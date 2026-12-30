# SPDX-License-Identifier: GPL-3.0-or-later
"""Count strict blank-board outcomes only, across exactly two matched opportunities."""
import csv
from pathlib import Path

ARMS = {"Astra": ("raw","retry"), "R12": ("fit","hybrid"), "R13": ("capacity","capacity2")}


def load(path):
    with path.open(newline="",encoding="utf-8") as f:
        records = list(csv.DictReader(f))
    ids = {(r["board"],r["seed"],r["arm"]):r for r in records}
    if len(ids)!=len(records):
        raise ValueError("duplicate trial")
    return ids


def summarize(first, second):
    cases = sorted((board,seed) for board,seed,arm in first if arm=="human")
    if not cases or cases!=sorted((b,s) for b,s,a in second if a=="human"):
        raise ValueError("different samples")
    output = []
    for case in cases:
        if first[*case,"human"]["sha256"]!=second[*case,"human"]["sha256"]:
            raise ValueError("different human reference")
        for name,(one,two) in ARMS.items():
            a,b = first[*case,one],second[*case,two]
            for r in (a,b):
                if r["passed"] not in ("True","False"):
                    raise ValueError("missing gate")
                if r["passed"]=="True" and any((r["mechanical"]!="True",
                        r["refill_changed"]!="False",len(r["sha256"])!=64,
                        any(r[x]!="0" for x in ("saved_opens","saved_errors","refill_opens","refill_errors")))):
                    raise ValueError("inconsistent strict receipt")
            success = [r for r in (a,b) if r["passed"]=="True"]
            output.append(dict(board=case[0],seed=case[1],method=name,
                               first=int(a["passed"]=="True"),second=int(b["passed"]=="True"),
                               qualifying=int(bool(success)),artifacts=len({r["sha256"] for r in success})))
    return output


if __name__=="__main__":
    folder = Path(__file__).resolve().parent
    rows = summarize(load(folder/"grade-first.csv"),load(folder/"grade-second.csv"))
    for method in ARMS:
        selected = [r for r in rows if r["method"]==method]
        print(method, {k:sum(r[k] for r in selected) for k in ("first","second","qualifying")},
              [(r["board"],r["seed"]) for r in selected if r["qualifying"]])
