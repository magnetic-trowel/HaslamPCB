# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc charge sensitivity. No engineering trial can clear a primary hold."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
from math import isclose
from pathlib import Path

from compare14 import read,stamp,write
from saved_menus14 import roster,portfolio_set
from saved_verdict14 import direct
from paired_screen14 import grade_case,verdict

MODES=("released","once","minimum")


def supports(result,screen,source):
    # Disallow reading any direction when any electrode in any copy
    # has nonphysical integrated sign. Keep every opportunity in the ledger.
    if result.get("hold"):
        return "mesh",{}
    rows=result["table"]
    series={}
    net=source["net"]
    if net!=result["net"]:
        raise ValueError("changed source")
    labels=screen["charge"]["order"]
    if [r["label"] for r in rows]!=list(labels)*3:
        raise ValueError("incomplete menu")
    for l in range(3):
        frames={(r["pitch_mm"],*r["origin"]) for r in rows if r["level"]==l}
        if len(frames)!=1:
            raise ValueError("different charge grids")
    saved=screen["charge"]["sources"][net]
    if result["method"]=="released":
        for r in rows:
            if (r["pitch_mm"]!=saved["pitch_mm"][r["level"]] or
                r["origin"]!=saved["origin_mm"][r["level"]]):
                raise ValueError("different client registration")
    for label in labels:
        entry=[r for r in rows if r["label"]==label]
        if sorted(r["level"] for r in entry)!=[0,1,2]:
            raise ValueError("repeated grid")
        for key in ("source_pF","world_pF",*["victim_pF/"+v for v in source["victims"]]):
            if any(key in r["invalid"] for r in entry):
                continue
            xs=[v for r in entry for v in r["values"][key]]
            interval=min(xs),max(xs)
            if result["method"]=="released" and key in saved["axes"]:
                ref=saved["axes"][key][labels.index(label)]
                if ref and not all(isclose(a,b,rel_tol=1.e-9,abs_tol=1.e-13)
                                   for a,b in zip(interval,ref,strict=True)):
                    raise ValueError("new solve differs from archived measurements")
            series[label,key]=interval
    if any(r["invalid"] for r in rows):
        return "electrode",{}
    return "available",series


def magnitude(record,axis,interval):
    """Midpoint discrepancy with the same reference support as the portable assay."""
    from compare14 import paired,support
    from paired_screen14 import physical
    x=physical(record,axis,"panel").get("panel")
    mid=sum(interval)/2 if interval is not None else None
    value=x[1]*1e12 if x and support(paired(record)) is not None else None
    error=abs(mid-value) if mid is not None and value is not None else None
    return dict(artifact=record["artifact_sha"],axis=axis,
                portable_pF=mid,reference_pF=value,
                abs_pF=error,error_pct=100*error/abs(value) if error is not None and value else None)


def collect(grade,work,trial,partial):
    for kind,p in roster(work):
        if (p/"solo.json").exists() or (p/"no-pair.json").exists():
            continue
        label=p.name
        b,s,*_=label.split("-")
        assay=grade/("both-"+b if kind=="blank" else "edit-"+label)
        if partial and not (p/"screen.json").is_file():
            continue
        doc=read(p/"screen.json")
        # In the archived JSON, board keys can be alphabetic even when
        # the actual client starts with a specific baseline. Rebuild the
        # latter order from the independent run before checking any values.
        order=doc["charge"]["order"]
        incomplete=set(order)!=set(doc["order"])
        if incomplete and (not doc["holds"] or not set(order)<set(doc["order"])):
            raise ValueError("unexplained charge cohort")
        reordered=not incomplete and list(read(p/"bound.json")["boards"])!=order
        home=trial.with_name(trial.name+"-ordered") if reordered else trial
        root=home/p.parent.name
        proof=root/(label+".stamp")
        if partial and (not proof.exists() or not (assay/"judgments.json").is_file()):
            continue
        hashes=read(proof)
        if any(hashes[k]!=stamp(p/k) for k in ("screen.json","bound.json","charge.json")):
            raise ValueError("different recorded experiment")
        source,=read(p/"charge.json")["sources"]
        net=source["net"]
        raw=grade_case(assay,int(s))
        entries={r["arm"]:r for r in raw["records"] if r["arm"] in doc["order"] and r["strict"]}
        if doc["board_sha256"]!={k:r["file_sha"] for k,r in entries.items()}:
            raise ValueError("unmatched substrate")
        labels=sorted(entries)
        axes={"source_pF":"source_F/"+net,"world_pF":"world_F/"+net}
        axes.update({"victim_pF/"+v:"victim_F/"+net+"/"+v for v in source["victims"]})
        for method in MODES:
            x=read(root/(label+"-"+method+".json"))
            if x["method"]!=method:
                raise ValueError("unmatched design")
            use,ranges=("client eligibility",{}) if incomplete else supports(x,doc,source)
            key=dict(kind=kind,case=label,board=b,seed=s,mode=method,decision=use,ordered_rerun=reordered,
                   other_hold=bool(set(doc.get("holds",{}))-{"charge"}),client=doc["status"])
            yield "menus",dict(key,variants=len(labels),seconds=x.get("build",0)+sum(
                  r["seconds"] for r in x.get("table",[])),
                  pitch=x["table"][-1]["pitch_mm"] if x.get("table") else None)
            for lab,tag in axes.items():
                for name in labels:
                    values=magnitude(entries[name],tag,ranges.get((name,lab)))
                    yield "magnitudes",dict(key,label=name,**values)
                for a,z in combinations(labels,2):
                    ref=direct(entries[a],entries[z],"electric",tag)
                    if use!="available":
                        side,answer=None,"held"
                    else:
                        i,j=ranges[a,lab],ranges[z,lab]
                        side="lower" if i[1]<j[0] else "higher" if i[0]>j[1] else "overlap"
                        answer=verdict(side,ref)
                    yield "pairs",dict(key,left=a,right=z,axis=tag,ref=ref,screen=side,answer=answer)


def main(grade,work,trial,out,partial):
    tables={"menus":[],"pairs":[],"magnitudes":[]}
    for k,r in collect(grade,work,trial,partial):
        tables[k].append(r)
    if not partial:
        expected={(k,c,m) for (k,c),paired in portfolio_set(work).items() if paired for m in MODES}
        actual={(r["kind"],r["case"],r["mode"]) for r in tables["menus"]}
        if expected!=actual or len(actual)!=len(tables["menus"]):
            raise ValueError("not all charge portfolios")
    out.mkdir()
    for k,rows in tables.items():
        write(out/(k+".csv"),rows)
    for method in MODES:
        for kind in ("blank","edit"):
            def chosen(t):
                return [r for r in tables[t] if r["kind"]==kind and r["mode"]==method]
            print(method,kind,dict(Counter(r["decision"] for r in chosen("menus"))),
                  dict(Counter(r["answer"] for r in chosen("pairs"))))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("grade","work","trial","out"):
        p.add_argument(arg,type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
