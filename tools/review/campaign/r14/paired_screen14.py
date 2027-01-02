# SPDX-License-Identifier: GPL-3.0-or-later
"""Direction, magnitude and retention on the exact alternatives shown by the client.

Compare like quantities. In particular, a copper-only transfer excludes
ideal package closures, and a clamped charge is not a receiver voltage.
The field model cannot validate an unavailable or refused local direction.
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
from math import isfinite
from pathlib import Path

from compare14 import (SMALL,LARGE,SEEDS,eligible,paired,support,validated,
                       required_models,read,envelope,direction,write,stamp,common_volumes)
from screen_audit14 import decisions


def probes(source):
    yield "dc_uW","dc_W","peec",1e6
    yield "drop_uV","max_drop_V","peec",1e6
    yield "j_eff_A_mm2","concentration_A_mm2","peec",1.
    yield "sense_uV/reference","sense_V/reference","peec",1e6
    for col,key,factor in (("drive_copper_nH","loop_H",1e9),("loop_mm2","loop_area_mm2",1.),
                           ("copper_partial_pH","copper_mutual_H",1e12),
                           ("shared_uohm","shared_ohm",1e6)):
        yield col+"/transient",key+"/transient","peec",factor
    for item in source["sources"]:
        n=item["net"]
        for label in ("world","source"):
            yield n+":"+label+"_pF",label+"_F/"+n,"panel",1e12
        for k in item["victims"]:
            yield n+":victim_pF/"+k,"victim_F/"+n+"/"+k,"panel",1e12


def pair_interval(value):
    if value is None:
        return None
    if type(value) in (float,int):
        value=[value,value]
    if (not isinstance(value,list) or len(value)!=2 or
        any(type(x) not in (float,int) or not isfinite(x) for x in value) or
        value[0]<0 or value[0]>value[1]):
        raise ValueError("invalid displayed magnitude")
    return tuple(value)


def observations(report,name):
    if ":" in name:
        net,field=name.split(":",1)
        section=report.get("charge",{})
        order=section.get("order",[])
        values=section.get("sources",{}).get(net,{}).get("axes",{}).get(field)
    else:
        order=report["order"]
        values=report["measurements"].get(name)
    if len(set(order))!=len(order) or set(order)-set(report["order"]):
        raise ValueError("incorrect order of proposals")
    if values is None:
        return {}
    return {k:pair_interval(v) for k,v in zip(order,values,strict=True)}


def relation(x,y):
    if x is None or y is None:
        return "missing"
    return "lower" if x[1]<y[0] else "higher" if x[0]>y[1] else "overlap"


def verdict(a,b):
    if "missing" in (a,b):
        return "missing"
    if b=="mixed":
        return "models differ"
    if a==b:
        return "neither" if a=="overlap" else "agree"
    if a=="overlap":
        return "reference only"
    return "screen only" if b=="overlap" else "opposite"


def physical(r,axis,model):
    section="electric" if model=="panel" else "axes"
    value=envelope([r],section,axis)
    return value if required_models(section,axis)<=set(value) else {}


def comparisons(grades,client,source,header,claim):
    users=client["order"]
    records={r["arm"]:r for r in grades["records"] if eligible(r) and r["arm"] in users}
    if len(records)!=len(users) or any(records[k]["file_sha"]!=client["board_sha256"][k] for k in users):
        raise ValueError("nonqualified or unbound physical peer")
    if len({r["artifact_sha"] for r in records.values()})!=len(records):
        raise ValueError("each alternative must be distinct")
    if (client["status"] not in ("screen_only","held") or bool(client["holds"])!=(client["status"]=="held")):
        raise ValueError("inconsistent portable disposition")
    key_order=sorted(users)
    for name,axis,method,factor in probes(source):
        local=observations(client,name)
        ref={k:physical(v,axis,method) for k,v in records.items()}
        for k in key_order:
            lohi=local.get(k)
            x=ref[k].get(method)
            available=support(paired(records[k])) is not None
            v=x[1]*factor if x and available else None
            mid=sum(lohi)/2 if lohi else None
            error=abs(mid-v) if mid is not None and v is not None else None
            yield "magnitudes",dict(header,label=k,artifact=records[k]["artifact_sha"],
                display=name,axis=axis,model=method,local_mid=mid,reference_mid=v,
                includes_zero=bool(x and x[0]<=0<=x[2]),abs_error=error,
                error_pct=100*error/abs(v) if error is not None and v else None)
        for a,b in combinations(key_order,2):
            x,y=records[a],records[b]
            g=support(paired(x))
            ok=g is not None and g==support(paired(y))
            section="electric" if method=="panel" else "axes"
            vote=direction(ref[a],ref[b]) if ok and common_volumes([x,y],section,axis) else "missing"
            single=direction({method:ref[a][method]},{method:ref[b][method]}) if (
                ok and method in ref[a] and method in ref[b]) else "missing"
            reported=relation(local.get(a),local.get(b))
            diagnostic=verdict(reported,vote)
            accepted=(not client["holds"] and claim["comparable"])
            yield "directions",dict(header,left=a,right=b,axis=axis,display=name,model=method,
                 local=reported,reference=vote,reference_single=single,diagnostic=diagnostic,
                 observed=diagnostic if not client["holds"] else "held",
                 fully_paired=diagnostic if accepted else "ungraded")


def grade_case(ref,seed):
    grade=validated(ref/"judgments.json")
    records=[r for r in grade["records"] if r["seed"]==seed]
    if len({r["arm"] for r in records})!=len(records):
        raise ValueError("ambiguous comparison")
    return {"records":records,"comparisons":[r for r in grade["comparisons"] if r["seed"]==seed]}


def desired(grade,blank):
    return {r["file_sha"] for r in grade["records"] if eligible(r) and
            (blank or r["arm"]=="parent" or r["arm"].startswith("r14-"))}


def study(study,package,case,b,seed,blank):
    from haslam.review.summary import digest
    grade=grade_case(study,seed)
    binding=read(package/"bound.json")
    inputs=read(package/"charge.json")
    data=read(package/"screen.json")
    hashes={k:stamp(Path(f)) for k,f in binding["boards"].items()}
    if (data["case_sha256"]!=digest(dict(portfolio=binding,sources=inputs)) or
            hashes!=data["board_sha256"] or set(hashes.values())!=desired(grade,blank)
            or len(hashes)!=len(set(hashes.values())) or
            ("blank" in binding)!=blank):
        raise ValueError("membership or measurement changed")
    proofs=read(package/"proof.json")
    if set(proofs)!=set(hashes):
        raise ValueError("incomplete native proof")
    for k,row in proofs.items():
        pcb=Path(binding["boards"][k])
        if hashes[k]!=row["board_sha256"] or any(
                stamp(pcb.with_suffix(ext))!=h for ext,h in row["files"].items()):
            raise ValueError("project no longer matches proof")
    if blank:
        receipt=read(package/"result.json")
        ctx=receipt["context"]
        from native_blank14 import bind
        checked,changes=bind(package)
        if (binding!=checked or changes!=read(package/"migration.json") or
                stamp(package/"migration.json")!=ctx["migration"]):
            raise ValueError("native records or no-zone proof changed")
        if (receipt["screen"]!=stamp(package/"screen.json") or receipt["timing"]!=stamp(package/"timing")
                or ctx["blank"]!=stamp(Path(binding["blank"])) or ctx["bound"]!=stamp(package/"bound.json")
                or ctx["sources"]!=stamp(package/"charge.json") or ctx["study"]!=stamp(study/"manifest.json")
                or ctx["proof"]!=stamp(package/"proof.json") or ctx["tool"]!=read(package.parent/"package.json")["tool"]):
            raise ValueError("changed offline run")
    duration,user,kernel,peak=map(float,(package/"timing").read_text().splitlines()[-1].split())
    context=dict(case=case,board=b,seed=seed,version=data["solver_version"],screen=data["status"])
    meta=decisions(grade,data)
    yield "studies",dict(context,**meta,holds=" ".join(sorted(data["holds"])),elapsed_s=duration,
                          cpu_s=user+kernel,rss_KiB=int(peak))
    yield from comparisons(grade,data,inputs,context,meta)


def audit(grade,inputs,out,kind,partial):
    blank=kind=="blank"
    if blank:
        expected=sorted(f"{b}-{s}" for b in SMALL|LARGE for s in SEEDS)
    else:
        expected=sorted(r["study"] for r in read(inputs.parent/"controls.json"))
    if len(set(expected))!=len(expected):
        raise ValueError("duplicate case")
    tables={k:[] for k in ("studies","directions","magnitudes")}
    for case in expected:
        b,s,*_=case.split("-")
        study_path=grade/("both-"+b if blank else "edit-"+case)
        p=inputs/case
        if (p/"solo.json").exists() or (p/"no-pair.json").exists():
            if blank and (len(desired(grade_case(study_path,int(s)),True))!=1 or
                          len(read(p/"solo.json")["offers"])!=1):
                raise ValueError("contradictory unopposed status")
            tables["studies"].append(dict(case=case,board=b,seed=int(s),screen="unopposed"))
            continue
        if partial and (not (study_path/"judgments.json").is_file() or
                       not (p/("result.json" if blank else "screen.json")).is_file()):
            continue
        for key,row in study(study_path,p,case,b,int(s),blank):
            tables[key].append(row)
    out.mkdir()
    for key,records in tables.items():
        if records:
            write(out/(key+".csv"),records)
    print(kind,len(tables["studies"]),"/",len(expected),"reconciled")
    for k in ("fully_paired","observed","diagnostic"):
        print(k,dict(Counter(v[k] for v in tables["directions"])))


if __name__=="__main__":
    p=ArgumentParser()
    for key in ("grade","inputs","out"):
        p.add_argument(key,type=Path)
    p.add_argument("kind",choices=("blank","edit"))
    p.add_argument("--partial",action="store_true")
    audit(**vars(p.parse_args()))
