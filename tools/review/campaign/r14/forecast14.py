# SPDX-License-Identifier: GPL-3.0-or-later
"""Do placement estimates predict what the router and field referee find?

This post hoc diagnostic reads sealed work. It neither reranks nor makes
new placements. Count missing gates, missing intervals and ties. The unit
is a pair inside a board and start, never an individual field sample.
"""
from argparse import ArgumentParser
from math import isfinite
from pathlib import Path

from compare14 import (SMALL, LARGE, SEEDS, check_circuit, definitions, paired,
                       direction, envelope, eligible, support, validated, required_models, planned, common_volumes)
from edits14 import write
from options14 import read, stamp
from registered14 import submitted

# For exploratory diagnostics. Use the directions in the original proposals.
MAP = {
    "opens": ("unescaped_pads", "unrouted_branches", "exit_conflict_mm", "unrouted_span_mm"),
    "dc_W": ("trace_tree_A2_squares", "distribution_squares", "loaded_exit_mm",
             "feed_moment_mm", "net_span_mm"),
    "loop_H": ("drive_fan_mm2", "drive_mm"),
    "loop_area_mm2": ("drive_fan_mm2",),
    "victim_F": ("victim_exposure_mm", "sensitive_span_mm"),
    "sense_V": ("victim_exposure_mm", "sensitive_span_mm"),
}
PAIRS = {"both": ("capacity2",), "independent": ("alternate", "autonomous", "both")}


def sign(x, y):
    if x is None or y is None:
        return "missing"
    if not isfinite(x) or not isfinite(y):
        raise ValueError("nonfinite observation")
    return "lower" if x < y else "higher" if x > y else "same"


def score(predicted, observed):
    if observed not in ("lower", "higher"):
        return observed
    if predicted in ("same", "missing"):
        return "flat" if predicted == "same" else "no prediction"
    return "agree" if observed == predicted else "reverse"


def read_plan(root, original, arm):
    ticket = root / "result.json"
    receipt = read(ticket) if ticket.is_file() else {}
    if not (root / "decision.json").is_file():
        return {}, receipt
    choice = read(root / "decision.json")
    if not choice.get("id"):
        return {}, receipt
    plan = read(root / "plan.json")
    chosen, = [c for c in plan["alternatives"] if c["id"] == choice["id"]]
    if chosen != choice:
        raise ValueError("changed choice")
    order = plan["exit_plan"]["route_order"]
    prior = None
    if arm in ("capacity2", "alternate"):
        prior = read(original / "decision.json")["id"]
    if choice["id"] != next(c for c in order if c != prior):
        raise ValueError("selected a different option")
    if arm == "alternate":
        first = read(original / "plan.json")
        if first["exit_plan"]["route_order"] != order or first["alternatives"] != plan["alternatives"]:
            raise ValueError("different drawing for alternate")
    return choice, receipt


def observe(a, b, ra, rb, *, fields=None):
    # a is the challenger, b the original. Opens can be nonzero.
    submitted_pair = a is not None and b is not None
    yield "opens", "opens", sign(ra.get("opens"), rb.get("opens")) if submitted_pair else "no pair"
    matched = eligible(a) and eligible(b)
    grids = [support(paired(r or {})) for r in (a, b)]
    for axis in MAP:
        if axis == "opens":
            continue
        section = "electric" if axis == "victim_F" else "axes"
        probes = {k for r in (a, b) for k in paired(r or {}).get(section, {})
                  if k.partition("/")[0] == axis}
        if fields:
            probes.update(k for g,k in fields if g==section and k.partition("/")[0]==axis)
        for key in sorted(probes or {axis}):
            vote = "missing" if matched else "no pair"
            if matched and grids[0] and grids[0] == grids[1]:
                left, right = (envelope([r], section, key) for r in (a, b))
                need=required_models(section,key)
                if need<=left.keys() and need<=right.keys() and common_volumes((a,b),section,key):
                    vote = direction(left, right)
                if a["artifact_sha"] == b["artifact_sha"] and vote != "missing":
                    if left != right:
                        raise ValueError("duplicate copper with different results")
                    vote = "same"
            yield axis, key, vote


def study(grade, board, phase):
    runner, lead = (grade.parent / k for k in ("runner", "lead"))
    groups, _ = definitions(phase)
    expected = {c for g in groups.values() for c in g} | {"human"}
    data = check_circuit(validated(grade / (phase+"-"+board) / "judgments.json"),
                         board, expected, runner, lead)
    for seed in SEEDS:
        case = f"{board}-{seed}"
        original = runner / "runs" / case / "capacity"
        b, rb = read_plan(original, original, "capacity")
        for arm in PAIRS[phase]:
            source = runner if phase == "both" else lead / "supp"
            path = source / "runs" / case / arm
            a, ra = read_plan(path, original, arm)
            for p, r in ((path, ra), (original, rb)):
                if submitted(p) and stamp(p / "board.kicad_pcb") != r["sha256"]:
                    raise ValueError("different board from receipt")
            new, old = data.get((seed, arm)), data.get((seed, "capacity"))
            for metric, key, observed in observe(new, old, ra, rb, fields=planned(board)):
                for estimator in MAP[metric]:
                    x, y = (c.get("estimates", {}).get(estimator) for c in (a, b))
                    predicted = sign(x, y)
                    yield dict(phase=phase, board=board, seed=seed, arm=arm,
                               original=b.get("kind"), challenger=a.get("kind"),
                               first_strict=eligible(old), next_strict=eligible(new),
                               estimator=estimator, original_estimate=y, estimate=x,
                               axis=key, predicted=predicted, observed=observed,
                               verdict=score(predicted, observed))


def main(grade, out, partial):
    rows = []
    for phase in PAIRS:
        for b in sorted(SMALL | LARGE):
            if partial and not (grade / (phase+"-"+b) / "judgments.json").is_file():
                continue
            rows.extend(study(grade, b, phase))
    write(out, rows)


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("grade", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--partial", action="store_true")
    main(**vars(p.parse_args()))
