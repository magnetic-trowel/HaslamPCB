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
COPPER_KNOBS = {"margin": (0.5, 2.0), "sw_scale": (1.0, 2.5), "n_vias": (2, 16), "bias": (-1.0, 1.0)}
EMISSION = ("cable_cm", "supply")
OTHER = ("overshoot", "pickup", "temp.junction")


def _limits_ok(u, ref, keys, tol):
    return max([0.0] + [u.get(k, 0.0) - max(1.0, ref.get(k, 0.0)) * (1 + tol) for k in keys if k in u])


def trial_eval(args):
    """One trial in a worker process: returns a JSON-able record."""
    (src, cell, knobs, work, ref_drc, ref_u, tol) = args
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.excite.evaluate import evaluate
    from haslam.stage import cells as C
    from haslam.stage import terms as T
    from haslam.stage.copper import _net_pads, region_of, stage_info, synthesize
    from p2_stage import drc_counts
    rec = dict(cell=cell["id"], knobs=knobs)
    t0 = time.time()
    try:
        b = load(src)
        info = stage_info(b, cell)
        mk = {k: knobs[k] for k in C.KNOBS}
        poses, notes = C.poses(b, cell, info, mk)
        rec["unplaced"] = notes["unplaced"]
        work = Path(work)
        work.mkdir(parents=True, exist_ok=True)
        pb = work / "poses.kicad_pcb"
        pcbnew_io.write_poses(src, str(pb), poses)
        bp = load(pb)
        infop = stage_info(bp, cell)
        sw_pads = _net_pads(bp, infop, infop["sw"], region_of(bp, infop, 2.0))
        sw0 = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads] or [1.0])
        dst = work / "cand.kicad_pcb"
        w = {infop["gnd"]: knobs["bias"], infop["vin"]: -knobs["bias"]} if knobs["bias"] else {}
        rec["synth"] = synthesize(pb, dst, cell, margin=knobs["margin"], sw_width=sw0 * knobs["sw_scale"],
                                  n_vias=int(knobs["n_vias"]), weights=w, board=bp)
        d = drc_counts(dst, work / "cand.drc.json")
        new_err = {t: v - ref_drc["errors"].get(t, 0) for t, v in d["errors"].items() if v > ref_drc["errors"].get(t, 0)}
        rec["drc"] = dict(unconnected=d["unconnected"], new_errors=new_err)
        rec["drc_excess"] = max(0, d["unconnected"] - ref_drc["unconnected"]) + sum(new_err.values())
        if rec["drc_excess"] == 0:
            ev = evaluate(str(dst), drc=str(work / "cand.drc.json"), log=lambda *a: None)
            v = T.full_view(ev, cell["id"])
            rec["cost_W"] = T.cost_W(v)
            rec["limit_u"] = T.limit_u(v)
            rec["cell_row"] = v["cell_row"]
            rec["emission_u"] = max([rec["limit_u"].get(k, 0.0) for k in EMISSION] + [0.0])
            rec["other_excess"] = _limits_ok(rec["limit_u"], ref_u, OTHER, tol)
            rec["board"] = str(dst)
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"[:300]
        rec["tb"] = traceback.format_exc()[-800:]
    rec["s"] = round(time.time() - t0, 1)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("board")
    ap.add_argument("--cells", default="")
    ap.add_argument("--trials", type=int, default=60)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--sampler", default="tpe", choices=("tpe", "nsga2"))
    ap.add_argument("--human-from", default="", help="scoreboard JSONL with the human stage's views (yardstick only)")
    ap.add_argument("--tol", type=float, default=0.02, help="relative tolerance on limits against the yardstick")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    import optuna
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import cells as C
    from p2_stage import drc_counts
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    src = tmp / "board.kicad_pcb"
    pcbnew_io.resave(str(CORPUS / "boards" / a.board / "board.kicad_pcb"), str(src))
    ref_drc = drc_counts(src, tmp / "ref.drc.json")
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
        study.enqueue_trial(dict(C.DEFAULT, margin=1.0, sw_scale=1.0, n_vias=8, bias=0.0))
        done = 0
        with ProcessPoolExecutor(max_workers=a.batch) as pool:
            while done < a.trials:
                trials, jobs = [], []
                for i in range(min(a.batch, a.trials - done)):
                    t = study.ask()
                    k = {}
                    for n, (lo, hi) in {**C.KNOBS, **COPPER_KNOBS}.items():
                        k[n] = t.suggest_int(n, lo, hi) if isinstance(lo, int) and isinstance(hi, int) \
                            else t.suggest_float(n, float(lo), float(hi))
                    trials.append(t)
                    jobs.append((str(src), cell, k, str(tmp / f"w{done + i}"), ref_drc, ref_u, a.tol))
                for t, rec in zip(trials, pool.map(trial_eval, jobs)):
                    feasible = "cost_W" in rec and rec["cost_W"] is not None
                    cons = [float(rec.get("drc_excess", 1.0) if "drc_excess" in rec else 1.0),
                            float(rec.get("other_excess", 0.0)) if feasible else 1.0]
                    t.set_user_attr("constraints", cons)
                    vals = [rec["cost_W"], rec["emission_u"]] if feasible else [1e3, 1e6]
                    study.tell(t, vals)
                    rec["trial"] = t.number
                    rec["constraints"] = cons
                    if feasible and rec.get("board"):
                        keep = out / f"{tag}.t{t.number}.kicad_pcb"
                        shutil.copy2(rec["board"], keep)
                        rec["board"] = str(keep)
                    with open(log_path, "a") as fh:
                        fh.write(json.dumps(rec, default=str) + "\n")
                done += len(trials)
        pareto = [dict(trial=t.number, values=t.values, knobs=t.params) for t in study.best_trials
                  if all(c <= 0 for c in t.user_attrs.get("constraints", [1]))]
        json.dump(dict(board=a.board, cell=cell["id"], yardstick=dict(cost_W=ref.get("cost_W"), limit_u=ref_u),
                       pareto=pareto), open(out / f"{tag}.pareto.json", "w"), indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
