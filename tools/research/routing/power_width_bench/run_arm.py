# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run one router arm on one harness board and seed, then score its power-net widths.

    python run_arm.py ARM BOARD SEED [--time 120] [--results DIR] [--force]
    python run_arm.py --all [--arms a,b] [--boards x,y] [--seeds 1,2,3] [-j 2]

Runs in the haslam venv (PYTHONPATH=<repo>/haslam/src); calls kicad-cli and the arm's command.
ARM is a key of arms.json: {"command": template, "classes": optional class transform, "note": text}. The template is
a shell command like haslambench's --command, with {input} (a copy of the board with its .kicad_pro / .kicad_dru
beside it), {output}, {seed}, {time}, {workdir} (the run folder), {py} (this Python) and {repo}.
"classes": "min" sets every class wider than Default to the board minimum track width in the copy the arm routes
(the "route at what fits" floor); scoring always uses the board's own classes.

After the command: the board's real .kicad_pro / .kicad_dru are put beside the output, `kicad-cli pcb drc
--refill-zones --save-board` refills and checks it, width_check.py (IPC-2221 branch current) and the width_human
measures run on the refilled board. Writes RESULTS/<arm>/<board>/s<seed>/{board.kicad_pcb, drc.json, width.json,
metrics.json, log.txt}.

metrics.json, per power net (a net whose class is >= 1.2 x the Default width, with >= 2 pads):
- w_class: the class width; routed_mm: its track length.
- narrow_mm: length narrower than 0.95 x w_class anywhere.
- neck_mm: the same beyond 1 mm of every same-net pad and outside a same-net zone outline on the layer (width_human's
  share_neck numerator, reach 1.0, tol 0.05; the "too narrow" length the router could have avoided).
- share_neck: neck_mm / track length beyond the pad reach; deficit: width_human's missing-width share.
Board level: unrouted (DRC unconnected_items), DRC errors / warnings by type, pooled share_neck and deficit,
width_check fails and short mm, wall seconds, Freerouting's start-necked count when the arm wrote {workdir}/report.json,
and a placement arm's placement cost (displacement, hot loops, courtyard overlaps, outline) when it wrote
{workdir}/placement.json.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
WIDTH_CHECK = REPO / "tools/research/llm-design/synth/scripts/width_check.py"
FORK = Path.home() / ".cache/haslambench/haslam-freerouting-fork-06d2686/bin/freerouting"
BOARDS = ["buck_tssop", "ldo_sot23", "dense_cross", "obd_u301"]
REACH, TOL, WIDE = 1.0, 0.05, 1.2


def arms():
    return json.loads((HERE / "arms.json").read_text())


def env():
    e = dict(os.environ)
    home = Path.home() / ".cache/haslambench"
    e.setdefault("HASLAM_HOME", str(home))
    e.setdefault("HASLAM_KICAD_WRAP", "")
    e.setdefault("KICAD10_SYMBOL_DIR", "/usr/share/kicad/symbols")
    e.setdefault("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
    e.setdefault("HASLAM_BRIDGE_FREEROUTING", str(FORK))
    e["PYTHONPATH"] = str(REPO / "haslam/src") + (":" + e["PYTHONPATH"] if e.get("PYTHONPATH") else "")
    e.update(PYTHONHASHSEED="0", HASLAM_WORKERS="1", OMP_NUM_THREADS="1")
    return e


def class_min(pro_path):
    """Set every class wider than Default to the board minimum track width (in place)."""
    d = json.loads(pro_path.read_text())
    wmin = d["board"]["design_settings"]["rules"]["min_track_width"]
    cls = d["net_settings"]["classes"]
    w0 = next(c["track_width"] for c in cls if c["name"] == "Default")
    for c in cls:
        if c["track_width"] > w0 + 1e-9:
            c["track_width"] = wmin
    pro_path.write_text(json.dumps(d, indent=2) + "\n")


def power_ref(board):
    """width_human reference for a board with no human layout: {net: {w_h = w_class = class width}} for nets whose
    class is >= WIDE x Default and that have >= 2 pads."""
    from haslam.route.width_human import class_width
    ncs = board.rules.netclasses
    w0 = ncs["Default"].track_width
    pads = Counter(p.net for f in board.footprints for p in f.pads if p.net)
    out = {}
    for net, n in pads.items():
        w = class_width(board, net) or w0
        if n >= 2 and w >= WIDE * w0 - 1e-9:
            out[net] = dict(w_h=w, w_class=w, human_mm=None, role=None, by_role=False, by_width=True, basis="class")
    return out


def width_measures(pcb):
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.route import width_human as WH
    b = load(pcb, rules=True)
    ref = power_ref(b)
    rows = WH.measure_layout(b, ref, tol=TOL, reach=REACH, branch=False, pour=True)
    pads = WH._pads(b)
    nets = {}
    for net, r in sorted(ref.items()):
        w = r["w_class"]
        row = rows.get(net)
        narrow = sum(WH._seg_len(t) for t in b.tracks if t.net == net and t.width < (1 - TOL) * w)
        nets[net] = dict(w_class=w, routed_mm=round(row["routed_mm"], 2) if row else 0.0,
                         narrow_mm=round(narrow, 2),
                         neck_mm=round(row["num"]["share_neck"], 2) if row else 0.0,
                         beyond_mm=round(row["den"]["share_neck"], 2) if row else 0.0,
                         share_neck=row["share_neck"] if row else None, deficit=row["deficit"] if row else None,
                         min_width=min((t.width for t in b.tracks if t.net == net), default=None),
                         pads=len(pads.get(net, ())))
    pooled = WH.pooled(rows)
    return nets, dict(share_neck=pooled["share_neck"], deficit=pooled["deficit"], share_x=pooled["share_x"])


def drc_summary(drc):
    err, warn = Counter(), Counter()
    for v in drc.get("violations", []):
        (err if v.get("severity") == "error" else warn)[v["type"]] += 1
    return dict(unrouted=len(drc.get("unconnected_items", [])), errors=dict(err), warnings=dict(warn),
                n_errors=sum(err.values()))


def run(arm, board, seed, time_s=120.0, results=HERE / "results", force=False):
    spec = arms()[arm]
    src = HERE / "boards" / board
    out = Path(results) / arm / board / f"s{seed}"
    if (out / "metrics.json").exists() and not force:
        return json.loads((out / "metrics.json").read_text())
    if out.exists():
        shutil.rmtree(out)
    (out / "in").mkdir(parents=True)
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copy(src / f"{board}.{ext}", out / "in" / f"{board}.{ext}")
    if spec.get("classes") == "min":
        class_min(out / "in" / f"{board}.kicad_pro")
    pcb = out / "board.kicad_pcb"
    cmd = spec["command"].format(input=out / "in" / f"{board}.kicad_pcb", output=pcb, seed=seed, time=int(time_s),
                                 workdir=out, py=sys.executable, repo=REPO)
    log = open(out / "log.txt", "w")
    log.write(f"$ {cmd}\n")
    log.flush()
    t0 = time.monotonic()
    try:
        rc = subprocess.run(cmd, shell=True, cwd=out, env=env(), stdout=log, stderr=subprocess.STDOUT,
                            timeout=3 * time_s + 300).returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    wall = time.monotonic() - t0
    m = dict(arm=arm, board=board, seed=seed, time_s=time_s, rc=rc, wall_s=round(wall, 1), command=cmd)
    if not pcb.exists():
        m["status"] = "no_output"
        (out / "metrics.json").write_text(json.dumps(m, indent=1) + "\n")
        return m
    # score against the board's own rules and classes
    for ext in ("kicad_pro", "kicad_dru"):
        shutil.copy(src / f"{board}.{ext}", out / f"board.{ext}")
    for stray in out.glob("board.kicad_prl"):
        stray.unlink()
    r = subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones",
                        "--save-board", "-o", str(out / "drc.json"), str(pcb)], capture_output=True, text=True)
    log.write(f"\n$ kicad-cli pcb drc ... (rc {r.returncode})\n{r.stdout[-2000:]}{r.stderr[-2000:]}\n")
    m.update(drc_summary(json.loads((out / "drc.json").read_text())))
    r = subprocess.run([sys.executable, str(WIDTH_CHECK), str(pcb), str(src / "netlist.json"), "--injections",
                        str(src / "injections.json"), "--json", str(out / "width.json")], capture_output=True,
                       text=True, env=env())
    log.write(f"\n$ width_check.py (rc {r.returncode})\n{r.stdout[-4000:]}{r.stderr[-2000:]}\n")
    try:
        wc = json.loads((out / "width.json").read_text())
        m["width_check"] = dict(fail=wc.get("fail"), short_mm={n: round(v["short_mm"], 2)
                                                                for n, v in wc["nets"].items()})
    except (OSError, ValueError, KeyError) as e:
        m["width_check"] = dict(error=repr(e))
    m["nets"], m["pooled"] = width_measures(pcb)
    m["neck_mm_total"] = round(sum(v["neck_mm"] for v in m["nets"].values()), 2)
    m["narrow_mm_total"] = round(sum(v["narrow_mm"] for v in m["nets"].values()), 2)
    rep = out / "report.json"
    if rep.exists():
        try:
            tel = json.loads(rep.read_text()).get("router", {}).get("report", {}).get("telemetry", {})
            m["start_necked"] = tel.get("start_necked")
        except ValueError:
            pass
    pl = out / "placement.json"
    if pl.exists():     # a placement arm's report (haslam.place.power_room, push_blockers.py)
        try:
            pr = json.loads(pl.read_text())
            m["placement"] = {k: pr.get(k) for k in ("mode", "displacement_mm", "displaced", "loops_before",
                                                     "loops_after", "loop_ratio", "overlaps_after",
                                                     "outline_unchanged", "kept_round", "rounds", "partners",
                                                     "escape_unresolved", "extra_unresolved") if k in pr}
        except ValueError:
            pass
    m["status"] = "ok"
    log.close()
    (out / "metrics.json").write_text(json.dumps(m, indent=1) + "\n")
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("arm", nargs="?")
    ap.add_argument("board", nargs="?")
    ap.add_argument("seed", nargs="?", type=int)
    ap.add_argument("--time", type=float, default=120.0)
    ap.add_argument("--results", default=str(HERE / "results"))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--all", action="store_true", help="every arm x board x seed below (skips finished runs)")
    ap.add_argument("--arms", default="")
    ap.add_argument("--boards", default=",".join(BOARDS))
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("-j", type=int, default=2, help="runs at once (each runs one Freerouting); at most 2 here")
    a = ap.parse_args(argv)
    if not a.all:
        m = run(a.arm, a.board, a.seed, a.time, a.results, a.force)
        print(json.dumps({k: m.get(k) for k in ("arm", "board", "seed", "status", "wall_s", "unrouted", "n_errors",
                                                "neck_mm_total", "pooled")}))
        return 0
    jobs = [(arm, b, int(s)) for arm in (a.arms.split(",") if a.arms else arms()) for b in a.boards.split(",")
            for s in a.seeds.split(",")]

    def one(j):
        m = run(*j, time_s=a.time, results=a.results, force=a.force)
        print(f"{j[0]:10} {j[1]:12} s{j[2]} {m.get('status')} {m.get('wall_s')} s unrouted {m.get('unrouted')} "
              f"errors {m.get('n_errors')} neck_mm {m.get('neck_mm_total')}", flush=True)
    with ThreadPoolExecutor(a.j) as ex:
        list(ex.map(one, jobs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
