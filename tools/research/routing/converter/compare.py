# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare complete four-conductor operating points by mode and mesh resolution."""

import argparse
import csv
from collections import defaultdict
from statistics import mean


def key(row):
    return tuple(row[k] for k in ("mode", "Vin", "Hz", "Vout", "split", "obstacle_mm", "net"))


def read(path):
    rows = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if row["model"] != "sheet" or key(row) in rows:
                raise ValueError(f"Duplicate or unresolved measurement {key(row)}")
            rows[key(row)] = row
    return rows


def compare(rows, fine):
    groups = defaultdict(lambda: defaultdict(dict))
    for (mode, *case, net), row in rows.items():
        groups[mode][tuple(case)][net] = row
    for mode, cases in groups.items():
        area, loss, full = [], [], []
        passed = 0
        for (vin, hz, vout, split, length), nets in cases.items():
            if set(nets) != {"VIN", "PGND", "VBUS", "GND"}:
                raise ValueError(f"Incomplete case {mode} {nets.keys()}")
            passed += all(r["fail"] == "-" for r in nets.values())
            area.append(sum(float(r["area_mm2"]) for r in nets.values()))
            loss.append(sum(float(r["loss_mW"]) for r in nets.values()))
            if (vin, hz, vout) == ("12", "0", "20"):
                full.append(loss[-1])
        print(
            f"{mode:12} {passed}/{len(cases)} pass, mean {mean(area):.2f} mm², {mean(loss):.2f} mW, "
            f"12 V DC to 20 V at 3 A {mean(full):.2f} mW"
        )
    if fine:
        if set(fine) != {k for k in rows if k[0] in ("cheapest", "efficiency")}:
            raise ValueError("Refinement needs both optimized modes and matching cases")
        changes = sum(rows[k]["fail"] != r["fail"] for k, r in fine.items())
        err = max(abs(float(rows[k]["R_mOhm"]) / float(r["R_mOhm"]) - 1) for k, r in fine.items())
        print(
            f"{len(fine)} refined rows, {changes} changed verdicts, maximum resistance difference {err:.3%}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix")
    parser.add_argument("--fine")
    args = parser.parse_args()
    compare(read(args.matrix), read(args.fine) if args.fine else None)
