# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck saved feedback winners independently on both KiCad and a finer thermal grid."""

import argparse
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of
from haslam.stage import feedback, thermal
from haslam.stage.options import operating_facts
from stage_proof import verify
from stage_synth import source_circuit


def verify_change(root, candidate, work):
    case, group = map(int, candidate.parent.name.split("-"))
    data = json.loads(sorted(root.glob("*/stage.json"))[case - 1].read_text())
    src = Path(data["board"])
    after = json.loads(candidate.read_text())
    old = next(
        m for m in data["modules"] if m["cells"] == data["groups"][group]["cells"]
    )
    if old["cells"] != after["cells"] or after["source"]["board"] != str(src):
        raise ValueError("campaign mismatch")
    work.mkdir(exist_ok=True, parents=True)
    trial = work / "trial.json"
    trial.write_text(json.dumps(dict(data, modules=[after])))
    (proof,) = verify(trial, work)
    if proof["group"] != group or any(proof[k] for k in ("errors", "opens", "narrow")):
        raise ValueError("unverified interface")
    full = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    full.path = str(src)
    plan = thermal.package_plan(full, operating_facts(src))
    pitch = min(m["thermal"]["pitch_mm"] for m in [old, after]) / 2

    def solve(m):
        path = m["source"]["stage_board"]
        scene = thermal.Scene(
            load(path), fills_of(path), plan, m["escapes"], pitch=pitch, budget=90000
        )
        result = scene.solve()
        return dict(
            pitch_mm=scene.grid.pitch,
            **{
                k: result.get(k)
                for k in (
                    "state",
                    "junction_C",
                    "high_parts",
                    "peak_rise_K",
                    "total_W",
                    "energy_residual_W",
                )
            },
        )

    a, b = solve(old), solve(after)
    good = (
        a["pitch_mm"] == b["pitch_mm"]
        and a["state"] == b["state"] == "estimated"
        and not set(b["high_parts"]) - set(a["high_parts"])
        and all(
            (b[k] or 0.0) <= (a[k] or 0.0) + 1e-8
            for k in ("junction_C", "peak_rise_K", "total_W")
        )
    )
    result = {
        "proof": proof,
        "before": a,
        "after": b,
        "consistent": good,
        "decision": feedback.compare(old, after),
        "path": after["path_screen"]["state"],
    }
    (work / "check.json").write_text(json.dumps(result, allow_nan=False))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("work", type=Path)
    ap.add_argument("runs", type=Path, nargs="+")
    args = ap.parse_args()
    for run in args.runs:
        for candidate in sorted(run.glob("*/candidate.json")):
            outcome = json.loads(candidate.read_text())
            if any(
                r["rejection"] is None
                for r in outcome.get("feedback", {}).get("steps", [])
            ):
                result = verify_change(
                    args.root, candidate, args.work / candidate.parent.name
                )
                print(
                    candidate.parent.name,
                    result["consistent"],
                    result["decision"],
                    flush=True,
                )
