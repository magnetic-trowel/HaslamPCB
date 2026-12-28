# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline R8 sensitivity analysis for extra independent verification slots.

Run in the campaign directory. Only JSON is written to stdout. For example

    python reserve8.py portfolio > portfolio-reserve.json
    python reserve8.py ninehybrid --choices selections.json --measures assessed --partial

Keep the frozen measured front, original and unresolved branches at every
budget. Exclude failed, unmatched and incomplete editor records from extra
slots. If the original is blocked, do not add nominees. Order by the sum
of upper per-rail loss samples, then the larger simultaneous total, fine
total and branch name. Skip already represented saved layouts. Take the
first zero, one, two or all distinct nominees per start. No retry after
checker rejection, no change to the recommendation and no field feedback.

Use selection_audit8's complete same-start candidate set, matching rules
and sampled and fine fronts for every budget. Label counts require the
exact branch. Physical coverage requires a retained, independently eligible
copy of the refilled layout. Count distinct layouts within each start before
summing across starts. Also report globally distinct retained layouts.
Equal geometry does not certify native validity or equality of field solves.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import shapely as sh

from fixtures8 import read, sha
from haslam.review.dc import Snapshot
from haslam.review.summary import digest
from haslam.review.trade import interval


BUDGETS = {"0": 0, "1": 1, "2": 2, "all": None}


def layout(snapshot):
    """R8 copper-only edits on fixed assemblies. Ignore UUIDs and ordering.

    Match exact normalized unions of the reviewer's saved copper shapes
    per net and layer, plus board outline, via barrels, component poses
    and layer stack. No rounding or area threshold. The identity is scoped
    to this copper-edit experiment on fixed designs.
    """
    groups = defaultdict(list)
    for layer, items in snapshot._shapes.items():
        for net, shape, _ in items:
            groups[net, layer].append(shape)
    copper = []
    for (net, layer), parts in sorted(groups.items()):
        union = sh.union_all(sorted(parts, key=lambda g: g.wkb))
        copper.append((net, layer, union.normalize().simplify(0).normalize().wkb_hex))
    board = snapshot.board
    outline = sh.union_all(board.outline).normalize().wkb_hex
    poses = sorted((f.ref, f.x, f.y, f.rot, f.side) for f in board.footprints)
    vias = sorted((v.net, v.x, v.y, v.size, v.drill, v.layers, v.type) for v in board.vias)
    return digest([outline, board.stackup.to_dict(), poses, vias, copper])


def identify(path, expected, cache):
    if sha(path) != expected:
        raise ValueError(f"changed board {path}")
    if expected not in cache:
        snapshot = Snapshot(path)
        if snapshot.saved.board_sha256 != expected:
            raise ValueError(f"changed board during inspection {path}")
        cache[expected] = layout(snapshot)
    return cache[expected]


def order(name, record):
    samples = record["samples"]
    probe = samples["probe_W"]
    rails = [v for k, v in samples.items() if k.startswith("loss_W/")]
    if not rails or any(len(v) != 2 or any(not math.isfinite(x) or x < 0 for x in v)
                        for v in [probe, *rails]):
        raise ValueError(f"invalid two-mesh loss samples for {name}")
    return interval(record, "probe_W")[1], max(probe), probe[-1], name


def nominate(decision, records, boards):
    """Use only frozen policy, editor records and saved input identities."""
    attempts = {"start", *decision["attempts"]}
    base = {"start", *decision["retained"], *decision["unresolved"]}
    if (records.keys() != boards.keys() or not base <= records.keys()
            or set(decision["failed"]) != attempts - records.keys()
            or not records.keys() <= attempts):
        raise ValueError("editor evidence and frozen policy disagree")
    parent = records["start"]
    pool = records.keys() - base
    excluded = sorted(n for n in pool if parent["issues"] or "start" in decision["unresolved"]
                      or records[n]["issues"] or records[n]["missing"]
                      or records[n]["signature"] != parent["signature"])
    represented = {boards[n] for n in base}
    queue = []
    for name in sorted(pool - set(excluded), key=lambda n: order(n, records[n])):
        if boards[name] not in represented:
            queue.append(name)
            represented.add(boards[name])
    return dict(base=sorted(base), queue=queue, excluded=excluded, saved_layouts=boards)


def compare(plan, verified, fronts):
    """Score fixed prefixes. A failed nominee still spends its slot."""
    result = {}
    for budget, limit in BUDGETS.items():
        added = plan["queue"][:limit]
        kept = set(plan["base"]).union(added)
        qualified = kept & verified.keys()
        physical = {verified[n] for n in qualified}
        row = result[budget] = dict(
            nominees=added, slots_used=len(added), retained_labels=len(kept),
            unique_boards=len({plan["saved_layouts"][n] for n in kept}),
            eligible_labels=len(qualified), unique_eligible_boards=len(physical),
            ineligible_nominees=sorted(set(added) - qualified), fronts={})
        for axis, reference in fronts.items():
            labels = set(reference["front"])
            ids = {verified[n] for n in labels}
            row["fronts"][axis] = dict(
                labels=len(labels), retained_labels=len(labels & qualified),
                unique_boards=len(ids), retained_unique_boards=len(ids & physical),
                missed_layouts=sorted(n for n in labels if verified[n] not in physical))
    return result


def inspect(key, decision, measures, partial):
    records, boards, cache = {}, {}, {}
    arms = list(dict.fromkeys(("start", *decision["attempts"])))
    for name in arms:
        item = read(measures / key / (name + ".json"))
        if item["key"] != key or item["arm"] != name:
            raise ValueError("mismatched editor receipt")
        if "record" not in item:
            if not item.get("editor_issue"):
                raise ValueError("unexplained editor exclusion")
            continue
        records[name] = item["record"]
        folder = Path("starts") / key if name == "start" else Path("live") / key / name
        boards[name] = identify(folder / "board.kicad_pcb", records[name]["board_sha256"], cache)
    plan = nominate(decision, records, boards)

    # The queue is complete before any checker result is read.
    from selection_audit8 import check, load
    result = check(key, decision, measures, partial)
    if result is None:
        return None
    audit, _ = result
    verified = {}
    for n in arms:
        cold = load(key, n)
        if not cold["failure"]:
            path = Path("checks") / key / n / "board.kicad_pcb"
            verified[n] = identify(path, cold["raw"]["refilled_sha256"], cache)
    return dict(key=key, picked=decision["branch"], measured_front=decision["retained"],
                unresolved=decision["unresolved"], failed=decision["failed"],
                common_axes=audit["common_axes"], missing=audit["missing"],
                eligible_labels=len(verified), unique_eligible_boards=len(set(verified.values())),
                plan=plan, eligible_layouts=verified,
                budgets=compare(plan, verified, audit["fronts"]))


def summarize(groups):
    summary = {}
    for budget in BUDGETS:
        rows = [g["budgets"][budget] for g in groups]
        totals = summary[budget] = {k: sum(row[k] for row in rows) for k in (
            "slots_used", "retained_labels", "unique_boards", "eligible_labels",
            "unique_eligible_boards")}
        totals["ineligible_nominees"] = sum(len(row["ineligible_nominees"]) for row in rows)
        saved, checked = set(), set()
        for group, row in zip(groups, rows):
            plan = group["plan"]
            kept = set(plan["base"]).union(row["nominees"])
            saved.update(plan["saved_layouts"][n] for n in kept)
            checked.update(group["eligible_layouts"][n] for n in kept & group["eligible_layouts"].keys())
        totals.update(global_unique_boards=len(saved), global_unique_eligible_boards=len(checked),
                      fronts={})
        for axis in sorted({a for row in rows for a in row["fronts"]}):
            refs = [row["fronts"][axis] for row in rows if axis in row["fronts"]]
            sums = totals["fronts"][axis] = {k: sum(r[k] for r in refs) for k in (
                "labels", "retained_labels", "unique_boards", "retained_unique_boards")}
            sums["starts"] = len(refs)
            sums["starts_missing_layouts"] = sum(bool(r["missed_layouts"]) for r in refs)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy")
    parser.add_argument("--choices", type=Path, default=Path("policies.json"))
    parser.add_argument("--measures", type=Path, default=Path("reviewed"))
    parser.add_argument("--partial", action="store_true", help="list and skip incomplete starts")
    args = parser.parse_args()
    groups, pending, absent = [], [], []
    for key, policies in read(args.choices).items():
        if args.policy not in policies:
            absent.append(key)
            continue
        row = inspect(key, policies[args.policy], args.measures, args.partial)
        if row is None:
            pending.append(key)
        else:
            groups.append(row)
    if not groups and not pending:
        parser.error("policy missing from every start")
    print(json.dumps(dict(policy=args.policy, starts=len(groups), pending=pending, no_policy=absent,
                          eligible_labels=sum(g["eligible_labels"] for g in groups),
                          unique_eligible_boards=sum(g["unique_eligible_boards"] for g in groups),
                          budgets=summarize(groups), groups=groups), indent=1, allow_nan=False))


if __name__ == "__main__":
    main()
