# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stage builder: one synthesis of a board's converter stages, shared by every flow, and its two writers.

    S = build.build("board.kicad_pcb", seed=0, budget_s=build.need_s("board.kicad_pcb"))
    specs = [build.to_elastic(st) for st in S.stages]          # haslam.elastic: rigid bodies, variants as alternatives
    files = build.write_modules(S, "work/stage_modules")        # haslam.joint (bridge): stage_modules=<folder>

Builder. The synthesis (tools/research/elastic/stage_synth.py of this checkout, haslam.stage) runs as a
subprocess with the stage checkout's haslam/src first on PYTHONPATH, so another version of the stage code
(HASLAM_STAGE_SRC) never meets this one. Its budget is its own (need_s), and it stops starting converters past
it. Results are cached under HASLAM_STAGE_CACHE (default /var/tmp/$USER/elastic/stages) by the board's files, the
stage checkout's code and the arguments, never by which flow asks: a board's staged and elastic runs share one build.
The cache keeps the synthesis' work folder beside its output, so every variant's stage board stays readable.

StageSet. What the synthesis found, in no flow's format: per stage (one anchor, its commutation cells, its members)
the layout variants it kept, each with the stage board it was laid out and measured on, its objective vector
(`vector`) and the elastic spec the synthesis exported from that board. No variant is chosen here: each flow puts
the variants on its own board and picks there (haslam.elastic.stages.pick; haslam.stage.integrate.front).

Writers. `to_elastic` gives the elastic spec (haslam.module/1 with ext haslam.elastic.stage/1; variants as
`alternatives`). `to_module` gives the role-based haslam.module/1 module of one variant (anchor pins, slots, copper,
vias, tracks and ports by role) that haslam.joint holds: geometry from the variant's own spec (its copper as written,
its vias and lanes), the members' pads from its stage board, so the two formats describe the same layout.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA = "haslam.module/1"
EXT = "haslam.elastic.stage/1"                 # the elastic fields stage_synth.py writes on top of SCHEMA
SYNTH = Path(__file__).resolve().parents[4] / "tools" / "research" / "elastic" / "stage_synth.py"
SYNTH_ENV = ("HASLAM_PLANNED_HEAT", "HASLAM_STAGE_FEEDS")     # environment the synthesis reads (part of the cache key)
SET_DIR = "stage_set"                       # a run's written StageSet (integrate.placer_dir fills its own "stage_modules")
VARIANT_GEOMETRY = ("parts", "ports", "lanes", "vias", "zone_objects", "copper")


def cache_dir():
    return Path(os.environ.get("HASLAM_STAGE_CACHE") or f"/var/tmp/{os.environ.get('USER', 'haslam')}/elastic/stages")


def stage_src():
    """The checkout whose haslam/src holds haslam.stage: HASLAM_STAGE_SRC when set (another version of the stage
    code), else this checkout."""
    s = os.environ.get("HASLAM_STAGE_SRC")
    p = Path(s).expanduser() if s else Path(__file__).resolve().parents[4]
    if not (p / "haslam" / "src" / "haslam" / "stage").is_dir():
        raise RuntimeError(f"HASLAM_STAGE_SRC={s or p}: no haslam/src/haslam/stage there")
    return p


def cache_key(board, args, src):
    """The build's identity: the board's files, the stage checkout's code (git HEAD and every haslam source, the
    synthesis' helper scripts), the environment it reads and the arguments."""
    h = hashlib.sha256()
    b = Path(board)
    for f in (b, b.with_suffix(".kicad_pro"), b.with_suffix(".kicad_dru"), b.with_suffix(".haslam_intent.json")):
        if f.exists():
            h.update(f.name.encode())
            h.update(f.read_bytes())
    try:
        head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001 - no git: the files' content only
        head = ""
    h.update(head.encode())
    package = Path(src) / "haslam" / "src" / "haslam"
    for path in sorted(package.rglob("*.py")):
        h.update(path.relative_to(package).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    helpers = [("elastic", f) for f in sorted(SYNTH.parent.glob("stage_*.py"))]
    helpers += [("power", f) for f in sorted((Path(src) / "tools" / "research" / "power").glob("*.py"))]
    for folder, helper in helpers:
        h.update(f"{folder}/{helper.name}".encode() + b"\0")
        h.update(hashlib.sha256(helper.read_bytes()).digest())
    h.update(json.dumps({k: os.environ.get(k) for k in SYNTH_ENV}, sort_keys=True).encode())
    h.update(json.dumps(args, sort_keys=True).encode())
    return h.hexdigest()[:20]


def need_s(board, x=1.0):
    """The build's budget for `board` (seconds of haslam.budget's clock), x times its need: haslam.stage.menu's need
    row (fitted on stage searches that ran to their end, by the board's commutation cells). HASLAM_STAGE_SYNTH_S
    overrides it. A board whose brief has no commutation cell needs none (0: nothing is synthesized)."""
    if os.environ.get("HASLAM_STAGE_SYNTH_S"):
        return float(os.environ["HASLAM_STAGE_SYNTH_S"])
    from haslam.stage import menu
    size = menu.board_size(str(board))
    return x * float(menu.need_s(str(board), size)) if size.get("cells") else 0.0


def rough_poses(board, seed=0, use_physics=True):
    """The synthesis' placement context: one coarse placement with the stage members still independent
    (haslam.elastic's seed placement), so a stage's ways out face where the rest of the board will be."""
    from haslam.elastic import io, physics, relax
    design = io.load(board)
    if use_physics:
        physics.attach(design, log=lambda _: None)
    relax.seed(design, seed=seed)
    return {ref: body.part_pose(ref) for body in design.bodies for ref in body.part_poses}


@dataclass
class Variant:
    """One layout of a stage: the stage board it was laid out and measured on, its objective vector and the elastic
    spec exported from that board."""
    board: str | None
    spec: dict                          # the variant's full spec (an alternative merged over its stage's spec)
    vector: dict
    record: dict                        # the variant as the synthesis wrote it (to_elastic reassembles from these)


@dataclass
class Stage:
    name: str
    anchor: str
    cells: list
    members: list
    variants: list                      # [Variant], the synthesis' order (variant 0 its own first choice)
    record: dict                        # the synthesis' module record (notes, trials, seconds, reports)


@dataclass
class StageSet:
    board: str
    stages: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    facts: dict | None = None           # the operating facts the stages were judged under (assumed loads marked)
    report: dict = field(default_factory=dict)
    file: str | None = None


def vector(spec):
    """The objective vector of a variant, each objective in its own unit, all minimized (haslam.stage.integrate's
    names): W.stage, the stage's quoted loss (the cells' quote_W); exceed.thermal_K, how far a part's temperature is
    over its limit (thermal screen excess_K); u.dc, the stage copper's worst DC utilization (copper rise over its
    limit, or via current over its rating; dc_screen). A measurement the variant does not have is left out, never
    filled in."""
    out = {}
    quotes = spec.get("quotes") or {}
    if quotes and all(q.get("quote_W") is not None for q in quotes.values()):
        out["W.stage"] = float(sum(q["quote_W"] for q in quotes.values()))
    t = spec.get("thermal") or {}
    if t.get("state") == "estimated" and t.get("excess_K") is not None:
        out["exceed.thermal_K"] = max(0.0, float(t["excess_K"]))
    rows = [r for r in (spec.get("dc_screen") or {}).get("results") or [] if r.get("state") == "nominal"]
    if rows:
        from haslam.route.critical_modules import DT_MAX_K
        out["u.dc"] = max(max(float(r["rise_K"]) / DT_MAX_K, float(r.get("max_via_util") or 0.0)) for r in rows)
    return out


def _variants(m):
    from copy import deepcopy
    out = []
    own = {key: v for key, v in m.items() if key != "alternatives"}
    for k in range(len(m.get("alternatives") or []) + 1):
        record = own if k == 0 else m["alternatives"][k - 1]
        # as haslam.elastic.stages.variant reads an alternative: a portfolio record is whole, any other replaces
        # only the fields it carries
        spec = own if k == 0 else dict(record) if record.get("portfolio_record") else {**own, **record}
        board = (spec.get("source") or {}).get("stage_board")
        out.append(Variant(board=board if board and Path(board).exists() else None, spec=deepcopy(spec),
                           vector=vector(spec), record=deepcopy(record)))
    return out


def stage_set(path):
    """The StageSet of a synthesis output file (stage_synth.py's)."""
    res = json.loads(Path(path).read_text())
    facts = None
    work = Path(path).with_suffix(".work") / "operating.json"
    if work.exists():
        facts = json.loads(work.read_text()).get("facts")
    stages = [Stage(name=m["name"], anchor=(m.get("anchor") or {}).get("ref"), cells=list(m.get("cells") or []),
                    members=sorted(m.get("parts") or {}), variants=_variants(m),
                    record={k: v for k, v in m.items() if k not in VARIANT_GEOMETRY and k != "alternatives"})
              for m in res.get("modules") or []]
    return StageSet(board=res.get("board"), stages=stages, failed=list(res.get("failed") or []), facts=facts,
                    report=dict(seconds=res.get("seconds"), charged_s=res.get("charged_s"),
                                partial=res.get("partial") or [], load_definition=res.get("load_definition", {}),
                                portfolio_trials=res.get("portfolio_trials") or [],
                                assembly_review=res.get("assembly_review")),
                    file=str(path))


def build(board_path, cells=None, trials=8, variants=3, jobs=2, timeout=None, log=print, python=None, seed=0,
          use_physics=True, deadline_s=None, feedback_steps=6, portfolio=True):
    """The StageSet of `board_path` (module docstring), and the build's report ({cached, seconds, budget_s, file})."""
    src = stage_src()
    if deadline_s is None:
        deadline_s = need_s(board_path)
    if deadline_s <= 0:
        log("stages: no converter cell on the board, nothing to synthesize")
        return StageSet(board=str(board_path), report=dict(skipped="no commutation cell")), dict(
            cached=False, seconds=0.0, budget_s=0.0, skipped="no commutation cell")
    if timeout is None:
        # the synthesis stops itself at its counted deadline; the converter in flight then finishes. Its wall limit
        # is a subprocess stage's (haslam.budget.stage_wall in work mode: CEILING_FACTOR x the budget, at least
        # STAGE_WALL_FLOOR for its start-up, never past the hard deadline)
        from haslam import budget as clock
        timeout = min(clock.wall_left(), max(clock.STAGE_WALL_FLOOR, clock.CEILING_FACTOR * deadline_s))
    args = dict(cells=sorted(cells) if cells else None, trials=int(trials), variants=int(variants), seed=seed,
                physics=use_physics, deadline_s=deadline_s, feedback_steps=int(feedback_steps))
    synth = SYNTH
    if portfolio:
        args["portfolio"] = hashlib.sha256(synth.with_name("stage_portfolio.py").read_bytes()).hexdigest()
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{Path(board_path).stem}.{cache_key(board_path, args, src)}.json"
    t0 = time.time()
    cached = out.exists()
    if not cached:
        cmd = [python or sys.executable, str(synth), str(board_path), str(out), "--trials", str(trials),
               "--variants", str(variants), "--jobs", str(jobs), "--feedback-steps", str(feedback_steps),
               "--deadline-s", str(deadline_s), "--seed", str(seed)]
        if not portfolio:
            cmd.append("--legacy-stages")
        if cells:
            cmd += ["--cells", ",".join(cells)]
        env = dict(os.environ, PYTHONPATH=str(src / "haslam" / "src"))
        log(f"stages: synthesizing with {src} ({' '.join(cmd[2:])})")
        with tempfile.TemporaryDirectory(dir=d) as tmp:
            context = Path(tmp) / "poses.json"
            context.write_text(json.dumps(rough_poses(board_path, seed, use_physics)))
            r = subprocess.run([*cmd, "--placement-context", str(context)], env=env, capture_output=True, text=True,
                               timeout=timeout)
        if r.returncode != 0 or not out.exists():
            raise RuntimeError(f"stage synthesis failed ({r.returncode}): {(r.stderr or r.stdout)[-2000:]}")
    S = stage_set(out)
    rep = dict(file=str(out), cached=cached, seconds=round(time.time() - t0, 1), budget_s=round(deadline_s, 1))
    return S, rep


def from_menu(root, board):
    """The StageSet of a stage menu folder (haslam.stage.menu.build: the per-cell search's modules, already
    role-based): one stage per cell, each module file one variant, in the menu's order (integrate.menus)."""
    from haslam.stage import integrate as SI
    files = SI.module_files(board, root)
    stages = []
    for cell, members in SI.menus(SI.load_modules(files)).items():
        vs = []
        for f, m in members:
            vec = SI.variant_vector(m)
            vs.append(Variant(board=(m.get("source") or {}).get("board"), spec=m, vector=vec, record=m))
        anchor = (members[0][1].get("anchor") or {}).get("ref")
        stages.append(Stage(name=f"stage:{anchor}", anchor=anchor, cells=[cell],
                            members=sorted({s.get("ref") for _, m in members for s in m.get("slots") or []} - {None}),
                            variants=vs, record=dict(source="haslam.stage.menu")))
    return StageSet(board=str(board), stages=stages, report=dict(menu=str(root)))


# ---------------------------------------------------------------------------------------------------- writers

def to_elastic(stage):
    """The elastic spec of `stage` as the synthesis wrote it: variant 0's record with the others as its alternatives
    (haslam.elastic.stages.variant puts an alternative in its place)."""
    first, *rest = stage.variants
    return dict(first.record, alternatives=[v.record for v in rest])


def _roles(spec):
    """{board net: role} of a stage: a single cell's stage roles (vin, sw, gnd, vout) where the spec names them, else
    the net's own name (several cells' nets are distinct roles: "vin:<cell>" is the spec's)."""
    return {n: (r if ":" not in str(r) else n) for n, r in (spec.get("roles") or {}).items()}


def to_module(stage, k=0, source_board=None, facts=None):
    """The role-based haslam.module/1 module of variant `k` of `stage` (haslam.module docstring), for haslam.joint's
    stage_modules folder: source.cell is the stage's first cell (the menu's key; the other cells' members are its
    slots), objectives ["watts"] = W.stage, judged.stage_W and the vector's limits, feeds the board's DC plan."""
    from haslam.board import transform as T
    from haslam.board.kicad_file import load
    v = stage.variants[k]
    if v.record.get("schema") == SCHEMA and "slots" in v.record and v.record.get("ext") != EXT:
        return v.record                     # already role-based (from_menu: the search's own export)
    if v.board is None:
        raise ValueError(f"{stage.name} variant {k}: no stage board to read the members' pads from")
    spec = v.spec
    b = load(v.board)
    by_ref = {fp.ref: fp for fp in b.footprints}
    anchor = by_ref.get(stage.anchor)
    if anchor is None:
        raise ValueError(f"{stage.name}: anchor {stage.anchor} is not on its stage board")
    n_cu = len(b.stackup.copper) if b.stackup and b.stackup.copper else 2
    roles = _roles(spec)

    def role(net):
        return roles.get(net, net or "")

    def loc(x, y):
        return T.to_local(x, y, anchor.x, anchor.y, anchor.rot, anchor.side)

    m = dict(schema=SCHEMA, name=stage.name,
             source=dict(board=str(source_board or ""), stage_board=v.board, cell=stage.cells[0], cells=stage.cells,
                         anchor=anchor.ref, variant=k, builder="haslam.stage.build"),
             anchor=dict(ref=anchor.ref, lib_id=anchor.lib_id, pins={p.number: role(p.net) for p in anchor.pads if p.net}),
             slots=[], copper=[], vias=[], tracks=[], ports=[],
             applies=dict(copper_layers=n_cu, stackup=b.stackup.to_dict() if b.stackup else None))
    for ref in sorted(spec.get("parts") or {}):
        fp = by_ref.get(ref)
        if fp is None or fp is anchor:
            continue
        lx, ly = loc(fp.x, fp.y)
        rel = (fp.rot - anchor.rot) % 360.0 if fp.side == anchor.side else None
        m["slots"].append(dict(ref=fp.ref, lib_id=fp.lib_id,
                               pose=dict(x=lx, y=ly, rot=rel, side_flip=fp.side != anchor.side),
                               pads=[dict(number=p.number, net=role(p.net), x=loc(p.x, p.y)[0], y=loc(p.x, p.y)[1])
                                     for p in fp.pads if p.net]))
    m["nets"] = {}
    for fp in [anchor] + [by_ref[r] for r in spec.get("parts") or {} if r in by_ref]:
        for p in fp.pads:
            if p.net:
                m["nets"].setdefault(role(p.net), p.net)
    # copper as the variant wrote it: its zones (an interface-complete stage) else its filled copper, in the spec's
    # frame (the anchor's library frame, front side up), one zone per layer
    # held copper is named as haslam.stage.macro names it (STAGE_ZONE_PREFIX<cell>:<role>): the bridge treats such
    # zones as the stage's, and the hold lifts them above every zone the board came with (integrate.hold)
    from haslam.stage.copper import STAGE_ZONE_PREFIX
    zones = spec.get("zone_objects")
    for z in zones or []:
        m["copper"].append(dict(layer=z["layer"], net=role(z["net"]), outline=z["outline"], holes=z.get("holes") or [],
                                priority=z.get("priority") or 0, min_thickness=z.get("min_thickness"),
                                clearance=z.get("clearance"), connect=z.get("connect"),
                                name=f"{STAGE_ZONE_PREFIX}{stage.cells[0]}:{role(z['net'])}"))
    if not zones:
        for c in spec.get("copper") or []:
            for layer in c.get("layers") or []:
                m["copper"].append(dict(layer=layer, net=role(c["net"]), outline=c["outline"], holes=c.get("holes") or [],
                                        priority=c.get("priority") or 0, name=f"{STAGE_ZONE_PREFIX}{stage.cells[0]}:{role(c['net'])}"))
    for via in spec.get("vias") or []:
        m["vias"].append(dict(x=via["x"], y=via["y"], net=role(via["net"]), size=via["size"], drill=via["drill"]))
    lanes = spec.get("lanes") or {}
    for t in lanes.get("tracks") or []:
        m["tracks"].append(dict(net=role(t["net"]), layer=t["layer"], width=t["width"], a=t["a"], b=t["b"]))
    for via in lanes.get("vias") or []:
        m["vias"].append(dict(x=via["x"], y=via["y"], net=role(via["net"]), size=via["size"], drill=via["drill"]))
    for p in spec.get("ports") or []:
        m["ports"].append(dict(p, net=role(p["net"])))
    if spec.get("lanes"):
        m["lanes"] = spec["lanes"]
    vec = v.vector
    if "W.stage" in vec:
        m.update(objectives=["watts"], values=[vec["W.stage"]])
    m["judged"] = dict(stage_W=vec.get("W.stage"), vector=vec,
                       limit_u={key[2:]: val for key, val in vec.items() if key.startswith("u.")},
                       basis="haslam.stage.build.vector of the variant's own measurements (stage quote, thermal "
                             "screen, path screen); a measurement it lacks is absent")
    m["quotes"] = spec.get("quotes") or {}
    if facts:
        m["facts"] = facts
    m["feeds"] = {}
    if source_board is not None:
        try:
            from haslam.physics.feeds import pad_currents
            m["feeds"] = {key: round(a, 6) for key, a in pad_currents(load(str(source_board)), facts).items()}
        except Exception as e:  # noqa: BLE001 - no DC plan: the module states no currents (reported)
            m["feeds_error"] = f"{type(e).__name__}: {e}"
    return m


def write_modules(S, folder, source_board=None, log=print):
    """Every variant of every stage of `S` as a module file in `folder` (<stage>.v<k>.module.json), the folder
    haslam.joint's stage_modules takes; [(path, why)] of variants that could not be written."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.module.json"):
        old.unlink()
    files, skipped = [], []
    for st in S.stages:
        for k in range(len(st.variants)):
            try:
                m = to_module(st, k, source_board=source_board or S.board, facts=S.facts)
            except (ValueError, OSError) as e:
                skipped.append((f"{st.name} v{k}", f"{type(e).__name__}: {e}"))
                continue
            f = folder / f"{st.name.replace(':', '_')}.v{k}.module.json"
            f.write_text(json.dumps(m, indent=1))
            files.append(f)
    log(f"stages: {len(files)} module variants written to {folder}" + (f", {len(skipped)} skipped" if skipped else ""))
    return files, skipped
