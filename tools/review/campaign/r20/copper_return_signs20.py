# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the original portable sign holds on the two Indicators fits.

This is a post-freeze diagnostic, independent of the grading process. A local
observer records charge vectors and mesh choices without modifying their
return values. No edited boards are staged or substituted.
"""

from argparse import ArgumentParser
from math import isclose
from pathlib import Path
from unittest.mock import patch

from copper_results20 import HERE, SEEDS, TREATMENT, check, digest, ledger, read, stamp, verify_plan, write


def trace(root, seed, refusal):
    from haslam_review.review import charge, copper_guarded
    from haslam_review.review.dc import Snapshot

    folder = root / "copper/jobs" / f"indicators-{seed}" / "fit"
    batch = read(folder / "batch/batch.json")
    report = read(folder / "batch/report.json")
    probe, = read(HERE / "sources20.json")["indicators"]["sources"]
    receiver, = probe["victims"]
    reference, = probe["reference"]
    parent = folder / "board.kicad_pcb"
    inputs = report["assist"]
    check(report["board_sha256"] == batch["parent_sha256"] == stamp(parent) == refusal["parent_sha256"]
          and report["solver_version"] == "0.18.0" and batch["report_sha256"] == digest(report)
          and inputs["charge_request"] == read(folder / "charge.json") == dict(sources=[probe])
          and refusal["status"] == "no trial" and refusal["guard_hold"] ==
          "Unresolved projected charge on " + receiver, "different frozen refusal")
    measurements, support = [], []
    original_solve, original_columns = charge.electric._maxwell, charge.columns

    def observe(panels, *args, **kwargs):
        result = original_solve(panels, *args, **kwargs)
        _, q, residual, _ = result
        code = panels[:, 4]
        check(set(code) == {-2, -1, 0, 1} and q.shape == (len(code), 2), "unexpected electrodes")
        measurements.append(dict(
            panels=len(panels), direct_pF=float(-q[code == -1, 0].sum()),
            reciprocal_pF=float(-q[code == 1, 1].sum()), reference_pF=float(-q[code == -2, 0].sum()),
            other_pF=float(-q[code == 0, 0].sum()), world_pF=float(q[:, 0].sum()), residual_V=float(residual)))
        return result

    def capture(copies, request, shift):
        check(request == probe and not shift and not support, "different probe or support")
        result = original_columns(copies, request, shift)
        support.extend(result[2])
        return result

    with patch.object(charge.electric, "_maxwell", observe), patch.object(charge, "columns", capture):
        try:
            copper_guarded.propose(Snapshot(parent), report, read(folder / "loads.json"), inputs["policy"],
                                   batch["pitch_mm"], inputs["variants"], [probe], None)
        except ValueError as exc:
            check(str(exc) == refusal["guard_hold"], "different refusal")
        else:
            raise ValueError("the expected sign refusal was lost")
    check(len(support) == 2 and len(measurements) == sum(len(block[2]) for block in support),
          "unexpected comparison size")
    probe_rows = iter(measurements)
    for level, (pitch, _, columns) in zip(("coarse", "fine"), support, strict=True):
        for i, column in enumerate(columns):
            row = next(probe_rows)
            check(row["panels"] == column["panels"] and row["residual_V"] == column["residual_V"]
                  and isclose(row["direct_pF"], row["reciprocal_pF"], abs_tol=1e-10),
                  "unexpected order or inconsistent reciprocity")
            yield dict(board="indicators", seed=seed, parent="fit", saved=stamp(parent),
                       report=batch["report_sha256"], wheel=TREATMENT, source=probe["net"],
                       receiver=receiver, reference=reference, level=level, pitch_mm=pitch, copy_index=i,
                       **row, held_outputs=" | ".join(column["invalid_sign"]))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    options = parser.parse_args()
    root = options.root.resolve()
    verify_plan(root)
    assignments, _, _ = ledger(root, "indicators")
    rows = [v for s in SEEDS for v in trace(root, s, assignments[s, "fitguarded"])]
    check(not options.out.exists(), "choose a new destination")
    write(options.out, rows)


if __name__ == "__main__":
    main()
