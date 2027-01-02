# SPDX-License-Identifier: GPL-3.0-or-later
"""Cost and opportunity cost of stopping at the first locally clean route.

Retrospective replay, never a reclassification of the enrolled trial.
The policy observes the pilot only. First drawings and deterministic
routing are charged even when the same computation was reused elsewhere.
Frontier counts require a complete common comparison. Failure to produce
a second drawing is different from evidence that it would be dominated.
"""
from argparse import ArgumentParser
import csv
from math import isfinite
from pathlib import Path
from statistics import median

from compare14 import PRIMARY, SMALL, LARGE, SEEDS
from edits14 import write

MODES=("first","native","screen","both")
ARMS={arm for pair in PRIMARY.values() for arm in pair}


def rows(p):
    with p.open(newline="") as stream:
        return list(csv.DictReader(stream))


def key(row):
    return f'{row["board"]}-{row["seed"]}',row["arm"]


def indexed(seq, fn):
    store={}
    for r in seq:
        k=fn(r)
        if k in store:
            raise ValueError("duplicate row")
        store[k]=r
    return store


def flag(x):
    if x not in ("True","False"):
        raise ValueError("expected boolean")
    return x=="True"


def choose(mode, first):
    """No independent measurements, marks or outcomes are visible here."""
    if mode=="first":
        return 1
    if mode=="both":
        return 2
    if mode not in {"native","screen"}:
        raise ValueError("unknown policy")
    clean=flag(first["submitted"]) and first["status"] in (
        ("measured","unresolved") if mode=="native" else ("measured",))
    return 1 if clean else 2


def audit(members, pair):
    """Count only extra, strictly valid geometry on matched primary support."""
    valid=[t for t in members.values() if flag(t["strict"])]
    stable=len({x["support_mm"] for x in valid})==1
    adequate=stable and all((x["front"] in ("survives","dominated") or
                             (a=="human" and x["front"]=="reference")) and
                            flag(x["primary_complete"]) and
                            len(set(x["support_mm"].split()))>=2
                            for a,x in members.items() if flag(x["strict"]))
    first,second=(members[a] for a in pair)
    new=(flag(second["strict"]) and (not flag(first["strict"]) or
                                   second["artifact_sha"]!=first["artifact_sha"]))
    unique=new and not any(flag(x["strict"]) and x["artifact_sha"]==second["artifact_sha"]
                           for a,x in members.items() if a!=pair[1])
    if not new:
        return "no new layout",False
    if not adequate:
        return "hold",unique
    return second["front"],unique


def simulate(ledger,gates,comparisons,partial):
    reg=indexed(gates,key)
    payments=indexed((r for r in ledger if r["arm"] in ARMS),lambda r:(r["case"],r["arm"]))
    groups={}
    for r in comparisons:
        if r["phase"]!="both":
            continue
        case,a=key(r)
        g=groups.setdefault(case,{})
        if a in g:
            raise ValueError("duplicate graded layout")
        g[a]=r
    cases={f"{b}-{s}" for b in SMALL|LARGE for s in SEEDS}
    keys={(k,a) for k in cases for a in ARMS}
    if (set(reg)!=keys or set(payments)!=keys or not set(groups)<=cases or
            not partial and set(groups)!=cases):
        raise ValueError("unmatched primary campaign")
    for k in sorted(cases):
        members=groups.get(k)
        if members and set(members)!=ARMS|{"human"}:
            raise ValueError("incomplete portfolio")
        for a in sorted(ARMS):
            r,g=payments[k,a],reg[k,a]
            if (flag(r["submitted"])!=(g["submission"]=="submitted") or
                    g["group"]!="primary" or r["scale"]!=("simple" if g["board"] in SMALL else "complex")):
                raise ValueError("inconsistent submission")
            if members:
                v=members[a]
                if v["pcb_sha"]!=g["sha256"] or flag(v["strict"])!=(g["strict"]=="True"):
                    raise ValueError("independent grade disagrees")
        for method,pair in PRIMARY.items():
            first=payments[k,pair[0]]
            extra,unique=audit(members,pair) if members else ("pending",None)
            for mode in MODES:
                n=choose(mode,first)
                attempted=pair[:n]
                pay=[payments[k,a] for a in attempted]
                passed=[reg[k,a]["strict"]=="True" for a in attempted]
                if not all(r["session_sha"] for r in pay):
                    raise ValueError("missing author charge")
                seconds=sum(float(r["paid_s"])+float(r["model_s"]) for r in pay)
                if not isfinite(seconds) or seconds<0:
                    raise ValueError("missing time receipt")
                yield dict(case=k,method=method,policy=mode,scale=first["scale"],calls=n,
                           tokens=sum(int(r["tokens"]) for r in pay),elapsed_s=seconds,
                           stage_peak_KiB=max(int(r["peak_KiB"]) for r in pay),
                           cpu_missing=any(flag(r["cpu_gap"]) for r in pay),
                           first_status=first["status"],first_strict=passed[0],
                           premature_stop=n==1 and not passed[0],
                           any_strict=any(passed),rescued=any(passed) and not passed[0],
                           extra_layout=extra,unique_to_second=unique)


def summarize(points):
    for method in PRIMARY:
        for mode in MODES:
            for scope in ("all","simple","complex"):
                cases=[r for r in points if (r["method"],r["policy"])==(method,mode) and
                       (scope=="all" or r["scale"]==scope)]
                times=[r["elapsed_s"] for r in cases]
                def skipped(state):
                    return sum(r["calls"]==1 and r["extra_layout"]==state for r in cases)
                yield dict(method=method,policy=mode,scope=scope,starts=len(cases),
                           clean=sum(r["any_strict"] for r in cases),
                           rescued=sum(r["rescued"] for r in cases),
                           stopped_unclean=sum(r["premature_stop"] for r in cases),
                           calls=sum(r["calls"] for r in cases),gross=sum(r["tokens"] for r in cases),
                           mean_s=sum(times)/len(times),median_s=median(times),
                           stage_peak_KiB=max(r["stage_peak_KiB"] for r in cases),
                           cpu_missing=sum(r["cpu_missing"] for r in cases),
                           missed_survivor=skipped("survives"),
                           missed_unique_survivor=sum(r["calls"]==1 and r["extra_layout"]=="survives"
                                                      and r["unique_to_second"] for r in cases),
                           missed_dominated=skipped("dominated"),missed_held=skipped("hold"),
                           skipped_pending=skipped("pending"))


def main(cost,gates,trials,out,partial):
    points=list(simulate(rows(cost),rows(gates),rows(trials),partial))
    totals=list(summarize(points))
    out.mkdir(exist_ok=False)
    write(out/"stops.csv",points)
    write(out/"costs.csv",totals)
    for d in totals:
        if d["scope"]=="all":
            print(d["method"],d["policy"],d["clean"],d["calls"],d["gross"],round(d["mean_s"],1),
                  d["missed_survivor"],d["missed_unique_survivor"],d["missed_held"])


if __name__=="__main__":
    parser=ArgumentParser()
    for arg in ("cost","gates","trials","out"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("--partial",action="store_true")
    main(**vars(parser.parse_args()))
