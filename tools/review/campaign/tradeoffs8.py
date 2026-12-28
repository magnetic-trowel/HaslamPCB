# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired effects, native and assembly trade-offs and distinct contributions.

Run only on frozen selections. No results feed back into the editor.
Comparisons are paired by the actual parent, never by the method's best seed.
The reserve file identifies identical copper after the independent refill.
"""
import argparse
from collections import Counter
from pathlib import Path
from statistics import mean, median

from fixtures8 import read,save,sha
from outcomes8 import csv_file,gain,interval,load,score,PHYSICAL
from selection_audit8 import frontier,scopes


def warning_counts(data):
    return Counter(v["type"] for v in data["violations"] if v.get("severity")=="warning")


def changes(a,b):
    """Retain gross increases by kind. A disappearance cannot offset a new warning of a different kind."""
    native=warning_counts(a["drc"])-warning_counts(b["drc"])
    x,y=a["editor"],b["editor"]
    lands=None
    if all("land_warnings" in r["samples"] for r in (x,y)):
        lands=sorted(set(x["land_warnings"])-set(y["land_warnings"]))
    return dict(added_native_by_type=dict(native),new_land_refs=lands,
                added_native=sum(native.values()),additional_slivers=native["copper_sliver"],
                new_land_count=None if lands is None else len(lands))


def data(key,name,folder):
    checked=load(key,name)
    if not checked or (checked["raw"] and checked["raw"]["status"]!="done"):
        raise ValueError(f"unchecked policy selection {key}/{name}")
    if checked["failure"]:
        return dict(unavailable=checked["failure"])
    editor=read(folder/key/(name+".json"))
    if editor["key"]!=key or editor["arm"]!=name or editor["record"]["board_sha256"]!=checked["raw"]["input_sha256"]:
        raise ValueError("editor/verification mismatch")
    path=Path("checks")/key/name/"drc.json"
    if sha(path)!=checked["raw"]["drc_sha256"]:
        raise ValueError("changed DRC")
    return dict(editor=editor["record"],drc=read(path),cold=checked)


def paired(key,family,policy,target,reference,a,b):
    if "unavailable" in a or "unavailable" in b:
        return dict(key=key,board=family,method=policy,branch=target,reference=reference,
                    unavailable=dict(candidate=a.get("unavailable"),reference=b.get("unavailable")))
    sa,sb=a["cold"],b["cold"]
    delta=score(sa,sb)
    if not delta or delta.get("probe_W")=="unavailable":
        raise ValueError("different draft, missing probe or changed verifier")
    more=sum(x["loss_W"]=="higher" for x in delta["per_net"].values())
    worse=sum(x["drop_V"]=="higher" for x in delta["per_net"].values())
    return dict(key=key,board=family,method=policy,branch=target,reference=reference,
                gain_pct=gain(sa,sb),higher_loss_rails=more,higher_drop_rails=worse,
                **changes(a,b),**{n:delta.get(n,"unavailable") for n in PHYSICAL})


def summarize(rows):
    absent={r["key"]:r["unavailable"] for r in rows if "unavailable" in r}
    rows=[r for r in rows if "unavailable" not in r]
    if not rows:
        return dict(n=0,unavailable=absent)
    result=dict(n=len(rows),avg_gain_pct=mean(r["gain_pct"] for r in rows),
                unavailable=absent,
                median_gain_pct=median(r["gain_pct"] for r in rows),
                clustered_pct=interval([(r["board"],r["gain_pct"]) for r in rows]))
    for col in ("higher_loss_rails","higher_drop_rails","new_land_count","added_native","additional_slivers"):
        sample=[r[col] for r in rows if r[col] is not None]
        result[col]=dict(known=len(sample),increased=sum(v>0 for v in sample))
    for col in PHYSICAL:
        result[col]=dict(Counter(r[col] for r in rows))
    return result


def contributions(key,decisions,identities):
    """Count unique cold layouts on the released menu, excluding parent aliases.

    The automated pool and exact language-model proposal form nested interventions.
    Credit overlaps separately, never in both exclusive columns. Preserve uncertain
    front membership and report the fine point frontier as a sensitivity check.
    """
    pool=decisions["released"]
    groups={"automatic":decisions["program6"]["attempts"],
            "projected":decisions["projected"]["attempts"],"raw":["ordinary"]}
    labels={"start",*pool["attempts"]}
    if labels!={"start",*(n for names in groups.values() for n in names)}:
        raise ValueError("incomplete union")
    checked={n:load(key,n) for n in sorted(labels)}
    if any(not c or c["raw"] and c["raw"]["status"]!="done" for c in checked.values()):
        raise ValueError("missing cold branch")
    viable={n:c for n,c in checked.items() if not c["failure"]}
    if viable.keys()!=identities.keys():
        raise ValueError("unmatched layout credits")
    axes,_=scopes(viable)
    # Incompatible editor records count as unavailable for the public decision.
    # They remain in the separate unfiltered cold selection audit.
    usable={k:v["sample"] for k,v in viable.items() if k not in pool["unresolved"] and k not in pool["failed"]}
    if "start" not in usable:
        return dict(key=key,unavailable=True)
    def contributors(ident):
        if ident==identities["start"]:
            return "original"
        return "+".join(k for k,names in groups.items() if any(
            n in usable and identities[n]==ident for n in names))
    scores={}
    for mode in ("fine","sampled"):
        for scope,names in {"dc":axes["total"],"extended":axes["extended"]}.items():
            survivors=frontier(usable,names,mode=="fine")
            ids={identities[n] for n in survivors}
            scores[scope+"_"+mode]=dict(Counter(contributors(i) for i in ids))
    chosen=pool["branch"]
    return dict(key=key,unavailable=False,unique=len({identities[k] for k in usable}),
                selected=contributors(identities[chosen]) if chosen in usable else "unavailable",fronts=scores)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--choices",type=Path,default=Path("policies.json"))
    p.add_argument("--measures",type=Path,default=Path("evidence"))
    p.add_argument("--members",type=Path,help="complete reserve8.py released JSON")
    p.add_argument("--methods",nargs="+",default=["driver1","driver2","driver2alt","program6","projected",
                                                 "real2","real3","real5","released","portfolio"])
    a=p.parse_args()
    starts=read(Path("starts.json"))
    decisions=read(a.choices)
    if set(decisions)!={k for k,r in starts.items() if r.get("source")}:
        raise ValueError("missing parents")
    exposures={}
    if a.members:
        verified=read(a.members)
        if verified["policy"]!="released" or verified["pending"] or verified["no_policy"]:
            raise ValueError("need a complete released audit")
        exposures={g["key"]:g["eligible_layouts"] for g in verified["groups"]}
    rows=[]
    owners=[]
    for key,policies in decisions.items():
        methods={k:policies[k]["branch"] for k in a.methods}
        base={"start":"start"}
        base.update({k:b for k,b in methods.items() if k in ("driver1","driver2","program6")})
        branches=set(methods.values())|set(base.values())
        readings={v:data(key,v,a.measures) for v in branches}
        for ref,b in base.items():
            for name,t in methods.items():
                if ref!=name:
                    rows.append(paired(key,starts[key]["board"],name,t,ref,readings[t],readings[b]))
        if a.members:
            owners.append(contributions(key,policies,exposures[key]))
    a.out.mkdir(parents=True,exist_ok=True)
    summary={k:summarize([r for r in rows if r["method"]==name and r["reference"]==base])
             for name,base in sorted({(r["method"],r["reference"]) for r in rows})
             for k in [name+"_vs_"+base]}
    save(a.out/"effects.json",summary)
    csv_file(a.out/"effects.csv",rows)
    if owners:
        save(a.out/"contributions.json",owners)
    for k,x in summary.items():
        if k.endswith("_vs_start"):
            print(k,x["n"],len(x["unavailable"]),x.get("probe_W"),x.get("new_land_count"),x.get("additional_slivers"))


if __name__=="__main__":
    main()
