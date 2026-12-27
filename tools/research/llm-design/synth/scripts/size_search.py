# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Find the smallest outline that passes the layout gates: start roomy, shrink while the board still fits.

    size_search.py DESIGN_OUT BOARD_JSON WORKDIR [--start-density 0.25] [--shrink 0.85] [--max-density 0.45]
                   [--seed 1] [--time S] [--max-attempts N] [--outline W H] [--local-retries 1] [--no-local]

Run from the repo root (layout.sh's working directory), in the haslam venv, with the job environment
(~/.cache/haslambench/env.sh). DESIGN_OUT is `haslamsynth build`'s out/ folder; BOARD_JSON should anchor its fixed
parts and holes to edges (board_spec.py) so it serves every outline.

1. Courtyard area from DESIGN_OUT/report.md (`layout.density`); the first outline keeps board.json's aspect ratio at
   --start-density courtyard density (default 25 %, roomy on 2 layers).
2. Each attempt: a copy of DESIGN_OUT in WORKDIR/<W>x<H>/out, sch_to_board.py --outline, preflight.py, then layout.sh
   with HASLAM_EVAL=0 (physics is scored once, at the chosen size) and HASLAM_TIME=--time when given.
3. Gates: KiCad DRC on the routed board 0 errors and 0 unconnected (eval/drc.json), width_check.py passes
   (eval/width.json), edge_check.py passes (eval/edge.json). Each attempt is classified (classify()):
   | class | meaning | search |
   |---|---|---|
   | pass | every gate passes | fits: shrink |
   | local | 0 unconnected, width passes, the only DRC errors are starved_thermal (a zone-fill spoke count) and at most MAX_SLIPS clearance / hole_clearance errors (router slips at one or two spots) | fits: shrink (more room would not change them); the layout stage must still pass its seeds |
   | edge | the same, but a part that belongs on an edge does not reach it or something stands in its mating direction (edge_check.py) | before any fit: the next seed (--local-retries), then stop; at once when a fixed part fails in preflight. Room does not move a part to its edge |
   | width | 0 unconnected and only local DRC errors, but tracks too narrow | before any fit: the next seed (--local-retries), then stop, naming the net, the place and what power copper tried: the router's widths do not depend on room |
   | size | anything else: open connections, other DRC errors, more slips, a failed preflight | grow (before a fit) or stop (after one) |
   Before the first fit the outline grows by 1/--shrink in area; after it, the next outline is the smallest fit
   shrunk by --shrink; the search stops at the first non-fit after a fit, at --max-density, or after --max-attempts
   this call. When the smallest fit only failed locally, it is routed again with the next seed (--local-retries
   times, default 1): a slip at one spot is usually seed-specific. --no-local makes local failures count as size
   failures (the search before the doorman-bus-gw test, 2026-12-05: 70 x 72 mm with 1 starved_thermal and 2 router
   clearance errors grew the board to 83 x 86 mm).
   --outline W H (a required outline, board.json "outline_required"): only that outline is tried (and retried with
   the next seed after a local failure); the search never grows or shrinks it.
4. WORKDIR/state.json records every attempt, so the search resumes where it stopped (calls can be short enough for a
   runner's time limit). It resumes only for the same inputs (design_inputs.size_inputs: nets, footprints, geometry,
   rules); the search of another design is kept aside as state-<hash>.json and a new one starts. `best` is the smallest fit (`best_class` pass or local, `best_local` the local errors the
   layout stage must clear); `best_pass` the smallest outline that passed every gate.
Exit 0 when a fitting outline exists.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design_inputs as DI  # noqa: E402

# Standalone pipeline scripts also run without the haslam package installed.
TRACK_CHECK = "all-track-errors/1"
INCOMPLETE_DRC = "incomplete DRC report or stale track check"


def courtyard_area(design_out):
    m = re.search(r"courtyards ([0-9.]+) mm2 on ([0-9.]+) mm2", (Path(design_out) / "report.md").read_text())
    if not m:
        raise SystemExit("no layout.density line in report.md: run haslamsynth build first")
    return float(m.group(1))


def outline_for(area, aspect, density):
    """(W, H) in whole mm with W/H = aspect and courtyard density `density`."""
    total = area / density
    h = math.sqrt(total / aspect)
    return (math.ceil(h * aspect), math.ceil(h))


def gates(run, require_modules=False):
    """{gate: (ok, detail)} for one routed attempt."""
    g = {}
    receipt = run / "eval" / "modules.json"
    if require_modules and not receipt.is_file():
        g["modules"] = (False, "missing module audit")
    if receipt.is_file():
        import hashlib
        data = json.loads(receipt.read_text())
        boards = list(run.glob("*.kicad_pcb"))
        current = (data.get("schema")=="haslam.modules/1" and data.get("implementation")=="M19m+M19n"
                   and len(boards)==1 and hashlib.sha256(boards[0].read_bytes()).hexdigest()==data.get("output_sha256"))
        mechanics = data.get("mechanics") or {}
        ok = (current and data.get("complete") and mechanics.get("clear", True) and
              all(not c.get("used") or (c.get("study",{}).get("complete") and
                  c["study"].get("track_check")==TRACK_CHECK and
                  "components_sha256" in data and "components_sha256" in c["study"] and
                  c["study"]["components_sha256"]==data["components_sha256"])
                  for c in data["cells"]))
        detail = "module audit complete" if ok else "module audit missing or stale"
        if current and mechanics.get("clear") is False:
            causes = ["overlap " + "/".join(row["pair"]) for row in mechanics.get("overlap", [])]
            causes.extend(f"{key} {ref}" for key in ("moved", "outside", "pad_only") for ref in mechanics.get(key, []))
            detail = "mechanical audit failed" + (": " + ", ".join(causes) if causes else "")
        g["modules"] = (bool(ok), detail)
    drc = run / "eval" / "drc.json"
    if drc.exists():
        d = json.loads(drc.read_text())
        if (not isinstance(d,dict) or not isinstance(d.get("violations"),list)
                or not isinstance(d.get("unconnected_items"),list)
                or ((require_modules or receipt.is_file()) and d.get("track_check")!=TRACK_CHECK)):
            g["drc"] = (False, INCOMPLETE_DRC)
        else:
            errs = [v for v in d["violations"] if v.get("severity") == "error"]
            unc = len(d["unconnected_items"])
            g["drc"] = (not errs and unc == 0, f"{len(errs)} errors, {unc} unconnected")
    else:
        g["drc"] = (False, "no eval/drc.json (DRC did not run)")
    w = run / "eval" / "width.json"
    if w.exists():
        report = json.loads(w.read_text())
        f = report.get("fail")
        if not isinstance(f, list):
            g["width"] = (False, "incomplete width report")
            return g
        detail = ["width check failed on " + "; ".join(width_failure(n, (report.get("nets") or {}).get(n) or {}, run) for n in f) if f else "no width failures reported"]
        if report.get("warn"):
            detail.append("warnings on " + ", ".join(report["warn"]))
        if report.get("plan_error"):
            detail.append("fallback current model: " + report["plan_error"])
        if report.get("unresolved_inputs"):
            detail.append("unresolved input wiring at " + ", ".join(report["unresolved_inputs"]))
        g["width"] = (not f, ". ".join(detail))
    else:
        g["width"] = (False, "no eval/width.json (width_check did not run)")
    e = run / "eval" / "edge.json"
    if e.exists():                                  # absent: a run routed before this gate existed
        d = json.loads(e.read_text())
        f, u = d.get("fail", []), d.get("unknown", [])
        g["edge"] = (not f, ("edge parts: " + "; ".join(f) if f else "edge parts at their edge")
                     + (f" (not judged: {'; '.join(u)})" if u else ""))
    return g


def width_failure(net, r, run):
    """'/PWR/SW at 1 A: 12.5 C rise at (43.86, 27.55) F.Cu (limit 10 C, fails above 9 C), narrowest track 0.35 mm; power
    copper: ...': the net, what the gate measured and where, and what the power copper stage tried
    (eval/power_copper.json "widths")."""
    m = r.get("margin", 1.0)
    at = lambda p: f" at ({p['x']:.2f}, {p['y']:.2f}) {p['layer']}" if p and "x" in p else ""
    what = {"heat": lambda: f"{r['hot_rise_c']:g} C rise{at(r.get('hot_at'))} (limit {r['rise_limit_c']:g} C, "
                            f"fails above {m * r['rise_limit_c']:g} C)",
            "current_density": lambda: f"{r['j_a_mm2']:g} A/mm2{at(r.get('j_at'))} (limit {r['j_limit_a_mm2']:g})",
            "drop": lambda: f"{r['drop_mv']:.3g} mV drop to {r.get('drop_load')} (limit {r['drop_allow_mv']:g} mV, "
                            f"fails above {m * r['drop_allow_mv']:g} mV)",
            "open_circuit": lambda: f"open circuit: {r.get('resistance_note', '')}"}
    out = []
    for k in r.get("physics_fail") or []:
        try:
            out.append(what[k]())
        except (KeyError, TypeError, ValueError):
            out.append(k)
    text = net + (f" at {r['i_max']:g} A" if r.get("i_max") else "") + (": " + ", ".join(out) if out else "")
    if r.get("min_mm"):
        text += f", narrowest track {r['min_mm']:g} mm"
    try:
        tried = json.loads((run / "eval" / "power_copper.json").read_text())["widths"]["lines"]
    except (OSError, ValueError, KeyError, TypeError):
        tried = []
    line = next((x for x in tried if x.startswith(net + ": ")), None)
    return text + (f"; power copper: {line[len(net) + 2:]}" if line else "")


# DRC error types that say nothing about room. starved_thermal: a pad joins its zone with fewer spokes than the zone
# asks (KiCad's fill on the finished copper; a refill or a zone-connect change clears it). clearance / hole_clearance
# at 0 unconnected: Freerouting leaves a connection open rather than break a rule it knows, so a clearance error on a
# board with every connection routed comes from a step after it (power copper, finishing, a functional rule the
# router was not given) at one spot, not from crowding (doorman-bus-gw 70 x 72 mm: 2 errors, one via and its track
# against one VIN track). MAX_SLIPS = 3 allows one or two such spots (a via and its track give 2 items); a crowded
# board shows unconnected items first, and dozens of clearance errors when it does not.
LOCAL_TYPES = ("starved_thermal",)
SLIP_TYPES = ("clearance", "hole_clearance")
MAX_SLIPS = 3
FIT = ("pass", "local")


def classify(run, allow_local=True):
    """(class, [reasons]) of one routed attempt: 'pass', 'local', 'width', 'edge' or 'size' (module docstring, step 3).
    Reasons name what failed: each local DRC error for 'local', the gate details otherwise."""
    g = gates(run)
    if all(ok for ok, _ in g.values()):
        return "pass", []
    if "modules" in g and not g["modules"][0]:
        return "size", [g["modules"][1]]
    if g["drc"][1] == INCOMPLETE_DRC:
        return "size", [g["drc"][1]]
    drc = run / "eval" / "drc.json"
    if not drc.exists() or not (run / "eval" / "width.json").exists():
        return "size", [d for ok, d in g.values() if not ok]
    d = json.loads(drc.read_text())
    unc = len(d.get("unconnected_items") or [])
    errs = [v for v in d.get("violations") or [] if v.get("severity") == "error"]
    minor = [v for v in errs if v.get("type") in LOCAL_TYPES]
    slips = [v for v in errs if v.get("type") in SLIP_TYPES]
    other = [v for v in errs if v.get("type") not in LOCAL_TYPES + SLIP_TYPES]
    local_drc = unc == 0 and not other and len(slips) <= MAX_SLIPS
    if local_drc and not g["width"][0]:
        return "width", [g["width"][1]]
    if local_drc and not g.get("edge", (True,))[0]:
        return "edge", [g["edge"][1]]
    if local_drc and allow_local:
        return "local", [_describe(v) for v in minor + slips]
    why = [g["drc"][1]] + [g[k][1] for k in ("width", "edge") if not g.get(k, (True,))[0]]
    if unc == 0 and not other and slips:
        why.append(f"{len(slips)} clearance errors (more than {MAX_SLIPS}: not a local slip)"
                   if len(slips) > MAX_SLIPS else "local errors only, counted as a failure (--no-local)")
    return "size", why


def _describe(v):
    """'starved_thermal: Pad 2 [GND] of U3 on F.Cu', 'clearance: Via [ADC_IN] vs Track [VIN] on F.Cu' (short)."""
    items = [it.get("description", "") for it in v.get("items") or []]
    if v.get("type") == "starved_thermal":
        items = [i for i in items if not i.startswith("Zone ")] or items
    items = [re.sub(r", length [0-9.]+ mm", "", i).replace(" on F.Cu - B.Cu", "") for i in items]
    return f"{v.get('type')}: {' vs '.join(items)}"[:160]


def attempt_class(x, allow_local=True):
    """An attempt record's class: from its routed run while that still exists (so a state written before classify()
    is judged the same way), else what the record says."""
    if x.get("stage") == "gates" and x.get("run") and (Path(x["run"]) / "eval").exists():
        return classify(Path(x["run"]), allow_local)[0]
    c = x.get("class") or ("pass" if x.get("ok") else "width" if x.get("not_size") else "size")
    return "size" if c == "local" and not allow_local else c


def attempt_seed(x, default=1):
    if x.get("seed"):
        return int(x["seed"])
    m = re.search(r"/s(\d+)$", x.get("run") or "")
    return int(m.group(1)) if m else default


def next_step(attempts, aspect, area, a):
    """(outline, seed, why) of the next attempt, or (None, None, why) to stop. Pure: from the attempt records alone,
    so a resumed search takes the same step. `a`: the parsed options."""
    allow = not a.no_local
    cls = [attempt_class(x, allow) for x in attempts]
    tried = {tuple(x["outline"]) for x in attempts}

    def at(ol):
        return [(x, c) for x, c in zip(attempts, cls) if tuple(x["outline"]) == tuple(ol)]

    def retry(ol, why):
        """Route the smallest fit again with the next seed while it only failed locally."""
        runs = at(ol)
        if any(c == "pass" for _, c in runs):
            return None, None, why
        if len(runs) > a.local_retries:
            return None, None, (f"{why}; {ol[0]} x {ol[1]} failed only locally on {len(runs)} seed(s): the layout "
                                "stage must clear those errors (another seed, a refill, a reroute)")
        seed = max(attempt_seed(x, a.seed) for x, _ in runs) + 1
        return tuple(ol), seed, f"{why}; {ol[0]} x {ol[1]} failed only locally: route it again with seed {seed}"

    def narrow(ol):
        """Every connection routed but a net is too narrow: the next seed, then stop with what the gate said."""
        runs = at(ol)
        d = runs[-1][0].get("detail")
        what = (d.get("width") if isinstance(d, dict) else d) or "too narrow (eval/width.txt)"
        if len(runs) <= a.local_retries:
            seed = max(attempt_seed(x, a.seed) for x, _ in runs) + 1
            return tuple(ol), seed, f"every connection routed, but {what}: route it again with seed {seed}"
        return None, None, (f"every connection routed on {len(runs)} seed(s), but {what}. A larger board does not widen "
                            "tracks: check the net's i_max (the gate reads it as the heating, RMS, current; a peak "
                            "belongs in i_peak), give the net room there, or state a thicker copper")

    if a.outline:
        ol = tuple(a.outline)
        if not at(ol):
            return ol, a.seed, "the required outline"
        if any(c == "local" for _, c in at(ol)):
            return retry(ol, "the required outline")
        if any(c == "pass" for _, c in at(ol)):
            return None, None, "the required outline passed"
        if at(ol)[-1][1] == "width" and len(at(ol)) <= a.local_retries:
            return narrow(ol)
        d = at(ol)[-1][0].get("detail")
        d = "; ".join(str(v) for v in d.values()) if isinstance(d, dict) else "; ".join(d) if isinstance(d, list) else d
        return None, None, ("the required outline failed (not only locally): fix the design or the outline"
                            + (f" ({d})" if d else ""))
    if not attempts:
        return outline_for(area, aspect, a.start_density), a.seed, "start"
    fits = [x for x, c in zip(attempts, cls) if c in FIT]
    if not fits:
        last = attempts[-1]["outline"]
        if cls[-1] == "edge":
            d = attempts[-1].get("detail")
            what = "; ".join(d) if isinstance(d, list) else (d or {}).get("edge") if isinstance(d, dict) else d
            if attempts[-1].get("stage") != "preflight" and len(at(last)) <= a.local_retries:
                seed = max(attempt_seed(x, a.seed) for x, _ in at(last)) + 1
                return tuple(last), seed, f"the placement missed an edge ({what}): try seed {seed}"
            return None, None, f"a larger board does not move a part to its edge: {what}"
        if cls[-1] == "width":
            return narrow(last)
        f = math.sqrt(1 / a.shrink)
        return (math.ceil(last[0] * f), math.ceil(last[1] * f)), a.seed, "grow: no outline fits yet"
    first = next(i for i, c in enumerate(cls) if c in FIT)
    small = min(fits, key=lambda x: x["outline"][0] * x["outline"][1])["outline"]
    if any(c not in FIT and tuple(attempts[i]["outline"]) != tuple(small) for i, c in enumerate(cls) if i > first):
        return retry(small, "shrunk past the smallest fitting outline")
    f = math.sqrt(a.shrink)
    ol = (math.ceil(small[0] * f), math.ceil(small[1] * f))
    if ol in tried:
        return retry(small, f"the next outline {ol[0]} x {ol[1]} was tried")
    if area / (ol[0] * ol[1]) > a.max_density:
        return retry(small, f"the next outline {ol[0]} x {ol[1]} is above --max-density {a.max_density:.0%}")
    return ol, a.seed, f"shrink from {small[0]} x {small[1]}"


def summarize(st, allow_local=True, only=None):
    """Set st's best (the smallest fitting outline), best_class ('pass' when a seed passed there, else 'local'),
    best_local (the local errors the layout stage must clear there) and best_pass (the smallest passing outline).
    only: a required outline; attempts at other outlines do not count."""
    recs = [(x, attempt_class(x, allow_local)) for x in st["attempts"]
            if only is None or list(x["outline"]) == list(only)]
    area = lambda x: x["outline"][0] * x["outline"][1]
    bp = min((x for x, c in recs if c == "pass"), key=area, default=None)
    bf = min((x for x, c in recs if c in FIT), key=area, default=None)
    st["best_pass"] = bp["outline"] if bp else None
    st["best"] = bf["outline"] if bf else None
    st["best_class"], st["best_local"] = None, []
    if bf is not None:
        same = [(x, c) for x, c in recs if x["outline"] == bf["outline"]]
        if any(c == "pass" for _, c in same):
            st["best_class"] = "pass"
        else:
            st["best_class"] = "local"
            st["best_local"] = sorted({w for x, c in same if c == "local" for w in _local_of(x)})
    return st


def _local_of(x):
    if x.get("run") and (Path(x["run"]) / "eval").exists():
        return classify(Path(x["run"]))[1]
    return x.get("local") or []


def snapshot_inputs(design_out, run):
    """Keep generated board UUIDs and their exact companion files with each seed."""
    root = run / "inputs"
    out = root / "out"
    shutil.copytree(design_out, out, ignore=shutil.ignore_patterns("*.kicad_pcb", "*-backups", "fp-info-cache"))
    # Keep the project-relative paths used by fp-lib-table and the width gate.
    fp = Path(design_out).resolve().parent / "footprints"
    if fp.is_dir():
        shutil.copytree(fp, root / "footprints")
    wi = Path(design_out).resolve().parent / "width_injections.json"
    if wi.is_file():
        shutil.copy2(wi, root / wi.name)
    return out


def attempt(design_out, board_json, wd, outline, seed, time_s, env):
    W, H = outline
    d = wd / f"{W}x{H}"
    run = d / f"s{seed}"
    if run.exists():                      # an earlier search's board and reports must not be read as this one's
        shutil.rmtree(run)
    out = snapshot_inputs(design_out, run)
    kpy = (env.get("HASLAM_KICAD_PYTHON") or (env.get("HASLAM_KICAD_WRAP", "") + " python3")).split()
    r = subprocess.run(kpy + [str(HERE / "sch_to_board.py"), str(out), str(board_json), "--outline", str(W), str(H)],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return {"outline": [W, H], "seed": seed, "ok": False, "class": "size", "stage": "sch_to_board",
                "detail": (r.stderr or r.stdout)[-400:]}
    board = next(out.glob("*.kicad_pcb"))
    r = subprocess.run([sys.executable, str(HERE / "preflight.py"), str(board)], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        fails = [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL")]
        edge = any(ln.startswith("FAIL board.edge") for ln in fails)
        return {"outline": [W, H], "seed": seed, "ok": False, "class": "edge" if edge else "size", "stage": "preflight",
                "detail": fails[:6]}
    lenv = dict(env, HASLAM_EVAL="0", **({"HASLAM_TIME": str(time_s)} if time_s else {}))
    with open(d / f"s{seed}.log", "w") as log:
        subprocess.run(["bash", str(HERE / "layout.sh"), str(board), str(run), str(seed)], stdout=log,
                       stderr=subprocess.STDOUT, env=lenv)
    g = gates(run, require_modules=True)
    cls, why = classify(run)
    if not g["modules"][0]:
        cls, why = "size", [g["modules"][1]]
    # not_size (kept for older readers): a board that routed every connection with only local DRC errors but fails
    # the width gate is not short of room: growing it does not change the widths the router draws (obd-solar 96 x 66)
    return {"outline": [W, H], "seed": seed, "ok": all(ok for ok, _ in g.values()), "stage": "gates",
            "detail": {k: v[1] for k, v in g.items()}, "run": str(run), "class": cls, "not_size": cls == "width",
            **({"local": why} if cls == "local" else {})}


def _mm(v):
    """A length in mm: an int when whole (the attempt folders are named <W>x<H>)."""
    f = float(v)
    return int(f) if f == int(f) else f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("design_out")
    ap.add_argument("board_json")
    ap.add_argument("workdir")
    ap.add_argument("--start-density", type=float, default=0.25)
    ap.add_argument("--shrink", type=float, default=0.85, help="area factor per step after a fit")
    ap.add_argument("--max-density", type=float, default=0.45)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--time", type=int, default=0, help="layout.sh budget per attempt, s (0: its default)")
    ap.add_argument("--max-attempts", type=int, default=3, help="attempts in this call (the search resumes)")
    ap.add_argument("--outline", type=_mm, nargs=2, metavar=("W", "H"),
                    help="a required outline: try only this one (board.json outline_required)")
    ap.add_argument("--local-retries", type=int, default=1,
                    help="seeds tried again at the smallest outline that failed only locally (default 1)")
    ap.add_argument("--no-local", action="store_true",
                    help="count local failures (starved_thermal, a few router clearance slips) as too small")
    a = ap.parse_args(argv)
    wd = Path(a.workdir).resolve()
    wd.mkdir(parents=True, exist_ok=True)
    state_p = wd / "state.json"
    area = courtyard_area(a.design_out)
    W0, H0 = json.loads(Path(a.board_json).read_text())["outline"]
    inputs = DI.size_inputs(a.design_out, next(Path(a.design_out).glob("*.kicad_pro")).stem, a.board_json)
    st = json.loads(state_p.read_text()) if state_p.exists() else None
    if st is not None and st.get("inputs") != inputs:
        old = wd / f"state-{DI.digest(st.get('inputs'))}.json"
        print(f"size_search: {', '.join(DI.changed(st.get('inputs'), inputs))} changed since this search: starting a new "
              f"one (the old one's record: {old.name})")
        state_p.replace(old)
        st = None
    st = st or {"area_mm2": area, "aspect": W0 / H0, "inputs": inputs, "attempts": []}
    env = dict(os.environ)
    ol, seed, why = next_step(st["attempts"], st["aspect"], area, a)
    for _ in range(a.max_attempts):
        if ol is None:
            break
        print(f"size_search: {ol[0]} x {ol[1]} mm ({area / (ol[0] * ol[1]):.0%} courtyard density), seed {seed}: "
              f"{why}", flush=True)
        res = attempt(Path(a.design_out).resolve(), Path(a.board_json).resolve(), wd, ol, seed, a.time, env)
        print(f"size_search: {'PASS' if res['ok'] else 'FAIL'} ({res['class']}) {res['stage']}: {res['detail']}"
              + "".join(f"\n  local: {w}" for w in res.get("local", [])), flush=True)
        st["attempts"].append(res)
        summarize(st, not a.no_local, a.outline)
        state_p.write_text(json.dumps(st, indent=1))
        ol, seed, why = next_step(st["attempts"], st["aspect"], area, a)
    summarize(st, not a.no_local, a.outline)
    st["finished"] = ol is None
    st["stop"] = why if ol is None else None
    st["required_outline"] = list(a.outline) if a.outline else None
    state_p.write_text(json.dumps(st, indent=1))
    if ol is None:
        print(f"size_search: stop: {why}")
    else:
        print(f"size_search: not finished: next {ol[0]} x {ol[1]} seed {seed} ({why}); run again")
    print(f"size_search: best {st.get('best')} ({st.get('best_class')}) after {len(st['attempts'])} attempt(s)"
          + "".join(f"\n  local at best: {w}" for w in st.get("best_local") or []) + f" ({state_p})")
    return 0 if st.get("best") else 1


if __name__ == "__main__":
    sys.exit(main())
