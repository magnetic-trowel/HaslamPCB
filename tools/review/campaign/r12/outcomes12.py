# SPDX-License-Identifier: GPL-3.0-or-later
"""Analyze locked submissions. Independent gates precede any physical comparison.

Only reads case headers and the referee's final observations. This program
never chooses a layout. Unknown metrics cannot imply a tie or a victory.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import hashlib
import json
from math import comb, fsum
from pathlib import Path
import itertools

PRIMARY = ("dc_W","max_drop_V","concentration_A_mm2","thermal_rise_K",
           "sense_V","loop_H","loop_area_mm2","copper_mutual_H","shared_ohm")
ELECTRIC = ("source_F","victim_F","world_F")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def in_scope(row,scope,*,strict_humans=False):
    eligible = (row["strict"] if row["arm"]!="human" or strict_humans
                else row.get("submitted_human",False))
    return bool(eligible and (row.get("fv_complete") if scope=="FV" else
                             row["measurements"].get(scope,{}).get("complete")))


def coherent(a,b):
    """Use strict separation per common model. Respect exact constant equalities."""
    if not a or a.keys()!=b.keys():
        return "unavailable"
    signs = set()
    for k,x in a.items():
        y = b[k]
        if x["high"]<y["low"]:
            signs.add("lower")
        elif x["low"]>y["high"]:
            signs.add("higher")
        elif x["low"]==x["high"]==y["low"]==y["high"]:
            continue
        else:
            signs.add("overlap")
    if {"higher","lower"}<=signs:
        return "reversal"
    return "overlap" if "overlap" in signs else next(iter(signs),"equal")


def pairs(a,b,scope):
    if scope=="FV":
        x,y = a["fv"],b["fv"]
        ax = {k:coherent(x.get(k,{}),y.get(k,{})) for k in x.keys() | y.keys()}
        return ax,{}
    m,n = (r["measurements"][scope] for r in (a,b))
    if (m["probe_mm"]!=n["probe_mm"] or len(set(m["probe_mm"]))!=2
        or a.get("fv_mm")!=b.get("fv_mm")):
        raise ValueError("incompatible support")
    for h in m["probe_mm"]:
        u,v = (r["fields"][str(h)] for r in (a,b))
        if any(u[k]!=v[k] for k in ("window","shape")):
            raise ValueError("incompatible field grid")
    def delta(table):
        x,y = m[table],n[table]
        return {k:coherent(x.get(k,{}),y.get(k,{})) for k in x.keys() | y.keys()}
    return delta("axes"),delta("electric")


def relation(axes):
    facts = set(axes.values())
    if not facts or "unavailable" in facts:
        return "missing"
    if {"lower","higher"}<=facts or "reversal" in facts:
        return "tradeoff"
    if "overlap" in facts:
        return "unresolved"
    if "lower" in facts:
        return "left-dominates"
    if "higher" in facts:
        return "right-dominates"
    return "equal"


def outcome(a,b,scope,*,strict_humans=False):
    if not (a and b):
        return "no-pair",{},{}
    if (a["board"],a["seed"],a["case"])!=(b["board"],b["seed"],b["case"]):
        raise ValueError("different circuit, seed or stimulus")
    if not all(in_scope(r,scope,strict_humans=strict_humans) for r in (a,b)):
        return "held",{},{}
    if a["artifact_sha"]==b["artifact_sha"]:
        return "same-artifact",{},{}
    ax,electric = pairs(a,b,scope)
    covered={name.split("/")[0] for name in ax}
    if (scope!="FV" and set(PRIMARY)-covered) or not {"dc_W","max_drop_V"}<=covered:
        return "missing",{},{}
    return relation(ax),ax,electric


def disposition(rows,scope):
    """One point per submitted artifact, including the alternatives the author declined."""
    menu = {}
    for row in rows:
        if row["arm"]!="human" and in_scope(row,scope):
            menu[row["artifact_sha"]]=row
    dominated = set()
    for a,b in itertools.combinations(menu.values(),2):
        label,_,_ = outcome(a,b,scope)
        if label=="left-dominates":
            dominated.add(b["artifact_sha"])
        if label=="right-dominates":
            dominated.add(a["artifact_sha"])
    return menu.keys()-dominated,dominated


def boardsign(scores):
    """An exploratory exact sign check. Aggregate repeats before counting circuits."""
    plus=sum(x>0 for x in scores)
    minus=sum(x<0 for x in scores)
    n=plus+minus
    p=min(1.,2*fsum(comb(n,i) for i in range(min(plus,minus)+1))/(2**n)) if n else None
    return dict(positive=plus,negative=minus,tied=len(scores)-n,two_sided=p)


def describe(games, left, right, scope, strict_humans=False):
    counts=Counter()
    signs=defaultdict(Counter)
    clusters=Counter()
    for key,group in games.items():
        a,b=group.get(left),group.get(right)
        match = (bool(a and a["strict"]),bool(b and b["strict"]))
        counts[("both_strict" if match[0] else "right_only") if match[1]
               else ("left_only" if match[0] else "neither")]+=1
        clusters[key[0]]+=int(match[0])-int(match[1])
        label,evidence,electric=outcome(a,b,scope,strict_humans=strict_humans)
        counts[label]+=1
        for k,value in {**evidence,**electric}.items():
            signs[k.split("/",1)[0]][value]+=1
        if evidence and scope!="FV":
            q = {k:v for k,v in electric.items() if k.split("/",1)[0] in ELECTRIC}
            supported = all(not r["measurements"][scope]["electric_gaps"] for r in (a,b))
            if supported and set(ELECTRIC)<={k.split("/",1)[0] for k in q}:
                counts["electric+"+relation({**evidence,**q})]+=1
            else:
                counts["electric+missing"]+=1
    return dict(n=len(games),circuits=len(clusters),counts=counts,
                strict_per_board=boardsign(list(clusters.values())),directions=signs)


def audit(locked, inputs, arms, *, single=False):
    groups = defaultdict(list)
    for row in locked["records"]:
        if row["board"] not in inputs or row["seed"] not in inputs[row["board"]]["seeds"]:
            raise ValueError("unknown board or seed")
        groups[row["board"],row["seed"]].append(row)
    games={}
    meta=[]
    for board,b in sorted(inputs.items()):
        for seed in b["seeds"]:
            key=(board,seed)
            rows=groups.get(key,[])
            if single and not any(r["arm"]!="human" for r in rows):
                continue
            chosen=games[key]={}
            for row in rows:
                if row["chosen"] and row["arm"] in arms:
                    if row["arm"] in chosen:
                        raise ValueError("ambiguous nominee")
                    chosen[row["arm"]]=row
            opt,dom=disposition(rows,"all")
            k=board+"-"+str(seed)
            if k+"/all" in locked["pareto"]:
                ref=locked["pareto"][k+"/all"]
                if set(ref["surviving"])!=opt or set(ref["dominated"])!=dom:
                    raise ValueError("independent frontier mismatch")
            for arm in arms:
                a=chosen.get(arm)
                menu=[r for r in rows if r["arm"]==arm]
                meta.append(dict(board=board,seed=seed,free=b["movable"],arm=arm,
                    nominated=bool(a),id=a["id"] if a else None,
                    submitted_clean=bool(a and a["submitted_clean"]),
                    mechanical=bool(a and a["mechanical"]),
                    changed_fill=bool(a and a["changed_fill"]),
                    any_strict=any(r["strict"] for r in menu),
                    strict=bool(a and a["strict"]),fv=bool(a and in_scope(a,"FV")),
                    full=bool(a and in_scope(a,"nominal")),
                    supplementary=bool(a and in_scope(a,"nominated")),
                    menu=len(menu),controlled=len(opt)+len(dom),
                    survivor=bool(a and a["artifact_sha"] in opt),
                    dominated=bool(a and a["artifact_sha"] in dom),
                    offered=len({z["artifact_sha"] for z in menu}&opt)))
    summaries={}
    for name,lo,hi in (("overall",0,float("inf")),("small",0,14),("medium",15,25),("large",26,float("inf"))):
        active={k:r for k,r in games.items() if lo<=inputs[k[0]]["movable"]<=hi}
        totals={}
        for arm in arms:
            rows=[r for r in meta if r["arm"]==arm and lo<=r["free"]<=hi]
            totals[arm]={k:sum(r[k] for r in rows) for k in
                ("nominated","any_strict","submitted_clean","mechanical","changed_fill",
                 "strict","fv","full","supplementary","survivor","dominated","offered","menu")}
        summaries[name]=dict(starts=len(active),totals=totals,pairs={
            l+"-"+r:{s:describe(active,l,r,s.split("+")[0],"+" in s)
                         for s in (("nominal+strict","nominal","paired","FV") if r=="human" else
                                   ("nominal","nominated","FV"))}
            for l,r in itertools.combinations(arms,2)})
    return dict(summaries=summaries,starts=meta,
        scope="Human electrical comparisons use qualified submitted originals unless +strict. "
              "Sign checks aggregate paired native yield per circuit. Axis counts exclude identical "
              "artifacts and count probes. Extra electric sensitivity requires both panel models. "
              "No incomplete observation is a Pareto point. Denominators include missing submissions.")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("judgments",type=Path)
    p.add_argument("pins",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("arms",nargs="+",help="put the reference arm human last")
    p.add_argument("--single",action="store_true",help="conditional editing experiment, one seed per admitted draft")
    a=p.parse_args()
    if "human" in a.arms[:-1] or len(set(a.arms))!=len(a.arms):
        p.error("supply distinct arms with any human reference last")
    results=audit(read(a.judgments),read(a.pins),a.arms,single=a.single)
    results["proof"]=[hashlib.sha256(v.read_bytes()).hexdigest() for v in (a.judgments,a.pins)]
    with a.output.open("x",encoding="utf-8") as stream:
        json.dump(results,stream,sort_keys=True,allow_nan=False,indent=2)
