# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize independent process timings and nested spans. Inclusive rows overlap."""

import csv, json, sys, bisect
from collections import Counter
from pathlib import Path

root = (
    Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "runs"
)
dest = Path(sys.argv[2]) if len(sys.argv) > 2 else root.parent / "results"
dest.mkdir(exist_ok=True)


def read(p):
    return json.loads(p.read_text()) if p.exists() else {}


def save(name, rows):
    with (dest / (name + ".csv")).open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


steps = []
spans = []
scores = []
rails = []
sweeps = []
details = []
for timing in sorted(root.glob("*/*/timing.jsonl")):
    d = timing.parent
    label = dict(case=d.parent.name, revision=d.name)
    for raw in timing.read_text().splitlines():
        job = json.loads(raw)
        stage = job["stage"]
        row = dict(**label, stage=stage)
        steps.append(
            dict(
                **row,
                wall_s=round(job["wall"], 3),
                cpu_s=round(job["cpu"], 3),
                peak_MiB=round(job["peak"], 1),
                rc=job["rc"]
            )
        )
        trace = d / (stage + ".trace")
        rep = (
            read(d / (stage + ".json"))
            if stage
            not in (
                "drc",
                "final-drc",
                "status",
                "excite",
                "return",
                "tombstone",
                "final-width",
                "sweep",
            )
            else {}
        )
        if isinstance(rep, dict):
            for k in ["stage_s", "stages", "seconds", "wall_by_phase_s"]:
                vals = rep.get(k, {})
                if not isinstance(vals, dict):
                    continue
                for n, v in vals.items():
                    if isinstance(v, (float, int)) and not isinstance(v, bool):
                        details.append(
                            dict(**row, reported=k, phase=n, seconds=round(v, 3))
                        )
            for n, v in (
                (rep.get("budget") or {}).get("ledger", {}).items()
                if isinstance(rep.get("budget"), dict)
                else []
            ):
                if not isinstance(v, dict) or not n:
                    continue
                details.append(
                    dict(**row, reported="ledger", phase=n, seconds=v.get("wall"))
                )
        if not trace.exists():
            continue
        rss = [
            tuple(map(float, line.split()))
            for line in (d / (stage + ".rss")).read_text().splitlines()
        ]
        times = [t for t, m in rss]
        counts = Counter()
        for start, end, pid, name in sorted(
            [line.split() for line in trace.read_text().splitlines()],
            key=lambda x: float(x[0]),
        ):
            start, end = float(start), float(end)
            i, j = bisect.bisect_left(times, start), bisect.bisect_right(times, end)
            counts[name] += 1
            spans.append(
                dict(
                    **row,
                    phase=name,
                    call=counts[name],
                    start_s=round(start - job["start"], 4),
                    wall_s=round(end - start, 4),
                    tree_peak_MiB=max((m for t, m in rss[i:j]), default=""),
                    samples=j - i
                )
            )
    for prefix in ["", "final-"]:
        a = read(d / (prefix + "drc.json"))
        b = read(d / ("final-width.json" if prefix else "width.json"))
        if not b or not a:
            continue
        cnt = Counter(v["severity"] for v in a["violations"])
        lab = dict(**label, board="finished" if prefix else "routed")
        scores.append(
            dict(
                **lab,
                opens=len(a["unconnected_items"]),
                errors=cnt["error"],
                warnings=cnt["warning"],
                nets=len(b["nets"]),
                failed=len(b["fail"]),
                failed_nets=" ".join(b["fail"]),
                warned=" ".join(b["warn"])
            )
        )
        for n, v in sorted(b["nets"].items()):
            rails.append(
                dict(
                    **lab,
                    net=n,
                    model=v.get("resistance_model"),
                    amps=v["i_max"],
                    drop_mV=v.get("drop_mv"),
                    loss_mW=(
                        round(1000 * v["loss_w"], 5)
                        if v.get("loss_w") is not None
                        else ""
                    ),
                    rise_C=v.get("hot_rise_c"),
                    J_A_mm2=v.get("j_a_mm2"),
                    result=v["verdict"],
                    why=" ".join(v["physics_fail"])
                )
            )
    for x in read(d / "sweep.json"):
        values = list(x["nets"].values())
        sweeps.append(
            dict(
                **label,
                vin=x["vin"],
                hz=x["hz"],
                vout=x["vout"],
                loss_mW=round(1000 * sum(i["loss_w"] for i in values), 5),
                max_drop_mV=max(i["drop_mv"] for i in values),
                max_rise_C=max(i["hot_rise_c"] for i in values),
                fail=" ".join(n for n, v in x["nets"].items() if v["physics_fail"])
            )
        )
for name, rows in [
    ("stages", steps),
    ("spans", spans),
    ("internal", details),
    ("verification", scores),
    ("rails", rails),
    ("sweeps", sweeps),
]:
    if rows:
        save(name, rows)
for case in sorted({r["case"] for r in steps}):
    for rev in sorted({r["revision"] for r in steps if r["case"] == case}):
        a = [r for r in steps if r["case"] == case and r["revision"] == rev]
        print(
            case,
            rev,
            len(a),
            *[round(sum(r[k] for r in a), 2) for k in ("wall_s", "cpu_s")],
            max(r["peak_MiB"] for r in a),
            [r["stage"] for r in a if r["rc"]]
        )
checks = []
totals = []
matrix = []
for path in sorted(root.glob("*/*/status.json")):
    d = path.parent
    name = d.parent.name
    label = dict(case=name, revision=d.name)
    field = read(d / "excite.json")
    status = read(path)
    signals = read(d / "return.json").get("summary", {})
    hazards = field.get("hazard_summary", {})
    term = next((t for t in status["terms"] if t["obs"] == "loss.copper"), {})
    tomb = read(d / "tombstone.json")
    checks.append(
        dict(
            **label,
            complete=status["complete"],
            partial=field.get("partial"),
            opens=" ".join(field.get("dc_open_rails") or []),
            dc_observation=term.get("value"),
            block=hazards.get("block"),
            warn=hazards.get("warn"),
            return_judged=signals.get("judged_nets"),
            return_warnings=signals.get("warn"),
            return_score=signals.get("score"),
            tombstone_checked=tomb.get("checked"),
            tombstone_warn=len(tomb.get("warnings", []))
        )
    )
    own = [x for x in steps if x["case"] == name and x["revision"] == d.name]
    prep = [
        x
        for x in steps
        if x["case"] == name.split("-")[0] + "-prep" and x["revision"] == d.name
    ]
    main = [
        x
        for x in own
        if x["stage"] in ("elastic", "place", "route", "copper", "finish", "lastmile")
    ]
    for group, items in [
        ("prep", prep),
        ("layout", main),
        ("validation_and_post", [x for x in own if x not in main]),
        ("from_handoff", own),
        ("combined" if all(not x["rc"] for x in prep) else "includes_failed_prep", prep + own),
    ]:
        if items:
            totals.append(
                dict(
                    **label,
                    group=group,
                    wall_s=round(sum(x["wall_s"] for x in items), 3),
                    cpu_s=round(sum(x["cpu_s"] for x in items), 3),
                    peak_MiB=max(x["peak_MiB"] for x in items)
                )
            )
    for x in read(d / "sweep.json"):
        if x["vin"] == 12 and x["vout"] == 20 and x["hz"] in (0, 400):
            for net, row in x["nets"].items():
                matrix.append(
                    dict(
                        **label,
                        hz=x["hz"],
                        net=net,
                        loss_mW=round(row["loss_w"] * 1000, 5),
                        drop_mV=row["drop_mv"],
                        rise_C=row["hot_rise_c"]
                    )
                )
for key, vals in [("checks", checks), ("totals", totals), ("corner", matrix)]:
    if vals:
        save(key, vals)
solver = []
extra = []
for path in sorted(root.glob("*/*/excite.json")):
    d = path.parent
    for x in read(path)["solver_stats"]:
        solver.append(
            dict(
                case=d.parent.name,
                revision=d.name,
                **{
                    k: x.get(k)
                    for k in [
                        "band",
                        "f_Hz",
                        "rhs",
                        "iters_min",
                        "iters_med",
                        "iters_max",
                        "t_factor_s",
                        "t_total_s",
                    ]
                }
            )
        )
for path in sorted(root.glob("*/*/paths.json")):
    d = path.parent
    for n, v in sorted(read(path)["nets"].items()):
        extra.append(
            dict(
                case=d.parent.name,
                revision=d.name,
                net=n,
                model=v.get("resistance_model"),
                amps=v["i_max"],
                drop_mV=v.get("drop_mv"),
                loss_mW=(
                    round(1000 * v["loss_w"], 5) if v.get("loss_w") is not None else ""
                ),
                rise_C=v.get("hot_rise_c"),
                J_A_mm2=v.get("j_a_mm2"),
                result=v["verdict"],
                why=" ".join(v["physics_fail"]),
            )
        )
if solver:
    save("solver", solver)
if extra:
    save("paths", extra)

cells = []
for path in sorted(root.glob("*/*/excite.json")):
    for cell in read(path)["cells"]:
        window = cell.get("window") or {}
        cells.append(dict(case=path.parents[1].name, revision=path.parent.name,
                          source=cell.get("source"), state=cell["state"],
                          pitch=window.get("pitch"), box=window.get("box"),
                          grown=window.get("grown"), seconds=window.get("seconds"),
                          L_nH=cell.get("L_loop_nH"), R_mOhm=cell.get("R_loop_mohm")))
if cells:
    save("cells", cells)
