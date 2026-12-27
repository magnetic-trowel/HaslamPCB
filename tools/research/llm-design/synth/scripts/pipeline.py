# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a design through the brief-to-board stages in order, and refuse a stage while an earlier gate is unmet.

    pipeline.py DESIGN_DIR status                 # every stage's gate and the next thing to do
    pipeline.py DESIGN_DIR build|board|preflight|size|layout|physics|warnings|review|fab [--seed N] [--time S]

Run from the repo root in the haslam venv with ~/.cache/haslambench/env.sh sourced (KICAD10_*_DIR set). DESIGN_DIR is
tools/research/llm-design/designs/<slug>. State and outputs: haslam-work/<slug>/pipeline/ (status.json per stage).

The stage table in docs/topics/workflow/brief-to-board.md is prose: an agent decides what "done" means, and in the
obd-solar run it skipped reading the rules, the DRC warnings, the physics, the seeds and the review (FRICTION.md
#39). Here each stage writes PASS/FAIL with its evidence, a stage runs only when every earlier gate passed, and `fab`
is the last stage, so fabrication files exist only for a board that passed everything.

A pass holds only for what it was given: each stage records the content hashes of everything its verdict rests on
(Ctx.rests: the design's sources, the build's outputs, the seeds and reports of earlier stages), and the pass lapses
(STALE, naming what changed) when any of them differs. A seed counts only when it was routed from the design's
present netlist, geometry, outline, rules and footprints (design_inputs.py; layout/<seed>/inputs.json).

| stage | does | gate |
|---|---|---|
| power (only with power.json) | host19.py | one selected converter recipe |
| build | haslamsynth jlc + build | both exit 0 (every part looked up at JLC; 0 unwaived errors, ERC, parity) |
| board | sch_to_board.py at the chosen outline (size stage's best, else board.json) | board written |
| preflight | preflight.py --probe | 0 FAIL (incl. board.fab: the fab profile) |
| size | size_search.py (resumable; may need several calls; density options pass through; board.json "outline_required" tries only that outline) | a fitting outline exists: one that passed, or failed only locally (starved_thermal, <= 3 router clearance slips, 0 unconnected) |
| layout | layout.sh, HASLAM_EVAL=0, one seed per call | >= SEEDS seeds routed from the present inputs; best passes DRC (0/0), width_check and edge_check |
| physics | haslam.excite.evaluate + haslam.intent status + haslam.physics.return_path on every passing seed; saves each seed as it finishes and keeps the best physics rank; compares tj_<ref> design calcs with haslam's junction temperatures | that seed: evaluation complete, no hard term violated or untested (--return-gate: no return-path warning on a net the intent states t_r_s for) |
| warnings | DRC warnings of the physics stage's seed by type, plus tombstone_risk (tombstone_check.py) | every type listed in DESIGN_DIR/drc_warnings.json with a reason |
| review | an independent review | DESIGN_DIR/REVIEW.md newer than design.py and parts.py, with header lines `Reviewer: <who>` and `Independent: yes` |
| fab | sch_to_board.py --update (the design's part fields onto the seed), fab_outputs.py (no --allow-open), board_matches.py | fab-report gate pass; the plotted board has the design's parts, values, footprints and nets; no blocking question open in report.md; every warning that the circuit may be wrong has a reason for this circuit in DESIGN_DIR/circuit_warnings.json (circuit_warnings.py) |
"""
from __future__ import annotations

import argparse
import hashlib
import tempfile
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
sys.path.insert(0, str(HERE))
import circuit_warnings as CW  # noqa: E402
import design_inputs as DI  # noqa: E402

REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "haslam/src"))
PHYSICS_SCHEMA = "haslam.physics/1"
# Evaluation semantics change independently of the capability receipt schema.
PASSIVE_MODEL = "catalog-passives/2"
STAGES = ["build", "board", "preflight", "size", "layout", "physics", "warnings", "review", "fab"]
SEEDS = int(os.environ.get("HASLAM_PIPELINE_SEEDS", "3"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def passive_records(folder):
    """Keep the evaluation cache sensitive to edits to the BOM's passive records."""
    from haslam.parts.board import passive_path
    parts = (_load_json(folder / "netlist.json") or {}).get("parts", [])
    records = {passive_path(str(item.get(key) or "")) for item in parts for key in ("value", "mpn")}
    return {p.name: digest(p) if p.is_file() else None for p in records if p is not None}


def physics_inputs(c, run, *, include_outputs=True):
    """Bind later stages to the exact delivered geometry, rules and converter evidence."""
    source = c.out / f"{c.slug}.kicad_pcb"
    board = Path(run) / source.name
    paths = [source.with_suffix(s) for s in (".kicad_pcb", ".kicad_pro", ".kicad_dru",
                                            ".haslam_intent.json", ".components.json", ".power.json")]
    paths.append(source.with_suffix(".synth-power.json"))
    paths.extend((source.parent/"netlist.json",source.parent/"width_injections.json",
                  source.parent.parent/"width_injections.json"))
    paths.extend(board.with_suffix(s) for s in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".haslam_intent.json"))
    paths.extend(Path(run) / "eval" / name for name in ("modules.json", "drc.json", "width.json", "edge.json"))
    if include_outputs:
        paths.extend(Path(run) / "eval" / name for name in ("excite.json", "status.json", "return_path.json"))
    return dict({str(p): digest(p) for p in paths if p.is_file()}, passive_model=PASSIVE_MODEL,
                passive_records=passive_records(c.out),
                cell_pitch=os.environ.get("HASLAM_CELL_PITCH", "0.125"))


class Ctx:
    def __init__(self, design_dir):
        self.dd = Path(design_dir).resolve()
        self.slug = self.dd.name
        self.out = self.dd / "out"
        self.work = REPO / "haslam-work" / self.slug / "pipeline"
        self.spec = self.dd / "modules.json"
        self.power = self.dd / "power.json"
        if self.spec.is_file():
            self.work /= "modules-" + digest(self.spec)[:20]
            doc = json.loads(self.spec.read_text())
            if doc.get("schema") != "haslam.modules/1":
                raise ValueError("unknown modules.json schema")
            if "synthesis" in doc:
                if self.power.is_file():
                    raise ValueError("use modules.json synthesis or power.json, not both")
                self.work.mkdir(parents=True, exist_ok=True)
                self.power = self.work / "request.json"
                # The upstream provider selects a BOM. Host geometry is generated
                # afresh by stage.dispatch, including for legacy power inputs.
                request = json.dumps(doc["synthesis"],sort_keys=True)+"\n"
                if not self.power.exists() or self.power.read_text()!=request:
                    self.power.write_text(request)
        if self.power.is_file():
            self.work /= "power-" + digest(self.power)[:20]
        self.work.mkdir(parents=True, exist_ok=True)
        self.status_p = self.work / "status.json"
        self.status = json.loads(self.status_p.read_text()) if self.status_p.exists() else {}

    def save(self):
        self.status_p.write_text(json.dumps(self.status, indent=1))

    provisional = False
    began = None            # `upstream` when the running stage began (main)

    def record(self, stage, ok, detail, quiet=False, **extra):
        # re-read first: stages run as separate (queued) processes, and writing back the copy read at start erased
        # what other stages recorded meanwhile (obd-solar FRICTION.md #86: a 10-min physics job wiped warnings/review)
        if self.status_p.exists():
            self.status = json.loads(self.status_p.read_text())
        moved = DI.changed(self.began, self.upstream(stage)) if self.began is not None and ok else []
        if moved:
            ok, detail = False, f"{', '.join(moved)} changed while the stage ran: run it again ({detail})"
        self.status[stage] = {"ok": bool(ok), "detail": detail, "at": time.time(), **extra}
        self.status[stage]["rests"] = self.rests(stage)
        if self.provisional:
            self.status[stage]["provisional"] = True
            detail = f"[provisional] {detail}"
        self.save()
        if not quiet:
            print(f"{stage}: {'PASS' if ok else 'FAIL'} {detail}")
        return 0 if ok else 1

    @property
    def stages(self):
        return (["power"] if self.power.is_file() else []) + STAGES

    def build_files(self):
        """{name: hash} of what the build writes and later stages read."""
        return {n: DI.file_hash(self.out / n) for n in ("netlist.json", "board.json", "findings.json", *(
            self.slug + e for e in (".kicad_sch", ".kicad_pro", ".kicad_dru", ".haslam_intent.json")))}

    def sources(self):
        """{name: hash} of the design's own files (jlc.json is the build stage's: `rests`)."""
        files = [*self.dd.glob("*.py"), self.dd / "board.json", self.dd / "width_injections.json", self.spec, self.dd / "power.json"]
        files += [f for f in (self.dd / "footprints").rglob("*") if f.is_file() and f.suffix not in (".pyc", ".license")]
        return {str(f.relative_to(self.dd)): DI.file_hash(f) for f in files if f.exists()}

    def seed_inputs(self):
        """design_inputs.seed_inputs of the present build at the present outline."""
        bj = board_json(self)
        return DI.seed_inputs(self.out, self.slug, bj, outline(self) if bj.exists() else [])

    def rests(self, stage):
        """{name: hash or nested} of everything the stage's recorded verdict rests on, as it is now."""
        st = self.status.get(stage) or {}
        pcb = f"{self.slug}.kicad_pcb"

        def seed(run):
            run = Path(run)
            return {n: DI.file_hash(run / n) for n in (pcb, DI.SEED_FILE, "eval/drc.json", "eval/width.json", "eval/edge.json", "eval/modules.json")}
        if stage == "power":
            return dict(request=DI.file_hash(self.power), schema=PHYSICS_SCHEMA,
                        recipe=DI.file_hash(Path(st["recipe"])) if st.get("recipe") else None)
        if stage == "build":
            return dict(sources=self.sources(), power=(self.status.get("power") or {}).get("digest"),
                        **({"profile_rail": 1} if self.power.is_file() else {}),
                        jlc=DI.file_hash(self.dd / "jlc.json"), outputs=self.build_files())
        if stage == "size":
            return dict(DI.size_inputs(self.out, self.slug, board_json(self)),
                        required=DI.digest(required_outline(board_json(self))))
        if stage in ("board", "preflight"):
            return dict(self.seed_inputs(), schematic=DI.file_hash(self.out / f"{self.slug}.kicad_sch"),
                        board=DI.file_hash(self.out / pcb))
        if stage == "layout":
            return dict(self.seed_inputs(), seeds={Path(r).name: seed(r) for r in st.get("passing") or []})
        if stage == "physics":
            best = st.get("best")
            lay = self.status.get("layout") or {}
            return dict(schema=PHYSICS_SCHEMA, evidence=physics_inputs(self, best) if best else None,
                        **({"receipts": {k: DI.file_hash(Path(v["receipt"]))
                                         for k, v in st["evolution"].items()}} if st.get("evolution") else {}),
                        intent=DI.file_hash(self.out / f"{self.slug}.haslam_intent.json"),
                        seeds={Path(r).name: seed(r) for r in lay.get("passing") or []},
                        verdict={n: DI.file_hash(Path(best) / n) for n in ("eval/excite.json", "eval/status.json")}
                        if best else None)
        if stage == "warnings":
            best = _chosen(self)
            return dict(seed=Path(best).name if best else None, acknowledged=DI.file_hash(self.dd / "drc_warnings.json"),
                        reports={n: DI.file_hash(Path(best) / n) for n in (pcb, "eval/drc.json", "eval/tombstone.json")}
                        if best else None)
        if stage == "review":
            src = {n: h for n, h in self.sources().items() if not n.endswith(".json")}   # the circuit and its parts,
            return dict(src, **{"REVIEW.md": DI.file_hash(self.dd / "REVIEW.md")})         # not the placement by hand
        fab = self.work / "fab"                                          # fab: every earlier verdict, and its files
        return dict(stages={s: DI.digest((self.status.get(s) or {}).get("rests")) for s in self.stages[:-1]},
                    report=DI.file_hash(self.out / "report.md"), circuit_warnings=DI.file_hash(self.dd / CW.FILE),
                    files={f.name: DI.file_hash(f) for f in sorted(fab.glob("*")) if f.suffix in (".zip", ".csv", ".kicad_pcb")})

    def upstream(self, stage):
        """What the stage is given: it must be the same when the stage ends as when it began."""
        i = self.stages.index(stage)
        return dict(sources=self.sources(), outputs=self.build_files() if stage not in ("power", "build") else None,
                    stages={s: DI.digest((self.status.get(s) or {}).get("rests")) for s in self.stages[:i]})

    def lapsed(self, stage):
        """What changed since the stage's verdict: [] when it still holds."""
        s = self.status.get(stage) or {}
        return DI.changed(s["rests"], self.rests(stage)) if s.get("rests") else ["its inputs (not recorded)"]

    def holds(self, stage):
        """The stage's own verdict: passed, on what is still there, and not run past an unmet gate (--provisional)."""
        s = self.status.get(stage)
        if stage in ("physics", "power") and (s or {}).get("physics_schema") != PHYSICS_SCHEMA:
            return False
        if stage == "power" and (not self.power.is_file() or digest(self.power) != s.get("request")
                                 or not s.get("recipe") or not Path(s["recipe"]).is_file()
                                 or digest(Path(s["recipe"])) != s.get("digest")):
            return False
        return bool(s and s["ok"] and not s.get("provisional") and not self.lapsed(stage))

    def gate_ok(self, stage):
        """The stage and every one before it hold. After an edit nothing downstream of the build passes until it has run
        again; a later stage whose own inputs came out the same then passes without a rerun."""
        return all(self.holds(s) for s in self.stages[:self.stages.index(stage) + 1])


def sh(cmd, log=None, env=None, cwd=None):
    if os.sep in str(cmd[0]) and not Path(cmd[0]).exists():           # a fresh clone: no venv yet
        txt = f"{cmd[0]} is not there: run bench/scripts/setup.sh --all\n"
        if log:
            Path(log).write_text(txt)
        return 127, txt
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
    if s.get("best") and c.holds("size"):              # a lapsed search says nothing about this design's size
        return s["best"]
    return json.loads(board_json(c).read_text())["outline"]


# ---------------------------------------------------------------------------------------------------- stages
def st_power(c, a):
    if c.gate_ok("power"):
        print(c.status["power"]["detail"])
        return 0
    dest = Path(tempfile.mkdtemp(dir=c.work, prefix="search-"))
    request = digest(c.power)
    rc, txt = converter_command(c, "power", c.power, dest)
    recipe = dest / "recipe.json"
    if rc or not recipe.is_file() or digest(c.power) != request:
        return c.record("power", False, tail_text(txt))
    return c.record("power", True, f"{tail_text(txt)} {recipe}", physics_schema=PHYSICS_SCHEMA, recipe=str(recipe),
                    request=request, digest=digest(recipe))


def converter_command(c, log, *args):
    research = REPO / "tools/research"
    paths = [str(REPO / "haslam/src"), str(research / "buck"), *filter(None, os.getenv("PYTHONPATH", "").split(os.pathsep))]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(paths), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    return sh([os.getenv("HASLAM_CONVERTER_PYTHON", sys.executable), str(research / "converter/host19.py"),
               *map(str, args)], c.work / f"{log}.log", env=env)


def bind_power(c):
    folder = c.work / "modules"
    rc, txt = converter_command(c, "bind", "--bind", c.out / f"{c.slug}.kicad_pcb",
                                c.status["power"]["recipe"], folder)
    if rc:
        raise ValueError(tail_text(txt))
    return folder


def st_build(c, a):
    env = os.environ.copy()
    if c.power.is_file():
        env["HASLAM_POWER_RECIPE"] = c.status["power"]["recipe"]
    synth = REPO / "tools/research/llm-design/synth/.venv/bin/haslamsynth"
    jrc, jtxt = sh([str(synth), "jlc", str(c.dd / "design.py")], c.work / "jlc.log", env=env)
    rc, txt = sh([str(synth), "build", str(c.dd / "design.py"), "-v"], c.work / "build.log", env=env)
    last = txt.strip().splitlines()[-1] if txt.strip() else ""
    problem, rows = CW.open_warnings(c.out, c.dd)
    if rc == 0 and (problem or rows):                    # said now, not after the hours of layout
        last += f"; fab will refuse: {problem or f'{len(rows)} circuit warnings without a current reason'}"
    if jrc:         # its exit code was overwritten by the build's: old stock figures and unchecked codes passed
        last += "; part lookup failed: " + tail_text(jtxt)
    return c.record("build", rc == 0 and jrc == 0, last)


def st_board(c, a):
    W, H = outline(c)
    rc, txt = sh(kpy() + [str(HERE / "sch_to_board.py"), str(c.out), str(board_json(c)), "--outline", str(W), str(H)],
                 c.work / "board.log")
    if rc == 0 and c.power.is_file():
        try:
            bind_power(c)
        except (ValueError, KeyError, OSError) as exc:
            return c.record("board", False, f"converter binding failed: {exc}")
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


def layout_env(c):
    env = dict(os.environ)
    env.pop("HASLAM_STAGE_DELIVERY", None)
    if c.power.is_file():
        env["HASLAM_POWER_MODULES"] = str(bind_power(c))
    if c.spec.is_file():
        env["HASLAM_MODULE_SPEC"] = str(c.spec)
    env.setdefault("HASLAM_STAGE_CACHE", str(c.work / "stage-cache"))
    return env


def st_size(c, a):
    req = required_outline(board_json(c))
    cmd = [sys.executable, str(HERE / "size_search.py"), str(c.out), str(board_json(c)), str(c.work / "size")]
    env = layout_env(c)
    rc, txt = sh(cmd + size_args(a, req), c.work / "size.log", env=env)
    st = json.loads((c.work / "size" / "state.json").read_text()) if (c.work / "size" / "state.json").exists() else {}
    ok, detail = size_detail(st, req)
    if ok and DI.changed(st.get("inputs"), DI.size_inputs(c.out, c.slug, board_json(c))):
        ok, detail = False, f"the search in {c.work / 'size'} is for other inputs (see size.log): run `size` again"
    done = st.get("attempts", [])
    return c.record("size", ok, detail, best=st.get("best"), best_class=st.get("best_class"),
                    best_local=st.get("best_local"), finished=st.get("finished"), required=req,
                    not_size=bool(done) and done[-1].get("class", "") == "width")


def _seed_dirs(c):
    return sorted(p for p in (c.work / "layout").glob("s*") if (p / "eval").exists())


def _seed_runs(c):
    """The seeds that ran to their end: layout.sh removes RESULT at its start and writes it last (OK or FAILED). Its
    eval/ exists from the start: a seed still running counted as routed ('PASS 3/3 seeds, 1 passing', F7 audit)."""
    return [p for p in _seed_dirs(c) if (p / "RESULT").exists()]


def _next_seed(c):
    """One past the highest seed folder, a running one included."""
    return max([int(r.name[1:]) for r in _seed_dirs(c) if r.name[1:].isdigit()] + [0]) + 1


def seed_changes(c, run):
    """What changed since a seed was routed: [] when it is a layout of the present design."""
    was = DI.load(Path(run) / DI.SEED_FILE)
    return DI.changed(was, c.seed_inputs()) if was else ["unrecorded inputs"]


def _current_runs(c):
    """(seeds routed from the present inputs, {name: [what changed]} of the others). The intent alone does not count:
    a board is judged under the current one (`st_physics` copies it)."""
    cur, old = [], {}
    for r in _seed_runs(c):
        ch = [x for x in seed_changes(c, r) if x != "intent"]
        if ch:
            old[r.name] = ch
        else:
            cur.append(r)
    return cur, old


def _route_seed(c, seed, a, judge_only=False):
    """Route one seed (or judge a routed board again) and record the inputs it came from. A folder of that number is
    replaced, and inputs that changed while it ran leave it without a record, so it never counts."""
    run = c.work / "layout" / f"s{seed}"
    if not judge_only and run.exists():
        shutil.rmtree(run)
    (run / DI.SEED_FILE).unlink(missing_ok=True)
    inputs = c.seed_inputs()
    env = dict(layout_env(c), HASLAM_EVAL="0", **({"HASLAM_TIME": str(a.time)} if a.time else {}),
               **({"EVAL_ONLY": "1"} if judge_only else {}))
    if judge_only:                                       # a crash must not leave the old reports to be read
        for n in ("drc.json", "width.json"):
            (run / "eval" / n).unlink(missing_ok=True)
    sh(["bash", str(HERE / "layout.sh"), str(c.out / f"{c.slug}.kicad_pcb"), str(run), str(seed)],
       c.work / f"layout-s{seed}{'-judge' if judge_only else ''}.log", env=env)
    if not DI.changed(inputs, c.seed_inputs()) and run.exists():
        (run / DI.SEED_FILE).write_text(json.dumps(inputs, indent=1))


def _gates(run):
    from size_search import gates
    return gates(run, require_modules=True)


def _run_population(c, run, count, seconds, *, recover=False):
    source = c.out / f"{c.slug}.kicad_pcb"
    stage = c.work / "population" / run.name
    stage.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=stage)) / "search"
    seed = int(run.name.removeprefix("s"))
    py = os.environ.get("HASLAM_PY", str(REPO / "haslam/.venv/bin/python"))
    paths = [REPO / "haslam/src", REPO / "tools/research/converter", REPO / "tools/research/buck"]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)), HASLAM_PY=py,
               HASLAM_BUDGET="work", HASLAM_WORKERS="1", PYTHONHASHSEED="0")
    settings = _load_json(run / "eval/layout_set.json") or {}
    if settings.get("HASLAM_SET"):
        env["HASLAM_SET"] = json.dumps(settings["HASLAM_SET"])
    if not env.get("HASLAM_BRIDGE_FREEROUTING"):
        pin = Path(env.get("HASLAM_HOME", Path.home() / ".cache/haslambench")) / "haslam-freerouting.pin"
        if pin.is_file():
            env["HASLAM_BRIDGE_FREEROUTING"] = pin.read_text().strip()
    log = root.parent / "production.log"
    rc, msg = sh([py, str(HERE / "population_stage.py"), str(source), str(run), str(root),
                  "--seed", str(seed), "--count", str(count), "--seconds", str(seconds),
                  *(["--recover-return"] if recover else []),
                  *(["--synthesized"] if c.power.is_file() else [])], log, env=env)
    return root, log, rc, msg


def _return_candidate(c, run, fresh):
    """A cleanly routed specialist can challenge a failed ground width check.

    The failed board remains in the seed archive. Only independently finished
    and checked copper can replace it in the list sent to physics.
    """
    gates = _gates(run)
    if {k for k,(ok,_) in gates.items() if not ok} != {"width"}:
        return run
    width = _load_json(run / "eval/width.json") or {}
    report = _load_json(run / "eval/modules.json") or {}
    grounds = {m["nets"]["gnd"] for m in report.get("cells",[]) if m.get("used")}
    if not width.get("fail") or not set(width["fail"]) <= grounds:
        return run
    cache = run / "eval/return-trial.json"
    inputs = physics_inputs(c,run,include_outputs=False)
    if fresh:
        root, log, rc, msg = _run_population(c,run,1,0,recover=True)
        trial = _load_json(root / "recovery.json") if not rc else None
        if not trial:
            print(f"  {run.name}: return trial failed ({log}) {tail_text(msg)}")
            trial = dict(accepted=None,log=str(log))
        child = physics_inputs(c,Path(trial["accepted"]),include_outputs=False) if trial.get("accepted") else {}
        cache.write_text(json.dumps(dict(inputs=inputs,trial=trial,child=child)))
    stored = _load_json(cache) or {}
    if stored.get("inputs") != physics_inputs(c,run,include_outputs=False):
        return run
    trial = stored["trial"]
    if trial.get("accepted"):
        path = Path(trial["accepted"])
        board = path / f"{c.slug}.kicad_pcb"
        if (path.name == run.name and board.is_file() and digest(board) == trial.get("output")
                and stored.get("child")==physics_inputs(c,path,include_outputs=False)
                and all(ok for ok,_ in _gates(path).values())):
            return path
    return run


def st_layout(c, a):
    if not c.holds("board"):
        return c.record("layout", False, "board stage is stale for the chosen outline: run `board` (and `preflight`) again")
    run = None
    if not a.collect:                                   # --collect: only re-judge the seeds already routed
        seed = a.seed or _next_seed(c)
        run = c.work / "layout" / f"s{seed}"
        _route_seed(c, seed, a)
    for r in _seed_runs(c):
        if seed_changes(c, r) in (["judge"], ["intent", "judge"]) and r.name[1:].isdigit():
            print(f"  {r.name}: only the width gate's inputs changed: judging the routed board again")
            _route_seed(c, int(r.name[1:]), a, judge_only=True)
    runs, old = _current_runs(c)
    for name, ch in old.items():
        print(f"  {name}: not counted, routed from other inputs ({', '.join(ch)})")
    unfinished = [r.name for r in _seed_dirs(c) if r not in runs]
    runs = [_return_candidate(c, r, r == run) for r in runs]
    res = {r.name: {k: v[1] for k, v in _gates(r).items()} for r in runs}
    passing = [r for r in runs if all(ok for ok, _ in _gates(r).values())]
    best = passing[0] if passing else None          # the physics stage evaluates every passing seed and picks
    ok = len(runs) >= SEEDS and best is not None
    hint = shrink_hint(extent(best / f"{c.slug}.kicad_pcb")) if best else None
    pending = (getattr(a, "batch_layout", False) and len(runs) < SEEDS
               and (a.collect or run in runs))
    if pending:
        print(f"layout in progress ({len(runs)}/{SEEDS} seeds evaluated, {len(passing)} passing)")
    elif hint:
        print(f"  {hint}")
    return c.record("layout", ok, f"{len(runs)}/{SEEDS} seeds, {len(passing)} passing DRC, width and edge parts"
                    + (f"; {len(old)} routed from other inputs not counted ({', '.join(old)})" if old else "")
                    + (f"; not counted, still running or stopped: {', '.join(unfinished)}" if unfinished else "")
                    + ("" if len(runs) >= SEEDS else f": run `layout` {SEEDS - len(runs)} more time(s)")
                    + (f"; {hint}" if hint else ""),
                    quiet=pending, seeds=res, best=str(best) if best else None,
                    passing=[str(r) for r in passing], shrink_hint=hint)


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
        runs = sorted(_current_runs(c)[0], key=_provisional_rank)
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


def _load_json(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def _saved(out, *inputs):
    """out parses and was made from these inputs' present contents (`_made_from` recorded them): a seed's saved result
    can be reused. By content, not file times: a copied or restored board is older than a result of another one."""
    made = (_load_json(out.with_name("made_from.json")) or {}).get(out.name)
    return made is not None and made == [DI.file_hash(p) for p in inputs] and _load_json(out) is not None


def _made_from(out, before):
    """Record beside `out` the input hashes taken before it was computed."""
    p = out.with_name("made_from.json")
    p.write_text(json.dumps(dict(_load_json(p) or {}, **{out.name: before}), indent=1))


def _routed_inputs(board, *extra):
    files = [board, board.with_suffix(".haslam_intent.json"),
             board.with_suffix(".kicad_pro"), board.with_suffix(".kicad_dru"), *extra]
    return {p.name: digest(p) if p.is_file() else None for p in files}


def _evaluate(c, run, refresh=False):
    """haslam.excite.evaluate + haslam.intent status of one routed seed, reusing outputs made from its present board
    and intent (`_saved`) unless refresh. Each output is written under a temporary name and renamed when complete, so a stage killed
    mid-seed (the doorman-bus-gw test, 2026-12-05: the 2 h job limit) keeps every finished seed and leaves no half-written
    file that a rerun would take for a result. Returns (status dict or None, error text or None)."""
    board = run / f"{c.slug}.kicad_pcb"
    intent = run / f"{c.slug}.haslam_intent.json"
    ex, sp = run / "eval/excite.json", run / "eval/status.json"
    env = dict(os.environ, PYTHONPATH=str(REPO / "haslam/src"))
    py = os.environ.get("HASLAM_PY", str(REPO / "haslam/.venv/bin/python"))
    components = getattr(c, "out", run) / f"{c.slug}.components.json"
    def input_key():
        return dict(files=_routed_inputs(board, components), passive_model=PASSIVE_MODEL,
                    passive_records=passive_records(components.parent),
                    cell_pitch=os.environ.get("HASLAM_CELL_PITCH", "0.125"))
    key = input_key()
    facts = key["files"][components.name]
    cached = _load_json(ex) if not refresh and _saved(ex, board, intent) else None
    if (not cached or cached.get("input_key") != key or
            (cached.get("capabilities") or {}).get("schema") != PHYSICS_SCHEMA):
        # 0.125 mm cell windows: the default 0.0625 mm needed > 8.5 GB on obd-solar's spread U301 input loop
        # (FRICTION #52)
        part = ex.with_name("excite.part.json")
        part.unlink(missing_ok=True)
        before = [DI.file_hash(board), DI.file_hash(intent)]
        rc, _ = sh([py, "-u", "-W", "ignore", "-m", "haslam.excite.evaluate", str(board), "--intent", str(intent),
                    *(["--components", str(components)] if facts else []),
                    "--cell-pitch", key["cell_pitch"], "-o", str(part)],
                   c.work / f"excite-{run.name}.log", env=env)
        if rc != 0:
            # a negative code is a signal: -9 is SIGKILL, which on a container is usually the OOM killer (the
            # obd-solar evaluation was killed at 13 GB resident on a 15 GB host, FRICTION.md #52)
            why = f"killed by signal {-rc} (SIGKILL: check `dmesg` for the OOM killer)" if rc < 0 else f"exit {rc}"
            return None, f"haslam.excite.evaluate {why}; see {c.work / f'excite-{run.name}.log'}"
        if not part.is_file():
            return None, "missing fresh physics evaluation"
        result = _load_json(part)
        if not result or input_key() != key:
            return None, "invalid physics output or inputs changed during physics evaluation"
        result["input_key"] = key
        result["component_digest"] = facts
        part.write_text(json.dumps(result))
        os.replace(part, ex)
        _made_from(ex, before)
    else:
        print(f"  {run.name}: reusing the saved evaluation (eval/excite.json is bound to the same routed inputs)")
    evaluation = _load_json(ex) or {}
    receipt = evaluation.get("capabilities") or {}
    if receipt.get("schema") != PHYSICS_SCHEMA or receipt.get("plan",{}).get("diagnostic"):
        return None, "Missing full routed-board physics receipt"
    # A matching timestamp or coverage summary alone cannot bind status to
    # the numerical arrays which actually went through haslam.intent.
    cached_status = _load_json(sp) or {}
    evaluation_digest = digest(ex)
    if (refresh or not _saved(sp, ex, intent) or cached_status.get("capabilities") != receipt
            or cached_status.get("evaluation_digest") != evaluation_digest):
        part = sp.with_name("status.part.json")
        part.unlink(missing_ok=True)
        before = [DI.file_hash(ex), DI.file_hash(intent)]
        sh([py, "-u", "-W", "ignore", "-m", "haslam.intent", "status", str(ex), "--intent", str(intent),
            "--detailed", "-o", str(part)], c.work / f"status-{run.name}.log", env=env)
        if not part.exists():
            return None, None                   # a stale status.json is no verdict on the new evaluation
        scored = _load_json(part)
        if not scored or digest(ex) != evaluation_digest or input_key() != key or scored.get("capabilities") != receipt:
            return None, "Evaluation changed during status calculation or lacks a physics receipt"
        scored["evaluation_digest"] = evaluation_digest
        part.write_text(json.dumps(scored,indent=2)+"\n")
        os.replace(part, sp)
        _made_from(sp, before)
    status = _load_json(sp)
    if not status or status.get("capabilities") != receipt:
        return None, "Physics status does not match evaluation"
    if not receipt.get("complete"):
        status.update(complete=False, why_incomplete="missing physics "+str(receipt.get("missing")))
    return status, None


def edge_critical(intent):
    """Nets the intent states an edge for (facts nets.<net>.t_r_s): the designer said their edges matter."""
    try:
        doc = json.loads(Path(intent).read_text())
    except (OSError, ValueError):
        return set()
    facts = doc.get("facts") or {} if doc.get("schema") else doc
    return {n for n, d in (facts.get("nets") or {}).items() if isinstance(d, dict) and "t_r_s" in d}


def _return_path(c, run, refresh=False):
    """Reuse return analysis only for matching copper, intent and rules."""
    board = run / f"{c.slug}.kicad_pcb"
    out = run / "eval/return_path.json"
    key = _routed_inputs(board)
    cached = _load_json(out) if not refresh else None
    if cached and cached.get("input_key") == key:
        return cached
    env = dict(os.environ, PYTHONPATH=str(REPO / "haslam/src"))
    py = os.environ.get("HASLAM_PY", str(REPO / "haslam/.venv/bin/python"))
    part = out.with_name("return_path.part.json")
    part.unlink(missing_ok=True)
    rc, _ = sh([py, "-u", "-W", "ignore", "-m", "haslam.physics.return_path",
                str(board), "-o", str(part)], c.work / f"return-path-{run.name}.log", env=env)
    result = _load_json(part)
    if rc or not result or key != _routed_inputs(board):
        out.unlink(missing_ok=True)
        return None
    result["input_key"] = key
    part.write_text(json.dumps(result))
    os.replace(part, out)
    return result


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


def _evolve(c, passing, args):
    """Keep original eligible seeds and challenge their exact finished copper.

    This runs after outline selection. Size trials and provisional diagnostics
    never trigger generation or consume another route budget.
    """
    source = c.out / f"{c.slug}.kicad_pcb"
    count = getattr(args, "evolution_rounds", 1)
    seconds = getattr(args, "evolution_seconds", 0)
    if count < 1 or seconds < 0:
        raise ValueError("invalid evolution rounds or routing budget")
    reports = {}
    nominees = set()
    extra = []
    ineligible = set()
    for path in passing:
        run = Path(path)
        modules = _load_json(run / "eval/modules.json")
        if not modules or not modules.get("complete"):
            raise ValueError(f"{run.name}: missing or incomplete module audit")
        if not all(ok for ok, _ in _gates(run).values()):
            raise ValueError(f"{run.name}: routed gates are stale")
        if not any(m.get("used") for m in modules.get("cells", [])):
            if c.power.is_file() or source.with_suffix(".power.json").exists():
                raise ValueError(f"{run.name}: converter requested but no qualified specialist survived")
            continue
        baseline = physics_inputs(c, run)
        root, log, rc, msg = _run_population(c, run, count, seconds)
        receipt = root / "delivery.json"
        receipt_hash = digest(receipt) if receipt.is_file() else None
        result = _load_json(receipt)
        if rc or not result or not result.get("assurance"):
            raise ValueError(f"{run.name}: missing specialist certification ({log}) {tail_text(msg)}")
        if Path(result["runs"]["incumbent"]) != run.resolve():
            raise ValueError("changed population parent")
        if physics_inputs(c, run) != baseline:
            raise ValueError("host inputs changed during specialist search")
        failures = result.get("interface_failures", {})
        preference = result.get("preference", {"tag":result["representative"],"reason":"legacy selection"})
        if (preference["tag"] not in result["front"] or preference["tag"] in failures or
                preference["tag"] not in ("incumbent",result["representative"])):
            raise ValueError("invalid specialist tie-break")
        if result["representative"] in failures or not failures.keys() <= result["runs"].keys():
            raise ValueError("invalid interface limit decision")
        for tag, folder in result["runs"].items():
            candidate = Path(folder)
            if digest(candidate / source.name) != result["certified"][tag]:
                raise ValueError(f"changed certified output {folder}")
            proof = result["assurance"].get("members", {}).get(tag, {})
            if proof.get("interface_failures", []) != failures.get(tag, []):
                raise ValueError("inconsistent interface verification levels")
            if tag in failures:
                ineligible.add(candidate.resolve())
                continue
            if tag == preference["tag"]:
                nominees.add(candidate.name)
            if tag != "incumbent":
                if not all(ok for ok, _ in _gates(candidate).values()):
                    raise ValueError(f"failed gates after delivery {folder}")
                extra.append(str(candidate))
        reports[run.name] = dict(receipt=str(receipt), receipt_sha256=receipt_hash, front=result["front"],
                                 interface_failures=failures, preference=preference,
                                 representative=result["representative"], rejected=result["rejected"])
        print(f"  {run.name}: specialist certified {len(result['runs'])} candidates, "
              f"{len(result['rejected'])} rejected ({root / 'delivery.json'})")
    return [p for p in passing if Path(p).resolve() not in ineligible] + extra, reports, nominees


def specialist_evidence(reports, *, compact=False):
    """Map local search tags to finished host IDs without pricing or filtering the alternatives."""
    summaries = {}
    for parent, report in reports.items():
        data = Path(report["receipt"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != report.get("receipt_sha256"):
            raise ValueError("changed specialist receipt")
        result = json.loads(data)
        members = result["assurance"].get("members", {})
        for tag, folder in result["runs"].items():
            if tag in report["interface_failures"]:
                continue
            proof = members.get(tag, {})
            name = Path(folder).name
            if name in summaries:
                raise ValueError("duplicate specialist layout ID")
            summaries[name] = dict(
                tag=tag, frontier=tag in report["front"], preferred=tag == report["preference"]["tag"],
                unstable=proof.get("unstable"), holdout_escapes=proof.get("holdout_escapes"),
                phase_escapes=proof.get("phase_escapes"), verification_levels=proof.get("verification_levels"),
                convergence=proof.get("converter_convergence"),
                assumptions={key: sorted(fields) for key, fields in proof.get("missing_evidence", {}).items()},
                profiles=proof.get("battery", []))
            if compact:
                summaries[name].pop("profiles")
                summaries[name].update(group=parent, receipt=report["receipt"], mesh_ranges=mesh_ranges(proof))
                if proof.get("objective_bounds"):
                    summaries[name].update(
                        objective_bounds=proof["objective_bounds"],
                        refinement_confirmed=proof.get("refinement_confirmed"),
                        comparison_context=DI.digest([proof.get(k) for k in
                            ("operating", "missing_evidence", "physical_loops", "grid_policy", "model_inputs")]))
    return summaries


def archived_layouts(c, selected=None):
    """Reopen finished, evaluated layouts only, never a pre-finish module trial."""
    prior = c.status.get("physics") or {}
    choices = prior.get("choices") or {}
    if not c.gate_ok("physics") or not choices:
        raise ValueError("no current physics run with finished layouts")
    if selected is not None and (not prior.get("seeds", {}).get(selected, {}).get("ok") or selected not in choices):
        raise ValueError("select a passing layout from a current physics run")
    paths = []
    for name, row in choices.items():
        run = Path(row["run"]).resolve()
        if run.name != name or not run.is_relative_to(c.work.resolve()):
            raise ValueError(f"invalid layout location for {name}")
        if DI.digest(physics_inputs(c, run)) != row["digest"]:
            raise ValueError(f"layout or evidence changed for {name}")
        if not all(ok for ok, _ in _gates(run).values()):
            raise ValueError(f"routed gates failed for {name}")
        paths.append(str(run))
    return paths, prior.get("evolution", {})


def mesh_ranges(proof):
    """Observed extrema over actual meshes. Missing observations remain missing."""
    import math
    samples = {}
    for mesh in (proof.get("cycle_meshes") or {}).values():
        for axis, value in (mesh.get("axes") or {}).items():
            if type(value) in (int, float) and math.isfinite(value):
                samples.setdefault(axis, []).append(value)
    return {axis: dict(low=min(v), high=max(v), samples=len(v)) for axis, v in samples.items()}


def audit_layout(c, board):
    py = os.environ.get("HASLAM_PY", str(REPO / "haslam/.venv/bin/python"))
    env = dict(os.environ, PYTHONPATH=str(REPO / "haslam/src"))
    cmd = [py, str(HERE / "layout_audit.py"), board, str(c.out / "netlist.json"), *kpy()]
    try:
        proc = subprocess.run(cmd, cwd=REPO, env=env, text=True, capture_output=True)
        if proc.returncode:
            return dict(ok=False, reason=tail_text(proc.stderr or proc.stdout))
        return json.loads(proc.stdout)
    except (OSError, ValueError) as exc:
        return dict(ok=False, reason=str(exc))


def layout_groups(rows):
    """Report repeated KiCad content without substituting one seed's evidence for another."""
    from haslam.board import sexpr

    def without_ids(item):
        if not isinstance(item, list):
            return item
        return [without_ids(x) for x in item if not (isinstance(x, list) and x[:1] == ["uuid"])]

    groups, unknown = {}, []
    for name, row in rows.items():
        try:
            board = sexpr.parse(Path(row["board"]).read_text(encoding="utf-8"))
        except (ValueError, IndexError):
            unknown.append(name)
            continue
        if board[:1] != ["kicad_pcb"] or len(board) < 2:
            unknown.append(name)
            continue
        # Top-level routing items may arrive in UUID order. Keep duplicates,
        # polygon vertex order, arc midpoints, zone fills and all rule fields.
        items = sorted(DI.digest(without_ids(item)) for item in board[1:])
        groups.setdefault(DI.digest(items), []).append(name)
    return dict(groups=list(groups.values()), unclassified=unknown)


def specialist_comparison(rows):
    """Compare finished layouts across seeds with the specialist's own interval rule."""
    from haslam.stage.promotion import dominates, ambiguous

    eligible, unranked = {}, {}
    for name, row in rows.items():
        s = row.get("specialist")
        if not s:
            continue
        bounds = s.get("objective_bounds")
        if not bounds or not s.get("comparison_context"):
            unranked[name] = "no interval receipt"
        elif s.get("unstable") is not False or s.get("holdout_escapes") or s.get("phase_escapes"):
            unranked[name] = "mesh sensitivity"
        elif not s.get("refinement_confirmed"):
            unranked[name] = "no confirmation mesh"
        elif not isinstance(bounds, dict) or not all(isinstance(v, (list, tuple)) and len(v)==2
                     and all(type(x) in (float,int) and math.isfinite(x) for x in v)
                     and v[0] <= v[1] for v in bounds.values()):
            raise ValueError(f"invalid objective bounds for {name}")
        else:
            eligible[name] = (s["comparison_context"], bounds)
    groups = {}
    for name, (context, bounds) in eligible.items():
        groups.setdefault((context, tuple(sorted(bounds))), {})[name] = bounds
    comparisons = []
    for group in groups.values():
        witnesses = {b: [a for a in group if a != b and dominates(group[a], group[b])] for b in group}
        comparisons.append(dict(
            frontier=[n for n in group if not witnesses[n]],
            dominated_by={n: v for n,v in witnesses.items() if v},
            unresolved=[[a,b] for a in group for b in group if a < b and ambiguous(group[a], group[b])]))
    return dict(groups=comparisons, unranked=unranked)


def layout_menu(c):
    """A compact, read-only view of the same archive accepted by --select-layout."""
    paths, evolution = archived_layouts(c)
    physics = c.status["physics"]
    evidence = specialist_evidence(evolution, compact=True)
    rows = {}
    for path in paths:
        run = Path(path)
        seed = physics["seeds"][run.name]
        if seed["ok"]:
            verdict = _load_json(run / "eval/status.json") or {}
            passives = (_load_json(run / "eval/excite.json") or {}).get("base_passives")
            rows[run.name] = dict(board=str(run / (c.slug + ".kicad_pcb")), evidence=str(run / "eval"),
                                  host_cost=seed["priced"], currency=verdict.get("currency"),
                                  fallback_passives=None if passives is None else sorted(
                                      ref for ref, model in passives.items() if model.get("nominal_source") == "fallback"),
                                  return_warnings=seed["return_path"])
            if run.name in evidence:
                rows[run.name]["specialist"] = evidence[run.name]
    result = dict(schema="haslam.layouts/1", selected=Path(physics["best"]).name, layouts=rows,
                  board_content=layout_groups(rows))
    if evidence:
        result["specialist_comparison"] = specialist_comparison(rows)
    return result


def st_physics(c, a):
    """Evaluate every seed that passed DRC and width (not only the first) and keep the one with the best physics
    rank; the gate passes when that seed's evaluation is complete, has no hard violation and no untested hard term.
    Before, the first passing seed was the only one evaluated, and a failed gate never tried the others."""
    lay = c.status.get("layout", {})
    passing = lay.get("passing") or ([lay["best"]] if lay.get("best") else [])
    if c.provisional:                                       # layout's record may be of an earlier design
        cur = {str(r) for r in _current_runs(c)[0]}
        passing = [p for p in passing if p in cur]
    if not passing:
        best = _best(c)                                     # provisional: the least bad routed seed
        passing = [best] if best else []
    if not passing:
        return c.record("physics", False, "no passing seed")
    evolution, nominees = {}, set()
    selected = getattr(a, "select_layout", None)
    gate_before = False
    if selected:
        try:
            passing, evolution = archived_layouts(c, selected)
            run = next(Path(b) for b in passing if Path(b).name == selected)
            replay = audit_layout(c, str(run / f"{c.slug}.kicad_pcb"))
            if not replay.get("ok"):
                print(f"Selection refused. {selected} failed the current layout audit: {json.dumps(replay)}")
                return 2
            # An external verifier can take time. Recheck the archive before
            # refreshing any files or replacing the previous selection.
            archived_layouts(c, selected)
        except (ValueError, OSError, KeyError) as exc:
            print(f"Selection refused. {exc}")
            return 2
        gate_before = c.status["physics"].get("return_gate", False)
    elif not c.provisional:
        try:
            passing, evolution, nominees = _evolve(c, passing, a)
        except (ValueError, OSError) as exc:
            return c.record("physics", False, f"specialist evolution: {exc}")
    seeds, stats, keys, scored_inputs = {}, {}, {}, {}
    gate_rp = getattr(a, "return_gate", False) or gate_before
    for b in passing:
        run = Path(b)
        now, own = (d / f"{c.slug}.haslam_intent.json" for d in (c.out, run))
        if now.exists() and DI.file_hash(now) != DI.file_hash(own):
            shutil.copyfile(now, own)
            print(f"  {run.name}: judged under the design's present intent, not the one it was routed with")
        before = physics_inputs(c, run, include_outputs=False)
        refresh = a.fresh or run.name == selected
        st, err = _evaluate(c, run, refresh=refresh)
        if err:
            return c.record("physics", False, f"{run.name}: {err}")
        ok, why, key = physics_verdict(st)
        rwhy = return_verdict(_return_path(c, run, refresh=refresh),
                              edge_critical(run / f"{c.slug}.haslam_intent.json"))
        if physics_inputs(c, run, include_outputs=False) != before:
            return c.record("physics", False, f"{run.name}: host inputs changed during scoring")
        scored_inputs[run.name] = physics_inputs(c, run)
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
    plans = {json.dumps((st.get("capabilities") or {}).get("plan"),sort_keys=True)
             for st in stats.values() if st.get("complete")}
    if len(plans)>1:
        return c.record("physics", False, "Different physics obligations across routed seeds", seeds=seeds)
    if len(seeds) != len(passing) or any(physics_inputs(c, b) != scored_inputs[Path(b).name] for b in passing):
        return c.record("physics", False, "duplicate layout ID or changed evidence during comparison")
    if all("no operating model" in (s.get("capabilities") or {}).get("missing", []) for s in stats.values()):
        return c.record("physics", False,
                        "No operating model. Check the rail sources, supply and return paths and load currents "
                        "in the circuit and intent. A current rating alone does not specify an operating load.",
                        seeds=seeds, design_issue="no operating model", evolution=evolution)
    try:
        summaries = specialist_evidence(evolution)
    except (ValueError, OSError) as exc:
        return c.record("physics", False, f"specialist evidence: {exc}")
    for name, evidence in summaries.items():
        seeds[name]["specialist"] = evidence
    # The caller may choose a measured trade-off. Every gate still applies.
    pick = (next(b for b in passing if Path(b).name == selected) if selected else
            min(passing, key=lambda b: (keys[Path(b).name], Path(b).name not in nominees, Path(b).name)))
    v = seeds[Path(pick).name]
    if v.get("specialist", {}).get("unstable"):
        print(f"  WARN {Path(pick).name}: unresolved mesh sensitivity. See physics.seeds for affected "
              "axes and alternatives. The host score does not establish converter superiority.")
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
    return c.record("physics", v["ok"], detail, physics_schema=PHYSICS_SCHEMA, best=str(pick),
                    choices={Path(b).name: dict(run=str(b), digest=DI.digest(scored_inputs[Path(b).name]))
                             for b in passing}, return_gate=gate_rp, selected=selected,
                    seeds=seeds, design_issue=same, tj_warnings=tj, evolution=evolution,
                    inputs=scored_inputs[Path(pick).name])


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
    """The seed later stages work on: the physics stage's pick, else the layout stage's (provisional) best. An earlier
    design's pick is no choice for this one (provisional runs; otherwise physics has lapsed and the stage is refused)."""
    best = c.status.get("physics", {}).get("best")
    if best and c.provisional and Path(best).name not in {r.name for r in _current_runs(c)[0]}:
        best = None
    return best or _best(c)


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
    measured = ts.get("land_balance")
    extra = {"tombstone_risk": len(ts["warnings"])}
    if measured is None:
        print("  filled copper balance unavailable")
        extra["land_balance_unavailable"] = 1
    else:
        board = Path(best) / f"{c.slug}.kicad_pcb"
        if measured.get("board_sha256") != hashlib.sha256(board.read_bytes()).hexdigest():
            return c.record("warnings", False, "copper balance belongs to a different board")
        for row in measured["incomplete"]:
            print(f"  unresolved copper balance {row['ref']} ({row['why']})")
        extra["land_balance_unresolved"] = len(measured["incomplete"])
    table = warning_table(d, ack, extra)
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
                    types=table, inputs=physics_inputs(c, best))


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
    ok, detail = review_verdict(c.dd / "REVIEW.md", [c.dd / f for f in ("design.py", "parts.py")] + ([p for p in (c.spec,c.dd / "power.json") if p.is_file()]))
    return c.record("review", ok, detail)


def blocking_open(rep):
    """Whether report.md says blocking questions are open (emit/report.py). Before, the stage looked for a phrase the
    report never writes, so such a question never stopped it."""
    return re.search(r"^\| Ready for fabrication \| NO \S+ \d+ blocking", rep, re.M) is not None


def st_fab(c, a):
    rep = (c.out / "report.md").read_text() if (c.out / "report.md").exists() else ""
    blocking = blocking_open(rep)
    best = Path(c.status["physics"]["best"])
    fab, src = c.work / "fab", c.work / "fab-in"
    for d in (fab, src):
        shutil.rmtree(d, ignore_errors=True)
    problem, rows = CW.open_warnings(c.out, c.dd)
    if problem or rows:
        if rows:
            print(CW.how_to(rows, c.out))
        return c.record("fab", False, problem or f"{len(rows)} circuit warnings without a reason for this circuit in "
                        f"{CW.FILE}: " + ", ".join(sorted({r["check"] for r in rows})))
    src.mkdir()
    # the seed with the design's present part fields (LCSC numbers and MPNs may change without a new layout); refuses
    # a board whose pad nets are not the schematic's
    pcb = src / f"{c.slug}.kicad_pcb"
    for n in (f"{c.slug}.kicad_pro", f"{c.slug}.kicad_dru", "fp-lib-table"):
        if (best / n).exists():
            shutil.copyfile(best / n, src / n)
    rc, txt = sh(kpy() + [str(HERE / "sch_to_board.py"), "--update", str(c.out), str(best / pcb.name), str(pcb)],
                 c.work / "fab-update.log")
    if rc or not pcb.exists():
        return c.record("fab", False, f"{best.name} is not a layout of this design: " + tail_text(txt))
    rc, txt = sh([sys.executable, str(HERE / "fab_outputs.py"), str(pcb), str(fab)], c.work / "fab.log")
    ok = rc == 0 and (fab / "fab-report.json").exists() and not blocking
    detail = ("blocking questions open in report.md; " if blocking else "") + tail_text(txt)
    if ok:
        rc, txt = sh(kpy() + [str(HERE / "board_matches.py"), str(fab / pcb.name), str(c.out / "netlist.json")],
                     c.work / "fab-matches.log")
        ok, detail = rc == 0, (f"{best.name}; " if rc == 0 else "") + tail_text(txt) + ("; " + detail if rc == 0 else "")
    if not ok:                                            # nothing that could be ordered stays behind a failed gate
        for f in [*fab.glob("*.zip"), *fab.glob("*-cpl.csv"), *fab.glob("*-bom.csv")]:
            f.unlink()
    return c.record("fab", ok, detail)


RUN = {"power": st_power, "build": st_build, "board": st_board, "preflight": st_preflight, "size": st_size, "layout": st_layout,
       "physics": st_physics, "warnings": st_warnings, "review": st_review, "fab": st_fab}


def show_selection(c):
    best = Path(c.status["physics"]["best"])
    print(f"Selected board {best / (c.slug + '.kicad_pcb')}")
    print(f"Evidence {best / 'eval'}")


def run_design(c, a):
    """Resume at the first stale gate. Only count seeds of the current design."""
    from copy import copy

    def invoke(stage, **changes):
        args = copy(a)
        vars(args).update(stage=stage, **changes)
        return run_stage(c, args)

    for stage in c.stages:
        if not c.gate_ok(stage) or (stage == "physics" and (a.fresh or a.select_layout)):
            if stage == "layout":
                # Recheck finished seeds before paying for another route.
                if _seed_runs(c):
                    invoke(stage, collect=True, batch_layout=True)
                needed = max(1, SEEDS - len(_current_runs(c)[0]))
                for _ in range(needed):
                    if c.gate_ok(stage):
                        break
                    seed = _next_seed(c)
                    if invoke(stage, seed=seed, batch_layout=True) and c.work / "layout" / f"s{seed}" not in _seed_runs(c):
                        return 1
            elif invoke(stage):
                return 1
            if stage == "size" and c.holds("size"):
                # The new outline invalidates the initial board. Rebuild it
                # before checking the combined verdict, even for --through size.
                for earlier in ("board", "preflight"):
                    if not c.holds(earlier) and invoke(earlier):
                        return 1
            if not c.gate_ok(stage):
                print(f"Stopped at {stage}. Check status before resuming.")
                return 1
        if stage == "physics":
            show_selection(c)
        if stage == a.through:
            return 0
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("design_dir")
    ap.add_argument("stage", choices=["status", "layouts", "run", "power"] + STAGES)
    ap.add_argument("--audit", action="store_true", help="rerun KiCad DRC, parts and module checks on finished layouts")
    ap.add_argument("--through", choices=STAGES, default="physics",
                    help="run: resume through this gate, stopping on failure (default physics)")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--select-layout", help="revalidate a passing finished layout by ID from physics.choices")
    ap.add_argument("--time", type=int, default=0)
    ap.add_argument("--evolution-seconds", type=int, default=0,
                    help="physics: optional joint route budget per invocation (default local edits only)")
    ap.add_argument("--evolution-rounds", type=int, default=1,
                    help="physics: generations per retained specialist seed (default 1, local unless routing funded)")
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
                    help="physics: re-evaluate every seed (default: reuse eval/ outputs made from this board and intent)")
    ap.add_argument("--provisional", action="store_true",
                    help="run past unmet gates to explore later stages; results are marked provisional, never count "
                         "as passed, and fab refuses to run on them")
    a = ap.parse_args(argv)
    if a.audit and a.stage != "layouts":
        ap.error("--audit requires layouts")
    if a.select_layout and (a.provisional or a.stage not in ("run", "physics") or
                            (a.stage == "run" and STAGES.index(a.through) < STAGES.index("physics"))):
        ap.error("--select-layout requires a non-provisional physics or run through at least physics")
    c = Ctx(a.design_dir)
    if a.stage == "layouts":
        try:
            menu = layout_menu(c)
            if a.audit:
                for row in menu["layouts"].values():
                    row["audit"] = audit_layout(c, row["board"])
                archived_layouts(c)
            print(json.dumps(menu, allow_nan=False, indent=2))
            if a.audit and (not menu["layouts"] or not all(r["audit"]["ok"] for r in menu["layouts"].values())):
                return 1
        except (ValueError, OSError, KeyError) as exc:
            print(f"Layouts unavailable. {exc}", file=sys.stderr)
            return 2
        return 0
    if a.stage == "run":
        if a.seed is not None or a.collect or a.provisional:
            ap.error("run manages seeds and requires every gate. Use individual stages for exploratory runs.")
        return run_design(c, a)
    rc = run_stage(c, a)
    if rc == 0 and a.stage in ("status", "physics") and c.gate_ok("physics"):
        show_selection(c)
    return rc


def run_stage(c, a):
    stages = c.stages
    if a.stage == "power" and not c.power.is_file():
        return c.record("power", False, "missing power.json")
    if a.stage == "status":
        nxt = None
        for s in stages:
            st = c.status.get(s)
            ok = c.gate_ok(s)
            mark = "PASS" if ok else ("PROV" if st and st.get("provisional") else
                                      ("STALE" if st and st["ok"] else ("FAIL" if st else "----")))
            why = c.lapsed(s) if mark == "STALE" else []
            print(f"{mark:5} {s:9} " + (f"[changed: {', '.join(why[:6])}{' ...' if len(why) > 6 else ''}] " if why else
                                        f"[{nxt} first] " if mark == "STALE" else "")
                  + (st["detail"] if st else ""))
            if not ok and nxt is None:
                nxt = s
        print(f"next: {nxt}" if nxt else "all gates pass")
        return 0
    i = stages.index(a.stage)
    unmet = [s for s in stages[:i] if not c.holds(s)]
    if unmet and ("power" in unmet or not a.provisional or a.stage == "fab"):
        print(f"refused: {a.stage} needs {', '.join(unmet)} to pass first (pipeline.py {c.dd} status)"
              + ("; fab never runs provisionally (use fab_outputs.py --allow-open for a review copy)"
                 if a.provisional and a.stage == "fab" else ""))
        return 2
    if unmet:
        c.provisional = True
        print(f"provisional: {a.stage} runs although {', '.join(unmet)} did not pass; its result will not count")
    c.began = c.upstream(a.stage)
    try:
        return RUN[a.stage](c, a)
    except ValueError as exc:
        if c.power.is_file() and a.stage in ("size", "layout"):
            return c.record(a.stage, False, str(exc))
        raise


if __name__ == "__main__":
    sys.exit(main())
