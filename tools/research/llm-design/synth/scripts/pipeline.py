# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a design through the brief-to-board stages in order, and refuse a stage while an earlier gate is unmet.

    pipeline.py DESIGN_DIR status                 # every stage's gate and the next thing to do
    pipeline.py DESIGN_DIR build|board|preflight|size|layout|physics|warnings|review|fab [--seed N] [--time S]

Run from the repo root in the haslam venv with ~/.cache/haslambench/env.sh sourced (KICAD10_*_DIR set). DESIGN_DIR is
tools/research/llm-design/designs/<slug>. State and outputs: haslam-work/<slug>/pipeline/ (status.json per stage).

The stage table in docs/topics/workflow/brief-to-board.md is prose: an agent decides what "done" means, and in the
obd-solar run it skipped reading the rules, the DRC warnings, the physics, the seeds and the review (FRICTION.md
#39). Here each stage writes PASS/FAIL with its evidence, a stage runs only when every earlier gate passed and is
newer than the design's sources, and `fab` is the last stage, so fabrication files exist only for a board that
passed everything.

| stage | does | gate |
|---|---|---|
| build | haslamsynth jlc + build | exit 0 (0 unwaived errors, ERC, parity) |
| board | sch_to_board.py at the chosen outline (size stage's best, else board.json) | board written |
| preflight | preflight.py --probe | 0 FAIL (incl. board.fab: the fab profile) |
| size | size_search.py (resumable; may need several calls; density options pass through; board.json "outline_required" tries only that outline) | a fitting outline exists: one that passed, or failed only locally (starved_thermal, <= 3 router clearance slips, 0 unconnected) |
| layout | layout.sh, HASLAM_EVAL=0, one seed per call | >= SEEDS seeds routed; best passes DRC (0/0) and width_check |
| physics | haslam.excite.evaluate + haslam.intent status + haslam.physics.return_path on every passing seed; saves each seed as it finishes and keeps the best physics rank; compares tj_<ref> design calcs with haslam's junction temperatures | that seed: evaluation complete, no hard term violated or untested (--return-gate: no return-path warning on a net the intent states t_r_s for) |
| warnings | DRC warnings of the physics stage's seed by type, plus tombstone_risk (tombstone_check.py) | every type listed in DESIGN_DIR/drc_warnings.json with a reason |
| review | an independent review | DESIGN_DIR/REVIEW.md newer than design.py and parts.py, with header lines `Reviewer: <who>` and `Independent: yes` |
| fab | fab_outputs.py (no --allow-open) | fab-report gate pass; no blocking question open in report.md |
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
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
STAGES = ["build", "board", "preflight", "size", "layout", "physics", "warnings", "review", "fab"]
SEEDS = int(os.environ.get("HASLAM_PIPELINE_SEEDS", "3"))


class Ctx:
    def __init__(self, design_dir):
        self.dd = Path(design_dir).resolve()
        self.slug = self.dd.name
        self.out = self.dd / "out"
        self.work = REPO / "haslam-work" / self.slug / "pipeline"
        self.work.mkdir(parents=True, exist_ok=True)
        self.status_p = self.work / "status.json"
        self.status = json.loads(self.status_p.read_text()) if self.status_p.exists() else {}

    def save(self):
        self.status_p.write_text(json.dumps(self.status, indent=1))

    provisional = False

    def record(self, stage, ok, detail, quiet=False, **extra):
        # re-read first: stages run as separate (queued) processes, and writing back the copy read at start erased
        # what other stages recorded meanwhile (obd-solar FRICTION.md #86: a 10-min physics job wiped warnings/review)
        if self.status_p.exists():
            self.status = json.loads(self.status_p.read_text())
        self.status[stage] = {"ok": bool(ok), "detail": detail, "at": time.time(), **extra}
        if self.provisional:
            self.status[stage]["provisional"] = True
            detail = f"[provisional] {detail}"
        self.save()
        if not quiet:
            print(f"{stage}: {'PASS' if ok else 'FAIL'} {detail}")
        return 0 if ok else 1

    def sources_mtime(self):
        files = [self.dd / "design.py", self.dd / "parts.py", self.dd / "board.json"]
        files += list((self.dd / "footprints").rglob("*")) if (self.dd / "footprints").exists() else []
        return max(f.stat().st_mtime for f in files if f.exists())

    def gate_ok(self, stage):
        """Passed, newer than the sources, and not run past an unmet gate (--provisional)."""
        s = self.status.get(stage)
        return bool(s and s["ok"] and not s.get("provisional") and s["at"] >= self.sources_mtime())


def haslam_py():
    """The haslam venv's python, chosen as layout.sh chooses it: HASLAM_PY, else <repo>/haslam/.venv/bin/python."""
    return os.environ.get("HASLAM_PY") or str(REPO / "haslam/.venv/bin/python")


def sh(cmd, log=None, env=None, cwd=None):
    with (open(log, "w") if log else open(os.devnull, "w")) as f:
        r = subprocess.run(cmd, stdout=f if log else subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           env=env or os.environ, cwd=cwd or REPO)
    return r.returncode, (Path(log).read_text() if log else r.stdout)


def tail_text(txt, n=300):
    """The end of a log, at most about n characters, starting at a line boundary (else a word boundary), so a stage
    detail never starts mid-word (the doorman-bus-gw test, 2026-12-05: "rman-bus-gw-bom.csv")."""
    txt = txt.strip()
    if len(txt) <= n:
        return txt
    cut = txt[-n:]
    nl = cut.find("\n")
    if 0 <= nl < len(cut) - 1:
        return "... " + cut[nl + 1:].strip()
    sp = cut.find(" ")
    return "... " + (cut[sp + 1:] if 0 <= sp < len(cut) - 1 else cut)


def kpy():
    """KiCad's Python: HASLAM_KICAD_PYTHON (a native KiCad), else $HASLAM_KICAD_WRAP python3 (as preflight.py)."""
    if os.environ.get("HASLAM_KICAD_PYTHON"):
        return os.environ["HASLAM_KICAD_PYTHON"].split()
    return (os.environ.get("HASLAM_KICAD_WRAP", "") + " python3").split()


def board_json(c):
    """The build's out/board.json (d.board + d.place.fixed merged with a hand board.json, haslamsynth.boardgeom),
    else the hand-written designs/<slug>/board.json."""
    return c.out / "board.json" if (c.out / "board.json").exists() else c.dd / "board.json"


def outline(c):
    s = c.status.get("size", {})
    if s.get("ok") and s.get("best"):
        return s["best"]
    return json.loads(board_json(c).read_text())["outline"]


# ---------------------------------------------------------------------------------------------------- stages
def st_build(c, a):
    synth = REPO / "tools/research/llm-design/synth/.venv/bin/haslamsynth"
    rc, txt = sh([str(synth), "jlc", str(c.dd / "design.py")], c.work / "jlc.log")
    rc, txt = sh([str(synth), "build", str(c.dd / "design.py"), "-v"], c.work / "build.log")
    last = txt.strip().splitlines()[-1] if txt.strip() else ""
    return c.record("build", rc == 0, last)


def st_board(c, a):
    W, H = outline(c)
    rc, txt = sh(kpy() + [str(HERE / "sch_to_board.py"), str(c.out), str(board_json(c)), "--outline", str(W), str(H)],
                 c.work / "board.log")
    return c.record("board", rc == 0, f"{W} x {H} mm" if rc == 0 else tail_text(txt), outline=[W, H])


def st_preflight(c, a):
    rc, txt = sh([sys.executable, str(HERE / "preflight.py"), str(c.out / f"{c.slug}.kicad_pcb"), "--probe"],
                 c.work / "preflight.log")
    fails = [ln for ln in txt.splitlines() if ln.startswith(("FAIL", "WARN"))]
    return c.record("preflight", rc == 0, txt.strip().splitlines()[-1] if txt.strip() else "", lines=fails)


def required_outline(bj):
    """[W, H] when board.json says the outline is a requirement (key "outline_required": true, or a non-empty
    string giving the reason, e.g. "REQ-4: fits the 50 x 35 mm enclosure"), else None. The size stage then tries
    only that outline (the dcdc-50v-buck test, 2026-12-05)."""
    try:
        d = json.loads(Path(bj).read_text())
    except (OSError, ValueError):
        return None
    req = d.get("outline_required")
    return [d["outline"][0], d["outline"][1]] if req and d.get("outline") else None


def size_args(a, req=None):
    """size_search.py options from the pipeline's: the density and shrink options pass through when given (the
    search's own defaults otherwise), a required outline becomes --outline."""
    out = ["--max-attempts", str(a.attempts)] + (["--time", str(a.time)] if a.time else [])
    for opt in ("start_density", "max_density", "shrink", "local_retries"):
        v = getattr(a, opt, None)
        if v is not None:
            out += [f"--{opt.replace('_', '-')}", f"{v:g}"]
    if getattr(a, "no_local", False):
        out.append("--no-local")
    if req:
        out += ["--outline", f"{req[0]:g}", f"{req[1]:g}"]
    return out


def size_detail(st, req=None):
    """(ok, detail) of the size stage from size_search's state.json."""
    done = st.get("attempts", [])
    best, cls = st.get("best"), st.get("best_class")
    ok = bool(best)
    if not done:
        return False, "no attempt yet: run `size`"
    head = (f"required outline {req[0]:g} x {req[1]:g} mm: " if req else "") + f"best {best}"
    if ok and cls == "local":
        head += (" (failed only locally there: " + "; ".join(st.get("best_local") or [])[:300]
                 + "; the layout seeds must clear them, or `layout` another seed)")
    elif ok and st.get("best_pass") and st["best_pass"] != best:
        head += f" (smallest outline that passed every gate: {st['best_pass']})"
    tail = f" after {len(done)} attempt(s)"
    if not st.get("finished", True):
        tail += " (search not finished: run `size` again)"
    elif st.get("stop") and not ok:
        tail += f" (stopped: {st['stop']})"
    return ok, head + tail


def st_size(c, a):
    req = required_outline(board_json(c))
    cmd = [sys.executable, str(HERE / "size_search.py"), str(c.out), str(board_json(c)), str(c.work / "size")]
    rc, txt = sh(cmd + size_args(a, req), c.work / "size.log")
    st = json.loads((c.work / "size" / "state.json").read_text()) if (c.work / "size" / "state.json").exists() else {}
    ok, detail = size_detail(st, req)
    done = st.get("attempts", [])
    return c.record("size", ok, detail, best=st.get("best"), best_class=st.get("best_class"),
                    best_local=st.get("best_local"), finished=st.get("finished"), required=req,
                    not_size=bool(done) and done[-1].get("class", "") == "width")


def _seed_runs(c):
    return sorted(p for p in (c.work / "layout").glob("s*") if (p / "eval").exists())


def _gates(run):
    sys.path.insert(0, str(HERE))
    from size_search import gates
    return gates(run)


def st_layout(c, a):
    if not c.gate_ok("board") or c.status["board"].get("outline") != list(outline(c)):
        return c.record("layout", False, "board stage is stale for the chosen outline: run `board` (and `preflight`) again")
    if not a.collect:                                   # --collect: only re-judge the seeds already routed
        seed = a.seed or (len(_seed_runs(c)) + 1)
        run = c.work / "layout" / f"s{seed}"
        env = dict(os.environ, HASLAM_EVAL="0", **({"HASLAM_TIME": str(a.time)} if a.time else {}))
        sh(["bash", str(HERE / "layout.sh"), str(c.out / f"{c.slug}.kicad_pcb"), str(run), str(seed)],
           c.work / f"layout-s{seed}.log", env=env)
    runs = _seed_runs(c)
    res = {r.name: {k: v[1] for k, v in _gates(r).items()} for r in runs}
    passing = [r for r in runs if all(ok for ok, _ in _gates(r).values())]
    best = passing[0] if passing else None          # the physics stage evaluates every passing seed and picks
    ok = len(runs) >= SEEDS and best is not None
    hint = shrink_hint(extent(best / f"{c.slug}.kicad_pcb")) if best else None
    if hint:
        print(f"  {hint}")
    return c.record("layout", ok, f"{len(runs)}/{SEEDS} seeds, {len(passing)} passing DRC and width"
                    + ("" if len(runs) >= SEEDS else f": run `layout` {SEEDS - len(runs)} more time(s)")
                    + (f"; {hint}" if hint else ""),
                    seeds=res, best=str(best) if best else None, passing=[str(r) for r in passing], shrink_hint=hint)


EXTENT = r'''
import json, sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
e = b.GetBoardEdgesBoundingBox()
mm = lambda r: [pcbnew.ToMM(v) for v in (r.GetLeft(), r.GetTop(), r.GetRight(), r.GetBottom())]
parts = []
for fp in b.GetFootprints():
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    parts.append(mm(cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)))
print("EXTENT " + json.dumps(dict(edge=mm(e), parts=[min(p[0] for p in parts), min(p[1] for p in parts),
                                                     max(p[2] for p in parts), max(p[3] for p in parts)])))
'''


def extent(board):
    """{edge, parts}: the board outline's and the parts' courtyards' bounding boxes [x0, y0, x1, y1] in mm (KiCad's
    Python), or None when KiCad cannot read the board."""
    if not Path(board).exists():
        return None
    try:
        r = subprocess.run(kpy() + ["-c", EXTENT, str(board)], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("EXTENT ")), None)
    return json.loads(line[7:]) if line else None


SHRINK_MARGIN_MM = 1.0          # per side beyond the courtyards: edge clearance (JLC 0.3 mm) plus a pour border
SHRINK_REPORT = 0.10            # report when the outline could lose at least this share of its area


def shrink_hint(ext, margin=SHRINK_MARGIN_MM):
    """'parts span ... : the outline could shrink to W x H mm (-N % area)' when the routed parts' courtyards plus
    `margin` per side leave at least SHRINK_REPORT of the outline empty (the doorman-bus-gw test, 2026-12-05: 83 x 86 mm
    with its right third empty), else None. A hint: edge-anchored parts move with the outline, so the size stage
    must route that outline (`size --start-density`, or a required outline) before it counts."""
    if not ext:
        return None
    e, p = ext["edge"], ext["parts"]
    W, H = e[2] - e[0], e[3] - e[1]
    w, h = min(W, p[2] - p[0] + 2 * margin), min(H, p[3] - p[1] + 2 * margin)
    if W <= 0 or H <= 0 or 1 - (w * h) / (W * H) < SHRINK_REPORT:
        return None
    side = lambda v, full: math.ceil(v) if v < full - 0.5 else round(full)     # the edge box includes its line
    return (f"parts' courtyards span {p[2] - p[0]:.1f} x {p[3] - p[1]:.1f} mm of the {W:.0f} x {H:.0f} mm outline: "
            f"it could shrink to about {side(w, W)} x {side(h, H)} mm (-{1 - w * h / (W * H):.0%} area, "
            f"{margin:g} mm margin) if the brief wants it small; route that outline in the size stage first")


def _provisional_rank(run):
    """Sort key for a seed that failed a gate: KiCad DRC errors + unconnected, then the too-narrow length summed over
    nets (width.json short_mm), then the seed's name. A missing report ranks last."""
    try:
        d = json.loads((run / "eval" / "drc.json").read_text())
        drc = sum(v.get("severity") == "error" for v in d.get("violations", [])) + len(d.get("unconnected_items", []))
    except (OSError, ValueError):
        drc = float("inf")
    try:
        nets = json.loads((run / "eval" / "width.json").read_text()).get("nets", {})
        narrow = sum(n.get("short_mm", 0.0) for n in nets.values() if n.get("verdict") == "fail")
    except (OSError, ValueError):
        narrow = float("inf")
    return (drc, narrow, run.name)


def _best(c):
    """The best passing seed; provisionally (no passing seed) the least bad routed one (_provisional_rank). Before,
    provisional physics took the first seed, whatever its DRC and width (obd-solar FRICTION.md #82)."""
    best = c.status.get("layout", {}).get("best")
    if not best and c.provisional:
        runs = sorted(_seed_runs(c), key=_provisional_rank)
        best = str(runs[0]) if runs else None
        if best:
            print(f"provisional: using {Path(best).name}, the seed with the fewest DRC errors, then least too-narrow mm")
    return best


def _hard_unwitnessed(st):
    """Hard terms of a haslam.intent status that nothing tested: matched no observation (and no more specific term
    took its observations), or rested on sources the solver could not compute. Before, such a term passed the gate
    (heat with no closed DC flow returns no temperatures; docs/research/physics-coverage-2612.md)."""
    return [r["id"] for r in st.get("terms") or [] if r.get("tier") == "hard"
            and (r.get("incomplete") or (not r.get("matched") and not r.get("overridden_by")))]


def failing_terms(st):
    """The hard terms a haslam.intent status says are violated: [{id, obs, value, limit, margin, dominant}] (the
    status's own strings; dominant names the source and condition that set the worst value)."""
    return [dict(id=r["id"], obs=r.get("obs"), value=r.get("value"), limit=r.get("limit"), margin=r.get("margin"),
                 dominant=r.get("dominant"), **({"f_MHz": r["f_MHz"]} if r.get("f_MHz") else {}))
            for r in (st or {}).get("terms") or [] if r.get("tier") == "hard" and r.get("met") is False]


def term_line(t):
    """'T-TJ-U1 151.4 C (max 150 C, margin -1.434 C; worst: junction temperature of U1)'."""
    return (f"{t['id']} {t.get('value')} ({t.get('limit')}"
            + (f", margin {t['margin']}" if t.get("margin") else "")
            + (f"; worst: {t['dominant']}" + (f" at {t['f_MHz']} MHz" if t.get("f_MHz") else "")
               if t.get("dominant") else "") + ")")


SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9}


def quantity(text):
    """(value, unit) of a status string such as '151.4 C', '1.256 mV', 'max 150 C', '889 µV'; None when it is not one.
    A prefix is folded into the value when a unit follows it ('mV' -> V; 'm' alone stays metres)."""
    m = re.search(r"(-?[0-9.]+(?:e[-+]?[0-9]+)?)\s*(\S*)\s*$", str(text or ""))
    if not m:
        return None
    v, unit = float(m.group(1)), m.group(2)
    if len(unit) > 1 and unit[0] in SI:
        return v * SI[unit[0]], unit[1:]
    return v, unit


SAME_SPREAD = 0.10      # every seed's value within 10 % of the limit of each other: the layout is not the lever


def same_hard_failure(seeds):
    """When every evaluated seed fails the same hard term(s) with similar values (their spread at most SAME_SPREAD of
    the limit), a line saying so, since another seed will not fix it (the dcdc-50v-buck test, 2026-12-05: three seeds at
    151.4-152.6 C against 150 C, and the stage still said to route another seed). None otherwise."""
    if len(seeds) < 2 or any(v["ok"] or not v.get("terms") for v in seeds.values()):
        return None
    common = frozenset.intersection(*[frozenset(t["id"] for t in v["terms"]) for v in seeds.values()])
    if not common:
        return None
    out = []
    for tid in sorted(common):
        ts = [t for v in seeds.values() for t in v["terms"] if t["id"] == tid]
        vals, lim = [quantity(t.get("value")) for t in ts], quantity(ts[0].get("limit"))
        if any(q is None for q in vals) or lim is None or len({q[1] for q in vals}) != 1:
            return None
        nums = [q[0] for q in vals]
        if max(nums) - min(nums) > SAME_SPREAD * max(abs(lim[0]), 1e-30):
            return None
        out.append(f"{tid} {min(nums):.4g}-{max(nums):.4g} {vals[0][1]} against {lim[0]:.4g} {lim[1]}")
    return (f"design issue: all {len(seeds)} seeds fail the same hard term(s) with similar values ("
            + "; ".join(out) + "): another seed will not fix it; change the design (the part, its copper, its "
            "operating point or the stated facts), rebuild and route again")


def physics_verdict(st):
    """(ok, reasons, rank key) of one seed's haslam.intent status. Fails on: no score, an incomplete evaluation, a hard
    violation (each violated term named with its value, limit and worst case: the dcdc-50v-buck test, 2026-12-05), a hard
    term nothing tested. Key: failing seeds last, then hard violation, then limit + cost
    (haslam.intent.objective.key)."""
    if st is None:
        return False, ["no eval/status.json (see excite.log)"], (1, float("inf"), float("inf"), float("inf"))
    tiers = st.get("tiers")
    complete = st.get("complete", tiers is not None and not st.get("not_computed"))
    hard = (tiers or {}).get("hard", 0)
    blind = _hard_unwitnessed(st)
    why = []
    if not complete:
        why.append(f"incomplete: {st.get('why_incomplete') or st.get('not_computed')}")
    if hard:
        terms = failing_terms(st)
        why.append(f"hard violation {hard:g}: " + "; ".join(term_line(t) for t in terms) if terms
                   else f"{hard:g} hard violation(s)")
    if blind:
        why.append(f"hard term(s) {blind} tested nothing (matched no observation or rest on uncomputed sources): "
                   "fix the term's obs/where, or make it 'report' if the board cannot show it")
    priced = (tiers["limit"] + tiers["cost"]) if tiers else float("inf")
    return not why, why, (int(bool(why)), len(blind), hard if tiers else float("inf"), priced)


def _fresh(out, *inputs):
    return out.exists() and all(out.stat().st_mtime >= p.stat().st_mtime for p in inputs if p.exists())


def _load_json(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def _saved(out, *inputs):
    """out exists, is newer than every input, and parses: a seed's saved result can be reused."""
    return _fresh(out, *inputs) and _load_json(out) is not None


def _evaluate(c, run, refresh=False):
    """haslam.excite.evaluate + haslam.intent status of one routed seed, reusing outputs newer than its board and
    intent unless refresh. Each output is written under a temporary name and renamed when complete, so a stage killed
    mid-seed (the doorman-bus-gw test, 2026-12-05: the 2 h job limit) keeps every finished seed and leaves no half-written
    file that a rerun would take for a result. Returns (status dict or None, error text or None)."""
    board = run / f"{c.slug}.kicad_pcb"
    intent = run / f"{c.slug}.haslam_intent.json"
    ex, sp = run / "eval/excite.json", run / "eval/status.json"
    env = dict(os.environ, PYTHONPATH=str(REPO / "haslam/src"))
    py = haslam_py()
    if refresh or not _saved(ex, board, intent):
        # 0.125 mm cell windows: the default 0.0625 mm needed > 8.5 GB on obd-solar's spread U301 input loop
        # (FRICTION #52)
        part = ex.with_name("excite.part.json")
        rc, _ = sh([py, "-u", "-W", "ignore", "-m", "haslam.excite.evaluate", str(board), "--intent", str(intent),
                    "--cell-pitch", os.environ.get("HASLAM_CELL_PITCH", "0.125"), "-o", str(part)],
                   c.work / f"excite-{run.name}.log", env=env)
        if rc != 0:
            # a negative code is a signal: -9 is SIGKILL, which on a container is usually the OOM killer (the
            # obd-solar evaluation was killed at 13 GB resident on a 15 GB host, FRICTION.md #52)
            why = f"killed by signal {-rc} (SIGKILL: check `dmesg` for the OOM killer)" if rc < 0 else f"exit {rc}"
            return None, f"haslam.excite.evaluate {why}; see {c.work / f'excite-{run.name}.log'}"
        if part.exists():
            os.replace(part, ex)
    else:
        print(f"  {run.name}: reusing the saved evaluation (eval/excite.json is newer than its board and intent)")
    if refresh or not _saved(sp, ex, intent):
        part = sp.with_name("status.part.json")
        sh([py, "-u", "-W", "ignore", "-m", "haslam.intent", "status", str(ex), "--intent", str(intent),
            "--detailed", "-o", str(part)], c.work / f"status-{run.name}.log", env=env)
        if not part.exists():
            return None, None                   # a stale status.json is no verdict on the new evaluation
        os.replace(part, sp)
    return _load_json(sp), None


def edge_critical(intent):
    """Nets the intent states an edge for (facts nets.<net>.t_r_s): the designer said their edges matter."""
    try:
        doc = json.loads(Path(intent).read_text())
    except (OSError, ValueError):
        return set()
    facts = doc.get("facts") or {} if doc.get("schema") else doc
    return {n for n, d in (facts.get("nets") or {}).items() if isinstance(d, dict) and "t_r_s" in d}


def _return_path(c, run, refresh=False):
    """haslam.physics.return_path of one routed seed (eval/return_path.json, reused while newer than the board and
    intent). Returns the result dict, or None when it did not run (the log says why)."""
    board = run / f"{c.slug}.kicad_pcb"
    intent = run / f"{c.slug}.haslam_intent.json"
    out = run / "eval/return_path.json"
    if refresh or not _fresh(out, board, intent):
        env = dict(os.environ, PYTHONPATH=str(REPO / "haslam/src"))
        sh([haslam_py(), "-u", "-W", "ignore", "-m", "haslam.physics.return_path",
            str(board), "-o", str(out)], c.work / f"return-path-{run.name}.log", env=env)
    return json.loads(out.read_text()) if out.exists() else None


def return_verdict(rp, critical):
    """Reasons a seed fails the return-path gate: warn-level findings (dV/V >= 0.05, haslam.physics.return_path) on a
    net the intent states an edge for. Other nets' findings are left to the warnings and review stages."""
    if rp is None:
        return ["return-path check did not run (see return-path-*.log)"] if critical else []
    bad = {}
    for f in rp.get("findings") or []:
        if f["net"] in critical and f["severity"] == "warn":
            bad.setdefault(f["net"], []).append(f)
    return [f"{n}: {len(fs)} return-path warning(s), worst {fs[0]['kind']} at {fs[0]['at']} "
            f"(dV/V {fs[0]['dv']:.3f} at t_r {fs[0]['t_r_ns']:g} ns)" for n, fs in sorted(bad.items())]


def final_limits(c, run):
    """One report after seed selection. Never reuse a different seed's operating limits."""
    path = run / "eval/operating_limits.json"
    log = run / "eval/operating_limits.final.log"
    log.parent.mkdir(exist_ok=True, parents=True)
    cmd = [haslam_py(), "-m", "haslam.stage.operating_limits",
           str(run / f"{c.slug}.kicad_pcb"), "--intent", str(run / f"{c.slug}.haslam_intent.json")]
    if os.environ.get("HASLAM_OPERATING_REQUEST"):
        cmd.extend(["--request", str(Path(os.environ["HASLAM_OPERATING_REQUEST"]).resolve())])
    try:
        # no time limit of its own: it runs to its end, and a failure is reported with its log
        code, text = sh(cmd, log, env=dict(os.environ, PYTHONPATH=str(REPO / "haslam/src")))
        if code:
            raise RuntimeError(f"operating limits process exited {code}: {tail_text(text)} (log {log})")
        report = json.loads(text.strip().splitlines()[-1])
        if report.get("schema") != "haslam.operating-limits/1":
            raise ValueError(f"no operating limits report in its output (log {log})")
    except (OSError, ValueError, RuntimeError, IndexError) as exc:
        print(f"  FAILED operating limits: {exc}")
        report = dict(state="unknown", verified=False, missing=[str(exc)])
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=1) + "\n")
    print("  Operating limits " + json.dumps(report.get("summary", report)))
    return report


def st_physics(c, a):
    """Evaluate every seed that passed DRC and width (not only the first) and keep the one with the best physics
    rank; the gate passes when that seed's evaluation is complete, has no hard violation and no untested hard term.
    Before, the first passing seed was the only one evaluated, and a failed gate never tried the others."""
    lay = c.status.get("layout", {})
    passing = lay.get("passing") or ([lay["best"]] if lay.get("best") else [])
    if not passing:
        best = _best(c)                                     # provisional: the least bad routed seed
        passing = [best] if best else []
    if not passing:
        return c.record("physics", False, "no passing seed")
    seeds, stats, keys = {}, {}, {}
    gate_rp = getattr(a, "return_gate", False)
    for b in passing:
        run = Path(b)
        st, err = _evaluate(c, run, refresh=a.fresh)
        if err:
            return c.record("physics", False, f"{run.name}: {err}")
        ok, why, key = physics_verdict(st)
        rwhy = return_verdict(_return_path(c, run, refresh=a.fresh),
                              edge_critical(run / f"{c.slug}.haslam_intent.json"))
        if rwhy and gate_rp:        # off by default: the thresholds are uncalibrated (physics-critics.md §7)
            why = why + rwhy
            ok, key = False, (1,) + tuple(key[1:])
        stats[run.name], keys[run.name] = st or {}, key
        tiers = (st or {}).get("tiers")
        seeds[run.name] = dict(ok=ok, why=why, return_path=rwhy, terms=failing_terms(st),
                               priced=round(tiers["limit"] + tiers["cost"], 4) if tiers else None)
        print(f"  {run.name}: {'pass' if ok else 'FAIL'}"
              + (f"  limits + costs {seeds[run.name]['priced']:.4g}" if tiers else "") + "".join(f"; {w}" for w in why)
              + ("".join(f"; (report only) {w}" for w in rwhy) if rwhy and not gate_rp else ""), flush=True)
        # progress in status.json after each seed (not a verdict: ok False, in_progress), so a killed stage shows what
        # it finished; the seed's own eval/ files are what a rerun reuses
        c.record("physics", False, f"in progress: {len(seeds)} of {len(passing)} seeds evaluated",
                 quiet=True, in_progress=True, seeds=seeds)
    pick = min(passing, key=lambda b: (keys[Path(b).name], Path(b).name))
    v = seeds[Path(pick).name]
    st = stats[Path(pick).name]
    tiers = st.get("tiers")
    n_ok = sum(s["ok"] for s in seeds.values())
    same = same_hard_failure(seeds)
    tj = tj_disagreements(calcs_of(c.out / "report.md"), junction_temps(Path(pick) / "eval/excite.json", st))
    for w in tj:
        print(f"  WARN {w}")
    if same:
        print(f"  {same}")
    detail = (f"{Path(pick).name} of {len(seeds)} evaluated ({n_ok} passing)"
              + (f", limits {tiers['limit']:.4g} + costs {tiers['cost']:.4g} {st.get('currency', '')}" if tiers else "")
              + "".join(f"; {w}" for w in v["why"])
              + ("" if v["ok"] else f"; {same}" if same else
                 "; route another seed (`layout`) and run `physics` again, or fix the design")
              + "".join(f"; WARN {w}" for w in tj))
    limits = final_limits(c, Path(pick))
    return c.record("physics", v["ok"], detail, best=str(pick), seeds=seeds, design_issue=same,
                    tj_warnings=tj, operating_limits=limits)


# ------------------------------------------------------------------------------------- design calcs vs physics
TJ_CALC = re.compile(r"^tj_([a-z]+[0-9]+)(?:_|$)", re.I)
# A hand calc on a datasheet R_thJA against the board's own heat network: 10-30 K/W apart at ~0.5 W is 5-15 K;
# beyond 15 K one of them rests on a wrong assumption (2026-12-05 tests: 44 K)
TJ_TOLERANCE_C = 15.0


def calcs_of(report):
    """{name: (value, unit)} of the build's calculations (out/report.md, '## Calculations' table: | Name | Value |
    Limit | Expression | Note |)."""
    try:
        text = Path(report).read_text()
    except OSError:
        return {}
    out, on = {}, False
    for ln in text.splitlines():
        if ln.startswith("## "):
            on = ln.strip() == "## Calculations"
            continue
        cells = [x.strip() for x in ln.strip().strip("|").split("|")] if on and ln.startswith("|") else []
        if len(cells) >= 2 and cells[0] not in ("Name", "") and not set(cells[0]) <= set("-: "):
            q = quantity(cells[1])
            if q:
                out[cells[0]] = q
    return out


def junction_temps(excite, status=None):
    """{ref: worst junction temperature in C} from haslam's evaluation: excite.json temp.junction observations (worst
    over corners), else the status's terms and unclaimed rows labelled 'junction temperature of <ref>'."""
    out = {}
    ev = _load_json(excite) or {}
    for o in ev.get("observations") or []:
        part = (o.get("scope") or {}).get("part")
        if o.get("id") == "temp.junction" and part and o.get("values"):
            out[part] = max(out.get(part, float("-inf")), max(o["values"]))
    if out:
        return out
    for r in ((status or {}).get("terms") or []) + ((status or {}).get("unclaimed") or []):
        m = re.match(r"junction temperature of (\S+)", str(r.get("dominant") or r.get("label") or ""))
        q = quantity(r.get("value") or r.get("worst"))
        if m and q and q[1] == "C" and (r.get("obs") == "temp.junction"):
            out[m.group(1)] = max(out.get(m.group(1), float("-inf")), q[0])
    return out


def tj_disagreements(calcs, tj, tol=TJ_TOLERANCE_C):
    """Lines for each design calc named tj_<ref>[_...] in C whose value differs from haslam's junction temperature
    of that part by more than tol (the dcdc-50v-buck test, 2026-12-05: calc tj_u1_max 107 C, haslam 151 C, and nothing
    compared them). A calc whose part haslam did not observe is named too: its claim is unchecked."""
    out = []
    refs = {r.upper(): r for r in tj}
    for name, (v, unit) in sorted(calcs.items()):
        m = TJ_CALC.match(name)
        if not m or unit != "C":
            continue
        ref = refs.get(m.group(1).upper())
        if ref is None:
            out.append(f"calc {name} {v:.4g} C: haslam reports no junction temperature for {m.group(1).upper()}, "
                       "so nothing checked it")
        elif abs(tj[ref] - v) > tol:
            out.append(f"calc {name} {v:.4g} C but haslam's worst junction temperature of {ref} is {tj[ref]:.4g} C "
                       f"({tj[ref] - v:+.0f} K, tolerance {tol:g} K; the calc is "
                       + ("optimistic" if tj[ref] > v else "conservative") + "): one of them rests on a wrong "
                       "assumption (R_thJA against this board's copper, the loss, the ambient); reconcile them")
    return out


def _chosen(c):
    """The seed later stages work on: the physics stage's pick, else the layout stage's (provisional) best."""
    return c.status.get("physics", {}).get("best") or _best(c)


def st_warnings(c, a):
    best = _chosen(c)
    if not best:
        return c.record("warnings", False, "no passing seed")
    d = json.loads((Path(best) / "eval/drc.json").read_text())
    ack_p = c.dd / "drc_warnings.json"
    ack = json.loads(ack_p.read_text()) if ack_p.exists() else {}
    ts = tombstones(Path(best), c.slug)
    if ts is None:
        return c.record("warnings", False, "tombstone check did not run (tombstone_check.py, KiCad's Python)")
    for w in ts["warnings"]:
        print(f"  tombstone_risk {w['ref']} ({w['size']}): {w['why']}")
    table = warning_table(d, ack, {"tombstone_risk": len(ts["warnings"])})
    for row in table:
        print(f"  {row['type']:24} {row['count']:4}  "
              + (f"acknowledged: {row['reason'][:110]}" if row["reason"] else "UNACKNOWLEDGED (needs a reason in "
                 "drc_warnings.json, or a fix)"))
    missing = [r["type"] for r in table if not r["reason"]]
    n = sum(r["count"] for r in table)
    return c.record("warnings", not missing,
                    f"{len(table)} warning types ({n} warnings); unacknowledged: "
                    + ", ".join(f"{r['type']} x{r['count']}" for r in table if not r["reason"]) if missing
                    else f"{len(table)} warning types ({n} warnings), each with a reason in drc_warnings.json",
                    types=table)


def tombstones(run, slug):
    """run/eval/tombstone.json (layout.sh writes it; run here when missing): small two-terminal parts with asymmetric
    pad copper (FRICTION.md #68). None when the check cannot run."""
    p = run / "eval" / "tombstone.json"
    if not p.exists():
        sh(kpy() + [str(HERE / "tombstone_check.py"), str(run / f"{slug}.kicad_pcb"), "--json", str(p)])
    return json.loads(p.read_text()) if p.exists() else None


def warning_table(drc, ack, extra=None):
    """Each DRC warning type of a report, plus `extra` {type: count} from the pipeline's own checks
    (tombstone_risk), with its count and the drc_warnings.json reason it matched ('' = none), most frequent first
    (FRICTION.md #38: a gate that counted errors only let 349 warnings through unread)."""
    counts = {t: n for t, n in (extra or {}).items() if n}
    for v in drc.get("violations", []):
        if v.get("severity") == "warning":
            counts[v["type"]] = counts.get(v["type"], 0) + 1
    return [dict(type=t, count=n, reason=str(ack.get(t, "")).strip())
            for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def edit_time(p):
    """When file p last changed: its last commit's time if git tracks it unmodified, else its mtime. A fresh checkout
    gives every file the checkout's mtime in write order, so mtimes alone made the review gate's verdict depend on
    which file git wrote last (obd-solar FRICTION.md #84)."""
    p = Path(p)
    try:
        dirty = subprocess.run(["git", "status", "--porcelain", "--", p.name], cwd=p.parent, capture_output=True,
                               text=True, timeout=30)
        log = subprocess.run(["git", "log", "-1", "--format=%ct", "--", p.name], cwd=p.parent, capture_output=True,
                             text=True, timeout=30)
        if dirty.returncode == 0 and not dirty.stdout.strip() and log.returncode == 0 and log.stdout.strip():
            return float(log.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return p.stat().st_mtime


def review_header(text):
    """{reviewer, independent} from REVIEW.md's header lines (before the first '## ' section): `Reviewer: <who>` and
    `Independent: yes|no`, any case, markdown emphasis allowed (**Reviewer:** x). Missing keys are None."""
    out = dict(reviewer=None, independent=None)
    for ln in text.splitlines():
        if ln.startswith("## "):
            break
        m = re.match(r"^[\s>*_-]*(reviewer|independent)[*_\s]*:[*_\s]*(.*?)[*_\s]*$", ln, re.I)
        if m:
            out[m.group(1).lower()] = m.group(2).strip() or None
    return out


REVIEW_HOW = ("an independent review is one written by a reader who did not write the design: a fresh session or "
              "sub-agent given only design.py, parts.py, out/report.md and docs/topics/workflow/"
              "design-review-checklist.md, or a person; it puts `Reviewer: <who>` and `Independent: yes` at the top "
              "of REVIEW.md")


def review_verdict(rv, sources):
    """(ok, detail) of the review gate: REVIEW.md exists, is newer than every source, and its header says
    `Independent: yes` with a `Reviewer:` (2026-12-05 tests: a self-review passed the gate)."""
    if not rv.exists():
        return False, f"write REVIEW.md following docs/topics/workflow/design-review-checklist.md; {REVIEW_HOW}"
    if edit_time(rv) < max(edit_time(s) for s in sources):
        return False, "REVIEW.md is older than design.py/parts.py: review the current design again"
    h = review_header(rv.read_text())
    ind = (h["independent"] or "").lower()
    if not h["reviewer"] or ind not in ("yes", "no"):
        return False, ("REVIEW.md has no `Reviewer: <who>` and `Independent: yes|no` header lines; " + REVIEW_HOW)
    if ind != "yes":
        return False, f"REVIEW.md is a self-review (Reviewer: {h['reviewer']}, Independent: no); {REVIEW_HOW}"
    return True, f"REVIEW.md is current, independent (Reviewer: {h['reviewer']})"


def st_review(c, a):
    ok, detail = review_verdict(c.dd / "REVIEW.md", [c.dd / f for f in ("design.py", "parts.py")])
    return c.record("review", ok, detail)


def st_fab(c, a):
    rep = (c.out / "report.md").read_text() if (c.out / "report.md").exists() else ""
    blocking = "BLOCKING" in rep and "not ready for fabrication" in rep.lower()
    best = Path(c.status["physics"]["best"])
    fab = c.work / "fab"
    if fab.exists():
        shutil.rmtree(fab)
    rc, txt = sh([sys.executable, str(HERE / "fab_outputs.py"), str(best / f"{c.slug}.kicad_pcb"), str(fab)],
                 c.work / "fab.log")
    ok = rc == 0 and (fab / "fab-report.json").exists() and not blocking
    return c.record("fab", ok, ("blocking questions open in report.md; " if blocking else "") + tail_text(txt))


RUN = {"build": st_build, "board": st_board, "preflight": st_preflight, "size": st_size, "layout": st_layout,
       "physics": st_physics, "warnings": st_warnings, "review": st_review, "fab": st_fab}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("design_dir")
    ap.add_argument("stage", choices=["status"] + STAGES)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--time", type=int, default=0)
    ap.add_argument("--attempts", type=int, default=2, help="size stage: attempts per call")
    ap.add_argument("--start-density", type=float, help="size: first outline's courtyard density (size_search.py)")
    ap.add_argument("--max-density", type=float, help="size: densest outline tried (size_search.py)")
    ap.add_argument("--shrink", type=float, help="size: area factor per step (size_search.py)")
    ap.add_argument("--local-retries", type=int, help="size: seeds tried again at an outline that failed only locally")
    ap.add_argument("--no-local", action="store_true",
                    help="size: count local failures (starved_thermal, a few router clearance slips) as too small")
    ap.add_argument("--collect", action="store_true", help="layout: judge the seeds already routed, route none")
    ap.add_argument("--return-gate", action="store_true",
                    help="physics: fail a seed with a return-path warning (haslam.physics.return_path, dV/V >= 0.05) "
                         "on a net the intent states an edge for (nets.<net>.t_r_s); default: reported only")
    ap.add_argument("--fresh", action="store_true",
                    help="physics: re-evaluate every seed (default: reuse eval/ outputs newer than board and intent)")
    ap.add_argument("--provisional", action="store_true",
                    help="run past unmet gates to explore later stages; results are marked provisional, never count "
                         "as passed, and fab refuses to run on them")
    a = ap.parse_args(argv)
    c = Ctx(a.design_dir)
    if a.stage == "status":
        nxt = None
        for s in STAGES:
            st = c.status.get(s)
            ok = c.gate_ok(s)
            mark = "PASS" if ok else ("PROV" if st and st.get("provisional") else
                                      ("STALE" if st and st["ok"] else ("FAIL" if st else "----")))
            print(f"{mark:5} {s:9} {st['detail'] if st else ''}")
            if not ok and nxt is None:
                nxt = s
        print(f"next: {nxt}" if nxt else "all gates pass")
        return 0
    i = STAGES.index(a.stage)
    unmet = [s for s in STAGES[:i] if not c.gate_ok(s)]
    if unmet and (not a.provisional or a.stage == "fab"):
        print(f"refused: {a.stage} needs {', '.join(unmet)} to pass first (pipeline.py {c.dd} status)"
              + ("; fab never runs provisionally (use fab_outputs.py --allow-open for a review copy)"
                 if a.provisional and a.stage == "fab" else ""))
        return 2
    if unmet:
        c.provisional = True
        print(f"provisional: {a.stage} runs although {', '.join(unmet)} did not pass; its result will not count")
    return RUN[a.stage](c, a)


if __name__ == "__main__":
    sys.exit(main())
