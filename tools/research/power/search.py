# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PST15 search (docs/topics/architecture/power-stage-human-parity.md): constrained multi-objective search over a stage's
knobs (haslam.stage.cells member knobs + haslam.stage.copper settings), every trial judged by the full evaluator.

    search.py OUT_DIR BOARD [--cells ID] [--trials 60] [--batch 4] [--human-from P0.jsonl] [--wideband 3]

Per cell: an Optuna study (multi-objective TPE with a constraints function; NSGA-II with --sampler nsga2) over
KNOBS. A trial: knobs -> member poses (cells.poses) -> board written through pcbnew -> stage copper
(copper.synthesize) -> KiCad DRC -> full evaluator (haslam.excite.evaluate). Objectives (both minimised): layout watts
(haslam.stage.terms.cost_W) and the worst emission-side u among cable CM and supply noise (radiated needs the wideband
evaluator: the `wideband` best Pareto members get it at the end). Constraints (feasible when <= 0): DRC no worse than
the board as given (unconnected, error types), every other limit not above max(1, yardstick) (the yardstick is the
board's own human stage, read from the scoreboard; it is a measuring stick only: no knob, pose or copper comes from it).
The search starts at cells.DEFAULT and the copper defaults; never at the human poses. `batch` trials run in parallel
worker processes (each holds one board evaluation in memory: declare --mem accordingly).

Output: OUT_DIR/<board>.<cell>.trials.jsonl (one line per trial), OUT_DIR/<board>.<cell>.pareto.json, and the Pareto
members' boards. Optuna is imported from PYTHONPATH (installed apart from the evaluator's venv).
"""
import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))
COPPER_KNOBS = {"margin": (0.5, 2.0), "sw_scale": (1.0, 2.5), "n_vias": (2, 16), "bias": (-1.0, 1.0),
                # PST14 vendor rules as knobs (the search decides whether they pay): no ground pour under the inductor,
                # a band around the switch node free of other stage pours (0 = off, else its width in mm)
                "rule_no_gnd_under_ind": (0, 1), "rule_sw_band_mm": (0.0, 2.0)}
EMISSION = ("cable_cm", "supply")
OTHER = ("overshoot", "pickup", "temp.junction")


def _limits_ok(u, ref, keys, tol):
    return max([0.0] + [u.get(k, 0.0) - max(1.0, ref.get(k, 0.0)) * (1 + tol) for k in keys if k in u])


def trial_stage(args):
    """Phase 1 of a trial in a worker: knobs -> poses -> copper -> DRC -> cell quote (seconds, no full evaluation)."""
    (src, cell, knobs, work, ref_drc) = args[:5]
    fixed_poses = args[5] if len(args) > 5 else None
    ref_drc_path = args[6] if len(args) > 6 else None
    facts = args[7] if len(args) > 7 else None      # --facts: the operating facts the evaluator is given, or None
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.excite.cellquote import quote_cells
    from haslam.stage import cells as C
    from haslam.stage import terms as T
    from haslam.stage.copper import _net_pads, region_of, stage_info, synthesize
    from p2_stage import drc_counts
    rec = dict(cell=cell["id"], knobs=knobs)
    t0 = time.time()
    try:
        b = load(src)
        info = stage_info(b, cell)
        fills = _fills(src)                     # other nets' pours by their KiCad fill, not their outline
        if fixed_poses is not None:              # a library stage: its poses, legalized by the stage's own scene
            poses, notes = legalize_poses(b, cell, info, fixed_poses, fills=fills)
        else:
            poses, notes = C.poses(b, cell, info, {k: knobs[k] for k in C.KNOBS}, fills=fills,
                                   via_in_pad=knobs.get("_via_in_pad"), facts=facts)
        rec["unplaced"] = notes["unplaced"]
        if notes["unplaced"]:                    # a member without a legal pose: infeasible, decided before synthesis
            rec["drc_excess"] = 10 * len(notes["unplaced"])
            rec["stage_s"] = round(time.time() - t0, 1)
            return rec
        work = Path(work)
        work.mkdir(parents=True, exist_ok=True)
        pb = work / "poses.kicad_pcb"
        pcbnew_io.write_poses(src, str(pb), poses)
        from p2_stage import with_project
        with_project(pb)
        bp = load(pb)
        infop = stage_info(bp, cell)
        sw_pads = _net_pads(bp, infop, infop["sw"], region_of(bp, infop, 2.0))
        sw0 = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads] or [1.0])
        dst = work / "cand.kicad_pcb"
        with_project(dst)                         # the repair loop's own DRCs judge with the board's rules
        w = {infop["gnd"]: knobs["bias"], infop["vin"]: -knobs["bias"]} if knobs["bias"] else {}
        rules = {}
        if int(knobs.get("rule_no_gnd_under_ind", 0)):
            rules["no_gnd_under_inductor"] = {}
        if float(knobs.get("rule_sw_band_mm", 0.0)) > 0.25:
            rules["no_gnd_around_sw"] = dict(width=float(knobs["rule_sw_band_mm"]))
        ko = None
        if rules:
            from haslam.stage.emission import rule_keepouts
            ko = rule_keepouts(bp, cell, rules)
        rec["rules"] = rules
        rec["synth"] = synthesize(pb, dst, cell, margin=knobs["margin"], sw_width=sw0 * knobs["sw_scale"],
                                  n_vias=int(knobs["n_vias"]), weights=w, board=bp, keepouts=ko,
                                  repair=bool(ref_drc_path), reference_drc=ref_drc_path,
                                  via_in_pad=knobs.get("_via_in_pad"),
                                  allow_human_copper=False)  # a new design has no human copper to fall back on
        d = drc_counts(dst, work / "cand.drc.json")
        new_err = {t: v - ref_drc["errors"].get(t, 0) for t, v in d["errors"].items() if v > ref_drc["errors"].get(t, 0)}
        rec["drc"] = dict(unconnected=d["unconnected"], new_errors=new_err)
        rec["warnings"] = (rec["synth"] or {}).get("warnings") or []
        rec["drc_excess"] = max(0, d["unconnected"] - ref_drc["unconnected"]) + sum(new_err.values())
        rec["board"] = str(dst)
        rec["drc_path"] = str(work / "cand.drc.json")
        if rec["drc_excess"] == 0:
            rows = quote_cells(str(dst), intent=facts, drc=rec["drc_path"], log=lambda *a: None, only=[cell["id"]])
            r = next((x for x in rows if T._is_cell(x.get("source"), cell["id"])), None) or {}
            rec["quote"] = {k: r.get(k) for k in ("state", "L_nH", "R_mohm")}
            ex = cell.get("excite") or {}
            I, f = ex.get("I") or 1.0, ex.get("f_sw_Hz") or 1e6
            if facts:                            # the quote prices the operating point the evaluator is given
                op = C._operating_point(bp, cell, facts)
                I, f = op["I"], op["f"]
            if r.get("state") == "ok" and r.get("L_nH") is not None:
                rec["quote_W"] = 0.5 * r["L_nH"] * 1e-9 * I * I * f + I * I * 0.25 * (r.get("R_mohm") or 0) * 1e-3
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"[:300]
        rec["tb"] = traceback.format_exc()[-800:]
    rec["stage_s"] = round(time.time() - t0, 1)
    return rec


_FILLS = {}


def _fills(src):
    """KiCad's fills of the input board, once per worker process."""
    if src not in _FILLS:
        from haslam.route.critical_recheck import fills_of
        _FILLS[src] = fills_of(str(src))
    return _FILLS[src]


def legalize_poses(b, cell, info, poses, fills=None):
    """Member poses from elsewhere (a library template) made legal with haslam.stage.cells' legalizer: each mapped
    member moves to its nearest legal pose; a member the template does not map keeps its pose if legal."""
    from haslam.stage import cells as C
    from haslam.stage.poses import Scene, _court, _order, movable
    members = _order(cell, movable(b, cell, info))
    clr = max(0.15, float(getattr(b.rules, "clearance", 0.0) or 0.0)) if b.rules else 0.2
    sc = Scene(b, cell, info, members, clr, fills=fills)
    placed, out, unplaced = [], {}, []
    for fp in members:
        x, y, r, side = poses.get(fp.uuid, (fp.x, fp.y, fp.rot, fp.side))
        if side != fp.side:
            unplaced.append(fp.ref)
            continue
        c0 = _court(fp, fp.x, fp.y, fp.rot)
        size = math.hypot(c0.bounds[2] - c0.bounds[0], c0.bounds[3] - c0.bounds[1]) if c0 is not None else 2.0
        got = C._legalize(sc, fp, x, y, r, placed, step=max(0.1, size / 40), max_shift=max(10.0, 1.5 * size))
        if got is None:
            unplaced.append(fp.ref)
            continue
        out[fp.uuid] = (got[0], got[1], got[2], fp.side)
        placed.append((fp.uuid, _court(fp, got[0], got[1], got[2])))
    return out, dict(unplaced=unplaced)


def library_seeds(board_id, b, cell, k=3, library_dir=None, origins=("human",)):
    """Up to k compatible library templates for this cell (library.retrieve: compatibility order spread over the
    operating points and stackups the templates stand for; k is a compute bound: the caller quotes every one on this
    board and judges the best), leave-project-out over each template's lineage (the board, its project and its
    near-duplicates are excluded, also as the source of a synthesized template's seed). `origins`: "human" and/or
    "synthesized" templates. [(template id, poses, copper params, match info)]; a synthesized template's copper
    params carry the search's copper knob names (COPPER_KNOBS)."""
    from haslam.stage import library as LB
    import library_build as LBB
    lib = library_dir or os.environ.get("HASLAM_STAGE_LIBRARY", os.path.join("/var/tmp", os.environ.get("USER", ""), "pst-library", "lib"))
    proj = None
    man = CORPUS / "manifest.jsonl"
    if man.exists():
        for line in open(man):
            if f'"{board_id}"' in line:
                row = json.loads(line)
                if row.get("id") == board_id or row.get("board_id") == board_id:
                    proj = LBB.project_key(row)
                    break
    try:
        ts = LB.retrieve(b, cell, lib, exclude_projects=[proj] if proj else (), exclude_boards=[board_id], limit=k,
                         origins=tuple(origins))
    except Exception:  # noqa: BLE001
        return []
    out = []
    for t in ts[:k]:
        ap = LB.apply(t, b, cell, legalize=False)
        s = t["source"]
        tid = "{}:{}".format(s.get("board_id"), s.get("cell_id"))
        if LB.origin(t) == "synthesized":          # one board yields a synthesized template per operating point
            tid = "synth:{}:{}".format(tid, LB.layout_key(t))
        out.append((tid, dict(ap), ap.copper,
                    dict(t.get("_match") or {}, stackup=t.get("stackup"), excite=t.get("excite"),
                         context=t.get("context"), judged_on_source=t.get("judged"),
                         won_at=[dict(point=w.get("point"), operating=w.get("operating"))
                                 for w in (t.get("variant") or {}).get("won_at") or []] or None)))
    return out


LOG_KNOBS = ("sw_scale", "n_vias")      # spans of a decade or more under --physical-ranges: sampled on a log scale


def _suggest(t, n, lo, hi, physical):
    """One knob from an Optuna trial. Under --physical-ranges the wide copper knobs are sampled on a log scale (equal
    weight to each factor of two); n_vias, which may be 0, through log(1 + n)."""
    if physical and n == "n_vias":
        return int(round(math.expm1(t.suggest_float("n_vias_log1p", 0.0, math.log1p(hi)))))
    if physical and n in LOG_KNOBS:
        return t.suggest_float(n, float(lo), float(hi), log=True)
    if isinstance(lo, int) and isinstance(hi, int):
        return t.suggest_int(n, lo, hi)
    return t.suggest_float(n, float(lo), float(hi))


def _enq(k, physical):
    """An enqueued start in the study's own parameter names."""
    k = dict(k)
    if physical and "n_vias" in k:
        k["n_vias_log1p"] = math.log1p(k.pop("n_vias"))
    return k


def _clamp(space, name, v):
    lo, hi = space[name]
    v = min(max(v, lo), hi)
    return int(round(v)) if isinstance(lo, int) and isinstance(hi, int) else float(v)


def physical_ranges(b, cell):
    """Copper knob ranges from this board's own parts (no fixed numbers): `sw_scale` (SW copper width over the
    narrowest SW pad, as trial_stage applies it) up to the longest side of any SW pad in the stage (the inductor's
    pad, which grows with its current rating); `n_vias` from 0 (the loop closed on the stage layer) to the number of
    ground vias of the board's own via rule (size + clearance pitch) that fit in the members' courtyard hull."""
    from haslam.stage.copper import _net_pads, _via_spec, region_of, stage_info
    info = stage_info(b, cell)
    sw = _net_pads(b, info, info["sw"], region_of(b, info, 2.0))
    dims = [(min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]),
             max(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1])) for _f, _p, pp in sw]
    out = {}
    if dims:
        sw0, longest = min(d[0] for d in dims), max(d[1] for d in dims)
        out["sw_scale"] = (1.0, max(1.0 + 1e-6, longest / max(sw0, 1e-3)))
    size, _drill, clr = _via_spec(b, info["gnd"])
    area = region_of(b, info, 0.0).area
    out["n_vias"] = (0, max(1, int(area / (size + clr) ** 2)))
    return out


def _sexpr_end(text, i):
    """Index just past the s-expression that opens at text[i] ('('), quoted strings skipped."""
    depth, q, n = 0, False, len(text)
    while i < n:
        c = text[i]
        if q:
            if c == "\\":
                i += 1
            elif c == '"':
                q = False
        elif c == '"':
            q = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced s-expression")


def set_values(path, values):
    """Rewrite the value of the footprints whose reference is in `values` ({ref: value}) in a .kicad_pcb (KiCad 8+
    properties or KiCad 6/7 fp_text). Every named reference must be found exactly once. The new value is written
    quoted."""
    import re
    text = Path(path).read_text()
    found, out, pos = {}, [], 0
    for m in re.finditer(r"\(footprint\s", text):
        if m.start() < pos:
            continue
        end = _sexpr_end(text, m.start())
        blk = text[m.start():end]
        # KiCad 8+: (property "Reference" "L1"); KiCad 6/7: (fp_text reference "L1") / (fp_text value 4.7u)
        r = re.search(r'\((?:property\s+"Reference"|fp_text\s+reference)\s+"?((?:[^"\\\s()]|\\.)*)"?', blk)
        if r and r.group(1) in values:
            v = (re.search(r'(\(property\s+"Value"\s+")((?:[^"\\]|\\.)*)(")', blk)
                 or re.search(r'(\(fp_text\s+value\s+")((?:[^"\\]|\\.)*)(")', blk)
                 or re.search(r'(\(fp_text\s+value\s+)([^"\s()]+)()', blk))
            if v is None:
                raise ValueError(f"{r.group(1)}: no Value property")
            found[r.group(1)] = found.get(r.group(1), 0) + 1
            new = values[r.group(1)].replace('"', '\\"')
            blk = blk[:v.start(2)] + (new if v.group(3) else f'"{new}"') + blk[v.end(2):]
        out.append(text[pos:m.start()])
        out.append(blk)
        pos = end
    out.append(text[pos:])
    bad = {k: found.get(k, 0) for k in values if found.get(k, 0) != 1}
    if bad:
        raise ValueError(f"--set-value: references not found exactly once: {bad}")
    Path(path).write_text("".join(out))


def trial_judge(args):
    """Phase 2: the full evaluator on a staged candidate."""
    (rec, cell, ref_u, tol) = args[:4]
    facts = args[4] if len(args) > 4 else None
    from haslam.excite.evaluate import evaluate
    from haslam.stage import terms as T
    t0 = time.time()
    try:
        ev = evaluate(rec["board"], drc=rec["drc_path"], log=lambda *a: None,
                      **({"intent": facts} if facts else {}))   # without --facts: the board's own (sidecar) facts
        v = T.full_view(ev, cell["id"])
        rec["cost_W"] = T.cost_W(v)
        rec["limit_u"] = T.limit_u(v)
        rec["cell_row"] = v["cell_row"]
        rec["terms"] = {t: sum(n["typ"] or 0.0 for n in ns) for t, ns in v["cost_terms"].items()}   # W per cost term
        rec["terms"]["loss.copper"] = sum(n["typ"] or 0.0 for n in v["board"].get("loss.copper") or [])
        rec["emission_u"] = max([rec["limit_u"].get(k, 0.0) for k in EMISSION] + [0.0])
        rec["other_excess"] = _limits_ok(rec["limit_u"], ref_u, OTHER, tol)
        rec["fidelity"] = "full"
    except Exception as e:  # noqa: BLE001
        rec["judge_error"] = f"{type(e).__name__}: {e}"[:300]
    rec["judge_s"] = round(time.time() - t0, 1)
    return rec


def _fit(pairs):
    """log(full) = a + b log(quote) by least squares over judged pairs; (a, b) or None with < 3 pairs."""
    import numpy as np
    pairs = [(q, f) for q, f in pairs if q and f and q > 0 and f > 0]
    if len(pairs) < 3:
        return None
    x = np.log([q for q, _ in pairs])
    y = np.log([f for _, f in pairs])
    b, a = np.polyfit(x, y, 1)
    return float(a), float(b)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("board")
    ap.add_argument("--cells", default="")
    ap.add_argument("--trials", type=int, default=60)
    ap.add_argument("--batch", type=int, default=4, help="trials judged by the full evaluator per round")
    ap.add_argument("--oversample", type=int, default=3, help="trials staged and quoted per judged trial")
    ap.add_argument("--sampler", default="tpe", choices=("tpe", "nsga2"))
    ap.add_argument("--human-from", default="", help="scoreboard JSONL with the human stage's views (yardstick only)")
    ap.add_argument("--tol", type=float, default=0.02, help="relative tolerance on limits against the yardstick")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--library", type=int, default=3, help="library templates judged first (PST10 reference); 0: none")
    ap.add_argument("--library-pool", type=int, default=16,
                    help="compatible templates quoted on this board, the best --library of them judged (compute bound)")
    ap.add_argument("--library-origins", default="human",
                    help="which library templates to retrieve: human, synthesized or human,synthesized "
                         "(haslam.stage.library origins; synthesized ones are LIB/synthesized/*.jsonl)")
    ap.add_argument("--library-seed", action="store_true",
                    help="templates become a layout choice of the search (knob 'layout'), their copper searched here")
    ap.add_argument("--physical-ranges", action="store_true",
                    help="copper knob ranges from this board's parts: SW width up to the longest SW pad side, ground "
                         "vias from 0 (a loop closed on the stage layer) to as many as fit in the stage region")
    ap.add_argument("--via-in-pad", default="", choices=("", "warn", "allow", "forbid"),
                    help="override the design's knobs.stage.via_in_pad (haslam.stage.options)")
    ap.add_argument("--facts", default="",
                    help="operating facts JSON (haslam.intent facts: cells.<id>.I_out_A, V_in_V, V_out_V, V_V, f_sw_Hz, "
                         "nets...) given to the evaluator, the cell quote and the pose targets alike (default: none, "
                         "the evaluator reads the board's own facts as before)")
    ap.add_argument("--set-value", action="append", default=[], metavar="REF=VALUE",
                    help="a part's value on the searched copy of the board (e.g. the inductor a ripple requirement "
                         "sizes, L1=2.2uH); the evaluator and the pose targets read part values from the board")
    a = ap.parse_args(argv)
    import optuna
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import cells as C
    from p2_stage import drc_counts, set_project, with_project
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    src = tmp / "board.kicad_pcb"
    pcbnew_io.resave(str(CORPUS / "boards" / a.board / "board.kicad_pcb"), str(src))
    facts = None
    if a.facts:
        from haslam.intent.facts import facts_of
        facts = facts_of(json.loads(Path(a.facts).read_text()))
    if a.set_value:
        set_values(src, dict(kv.split("=", 1) for kv in a.set_value))
    set_project(a.board)                      # forked workers inherit it: every written board gets the project rules
    with_project(src)
    ref_drc = drc_counts(src, tmp / "ref.drc.json")
    from haslam.stage.options import via_in_pad as _vip
    vip_mode = a.via_in_pad or _vip(CORPUS / "boards" / a.board / "board.kicad_pcb")
    b = load(src)
    cells = [s for s in build(b, facts=False).get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.cells:
        cells = [c for c in cells if c["id"] in set(a.cells.split(","))]
    human = {}
    if a.human_from and os.path.exists(a.human_from):
        for line in open(a.human_from):
            r = json.loads(line)
            if r.get("arm") == "human" and "error" not in r:
                human = r.get("cells") or {}
    for cell in cells:
        ref = human.get(cell["id"]) or {}
        ref_u = ref.get("limit_u") or {}
        tag = f"{a.board}.{cell['id'].replace(':', '_')}"
        log_path = out / f"{tag}.trials.jsonl"

        def constraints(t):
            return t.user_attrs.get("constraints", [1.0, 1.0])

        sampler = (optuna.samplers.NSGAIISampler(seed=a.seed, constraints_func=constraints) if a.sampler == "nsga2"
                   else optuna.samplers.TPESampler(seed=a.seed, constraints_func=constraints, multivariate=True))
        study = optuna.create_study(directions=["minimize", "minimize"], sampler=sampler)
        space = dict({**C.KNOBS, **COPPER_KNOBS})
        if a.physical_ranges:
            space.update(physical_ranges(b, cell))
        for d in range(8):                        # one start per inductor direction: the defaults are not a layout
            study.enqueue_trial(_enq(dict(C.DEFAULT, ind_dir=d, rect_dir=d, out_dir=d, margin=1.0, sw_scale=1.0, n_vias=12,
                                     bias=0.0, rule_no_gnd_under_ind=d % 2, rule_sw_band_mm=0.0 if d < 4 else 1.0,
                                     **({"layout": "knobs"} if a.library_seed else {})), a.physical_ranges))
        done, pairs = 0, []
        lib_recs = []
        with ProcessPoolExecutor(max_workers=a.batch) as pool:
            seeds = library_seeds(a.board, b, cell, k=max(a.library, a.library_pool),
                                  origins=[o for o in a.library_origins.split(",") if o]) if a.library else []
            layouts = {}
            if seeds:
                base = dict(C.DEFAULT, margin=1.0, sw_scale=1.0, n_vias=12, bias=0.0, rule_no_gnd_under_ind=0,
                            rule_sw_band_mm=0.0)
                jobs = []
                for i, (tid, poses, cp, _m) in enumerate(seeds):
                    kn = dict(base, **{kk: cp[kk] for kk in COPPER_KNOBS if cp.get(kk) is not None})
                    jobs.append((str(src), cell, dict(kn, _via_in_pad=vip_mode), str(tmp / f"lib{i}"), ref_drc, poses,
                                 str(tmp / "ref.drc.json"), facts))
                staged = list(pool.map(trial_stage, jobs))
                # the target decides: every template quoted on this board, the best `--library` judged
                quoted = sorted([i for i, r in enumerate(staged) if r.get("quote_W") is not None],
                                key=lambda i: staged[i]["quote_W"])
                pick = quoted[:a.library]
                judged = list(pool.map(trial_judge, [(staged[i], cell, ref_u, a.tol, facts) for i in pick]))
                for i, r in zip(pick, judged):
                    staged[i] = r
                for i, ((tid, poses, cp, m), rr) in enumerate(zip(seeds, staged)):
                    rr["library_template"] = tid
                    rr["library_match"] = m
                    rr["trial"] = "library" if i in pick else "library-quote"
                    if rr.get("cost_W") is not None and rr.get("board"):
                        keep = out / f"{tag}.lib-{len(lib_recs)}.kicad_pcb"
                        shutil.copy2(rr["board"], keep)
                        rr["board"] = str(keep)
                    if i in pick:
                        lib_recs.append(rr)
                    with open(log_path, "a") as fh:
                        fh.write(json.dumps(rr, default=str) + "\n")
                if a.library_seed:
                    for i in quoted:                       # DRC-clean templates, best quote first
                        tid, poses, cp, _m = seeds[i]
                        layouts[tid] = poses
                        study.enqueue_trial(_enq(dict(base, layout=tid, **{kk: _clamp(space, kk, cp[kk])
                                                                           for kk in COPPER_KNOBS
                                                                           if cp.get(kk) is not None}), a.physical_ranges))
            while done < a.trials:
                n_ask = min(a.batch * a.oversample, a.trials - done)
                trials, jobs = [], []
                for i in range(n_ask):
                    t = study.ask()
                    k = {}
                    for n, (lo, hi) in space.items():
                        k[n] = _suggest(t, n, lo, hi, a.physical_ranges)
                    if a.library_seed and layouts:
                        k["layout"] = t.suggest_categorical("layout", ["knobs"] + sorted(layouts))
                    trials.append(t)
                    jobs.append((str(src), cell, dict(k, _via_in_pad=vip_mode), str(tmp / f"w{done + i}"), ref_drc,
                                 layouts.get(k.get("layout")), str(tmp / "ref.drc.json"), facts))
                staged = list(pool.map(trial_stage, jobs))
                # the full evaluator for the `batch` best by quote (space mapping: the quote orders, the judge decides)
                order = sorted([i for i, r in enumerate(staged) if r.get("quote_W") is not None],
                               key=lambda i: staged[i]["quote_W"])
                pick = order[:a.batch]
                judged = list(pool.map(trial_judge, [(staged[i], cell, ref_u, a.tol, facts) for i in pick]))
                for i, r in zip(pick, judged):
                    staged[i] = r
                    if r.get("cost_W"):
                        pairs.append((r["quote_W"], r["cost_W"]))
                fit = _fit(pairs)
                for t, rec in zip(trials, staged):
                    full = rec.get("fidelity") == "full" and rec.get("cost_W") is not None
                    if full:
                        vals = [rec["cost_W"], rec["emission_u"]]
                        cons = [float(rec["drc_excess"]), float(rec.get("other_excess", 0.0))]
                    elif rec.get("quote_W") is not None:
                        est = math.exp(fit[0] + fit[1] * math.log(rec["quote_W"])) if fit else rec["quote_W"]
                        rec["fidelity"], rec["cost_est_W"] = "quote", est
                        vals = [est, 1e3]                    # emission unknown at quote fidelity: never preferred
                        cons = [0.0, 0.0]
                    else:
                        vals, cons = [1e3, 1e6], [float(rec.get("drc_excess", 1.0) or 1.0), 1.0]
                    t.set_user_attr("constraints", cons)
                    t.set_user_attr("fidelity", rec.get("fidelity", "none"))
                    study.tell(t, vals)
                    rec["trial"], rec["constraints"] = t.number, cons
                    if full and rec.get("board"):
                        keep = out / f"{tag}.t{t.number}.kicad_pcb"
                        shutil.copy2(rec["board"], keep)
                        rec["board"] = str(keep)
                    with open(log_path, "a") as fh:
                        fh.write(json.dumps(rec, default=str) + "\n")
                done += len(trials)
        pareto = [dict(trial=t.number, values=t.values, knobs=t.params) for t in study.best_trials
                  if all(c <= 0 for c in t.user_attrs.get("constraints", [1])) and t.user_attrs.get("fidelity") == "full"]
        libs = [r for r in lib_recs if r.get("cost_W") is not None and r.get("other_excess", 1) <= 0]
        lib_ref = min(libs, key=lambda r: r["cost_W"]) if libs else None
        for p_ in pareto:                          # PST10: does the search stage dominate the library stage?
            p_["dominates_library"] = None if lib_ref is None else bool(
                p_["values"][0] <= lib_ref["cost_W"] and p_["values"][1] <= lib_ref["emission_u"] * (1 + a.tol))
        from haslam.stage.library import context as _ctx
        json.dump(dict(board=a.board, cell=cell["id"], yardstick=dict(cost_W=ref.get("cost_W"), limit_u=ref_u),
                       target_context=_ctx(b, cell), options=dict(library_seed=a.library_seed,
                                                                  library_origins=a.library_origins,
                                                                  physical_ranges=a.physical_ranges,
                                                                  library_pool=a.library_pool),
                       facts=facts, set_values=a.set_value,
                       operating_point=C._operating_point(b, cell, facts) if facts else None,
                       library_reference=None if lib_ref is None else dict(
                           template=lib_ref.get("library_template"), cost_W=lib_ref["cost_W"],
                           emission_u=lib_ref["emission_u"], board=lib_ref.get("board")),
                       library_tried=[dict(template=r.get("library_template"), cost_W=r.get("cost_W"),
                                           drc_excess=r.get("drc_excess"), unplaced=r.get("unplaced"))
                                      for r in lib_recs],
                       pareto=pareto), open(out / f"{tag}.pareto.json", "w"), indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
