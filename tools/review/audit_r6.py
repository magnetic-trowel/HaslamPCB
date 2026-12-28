# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the R6 diagnostic without KiCad or external packages. No board edits."""
import csv
import io
import json
import math
import sys
import zipfile
from collections import Counter


def sample(*values):
    xs = list(map(float, values))
    if not xs or not all(math.isfinite(x) and x >= 0 for x in xs):
        raise ValueError("Expected finite nonnegative observations")
    return min(xs), max(xs)


def dominates(x, y):
    pairs = list(zip(x, y, strict=True))
    return all(a[1] <= b[0] for a, b in pairs) and any(a[1] < b[0] for a, b in pairs)


def compare(a, b):
    if dominates(a, b):
        return "better"
    if dominates(b, a):
        return "worse"
    if (any(x[1] < y[0] for x, y in zip(a, b)) and
            any(y[1] < x[0] for x, y in zip(a, b))):
        return "trade"
    return "unresolved"


def screen(rank, selected):
    # Retrospective projection only. Axes must describe simultaneous test loads.
    losses = [i for i, a in enumerate(rank["axes"]) if a[0] == "results" and a[2] == "loss_W"]
    area, = [i for i, a in enumerate(rank["axes"]) if a == ["loops", "bypass", "drive_area_mm2"]]
    if not losses:
        raise ValueError("Missing probe losses")
    counts = Counter(unresolved=len(rank["unresolved"]))
    for group in rank["groups"].values():
        projected = {}
        for name, record in group.items():
            ranges = [sample(*r) for r in record["ranges"]]
            total = tuple(sum(ranges[i][j] for i in losses) for j in range(2))
            projected[name] = (total, ranges[area])
            counts["ranked"] += 1
            counts["retained"] += int(not record["dominated_by"])
        for name, point in projected.items():
            if not any(dominates(other, point) for other in projected.values()):
                counts["projected"] += 1
                counts["selected_retained"] += int(name == selected)
    return counts


def audit(archive):
    rows = list(csv.DictReader(io.StringIO(archive.read("results.csv").decode("utf-8-sig"))))
    index = {(r["board"], r["seed"], r["arm"]): r for r in rows}
    expected = {(board, seed, arm)
                for board in ("analog1", "usb1", "buck5", "buck6")
                for seed, arm in (("", "human"), ("83", "ordinary"), ("83", "review"),
                                  ("149", "ordinary"), ("149", "review"))}
    if len(index) != len(rows) or set(index) != expected:
        raise ValueError("Incomplete or duplicate R6 board manifest")
    summary = {name: Counter() for name in ("ordinary", "human", "live", "replay")}
    pairs = []
    for (board, seed, arm), row in sorted(index.items()):
        if arm != "review":
            continue
        ordinary = index[board, seed, "ordinary"]
        human = index[board, "", "human"]
        group = [row, ordinary, human]
        if any(r["opens"] != "0" or r["errors"] != "0" or r["facts_match"] != "True"
               or r["complete"] != "True" for r in group):
            raise ValueError("R6 diagnostic requires complete, matched, DRC-clean results")
        loop = bool(row["loop_nH"])
        if any(bool(r["loop_nH"]) != loop for r in group):
            raise ValueError("Inconsistent loop coverage")

        def axes(r):
            return (sample(r["full_uW"], r["coarse_uW"]),
                    sample(r["loop_nH"], r["coarse_nH"]) if loop else sample(r["area_mm2"]))

        pair = dict(board=board, seed=seed, second_axis="nH" if loop else "area_proxy",
                    mechanical_flags=[r["arm"] for r in group if r["mechanical"] != "True"])
        for name, other in (("ordinary", ordinary), ("human", human)):
            pair[name] = compare(axes(row), axes(other))
            summary[name][pair[name]] += 1
        pairs.append(pair)
        for label, filename in (("live", "rank"), ("replay", "rerank")):
            data = json.loads(archive.read(f"review/{board}-{seed}/{filename}.json"))
            summary[label].update(screen(data, row["choice"]))
    return dict(summary=summary, pairs=pairs,
                scope="Electrical diagnostic including flagged human references. Mesh spans are "
                      "samples only. Area is a single bypass proxy. No preference or release verdict.")


if __name__ == "__main__":
    with zipfile.ZipFile(sys.argv[1]) as source:
        print(json.dumps(audit(source), indent=2))
