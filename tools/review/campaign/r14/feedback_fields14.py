# SPDX-License-Identifier: GPL-3.0-or-later
"""Check all pairings of two model draws under each feedback condition.

A circuit/start is the experimental unit. A crossing or a missing
alternative cannot become a reproducible improvement through averaging.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
import csv
from itertools import product
from pathlib import Path
from compare14 import SMALL,LARGE,SEEDS,contrasts,planned,validated,write

BASE=("base1","base2")
HINT=("hint1","hint2")
EXTRA=BASE+HINT
ALL=EXTRA+("capacity",)


def conclusion(results):
    if len(results)!=4:
        raise ValueError("need the entire two by two panel")
    options=set(results)
    if options=={"lower"} or options=={"higher"}:
        return results[0]
    if "lower" in options and "higher" in options:
        return "reversal"
    if "no pair" in options or "missing" in options or "mixed" in options:
        return "incomplete"
    if "lower" in options or "higher" in options:
        return "intermittent"
    if not options<={"same","overlap"}:
        raise ValueError("invalid outcome")
    return "unseparated"


def ledger(grade):
    with (grade/"feedback-gates.csv").open(newline="") as f:
        data=list(csv.DictReader(f))
    index=defaultdict(dict)
    for r in data:
        b,s,a=r["board"],int(r["seed"]),r["arm"]
        if (b not in SMALL|LARGE or s not in SEEDS or a in index[b,s] or
                r["group"]!="independent-feedback-"+b):
            raise ValueError("duplicate trial or wrong study")
        index[b,s][a]=r
    if len(index)!=16 or any(set(t)!=set(ALL) for t in index.values()):
        raise ValueError("unexpected opportunities")
    return index


def check(data,receipt,b,s):
    records={}
    for r in data["records"]:
        if r["arm"]=="human" or r["seed"]!=s:
            continue
        name=r["arm"]
        if (name not in receipt or name in records or r["board"]!=b or
                r["file_sha"]!=receipt[name]["sha256"] or
                r["strict"]!=(receipt[name]["strict"]=="True")):
            raise ValueError("feedback scenario or native decision changed")
        records[name]=r
    if set(records)!={k for k,r in receipt.items() if r["sha256"]}:
        raise ValueError("missing assessment")
    return {k:records.get(k) for k in ALL}


def rows(board,seed,records):
    for phase in ("revision","retained"):
        groups={a:(a,) if phase=="revision" else ("capacity",a) for a in EXTRA}
        raw=list(contrasts(records,groups,list(product(HINT,BASE)),
                           dict(board=board,seed=seed,phase=phase),sorted(planned(board)),True))
        separate=defaultdict(list)
        for r in raw:
            separate[r["axis"]].append(r["decision"])
            yield "pairs",r
        for axis,result in sorted(separate.items()):
            counts=Counter(result)
            yield "starts",dict(board=board,seed=seed,phase=phase,axis=axis,verdict=conclusion(result),
                lower=counts["lower"],higher=counts["higher"],same=counts["same"],
                overlap=counts["overlap"],missing=counts["missing"],no_pair=counts["no pair"],
                mixed=counts["mixed"])


def main(grade,out,partial):
    panels=ledger(grade)
    tables=defaultdict(list)
    for b in sorted({k[0] for k in panels}):
        report=grade/("independent-feedback-"+b)/"judgments.json"
        if partial and not report.is_file():
            continue
        d=validated(report)
        if any((b,r["seed"]) not in panels for r in d["records"] if r["arm"]!="human"):
            raise ValueError("unregistered study")
        for (board,seed),r in panels.items():
            if board!=b:
                continue
            for k,v in rows(b,seed,check(d,r,b,seed)):
                tables[k].append(v)
    if not partial and (len(tables["starts"])!=480 or len(tables["pairs"])!=1920):
        raise ValueError("incomplete opportunities")
    if tables:
        out.mkdir()
    for name,table in sorted(tables.items()):
        write(out/(name+".csv"),table)
        print(name,len(table),dict(Counter(v.get("verdict",v.get("decision")) for v in table)))


if __name__=="__main__":
    p=ArgumentParser()
    for k in ("grade","out"):
        p.add_argument(k,type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
