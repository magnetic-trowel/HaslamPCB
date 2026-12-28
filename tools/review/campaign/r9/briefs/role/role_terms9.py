# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exploratory lexical audit of explicit information requests, after unblinding.

These are mention counts and not a success criterion. General mentions of a
waveform may imply more than is explicitly named. Use only the unknowns list.
"""
from pathlib import Path
import argparse
import re

from role_queue9 import read
from role_score9 import dump

TERMS={
    "frequency":r"\bfrequenc(?:y|ies)\b",
    "duty":r"\bduty\b",
    "current_step":r"\bcurrent\s+step(?:s)?\b",
    "voltage_swing":r"\bvoltage\s+swing(?:s)?\b",
    "edge_timing":r"\b(?:edge|transition)\s+(?:duration|timing|time|rate|speed)s?\b",
    "hard_edges":r"\bhard[- ]switching\b",
}


def matches(unknowns):
    note=" ".join(unknowns)
    return {k:bool(re.search(v,note,re.I)) for k,v in TERMS.items()}


def measure(folder):
    observed=read(folder/"summary.json")["observations"]
    blind=read(folder/"blind.private.json")
    counts={}
    evidence=[dict(schematic=x["board"],cohort=x["cohort"],arm=x["arm"],
                   terms=matches(blind[x["job"]]["answer"].get("unknowns",[]))) for x in observed]
    for cohort in ("matched","pilot","overall"):
        for arm in ("unaided","assisted"):
            subset=[x for x in observed if x["arm"]==arm and (cohort=="overall" or x["cohort"]==cohort)]
            entries=[matches(blind[x["job"]]["answer"].get("unknowns",[])) for x in subset]
            counts.setdefault(cohort,{})[arm]=dict(
                n=len(entries),terms={k:sum(x[k] for x in entries) for k in TERMS})
    return dict(status="exploratory lexical audit after unblinding",observations=counts,mentions=evidence)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("graded",type=Path)
    options=cli.parse_args()
    print(dump(measure(options.graded)))
