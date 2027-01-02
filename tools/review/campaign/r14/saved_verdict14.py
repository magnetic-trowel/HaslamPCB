# SPDX-License-Identifier: GPL-3.0-or-later
"""Are saved minima and their reported costs borne out on the same drawings?"""
from argparse import ArgumentParser
from collections import Counter
import csv
from itertools import combinations
from pathlib import Path

from compare14 import (paired,support,common_volumes,direction,envelope,required_models,read,write,stamp)
from paired_screen14 import probes,grade_case,desired,relation,pair_interval,verdict
from saved_menus14 import axes,check_summary,verify_roster


def quantities(source,screen):
    for name,axis,model,_ in probes(source):
        if model=="panel":
            # Source names can contain punctuation. Bind charge by the manifest tuple.
            continue
        yield (None,name),("axes",axis)
    for t in source["sources"]:
        s=t["net"]
        for y in ("world","source"):
            yield (s,y+"_pF"),("electric",y+"_F/"+s)
        for n in t["victims"]:
            yield (s,"victim_pF/"+n),("electric","victim_F/"+s+"/"+n)
    for k in screen["measurements"]:
        if k.startswith("net_loss_uW/"):
            yield (None,k),("extra","net_W/"+k.partition("/")[2])


def fields(record,section,axis):
    v=envelope([record],section,axis)
    group,name=("axes","dc_W") if section=="extra" else (section,axis)
    required=required_models(group,name)
    if group=="electric":
        required=required|{"coverage"}
    complete=(required==set(v) and all(c[3]==(4 if k in ("wall","land","overlay_wall","overlay_land")
               or name.startswith("victim_F/") else 2) for k,c in v.items()))
    return v if complete else {}


def direct(a,b,group,key):
    u,v=paired(a),paired(b)
    if not support(u) or support(u)!=support(v):
        return "missing"
    if not common_volumes([a,b],* (("axes","dc_W") if group=="extra" else (group,key))):
        return "missing"
    return direction(fields(a,group,key),fields(b,group,key))


def decision(signs):
    votes=set(signs)
    if not votes:
        raise ValueError("no comparison")
    if "missing" in votes:
        return "missing"
    if "higher" in votes:
        return "contradicted"
    if "mixed" in votes or "overlap" in votes:
        return "unresolved"
    if votes!={"lower"}:
        raise ValueError("unexpected direction")
    return "confirmed"


def collect(doc,brief,source,grade,context):
    selected=check_summary(doc,brief)
    held=bool(doc["holds"])
    records={v["arm"]:v for v in grade["records"] if v["arm"] in doc["order"]}
    if (len(records)!=len(doc["order"]) or any(not x["strict"] for x in records.values()) or
          {k:v["file_sha"] for k,v in records.items()}!=doc["board_sha256"] or
          set(doc["board_sha256"].values())!=desired(grade,context["kind"]=="blank")):
        raise ValueError("different set of acceptable layouts")
    raw={(s,k):r for s,k,r in axes(doc)}
    labels=sorted(doc["order"])
    table=dict(quantities(source,doc))
    leaders={**brief.get("inspect",{}),**brief.get("also_retained",{})}
    cost=set()
    for k,r in leaders.items():
        for net,v in [(None,r.get("higher",[])),*r.get("higher_charge",{}).items()]:
            for key in v:
                cost.add((net,key,k))
    for net,key,owner in sorted(cost,key=str):
        tag=table.get((net,key))
        base=doc["baseline"]
        outcome=direct(records[owner],records[base],*tag) if tag else "unmatched axis"
        if not held:
            yield "costs",dict(context,layout=owner,base=base,source=net,display=key,
                         other=owner in brief.get("also_retained",{}),
                         reference=tag[1] if tag else None,result=outcome)
    for ident,(leader,_) in selected.items():
        name=table.get(ident)
        votes=Counter(direct(records[leader],records[x],*name) for x in labels
                      if x!=leader) if name else {}
        if held:
            raise ValueError("minimum on withheld report")
        yield "claims",dict(context,source=ident[0],display=ident[1],
                     axis=name[1] if name else None,layout=leader,competitors=len(labels)-1,
                     result=decision(votes) if votes else "unmatched axis",**votes)
    for (s,k),(cat,axis) in table.items():
        for left,right in combinations(labels,2):
            x,y=records[left],records[right]
            has_claim=selected.get((s,k),(None,None))[0]
            vals=raw.get((s,k),{})
            local=relation(*[pair_interval(vals.get(i)) for i in (left,right)])
            physical=direct(x,y,cat,axis)
            metric=axis.partition("/")[0]
            vote="held" if held else verdict(local,physical)
            yield "pairs",dict(context,axis=axis,metric=metric,display=k,source=s,left=left,right=right,
                        local=local,reference=physical,observed=vote,
                        displayed_minimum_in_pair=has_claim in (left,right))
    # Show cases where total watts and at least one separately measured rail disagree.
    for left,right in combinations(labels,2):
        if held:
            continue
        x,y=records[left],records[right]
        a=raw.get((None,"dc_uW"),{})
        total=relation(*[pair_interval(a.get(i)) for i in (left,right)])
        if total not in {"lower","higher"}:
            continue
        truth=direct(x,y,"axes","dc_W")
        for (s,k),(cat,axis) in table.items():
            if cat!="extra":
                continue
            vals=raw[(s,k)]
            rail=relation(*[pair_interval(vals.get(i)) for i in (left,right)])
            if {total,rail}=={"lower","higher"}:
                real=direct(x,y,cat,axis)
                yield "opposing",dict(context,left=left,right=right,net=axis.partition("/")[2],
                         total=total,rail=rail,reference_total=truth,reference_rail=real,
                         confirmed=total==truth and rail==real,
                         disputed=any({v,w}=={"lower","higher"} for v,w in ((total,truth),(rail,real))))


def main(work,grade,reading,summary,out,partial):
    table={k:[] for k in ("claims","pairs","opposing","costs")}
    n=0
    reported=[]
    with (reading/summary/"menus.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            reported.append(row)
            if row["status"]=="unopposed":
                continue
            b,s,*_=row["case"].split("-")
            blank=row["kind"]=="blank"
            d=grade/("both-"+b if blank else "edit-"+row["case"])
            if partial and not (d/"judgments.json").exists():
                continue
            site=reading/(row["kind"]+"-"+row["case"])
            orig=work/("blank-check124" if blank else "paired-reviews-0.12.4")/row["case"]
            saved=site/"replay/screen.json" if (site/"replay").exists() else orig/"screen.json"
            if stamp(saved)!=row["menu_sha256"] or stamp(site/"handoff.json")!=row["brief_sha256"]:
                raise ValueError("offline evidence changed")
            ctx=dict(case=row["case"],kind=row["kind"],board=b,seed=s,screen=row["status"])
            refs=grade_case(d,int(s))
            n+=1
            for name,v in collect(read(saved),read(site/"handoff.json"),read(orig/"charge.json"),refs,ctx):
                table[name].append(v)
    if not partial:
        verify_roster(work,reported)
    if not partial and n!=sum(v["status"]!="unopposed" for v in reported):
        raise ValueError("incomplete direct comparison")
    out.mkdir()
    for k,rows in table.items():
        if rows:
            write(out/(k+".csv"),rows)
    print(n,"menus",dict(Counter(r["result"] for r in table["claims"])),
          "adverse estimates",dict(Counter(r["result"] for r in table["costs"])))
    print("opposing rails",len(table["opposing"]),sum(v["confirmed"] for v in table["opposing"]),
          "confirmed,",sum(v["disputed"] for v in table["opposing"]),"disputed")
    print("net loss",dict(Counter(v["observed"] for v in table["pairs"] if v["metric"]=="net_W")))


if __name__=="__main__":
    p=ArgumentParser()
    for name in ("work","grade","reading","summary","out"):
        p.add_argument(name,type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
