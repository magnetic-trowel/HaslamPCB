# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Placement arms from haslam's own placer: place the bench board from scratch, then route it with a router arm.

    python place_arm.py ROUTER_ARM INPUT OUTPUT --seed S --time T --workdir W [--place-set KEY=VALUE ...]
                        [--place-time 60] [--repair N]

1. Place: `haslam place INPUT --seed S --time PLACE_TIME` in work mode (HASLAM_BUDGET=work: the same work on any
   host load, so a placement is a function of board, seed and settings). `--place-set KEY=VALUE` sets a placer
   setting (haslam.route.constraints DEFAULTS) as the project's HASLAM_<KEY> text variable in the copy placed.
   Placements are cached in results/_placed/<sha of board + settings + seed + PLACE_VERSION>/: every router arm on
   the same placer setting and seed routes the same placement.
2. Route: ROUTER_ARM's arms.json command on the placed board (project files beside it), seed S, time T.
3. `--repair N`: haslam.route.power_repair on the routed board with at most N tries (move a part, re-route the
   nets it touches, keep the whole board only when it improved).

W/placement.json: the placer's settings, hot loops of the bench placement (loops_before) and of the placed board
(loops_after; haslam.place.power_room.hot_loops: the brief's commutation cells, else bulk decap loops), their ratio,
courtyard overlaps after, the placer's legality and its power_approach report; the repair's report when run.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_arm  # noqa: E402

PLACE_VERSION = "1"         # bump when the placer's control path changes (invalidates the cache)
CACHE = Path(os.environ.get("PWB_PLACE_CACHE") or HERE / "results" / "_placed")   # shared by queued jobs


def set_text_vars(pro, kv):
    d = json.loads(Path(pro).read_text())
    tv = d.setdefault("text_variables", {})
    for k, v in kv.items():
        tv["HASLAM_" + k.upper()] = str(v)
    Path(pro).write_text(json.dumps(d, indent=2) + "\n")


def poses_of(pcb):
    from haslam.board.kicad_file import load
    b = load(pcb, rules=True)
    return {fp.ref: (fp.x, fp.y, fp.rot, fp.side) for fp in b.footprints}


def loops(pcb):
    from haslam.board.kicad_file import load
    from haslam.place import power_room as PR
    b = load(pcb, rules=True)
    ctx = PR.context(b)
    return ctx.loop_lengths(ctx.poses0), PR.courtyard_overlaps(ctx, ctx.poses0)


def place(inp, seed, kv, place_time):
    """The placed board (cached) for input board `inp`, settings kv, seed. Returns (dir, placer report)."""
    inp = Path(inp)
    h = hashlib.sha1(inp.read_bytes())
    for ext in ("kicad_pro", "kicad_dru"):
        h.update(inp.with_suffix(f".{ext}").read_bytes())
    h.update(json.dumps([sorted(kv.items()), seed, place_time, PLACE_VERSION]).encode())
    key = CACHE / f"{inp.stem}-s{seed}-{h.hexdigest()[:16]}"
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / f"{key.name}.lock", "w") as lk:      # two router arms of one placement: place it once
        fcntl.flock(lk, fcntl.LOCK_EX)
        return _place(inp, seed, kv, place_time, key)


def _place(inp, seed, kv, place_time, key):
    out = key / f"{inp.stem}.kicad_pcb"
    if (key / "place.json").exists() and out.exists():
        return key, json.loads((key / "place.json").read_text())
    tmp = key.with_name(key.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copy(inp.with_suffix(f".{ext}"), tmp / f"{inp.stem}.{ext}")
    if kv:
        set_text_vars(tmp / f"{inp.stem}.kicad_pro", kv)
    e = run_arm.env()
    e["HASLAM_BUDGET"] = "work"
    rep = tmp / "placer.json"
    with open(tmp / "place.log", "w") as log:
        rc = subprocess.run([sys.executable, "-m", "haslam.cli", "place", str(tmp / f"{inp.stem}.kicad_pcb"),
                             str(tmp / "placed.kicad_pcb"), "--seed", str(seed), "--time", str(place_time),
                             "--report", str(rep)], env=e, stdout=log, stderr=subprocess.STDOUT).returncode
    if rc or not (tmp / "placed.kicad_pcb").exists():
        raise SystemExit(f"placement failed (rc {rc}): {tmp / 'place.log'}")
    shutil.move(tmp / "placed.kicad_pcb", tmp / f"{inp.stem}.kicad_pcb.placed")
    # the placed board under the board's name, with the board's own (unchanged) project files beside it
    os.replace(tmp / f"{inp.stem}.kicad_pcb.placed", tmp / f"{inp.stem}.kicad_pcb")
    for ext in ("kicad_pro", "kicad_dru"):
        shutil.copy(inp.with_suffix(f".{ext}"), tmp / f"{inp.stem}.{ext}")
    r = json.loads(rep.read_text())
    keep = dict(settings=kv, seed=seed, place_time=place_time, legal=r.get("legal"), exact=r.get("exact"),
                hpwl=r.get("hpwl"), scorecard=(r.get("scorecard") or {}).get("total_linear"),
                power_approach=r.get("power_approach"), anneal=(r.get("anneal") or {}).get("moves"),
                hazards=[h_.get("code") for h_ in r.get("hazards") or []])
    (tmp / "place.json").write_text(json.dumps(keep, indent=1, default=str) + "\n")
    shutil.rmtree(key, ignore_errors=True)
    tmp.rename(key)
    return key, keep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("router")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--time", type=int, default=120)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--place-set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--place-time", type=float, default=60.0)
    ap.add_argument("--repair", type=int, default=0, help="power_repair tries after routing (0: none)")
    ap.add_argument("--repair-arg", action="append", default=[], help="extra power_repair argument")
    a = ap.parse_args(argv)
    kv = dict(s.split("=", 1) for s in a.place_set)
    inp, out, wd = Path(a.input).resolve(), Path(a.output).resolve(), Path(a.workdir).resolve()
    key, prep = place(inp, a.seed, kv, a.place_time)
    placed = wd / "placed"
    placed.mkdir(parents=True, exist_ok=True)
    for f in key.iterdir():
        if re.search(r"\.(kicad_pcb|kicad_pro|kicad_dru)$", f.name):
            shutil.copy(f, placed / f.name)
    pb = placed / inp.name
    l0, _ = loops(inp)
    l1, ov = loops(pb)
    p0, p1 = poses_of(inp), poses_of(pb)
    rep = dict(mode="haslam_place" + ("+" + ",".join(f"{k}={v}" for k, v in sorted(kv.items())) if kv else ""),
               placer=prep, placement_key=key.name, loops_before=l0, loops_after=l1,
               loop_ratio={k: round(l1[k] / l0[k], 3) for k in l1 if l0.get(k)}, overlaps_after=ov,
               displacement_mm=round(sum(((p1[r][0] - p0[r][0]) ** 2 + (p1[r][1] - p0[r][1]) ** 2) ** 0.5
                                         for r in p1 if r in p0), 2),
               outline_unchanged=True)
    spec = run_arm.arms()[a.router]
    routed = out if not a.repair else wd / "routed.kicad_pcb"
    cmd = run_arm.command(spec, input=pb, output=routed, seed=a.seed, time=a.time, workdir=wd, py=sys.executable,
                          repo=run_arm.REPO)
    print(f"$ {cmd}", flush=True)
    rc = subprocess.run(cmd, shell=True, cwd=wd, env=run_arm.env()).returncode
    if a.repair and routed.exists():
        rr = wd / "repair.json"
        rcmd = [sys.executable, "-m", "haslam.route.power_repair", str(routed), str(out), "--placed", str(pb),
                "--seed", str(a.seed), "--tries", str(a.repair), "--report", str(rr), "--workdir",
                str(wd / "repair"), *a.repair_arg]
        src = HERE / "boards" / inp.stem
        if (src / "netlist.json").exists():
            # the physics width verdict the bench scores (width_check at the nets' i_max) as the repair's judge
            q = lambda f: shlex.quote(str(f))      # noqa: E731 - judge_fails fills {pcb} and {out} in quoted
            rcmd += ["--judge", f"{q(sys.executable)} {q(run_arm.WIDTH_CHECK)} {{pcb}} {q(src / 'netlist.json')} "
                                f"--injections {q(src / 'injections.json')} --json {{out}}"]
        print("$ " + " ".join(rcmd), flush=True)
        rc = subprocess.run(rcmd, cwd=wd, env=run_arm.env()).returncode
        if rr.exists():
            r_ = json.loads(rr.read_text())
            rep["repair"] = dict(neck_in=r_["input"]["neck_mm"], neck_end=r_["end"]["neck_mm"], kept=r_["kept"],
                                 changed=r_["changed"], repour=(r_.get("repour") or {}).get("why"),
                                 tries=[dict(cand=t["cand"], kept=t.get("kept"), why=t.get("why") or
                                             (t.get("move") or {}).get("why") or t.get("error"),
                                             moved=t.get("moved")) for t in r_["tries"]])
        if not out.exists():
            shutil.copy(routed, out)
    (wd / "placement.json").write_text(json.dumps(rep, indent=1, default=str) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
