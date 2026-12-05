# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tabulate haslam.elastic runs made with --metrics: one row per (arm, board), cells 'seed0/seed1/...'.

    python tools/research/elastic/ground_table.py RUNS_DIR [--sum]

RUNS_DIR/<arm>/<board>-s<seed>/report.json as written by `python -m haslam.elastic ... --metrics --report`.
--sum adds per-arm totals over all boards and seeds (counts summed, others averaged).
"""
import argparse
import glob
import json
import os
import re
from collections import defaultdict

COLS = [("sig", "sig_unc"), ("gnd", "gnd_unc"), ("starv", "starved"), ("clr", "clearance"), ("oth", "other"),
        ("vias", "vias"), ("trk", "track_mm"), ("cut", "cut_mm"), ("hops", "hops"), ("slot", "longest_slot_mm"),
        ("pcs", "plane_pieces"), ("hotX", "hot_cross"), ("cell", "max_cell_mm2"), ("Rmed", "r_source_med_mohm"),
        ("Rmax", "r_source_max_mohm"), ("spof", "spof_pads"), ("loopmax", "hot_loop_nH_max"),
        ("isl", "sheet_islands"), ("brk", "sheet_breaks"), ("t", "run_s")]
SUMMED = {"sig_unc", "gnd_unc", "starved", "clearance", "other"}


def load(runs):
    rows = defaultdict(dict)
    for f in sorted(glob.glob(os.path.join(runs, "*", "*-s*", "report.json"))):
        arm = f.split(os.sep)[-3]
        m = re.match(r"(.*)-s(\d+)$", f.split(os.sep)[-2])
        board, seed = m.group(1), int(m.group(2))
        rep = json.load(open(f))
        met = dict(rep.get("metrics") or {})
        met["run_s"] = rep.get("run_s") or rep.get("seconds")
        met["spec"] = (rep.get("ground") or {}).get("spec")
        rows[(arm, board)][seed] = met
    return rows


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.0f}" if abs(v) >= 100 else f"{v:.1f}" if abs(v) >= 1 else f"{v:.2f}"
    return str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("--sum", action="store_true")
    a = ap.parse_args()
    rows = load(a.runs)
    boards = sorted({b for _a, b in rows})
    for b in boards:
        print(f"\n### {b}\n")
        print("| arm | spec | " + " | ".join(c for c, _k in COLS) + " |")
        print("|---" * (len(COLS) + 2) + "|")
        for (arm, bb), seeds in sorted(rows.items()):
            if bb != b:
                continue
            spec = next((m.get("spec") for m in seeds.values() if m.get("spec")), "")
            cells = ["/".join(fmt(seeds[s].get(k)) for s in sorted(seeds)) for _c, k in COLS]
            print(f"| {arm} | {spec} | " + " | ".join(cells) + " |")
    if a.sum:
        print("\n### totals (counts summed, others mean)\n")
        print("| arm | runs | " + " | ".join(c for c, _k in COLS) + " |")
        print("|---" * (len(COLS) + 2) + "|")
        by = defaultdict(list)
        for (arm, _b), seeds in rows.items():
            by[arm] += list(seeds.values())
        for arm, ms in sorted(by.items()):
            cells = []
            for _c, k in COLS:
                vs = [m.get(k) for m in ms if isinstance(m.get(k), (int, float))]
                cells.append(fmt(sum(vs) if k in SUMMED else (sum(vs) / len(vs) if vs else None)) if vs else "-")
            print(f"| {arm} | {len(ms)} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
