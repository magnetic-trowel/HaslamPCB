# SPDX-License-Identifier: GPL-3.0-or-later
"""Reprice matched Stage 08 paired fixture metrics after geometry checks."""
import argparse
import json
from pathlib import Path

from haslam.stage.neighbor import select


def read(root, seed, method):
    data = json.loads((root / f"{seed}-{method}" / "metrics.json").read_text())
    if (data["seed"], data["method"]) != (seed, method):
        raise ValueError("wrong candidate")
    if "failure" in data:
        return data["spacing"], None
    rows = {(r["pitch"], r["state"]): (r["rails"], r["K"]) for r in data["rows"]}
    if len(rows) != len(data["rows"]):
        raise ValueError("duplicate state")
    return data["spacing"], rows


def run(root, seed, methods, limit):
    spacing, before = read(root, seed, "equal")
    if before is None:
        raise ValueError("failed parent")
    candidates = {}
    for name in methods:
        size, rows = read(root, seed, name)
        if size != spacing:
            raise ValueError("unmatched spacing")
        candidates[name] = rows
    winner, records = select(before, candidates, path_limit_K=limit, board_limit_K=limit)
    return dict(seed=seed, winner=winner, records=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--seeds", nargs="+", type=int, required=True)
    parser.add_argument("--methods", nargs="+", default=["balance", "shape"])
    parser.add_argument("--limit", type=float, required=True)
    args = parser.parse_args()
    for seed in args.seeds:
        print(json.dumps(run(args.root, seed, args.methods, args.limit), allow_nan=False))
