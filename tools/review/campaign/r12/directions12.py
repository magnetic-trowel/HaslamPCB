# SPDX-License-Identifier: GPL-3.0-or-later
"""Public per-start evidence, without exposing private files or signal names.

Keep the whole denominator. Collapse several receivers only when their
direction is the same, and preserve missing and conflicting evidence.
Check the abbreviated rows against all original counts before writing.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
import csv
from pathlib import Path

from evidence12 import EXTRA,PROBES
from outcomes12 import read

METRICS=(*PROBES,"cut_cell_K")
COLS=("study","left","right","grid","circuit","seed","movable","primary","support",
      "area_sensitivity","via_left","via_right","plan_mm2_left","plan_mm2_right",
      "islands_left","islands_right",*METRICS)
SIGNS={"lower","higher","equal","overlap","unavailable","reversal"}


def fold(values):
    unique=set(values)
    if not unique:
        return ""
    if unique-SIGNS:
        raise ValueError("unknown direction")
    if "unavailable" in unique:
        return "unavailable"
    if len(unique)==1:
        return next(iter(unique))
    return "mixed"


def rows(study,pair,scope,ledger):
    left,right=pair.split("-")
    seen=set()
    primary,support,local=Counter(),Counter(),Counter()
    counts=defaultdict(Counter)
    for case in ledger["starts"]:
        label=case["board"]
        seed=case["seed"]
        if (label,seed) in seen or not label.isascii() or not label.isalnum() or type(seed)!=int:
            raise ValueError("unexpected or repeated input")
        seen.add((label,seed))
        second=case.get("secondary","unavailable")
        primary[case["complete"]]+=1
        support[case["evidence"]]+=1
        local[second]+=1
        signs=defaultdict(list)
        for key,sign in case["signs"].items():
            name=key if key in EXTRA else key.split("/")[0]
            if name not in METRICS:
                raise ValueError("unexpected axis")
            signs[name].append(sign)
            counts[name][sign]+=1
        facts=[entry for k in ("via","plan_area_mm2","floating_islands")
               for entry in case.get(k,["",""])]
        row=[study,left,right,scope,label,seed,case["movable"],case["complete"],
             case["evidence"],second,*facts,*(fold(signs[m]) for m in METRICS)]
        if len(row)!=len(COLS):
            raise ValueError("wrong columns")
        yield row
    if (len(seen)!=ledger["scheduled"] or primary!=ledger["main"] or support!=ledger["available"]
            or local!=ledger["sensitivity"] or counts!=ledger["directions"]):
        raise ValueError("row and summary mismatch")


def export(obj,dest):
    if obj["pending"]:
        raise ValueError("wait for adjudication")
    data=[]
    for pair,group in sorted(obj["pairs"].items()):
        for scope,info in sorted(group.items()):
            data.extend(rows(obj["study"],pair,scope,info))
    with dest.open("x",newline="",encoding="utf8") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(COLS)
        w.writerows(data)
    return len(data)


if __name__=="__main__":
    args=ArgumentParser(description=__doc__)
    args.add_argument("matched",type=Path)
    args.add_argument("output",type=Path)
    a=args.parse_args()
    print(export(read(a.matched),a.output),"comparisons including held or absent pairs")
