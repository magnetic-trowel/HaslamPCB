# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc electric-risk veto and bounded heat sensitivity. See PARETO-CHECK.md."""
from argparse import ArgumentParser
from collections import Counter
from functools import cache
from itertools import combinations
from math import isfinite
from pathlib import Path

from compare14 import (SMALL, LARGE, SEEDS, PRIMARY, planned, required_models, common_volumes,
                       support, validated, read, write)
from paired_screen14 import study as client_study


HEAT="thermal_rise_K"
RISK={"world_F","source_F","victim_F"}
OWNERS={k:n for n,v in PRIMARY.items() for k in v}
CONTACTS={"wall","land","overlay_land","overlay_wall"}


@cache
def probes(board):
    measures=planned(board)
    core=tuple(sorted(k for section,k in measures if section=="axes"))
    caps=tuple(sorted(k for section,k in measures if section=="electric" and k.partition("/")[0] in RISK))
    if not caps or HEAT not in core:
        raise ValueError("no declared receiver or thermal quantity")
    return core,caps


def interval(v):
    ends=(v["low"],v["median"],v["high"])
    if not all(isfinite(x) for x in ends) or tuple(sorted(ends))!=ends:
        raise ValueError("invalid physical interval")
    return ends[0],ends[-1]


def models(row,section,key):
    name="electric" if section=="electric" else "axes"
    out={}
    entries=row.get(name,{}).get(key,{})
    required=required_models(name,key)
    if name=="electric":
        required=required|{"coverage"}
    if set(entries)-required:
        raise ValueError("unregistered comparison method")
    if not required<=set(entries):
        return None
    for model,x in entries.items():
        # A receiver interval pools forward and reciprocal results at both pitches.
        reciprocal=name=="electric" and key.partition("/")[0] in {"victim_F","victims_F"}
        if x["count"]!=(4 if model in CONTACTS or reciprocal else 2):
            return None
        out[model]=interval(x)
    return out


def heat_envelope(x,h):
    if not h or not h["electrical_coverage"] or not h["secondary"]:
        return None
    if (h["original_complete"]!=x["complete"] or h["original_missing"]!=x["missing"]
            or h["original_thermal"]!=x["axes"].get(HEAT)
            or sorted(h["pitches"])!=sorted(x["probe_mm"])):
        raise ValueError("mismatched thermal study")
    a,b=interval(h["secondary"])
    orig=models(x,"axes",HEAT)
    if orig:
        c,d=orig["steady"]
        a,b=min(a,c),max(b,d)
    elif x["missing"]!=["thermal"]:
        return None
    return {"steady":(a,b)}


def sign(a,b):
    if a[1]<b[0]:
        return "lower"
    if a[0]>b[1]:
        return "higher"
    return "equal" if a[0]==a[1]==b[0]==b[1] else "overlap"


def direction(a,b):
    if not a or a.keys()!=b.keys():
        raise ValueError("incompatible witnesses")
    votes={sign(a[k],b[k]) for k in a}
    if {"lower","higher"}<=votes:
        return "reversal"
    if "overlap" in votes:
        return "overlap"
    return next(iter(votes-{"equal"}),"equal")


def classify(signs):
    votes=set(signs.values())
    if not votes or votes-{"lower","higher","reversal","overlap","equal"}:
        raise ValueError("invalid comparison")
    if "reversal" in votes or {"lower","higher"}<=votes:
        return "tradeoff"
    if "overlap" in votes:
        return "unresolved"
    if "lower" in votes:
        return "left-dominates"
    return "right-dominates" if "higher" in votes else "equal"


def veto(winner,loser):
    """Upper bound no worse than lower bound, for every witness on every source."""
    if not winner or winner.keys()!=loser.keys():
        raise ValueError("unmeasured charge")
    opposing,sensitive,overlap=[],[],[]
    for k in sorted(winner):
        a,b=winner[k],loser[k]
        if set(a)!={"panel","coverage"} or a.keys()!=b.keys():
            raise ValueError("incomplete charge coverage")
        if all(a[m][0]>b[m][1] for m in a):
            opposing.append(k)
        elif any(a[m][0]>b[m][1] for m in a):
            sensitive.append(k)
        elif any(a[m][1]>b[m][0] for m in a):
            overlap.append(k)
    action=("opposite" if opposing else "sensitive" if sensitive else "overlap"
            if overlap else "confirmed")
    return action," ".join(opposing)," ".join(sensitive)," ".join(overlap)


def peers(g,scope,with_human):
    return [v for v in g if v["strict"] and (v["chosen"] or scope=="all") and
            (with_human or v["arm"]!="human")]


def compressed(candidates,scope):
    by_sha={}
    for item in candidates:
        sha=item["artifact_sha"]
        if not sha:
            raise ValueError("missing physical identity")
        siblings=by_sha.setdefault(sha,[])
        if siblings and any(item["measurements"].get(scope)!=r["measurements"].get(scope) or
                            item.get("fv_mm")!=r.get("fv_mm") for r in siblings):
            raise ValueError("conflicting judgments on identical copper")
        siblings.append(item)
    return by_sha


def field_key(r,grid):
    out=[]
    for pitch in grid:
        f=r["fields"][str(pitch)]
        out.append((tuple(f["window"]),tuple(f["shape"])))
    return tuple(out)


def collect(items,scope,heat,core,caps):
    grids={support(r["measurements"].get(scope,{})) for r in items}
    if len(grids)!=1 or None in grids or len(next(iter(grids)))!=2:
        return "field grids",{},{}
    grid=next(iter(grids))
    if any(field_key(r,grid)!=field_key(items[0],grid) for r in items):
        raise ValueError("field windows differ")
    if not common_volumes(items,"axes","dc_W"):
        return "FV grids",{},{}
    issues=set()
    axes,charge={},{}
    for r in items:
        sha=r["artifact_sha"]
        q=r["measurements"][scope]
        if set(q.get("missing",[]))-{"thermal"} or set(q["axes"])-set(core):
            issues.add("electrical")
        if not q.get("complete") and not heat:
            issues.add("thermal" if q.get("missing")==["thermal"] else "electrical")
        measures={}
        for k in core:
            if k==HEAT and heat:
                s=heat[r["seed"],r["arm"]]["scopes"].get(scope)
                value=heat_envelope(q,s)
            else:
                value=models(q,"axes",k)
            if not value:
                issues.add("heat sensitivity" if k==HEAT and heat else
                           "thermal" if k==HEAT else "electrical")
            measures[k]=value
        axes[sha]=measures
        charge[sha]={k:models(q,"electric",k) for k in caps}
        if q.get("electric_gaps") or any(v is None for v in charge[sha].values()):
            issues.add("electric")
    return " + ".join(sorted(issues)),axes,charge


def identity(r):
    return r["arm"]+"/"+r["id"]


def compare(c,a,b,axes,charge,original):
    x,y=a["artifact_sha"],b["artifact_sha"]
    if (c["same"] or c["left"]!=identity(a) or c["right"]!=identity(b) or
            sorted(c["common_mm"])!=sorted(a["measurements"][c["scope"]]["probe_mm"])):
        raise ValueError("different comparison")
    signs={k:direction(val,axes[y][k]) for k,val in axes[x].items()}
    result=classify(signs)
    if original and (not c["full"] or result!=c["outcome"] or signs!=c["direction"]):
        raise ValueError("did not reproduce frozen ranking")
    if any(val!=c["direction"].get(k) for k,val in signs.items() if k!=HEAT):
        raise ValueError("changed electrical decision")
    if any(direction(val,charge[y][k])!=c["electric"].get(k) for k,val in charge[x].items()):
        raise ValueError("changed electrostatic evidence")
    action=opposite=sensitive=overlap=loser=winner=""
    if result.endswith("-dominates"):
        winner,loser=(x,y) if result.startswith("left") else (y,x)
        action,opposite,sensitive,overlap=veto(charge[winner],charge[loser])
    return dict(left=x,right=y,nine=result,winner=winner,loser=loser,
                charge=action,opposite=opposite,sensitive=sensitive,overlap=overlap)


def heat_records(doc,h):
    if h["primary"]!=doc["manifest"]:
        raise ValueError("heat is from a different study")
    table={(r["seed"],r["arm"]):r for r in h["records"]}
    if len(table)!=len(h["records"]) or len(table)!=len(doc["records"]):
        raise ValueError("missing heat record")
    for r in doc["records"]:
        t=table[r["seed"],r["arm"]]
        if (any(r[k]!=t[k] for k in ("id","job","strict","board","chosen")) or
            t["artifact"]!=r["artifact_sha"]):
            raise ValueError("heat assignment changed")
    return table


def measure(d,board,seed,study,scope,heat,view="generated",subset=None):
    rows=[x for x in d["records"] if x["seed"]==seed]
    if not rows or any(x["board"]!=board for x in rows):
        raise ValueError("study roster changed")
    candidates=peers(rows,scope,view=="with reference" or subset is not None)
    if subset is not None:
        candidates=[r for r in candidates if r["arm"] in subset]
        if {v["arm"] for v in candidates}!=set(subset):
            raise ValueError("the menu changed")
    bins=compressed(candidates,scope)
    distinct=[s[0] for s in bins.values()]
    has_human=any(t["arm"]=="human" for t in candidates)
    tags=dict(kind="blank" if study.startswith("both-") else "edit",study=study,
              board=board,seed=seed,view=view,support=scope,thermal="union" if heat else "primary")
    nine_lost,removed=set(),set()
    outcome=dict(tags,labels=len(candidates),distinct=len(distinct),status="graded")
    pairs=[]
    if view=="with reference" and not has_human:
        outcome["status"]="reference ineligible"
    elif len(distinct)<2:
        outcome["status"]="unopposed"
    else:
        missing,axes,charge=collect(candidates,scope,heat,*probes(board))
        if missing:
            outcome["status"]=missing
        else:
            by_label={identity(r):r for r in distinct}
            index={frozenset([v["left"],v["right"]]):v for v in d["comparisons"]
                   if v["scope"]==scope and v["seed"]==seed}
            for k,z in combinations(by_label,2):
                c=index[frozenset([k,z])]
                u=compare(c,by_label[c["left"]],by_label[c["right"]],axes,charge,not heat)
                if u["loser"]:
                    nine_lost.add(u["loser"])
                    if u["charge"]=="confirmed":
                        removed.add(u["loser"])
                pairs.append(dict(tags,**u))
            if not heat and view=="generated":
                front=d["pareto"][f"{board}-{seed}/{scope}"]
                if (front["artifacts"]!=len(bins) or set(front["dominated"])!=nine_lost or
                        set(front["surviving"])!=set(bins)-nine_lost):
                    raise ValueError("did not reproduce the artifact frontier")
            tally=Counter(v["charge"] for v in pairs)
            outcome.update(pairs=len(pairs),nine_wins=sum(bool(r["loser"]) for r in pairs),
                           **{k:tally[k] for k in ("confirmed","opposite","overlap","sensitive")},
                           nine_survivors=len(bins)-len(nine_lost),
                           charge_survivors=len(bins)-len(removed),restored=len(nine_lost-removed))
    membership=[]
    for sha,items in bins.items():
        labels=sorted(r["arm"] for r in items)
        methods=sorted({OWNERS.get(n,n) for n in labels})
        graded=outcome["status"]=="graded"
        membership.append(dict(tags,sha=sha,labels=" ".join(labels),methods=" ".join(methods),
                         nine=sha not in nine_lost if graded else None,
                         charge=sha not in removed if graded else None,status=outcome["status"]))
    return outcome,pairs,membership


def screens(root,work,study,board,seed,doc,heat,partial):
    blank=study.startswith("both-")
    name=f"{board}-{seed}" if blank else study.removeprefix("edit-")
    options={"0.12.4":"blank-check124"} if blank else {v:"paired-reviews-"+v for v in ("0.11.0","0.12.4")}
    for version,directory in options.items():
        folder=work/directory/name
        context=dict(kind="blank" if blank else "edit",study=study,board=board,seed=seed,version=version)
        if (folder/("solo.json" if blank else "no-pair.json")).is_file():
            yield dict(context,status="unopposed")
            continue
        if partial and not (folder/("result.json" if blank else "screen.json")).is_file():
            continue
        # Recheck the native and client bindings before using a retained label.
        _,entry=next(client_study(root,folder,name,board,seed,blank))
        local=read(folder/"screen.json")
        labels=set(local["order"])
        evidence={r["arm"]:r["artifact_sha"] for r in doc["records"]
                  if r["arm"] in labels and r["seed"]==seed}
        if local["solver_version"]!=version or set(evidence)!=labels:
            raise ValueError("different review or candidates")
        kept={evidence[x] for x in local["retained"]}
        for models_used in [None,heat]:
            menu,_,items=measure(doc,board,seed,study,"paired",models_used,"client",labels)
            status="held" if local["holds"] else menu["status"]
            support=dict(context,thermal=menu["thermal"],status=status,grade=menu["status"],
                         screen=entry["screen"],distinct=len(items),retained=len(kept))
            if status=="graded":
                survivors={t["sha"] for t in items if t["charge"]}
                if not models_used and entry["reference_survivors"]!=menu["nine_survivors"]:
                    raise ValueError("different original frontier")
                support.update(survivors=len(survivors),preserved=len(survivors&kept),
                               lost=len(survivors-kept),removed=len(items)-len(kept))
            yield support


def studies(work):
    for board in sorted(SMALL|LARGE):
        yield "both-"+board,board,SEEDS
    for case in read(work/"controls.json"):
        yield "edit-"+case["study"],case["board"],[case["seed"]]


def client_coverage(state,clients):
    """Require exactly the recorded inputs for both thermal probes."""
    expected=set()
    for (kind,name),compares in state.items():
        if not compares:
            # A solo placement is recorded once. A draft with no routed
            # alternatives has no independent numerical cohort to join.
            if kind=="blank":
                expected.add((kind,name,"0.12.4",None))
            continue
        versions=("0.12.4",) if kind=="blank" else ("0.11.0","0.12.4")
        for version in versions:
            for scenario in ("primary","union"):
                expected.add((kind,name,version,scenario))
    have=set()
    for r in clients:
        name=(f'{r["board"]}-{r["seed"]}' if r["kind"]=="blank"
              else r["study"].removeprefix("edit-"))
        key=r["kind"],name,r["version"],r.get("thermal")
        if key in have or (r.get("thermal") is None and r.get("status")!="unopposed"):
            raise ValueError("duplicate or incomplete portfolio assessment")
        have.add(key)
    if have!=expected:
        raise ValueError("unmatched portfolio assessments")


def main(grade,work,out,partial,skip_clients):
    bundles,pairs,members,clients=[],[],[],[]
    for study,board,seeds in studies(work):
        root=grade/study
        if not (root/"balance-split.json").is_file():
            if partial:
                continue
            if study.startswith("edit-") and (work/"paired-reviews-0.12.4"/study[5:]/"no-pair.json").exists():
                if (root/"judgments.json").is_file():
                    raise ValueError("undocumented missing study")
                continue
        doc=validated(root/"judgments.json")
        heat=heat_records(doc,validated(root/"balance-split.json"))
        if set(seeds)!={r["seed"] for r in doc["records"]}:
            raise ValueError("wrong crossing")
        for seed in seeds:
            modes=[("paired","generated"),("all","generated")]
            if study.startswith("both-"):
                modes.append(("paired","with reference"))
            for scope,group in modes:
                for h in (None,heat):
                    entry,witness,options=measure(doc,board,seed,study,scope,h,group)
                    bundles.append(entry)
                    pairs.extend(witness)
                    members.extend(options)
            if not skip_clients:
                clients.extend(screens(root,work,study,board,seed,doc,heat,partial))
    if not partial:
        from saved_menus14 import portfolio_set
        state=portfolio_set(work)
        eligible_edits=sum(active for (kind,_),active in state.items() if kind=="edit")
        if len(bundles)!=24*6+eligible_edits*4:
            raise ValueError("incomplete final docket")
        if not skip_clients:
            client_coverage(state,clients)
    out.mkdir()
    for label,rows in [("menus",bundles),("alternatives",members),("witnesses",pairs),("client",clients)]:
        if rows:
            write(out/(label+".csv"),rows)
    for kind in ("blank","edit"):
        for model in ("primary","union"):
            x=[r for r in bundles if r["support"]=="paired" and r["view"]=="generated"
               and r["thermal"]==model and r["kind"]==kind]
            print(kind,model,dict(Counter(r["status"] for r in x)),
                  {k:sum(r.get(k,0) for r in x) for k in ("pairs","nine_wins","opposite",
                         "confirmed","nine_survivors","charge_survivors","restored")})


if __name__=="__main__":
    p=ArgumentParser()
    for name in ("grade","work","out"):
        p.add_argument(name,type=Path)
    p.add_argument("--partial",action="store_true")
    p.add_argument("--skip-clients",action="store_true")
    main(**vars(p.parse_args()))
