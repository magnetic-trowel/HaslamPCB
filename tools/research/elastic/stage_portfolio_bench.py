# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired Elastic runs in separate source trees. Preserve failures and raw audits."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def summarize(rep):
    stages = rep.get("stages") or {}
    judge = rep.get("judge") or {}
    plane = rep.get("plane_audit") or {}
    final = stages.get("final") or {}
    limits = rep.get("operating_limits") or {}
    trials = stages.get("portfolio_trials") or []
    electrical = stages.get("electrical") or {}
    return dict(
        electrical=electrical.get("state"), electrical_choice=electrical.get("selected"),
        invalid=judge.get("invalid"), opens=judge.get("unconnected"),
        drc=sum(judge["counts"].values()) if "counts" in judge else None,
        placement=rep.get("placement_violations"),
        hazards=len(plane["hazards"]) if "hazards" in plane else None,
        plane_error=plane.get("error"), stage_error=stages.get("error") or stages.get("pick_error"),
        failed=stages.get("failed"), partial=stages.get("partial"),
        rejected=stages.get("rejected_interfaces"), portfolio=stages.get("portfolio"),
        extra=sum(len(t.get("added", [])) for t in trials),
        trial_errors=[t["error"] for t in trials if "error" in t],
        picked=[(r.get("stage"), r.get("chosen")) for r in stages.get("pick", [])],
        placed=[m["name"] for m in stages.get("placed", [])],
        audit=final.get("status"), limits=limits.get("state"),
        blockers=limits.get("host_blockers"), physics=(rep.get("physics") or {}).get("total"),
        synth_s=stages.get("synth_s"), pick_s=stages.get("pick_s"), cached=stages.get("cached"),
    )


def run(tree, mode, board, seed, directory, trials):
    directory.mkdir()
    env = dict(os.environ, HASLAM_STAGE_SRC=str(tree), HASLAM_STAGE_CACHE=str(directory / "cache"),
               PYTHONPATH=os.pathsep.join([str(tree / "haslam/src"), os.getenv("PYTHONPATH", "")]))
    for key in ("HASLAM_STAGE_WIDTHS", "HASLAM_PHYSICAL_PAD_BONDS", "HASLAM_STAGE_LAUNCH",
                "HASLAM_STAGE_ASSEMBLY", "HASLAM_STAGE_MARGIN"):
        env.pop(key, None)
    cmd = [sys.executable, "-m", "haslam.elastic", str(board), str(directory / "out.kicad_pcb"),
           "--report", str(directory / "report.json"), "--seed", str(seed), "--outline", "fixed",
           "--finish", "negotiate", "--stages", "auto", "--stage-trials", str(trials)]
    if mode == "legacy":
        cmd.append("--legacy-stages")
    start = time.monotonic()
    result = dict(mode=mode, seed=seed, tree=str(tree), cmd=cmd)
    try:
        result["head"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
        with (directory / "run.log").open("w") as log:
            result["exit"] = subprocess.run(cmd, cwd=tree, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        report = json.loads((directory / "report.json").read_text())
        result.update(summarize(report))
        result["output_sha256"] = hashlib.sha256((directory / "out.kicad_pcb").read_bytes()).hexdigest()
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["wall_s"] = round(time.monotonic() - start, 3)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline", type=Path, help="clean main checkout at add96b1")
    ap.add_argument("output", type=Path, help="new directory")
    ap.add_argument("boards", type=Path, nargs="+")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0])
    ap.add_argument("--trials", type=int, default=8)
    ap.add_argument("--ablate", action="store_true", help="also run candidate with legacy stage behavior")
    a = ap.parse_args()
    base, root, out = a.baseline.resolve(), Path(__file__).resolve().parents[3], a.output.resolve()
    if base == root or a.trials < 1 or len(set(a.seeds)) != len(a.seeds):
        ap.error("use distinct trees, positive trial count and distinct seeds")
    modes = [(base, "baseline"), (root, "portfolio")]
    if a.ablate:
        modes.append((root, "legacy"))
    out.mkdir(parents=True)
    failed = False
    with (out / "results.jsonl").open("x") as log:
        for i, board in enumerate(a.boards):
            for seed in a.seeds:
                for tree, mode in modes:
                    row = run(tree, mode, board.resolve(), seed, out / f"{i}-{seed}-{mode}", a.trials)
                    row.update(index=i, board=str(board.resolve()))
                    print(json.dumps(row), file=log, flush=True)
                    failed |= bool(row.get("exit") != 0 or row.get("error") or row.get("stage_error")
                                   or row.get("trial_errors") or (mode == "portfolio" and not row.get("portfolio")))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
