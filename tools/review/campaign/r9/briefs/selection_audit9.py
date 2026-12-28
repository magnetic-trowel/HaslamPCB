# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently audit the evidence actually seen by each blind selector.

Reads frozen campaign artefacts. Reports counts only. Never edits a board,
queries a model, dispatches the native checker or reruns the review solver.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def check(match, label):
    if not match:
        raise ValueError(f"campaign differs at {label}")


def verified(path, expected):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == expected, "file digest")
    return raw


def warning_profile(drc):
    """Count types and multisets of finite locations, independent of UUIDs."""
    counts, places = Counter(), Counter()
    for item in drc["violations"]:
        if item["severity"] != "warning":
            continue
        key = item["type"]
        counts[key] += 1
        points = []
        if drc.get("coordinate_units") == "mm":
            for obj in item.get("items", []):
                xy = tuple(obj.get("pos", {}).get(axis) for axis in ("x", "y"))
                if all(type(x) in (int, float) and math.isfinite(x) for x in xy):
                    points.append(xy)
        if points:
            places[key, tuple(sorted(points))] += 1
    return counts, places


def warning_summary(base, current):
    counts, places = warning_profile(current)
    positive = places - warning_profile(base)[1]
    additions = defaultdict(list)
    for (kind, points), multiplicity in positive.items():
        additions[kind].extend([points] * multiplicity)
    changes = {kind: {"count": len(items), "example_mm": [list(p) for p in min(items)]}
               for kind, items in additions.items()}
    return dict(counts), changes


def warning_audit(base, path, shown, tally):
    if not path.is_file():
        check(not {"warnings", "warning_types", "new_warning_locations"} & shown.keys(),
              "native evidence without DRC")
        tally["no_native_report"] += 1
        return
    counts, changes = warning_summary(base, read(path))
    tally["native_reports"] += 1
    if "warnings" in shown:
        total = shown["warnings"]
        check(total == (sum(counts.values()) if type(total) is int else counts), "warning totals")
    for name, expected in (("warning_types", counts), ("new_warning_locations", changes)):
        if expected:
            tally[name + "_expected"] += 1
        if name in shown:
            check(shown[name] == expected, name)
            tally[name + "_shown"] += bool(expected)
        elif expected:
            tally[name + "_missing"] += 1


def retry_evidence(root, key, tally):
    base = read(root/"starts"/key/"drc.json")
    for attempt in range(2, 5):
        folder = root/f"attempt-{attempt}"
        raw = verified(folder/"queue"/(key+".1.in"), read(folder/"digests.json")[key])
        parts = [json.loads(x) for x in raw.splitlines() if x.startswith(b"{")]
        check(parts[0] == read(root/"starts"/key/"geometry.json"), "retry geometry")
        history = parts[1]
        check(len(history) == attempt - 1, "retry history length")
        tally["prompts"] += 1
        for old in range(1, attempt):
            part = root/"ordinary"/key if old == 1 else root/"retry"/key/str(old)
            row = history["candidate" if old == 1 else f"retry-{old}"]
            warning_audit(base, part/"drc.json", row, tally)


def evidence(root, row, geometry, shown, tally):
    key, arm = row["key"], row["arm"]
    baseline = root/"starts"/key
    base = read(baseline/"drc.json")
    check(geometry == read(baseline/"geometry.json"), "prompt geometry")
    check(shown["eligible"] == sorted(row["options"]), "available options")
    tally["prompts"] += 1
    tally["options"] += len(row["options"])
    check(shown["unchanged_warnings"] == sum(warning_profile(base)[0].values()), "baseline count")
    warning_audit(base, baseline/"drc.json", shown.get("unchanged_details", {}), tally)
    warning_audit(base, root/"ordinary"/key/"drc.json", shown["first_edit"], tally)
    if arm == "retry":
        for i in range(2, 5):
            warning_audit(base, root/"retry"/key/str(i)/"drc.json",
                          shown["other_attempts"][f"retry-{i}"], tally)
    if arm in ("ordinary", "retry"):
        check(not {"guidance", "measured", "review_instructions"} & shown.keys(), "unaided arm")
        return
    branch = root/row["tag"]
    folder = branch/key
    trials = folder/"trials"
    if read(folder/"receipt.json")["state"] != "decided":
        check(set(row["options"]) == {"input"}, "failed host fallback")
        tally["review_unavailable"] += 1
        return
    result = read(trials/"result.json")
    check(result["table"] == shown["measured"], "forwarded result table")
    check(read(folder/"host.out")["decision"] == shown["guidance"], "forwarded decision")
    advice = shown.get("review_instructions", "")
    skill = (branch/"SKILL.md").read_text(encoding="utf-8")
    start = skill.index("Compare refilled layouts with identical loads and checks.")
    stop = skill.index("Keep `withheld`", start)
    check(advice and skill[start:stop].strip() == advice, "verbatim skill")
    tally["guidance_table_and_skill"] += 1
    check(result["rows"].keys() == shown["trials"].keys(), "trial menu")
    for label, trial in result["rows"].items():
        if "native" in trial:
            warning_audit(base, trials/label/"drc.json", shown["trials"][label], tally)
    switch = shown["guidance"].get("switching", {})
    if "board_sha256" in switch:
        ident = switch["choice"]
        check(switch["board_sha256"] == row["options"][ident]["files"][".kicad_pcb"],
              "switching evidence board")
        tally["witness_board_verified"] += 1


def audit(root, selection):
    for name, pin in read(selection/"frozen.json").items():
        verified(selection/name, pin)
    jobs = read(selection/"private.json")
    choices = read(selection/"choices.json")
    chosen = {entry["job"]: entry for entry in choices}
    check(len(choices) == len(chosen) and jobs.keys() == chosen.keys(), "selection job list")
    totals = defaultdict(Counter)
    catalog = Counter()
    for job, row in jobs.items():
        raw = verified(selection/"queue"/(job+".1.in"), row["sha256"])
        geom, shown = map(json.loads, raw.splitlines()[-2:])
        answer = chosen[job]
        key, arm = row["key"], row["arm"]
        check((key, arm, row["sha256"]) == (answer["key"], answer["arm"], answer["prompt"]),
              "selector assignment")
        evidence(root, row, geom, shown, totals[arm])
        if arm == "retry":
            retry_evidence(root, key, totals["retry_history"])
        check(answer["choice"] in row["options"], "chosen option")
        for label, option in row["options"].items():
            path = (root/option["path"]).resolve()
            check(path.is_relative_to(root.resolve()), "outside campaign")
            for suffix, pin in option["files"].items():
                verified(path.with_suffix(suffix), pin)
            catalog[key, arm, label, str(path), label == answer["choice"]] += 1
    records = Counter((r["board"]+"-"+str(r["seed"]), r["arm"].split("-")[0],
                       r["id"], str(Path(r["file"]).resolve()), r["chosen"])
                      for r in read(selection/"audit.json"))
    check(records == catalog, "scoring catalog")
    return dict(totals)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("campaign", type=Path)
    p.add_argument("--select", default="select")
    args = p.parse_args()
    summary = audit(args.campaign.resolve(), args.campaign/args.select)
    print(json.dumps(summary, sort_keys=True, indent=2))
    return int(any(value for group in summary.values()
                   for metric, value in group.items() if metric.endswith("_missing")))


if __name__ == "__main__":
    raise SystemExit(main())
