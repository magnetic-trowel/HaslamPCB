#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Anonymized result tables from a reconciled diagnostic campaign.

Optional --before points to the same cases before current-path upgrades.
An unmatched source cell is never priced as a zero-loss baseline.
"""

import argparse
import json
from pathlib import Path
from stage_thermal_report import write, report


def metrics(m):
    t = m.get("thermal") or {}
    return dict(
        quote_W=sum(q["quote_W"] for q in m["quotes"].values()),
        package_W=t.get("package_W"),
        copper_W=t.get("copper_W"),
        junction_C=t.get("junction_C"),
        peak_rise_K=t.get("peak_rise_K"),
        thermal_state=t.get("state"),
        load_scope=t.get("load_scope"),
    )


def tables(root, out, before):
    report(root, out)
    stages, paths, cooling, limits, loops, proof = [], [], [], [], [], []
    for i, p in enumerate(sorted(root.glob("*/stage.json")), 1):
        data = json.loads(p.read_text())
        prior = json.loads((before / p.parent.name / p.name).read_text()) if before else {}
        checks = json.loads((p.parent / "proof.json").read_text())
        proof.extend(dict(case=i, **r) for r in checks)
        old = {tuple(sorted(m["cells"])): m for m in prior.get("modules", [])}
        mods = {tuple(sorted(m["cells"])): m for m in data["modules"]}
        if len(checks) != len(mods) or any(c["errors"] or c["opens"] or c["narrow"] for c in checks):
            raise ValueError(f"geometry proof mismatch at {i}")
        plan = next((m["thermal"] for m in mods.values() if m["thermal"].get("cooling_budget")), {})
        cooling.append(
            dict(
                case=i,
                limited_feeds=len(plan.get("supply_limits", [])),
                reduced_loads=len(plan.get("shortfalls", [])),
                **(plan.get("cooling_budget") or dict(state="unavailable")),
            )
        )
        for k, feed in enumerate(plan.get("supply_limits", [])):
            limits.append(dict(case=i, feed=k, **{f: v for f, v in feed.items() if f != "rail"}))
        for g, spec in enumerate(data["groups"]):
            key = tuple(sorted(spec["cells"]))
            m = mods.get(key)
            row = dict(
                case=i,
                group=g,
                cells=len(key),
                required=spec["required"],
                geometry="missing",
                path_screen="missing",
            )
            stages.append(row)
            if not m:
                continue
            e = m["escapes"]
            state = m["path_screen"]["state"]
            row.update(
                geometry="refilled",
                path_screen=state,
                ports=len(e),
                unknown_nominal=sum(r["port"].get("current_A") is None for r in e),
                unknown_both=sum(
                    r["port"].get("current_A") is None and r["port"].get("design_current_A") is None for r in e
                ),
                design_paths=sum(bool(r["port"].get("design_current_A")) for r in e),
                **metrics(m),
            )
            prev = old.get(key)
            if prev:
                row.update(
                    changed=prev["source"]["stage_board"] != m["source"]["stage_board"],
                    **{"before_" + k: v for k, v in metrics(prev).items()},
                )
            for j, c in enumerate(spec["cells"]):
                q = m["quotes"][c]
                fields = ("L_nH", "R_mohm", "quote_W")
                record = dict(case=i, group=g, cell=j, topology=c.split(":")[1], **{k: q.get(k) for k in fields})
                if prev:
                    record.update({"before_" + k: prev["quotes"][c].get(k) for k in fields})
                loops.append(record)
                for kind in ("output", "phase"):
                    results = [r for r in m[kind + "_stress"]["results"] if r["cell"] == c]
                    for n, r in enumerate(results):
                        ex = next((x["port"] for x in e if x["net"] == r["net"]), {})
                        fields = (
                            "declared_A",
                            "load_A",
                            "port_width_mm",
                            "full_output_width_mm",
                            "meets_full_output",
                            "rise_K",
                            "rise_delta_K",
                            "loss_W",
                            "loss_delta_W",
                            "drop_mV",
                            "max_via_util",
                        )
                        verdict = r["state"]
                        if verdict == "nominal":
                            verdict = "overload" if r["over_limit"] else "estimated"
                        paths.append(
                            dict(
                                case=i,
                                group=g,
                                cell=j,
                                path=n,
                                kind=kind,
                                state=verdict,
                                layer=ex.get("layer"),
                                excitations=len(r.get("cases", [])),
                                **{k: r.get(k) for k in fields},
                            )
                        )
    for name, rows in (
        ("groups", stages),
        ("paths", paths),
        ("cooling", cooling),
        ("feed-limits", limits),
        ("loops", loops),
        ("verification", proof),
    ):
        write(out / (name + ".csv"), rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--before", type=Path)
    a = ap.parse_args()
    tables(a.root, a.out, a.before)
