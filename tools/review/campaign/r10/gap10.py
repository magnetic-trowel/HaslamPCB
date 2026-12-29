# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnose development failures. Never feed these retrospective minima to an editor."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median

from experiment9 import read, save


def gaps(summary):
    rows = defaultdict(dict)
    for label in summary["candidates"]:
        group = label["arm"].split("-")[0]
        if group not in ("r9", "retry", "ordinary"):
            continue
        src = summary["boards"][label["code"]]
        if not src["admissible"]:
            continue
        if src["pcb_sha256"] != label["pcb_sha256"]:
            raise ValueError("mismatched PCB")
        name = f'{label["board"]}-{label["seed"]}'
        slots = rows[name].setdefault(group, dict(all={}))
        if label["id"] in slots["all"]:
            raise ValueError("duplicate choice")
        stats = src["conditional_layout_subtotal_W"]["terminal"]
        slots["all"][label["id"]] = stats
        if label["chosen"]:
            if "selected" in slots:
                raise ValueError("two choices")
            slots["selected"] = label["id"]
    results = {}
    for key, groups in sorted(rows.items()):
        if not all("selected" in groups.get(g, {}) for g in ("r9","retry")):
            continue
        savings = {}
        for g, d in groups.items():
            values = {n: x["median"] for n,x in d["all"].items()}
            d["lowest"] = min(values, key=values.get)
            if "selected" in d:
                d["selected_W"] = values[d["selected"]]
                d["gap"] = d["selected_W"] / min(values.values()) - 1
            savings[g] = d
        r, u = groups["r9"], groups["retry"]
        rmin, umin = (g["all"][g["lowest"]]["median"] for g in (r,u))
        results[key] = dict(groups=savings, ratio=r["selected_W"]/u["selected_W"],
                            min_ratio=rmin/umin, r9_min_vs_selected=rmin/u["selected_W"])
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cold", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    results = gaps(read(a.cold))
    save(a.out,results)
    for key,row in results.items():
        print(key, *(f'{row[k]:.3f}' for k in ("ratio", "min_ratio", "r9_min_vs_selected")),
              *(f'{g}={d["selected"]}->{d["lowest"]}' for g,d in row["groups"].items()
                if "selected" in d and d["selected"]!=d["lowest"]))
    for k in ("ratio","min_ratio","r9_min_vs_selected"):
        ratios = [row[k] for row in results.values()]
        print(k, len(ratios), sum(x<1 for x in ratios), median(ratios))
