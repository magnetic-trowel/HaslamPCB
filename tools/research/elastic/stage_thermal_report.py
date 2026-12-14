# SPDX-License-Identifier: GPL-3.0-or-later
"""Anonymized thermal campaign, including every group, unsupported load and failed solve."""

from pathlib import Path
import json
import argparse
import csv
from stage_compare import failure


def write(dest, rows):
    with dest.open("w", newline="") as f:
        fields = dict.fromkeys(k for row in rows for k in row)
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def report(src, dest):
    dest.mkdir(parents=True, exist_ok=True)
    groups, profile, offers = [], [], []
    for i, p in enumerate(sorted(src.glob("*/stage.json")), 1):
        d = json.loads(p.read_text())
        profile.append(dict(case=i, **d["thermal_profile"]))
        for j, g in enumerate(d["groups"]):
            m = next((m for m in d["modules"] if m["cells"] == g["cells"]), None)
            row = dict(case=i, group=j, cells=len(g["cells"]), required=g["required"], state="no_export")
            groups.append(row)
            if not m:
                row.update(failure=failure(g.get("error", "")))
                continue
            t = m["thermal"]
            row.update(
                ports=len(m["escapes"]),
                unknown=sum(e["port"].get("current_A") is None for e in m["escapes"]),
                alternatives=len(t["requests"]),
                missing_parts=len(t.get("unresolved_packages", [])),
                unresolved_rails=len(t.get("unresolved_rails", [])),
                load_scope=t.get("load_scope", "board_plan"),
            )
            for k in (
                "state",
                "solved_rails",
                "pitch_mm",
                "ambient_C",
                "h_W_m2K",
                "package_W",
                "copper_W",
                "remote_package_W",
                "peak_rise_K",
                "junction_C",
                "outside_class_limits",
                "excess_K",
                "mesh_delta_K",
                "energy_residual_W",
            ):
                row[k] = t.get(k)
            for rank, r in enumerate(t["requests"]):
                offers.append(
                    dict(case=i, group=j, rank=rank, **{k: v for k, v in r.items() if k not in ("geometry", "net")})
                )
    write(dest / "thermal.csv", groups)
    write(dest / "requests.csv", offers)
    write(dest / "profile.csv", profile)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    report(a.root, a.dest)
