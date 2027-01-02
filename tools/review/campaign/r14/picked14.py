# SPDX-License-Identifier: GPL-3.0-or-later
"""Check pre-identified choices against each eligible competitor drawing."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path

from compare14 import PRIMARY, HUMAN, LARGE, SMALL, status, eligible, validated, write
from options14 import SEEDS, read, stamp
import pick14
from saved_verdict14 import direct


def decision(matrix, chosen):
    # Require evidence on all the original choices, not just the picked one.
    if not matrix or any(not v for v in matrix.values()):
        return "no pair"
    if any("missing" in v for v in matrix.values()):
        return "missing"
    if not chosen:
        return "no selection"
    votes = matrix[chosen]
    if all(v == "lower" for v in votes):
        return "wins"
    if "higher" in votes:
        return "better rival"
    if "same" in votes:
        return "shared"
    return "unresolved"


def match(x, y, section, axis):
    result = direct(x, y, section, axis)
    if x["file_sha"] == y["file_sha"]:
        if x["artifact_sha"] != y["artifact_sha"] or result not in ("overlap", "missing"):
            raise ValueError("conflicting geometry alias")
        if result == "overlap":
            return "same"
    return result


def check(slot, state):
    method, main, chosen = slot["method"], slot["first_available"], slot["picked"]
    own = {k: state[k] for k in PRIMARY[method] if eligible(state.get(k))}
    files = {k: v["file_sha"] for k, v in own.items()}
    if ([files.get(key, "") for key in PRIMARY[method]] != [slot["initial"], slot["revision"]]
            or next(iter(files), "") != main or (chosen and chosen not in files)
            or files.get(chosen, "") != slot["pcb"]):
        raise ValueError("different options after independent verification")
    for opponent, names in {**PRIMARY, "human": (HUMAN,), "as_saved": (HUMAN,)}.items():
        if method == opponent:
            continue
        rival = {k: state[k] for k in names if status(state.get(k), opponent == "as_saved")}
        matrix = {k: [match(x, y, slot["section"], slot["axis"]) for y in rival.values()]
                  for k, x in own.items()}
        first = decision(matrix, main)
        result = decision(matrix, chosen)
        wins = [k for k in own if decision(matrix, k) == "wins"]
        yield dict(board=slot["board"], seed=slot["seed"], method=method, opponent=opponent,
                   axis=slot["axis"], action=slot["action"], label=chosen, pcb=slot["pcb"],
                   first_available=main, strict_alternatives=len(set(files.values())),
                   rivals=len({v["file_sha"] for v in rival.values()}),
                   winners=" ".join(wins), first_result=first, identified=result)


def load_actions(actions, partial):
    token = read(actions / "binding.json")
    if (token["partial"] != partial or token["program"] != pick14.PROGRAM
            or token["objectives"] != stamp(pick14.SOURCES)
            or token["plan"] != stamp(Path(pick14.__file__))
            or token["actions"] != stamp(actions / "actions.csv")):
        raise ValueError("changed pre-scoring decisions")
    with (actions / "actions.csv").open(encoding="utf8", newline="") as f:
        slots = list(csv.DictReader(f))
    expected = {(b, s, m, sect, axis) for b in SMALL | LARGE for s in SEEDS
                for m in PRIMARY for sect, axis in pick14.objectives(b).values()}
    seen = {(r["board"], int(r["seed"]), r["method"], r["section"], r["axis"]) for r in slots}
    if len(slots) != len(seen) or seen - expected or (not partial and seen != expected):
        raise ValueError("decision not enrolled, missing or repeated")
    return slots


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["method"], r["opponent"], r["axis"].partition("/")[0]].append(r)
    for (method, opponent, quantity), cases in sorted(groups.items()):
        n = Counter(r["identified"] for r in cases)
        wins = [r for r in cases if r["identified"] == "wins"]
        yield dict(method=method, opponent=opponent, quantity=quantity, starts=len(cases),
                   available=sum(bool(r["winners"]) for r in cases), identified=len(wins),
                   single=sum(r["strict_alternatives"] == 1 for r in wins),
                   readout=sum(r["strict_alternatives"] > 1 for r in wins),
                   earliest=sum(r["first_result"] == "wins" for r in cases),
                   new=sum(r["first_result"] != "wins" for r in wins),
                   forgone=sum(r["first_result"] == "wins" and r["identified"] != "wins" for r in cases),
                   better_rival=n["better rival"], shared=n["shared"], unresolved=n["unresolved"],
                   abstained=n["no selection"], missing=n["missing"], no_pair=n["no pair"])


def grade_picks(grade, actions, out, partial):
    choices = load_actions(actions, partial)
    rows = []
    for b in sorted(SMALL | LARGE):
        report = validated(grade / ("both-" + b) / "judgments.json")
        for s in SEEDS:
            selected = [r for r in report["records"] if r["seed"] == s]
            state = {r["arm"]: r for r in selected}
            if len(state) != len(selected):
                raise ValueError("duplicated grading label")
            for item in choices:
                if item["board"] == b and int(item["seed"]) == s:
                    rows.extend(check(item, state))
    counts = list(summarize(rows))
    if not partial and (len(rows) != 72 * 12 * 4 or len(counts) != 3 * 12 * 4
                        or any(r["starts"] != 24 for r in counts)):
        raise ValueError("incomplete scoring")
    out.mkdir()
    write(out / "paired.csv", rows)
    write(out / "summary.csv", counts)
    print(len(rows), "competitor comparisons", len(counts), "summaries")
    print("quantity, available, single, readout, earlier, new, forgone, abstained, missing")
    for r in counts:
        if r["method"] == "R14" and r["opponent"] == "Astra":
            print(*(r[k] for k in ("quantity", "available", "single", "readout", "earliest",
                                   "new", "forgone", "abstained", "missing")))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for name in ("grade", "actions", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("--partial", action="store_true")
    grade_picks(**vars(p.parse_args()))
