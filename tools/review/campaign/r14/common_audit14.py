# SPDX-License-Identifier: GPL-3.0-or-later
"""Check four-terminal ordering on matched copies and independent FV contacts."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
import csv
from pathlib import Path

from common_fv14 import check_samples
from common_return14 import pins
from compare14 import read,stamp,eligible,write,support,paired,direction,envelope,validated
from paired_screen14 import verdict

KEY="shared_ohm/transient"


def intervals(value):
    """Use both reciprocal measurements and every requested registration."""
    check_samples(value)
    groups={}
    for s in value["samples"]:
        key=(s["contact"],tuple(s["phase"]))
        groups.setdefault(key,[]).extend([s["forward_uohm"],s["reverse_uohm"]])
    span={}
    for key,values in groups.items():
        x,y=min(values),max(values)
        if x<0<y:
            return {}
        a,b=sorted((abs(x),abs(y)))
        span[key]=[a,(a+b)/2,b,len(values)]
    return span


def compare_fv(a,b):
    if (not a.get("complete") or not b.get("complete") or
            set(a["grid"])!=set(b["grid"]) or a["terminals"]!=b["terminals"] or
            a["net"]!=b["net"] or a["versions"]!=b["versions"]):
        return "missing"
    return direction(intervals(a),intervals(b))


def reference(a,b):
    if not support(paired(a)) or support(paired(a))!=support(paired(b)):
        return "missing"
    return direction(*[envelope([r],"axes",KEY) for r in (a,b)])


def answer(vote_a,vote_b):
    if "missing" in (vote_a,vote_b):
        return "missing"
    if "mixed" in (vote_a,vote_b):
        return "mixed"
    if vote_a==vote_b:
        return "agree" if vote_a!="overlap" else "neither"
    if vote_a=="overlap":
        return "FV only"
    if vote_b=="overlap":
        return "PEEC only"
    return "opposite"


def recorded(raw,replay,circuit,drive,plan,version,partial):
    results={}
    summary=[]
    for k,r in sorted(circuit.items()):
        f=raw/(k+".json")
        extra=replay/(k+".json")
        if not f.is_file():
            if not partial:
                raise ValueError("missing port receipt")
            continue
        first=read(f)
        rec=first
        if extra.exists():
            rec=read(extra)
            if (first["result"].get("hold")!="memory" or rec["recheck"]!=stamp(f)
                    or rec["key"]!=first["key"]):
                raise ValueError("unmatched memory check")
        lock=rec["key"]
        if (lock["file"]!=k or lock["program"]!=version or lock["board"]!=r["board"] or
                lock["case"]!=r["case"] or lock["plan"]!=plan):
            raise ValueError("unmatched native case")
        x=rec["result"]
        q=dict(board=r["board"],file=k,complete=x["complete"],
               first=first["result"]["complete"],rechecked=first is not rec,
               original_hold=first["result"].get("hold","" if first["result"]["complete"] else "numerical"),
               elapsed_s=first["seconds"]+(rec["seconds"] if first is not rec else 0.),
               peak_KiB=max(first["result"]["peak_KiB"],x["peak_KiB"]))
        if x["complete"]:
            cfg=drive[r["board"]]["loops"]["transient"]
            if ((x["net"],*x["terminals"])!=pins(cfg) or x["file"]!=k or x["board"]!=r["board"]):
                raise ValueError("unmatched electrode or board")
            seen=intervals(x)
            q.update(contact_profiles=len(seen),pitches_mm=" ".join(map(str,sorted(x["grid"]))),
                     maximum_residual_uohm=max(s["residual_uohm"] for s in x["samples"]),
                     maximum_energy_residual=max(s["energy"] for s in x["samples"]),
                     maximum_kcl_residual=max(s["kcl"] for s in x["samples"]))
        results[k]=x
        summary.append(q)
    return results,summary


def audit(grade,raw,reruns,client,out,partial):
    src=Path(__file__).parent
    cfg={}
    for declared in read(src/"terminals14.json").values():
        b=declared["name"]
        details=read(grade.parent/"fresh"/"enroll"/"data"/b/"checks.json")
        original=declared["loops"]["transient"]
        bound=details["loops"]["transient"]
        for leg in ("drive","receiver"):
            if original[leg]!=[k for _,a,c in bound[leg] for k in (a,c)]:
                raise ValueError("different declared current path")
        if any(bound[k]!=original[k] for k in ("current_A","di_dt_A_per_s")):
            raise ValueError("different operating case")
        cfg[b]=details
    files={}
    cases={}
    for prefix in ("both","edit"):
        for fn in sorted(grade.glob(prefix+"-*/judgments.json")):
            for r in validated(fn)["records"]:
                if not eligible(r):
                    continue
                k=r["file_sha"]
                if k in files and files[k]["case"]!=r["case"]:
                    raise ValueError("one layout across multiple stimuli")
                files[k]=r
                ident=r["board"]+"-"+str(r["seed"]) if prefix=="both" else fn.parent.name[5:]
                group=cases.setdefault((prefix,ident),{})
                if r["arm"] in group:
                    raise ValueError("duplicate owner")
                group[r["arm"]]=r
    version=[stamp(src/(n+".py")) for n in ("common_fv14","common_return14")]
    measured,costs=recorded(raw,reruns,files,cfg,stamp(grade/"plan/fieldplan.json"),version,partial)
    def compare(kind,key,left,right):
        a,b=[cases[kind,key][n] for n in (left,right)]
        f,g=[measured.get(r["file_sha"],{}) for r in (a,b)]
        ref=reference(a,b)
        extra=compare_fv(f,g)
        grid=support(paired(a))
        match=(grid is not None and grid==support(paired(b)) and
               grid==tuple(sorted(f.get("grid",[])))==tuple(sorted(g.get("grid",[]))))
        return dict(kind=kind,case=key,board=a["board"],seed=a["seed"],left=left,right=right,
                    first_file=a["file_sha"],second_file=b["file_sha"],same_grid=match,
                    peec=ref,fv=extra,status=answer(ref,extra))
    rows=[]
    launch=[]
    for (kind,name),records in sorted(cases.items()):
        owners={r["file_sha"]:k for k,r in sorted(records.items())}
        for a,b in combinations(sorted(owners.values()),2):
            rows.append(compare(kind,name,a,b))
    for label,kind in (("blank","both"),("r13","edit"),("r14","edit")):
        path=client/label/"directions.csv"
        if partial and not path.is_file():
            continue
        with path.open(newline="") as stream:
            for r in csv.DictReader(stream):
                if r["axis"]!=KEY:
                    continue
                v=compare(kind,r["case"],r["left"],r["right"])
                if v["peec"]!=r["reference"]:
                    raise ValueError("different independent measurement")
                launch.append(dict(v,package=label,local=r["local"],direct=r["observed"],
                      supplemental="held" if r["observed"]=="held" else verdict(r["local"],v["fv"])))
    out.mkdir()
    for name,data in (("drawings",costs),("cohort",rows),("client",launch)):
        if data:
            write(out/(name+".csv"),data)
    print(len(costs),"receipts for",len(files),"drawings",sum(v["complete"] for v in costs),"qualified")
    print("reference pairs",dict(Counter(r["status"] for r in rows)))
    for k in ("blank","r13","r14"):
        items=[v for v in launch if v["package"]==k]
        print(k,len(items),*[dict(Counter(v[f] for v in items)) for f in ("direct","supplemental")])


if __name__=="__main__":
    p=ArgumentParser()
    for k in ("grade","raw","reruns","client","out"):
        p.add_argument(k,type=Path)
    p.add_argument("--partial",action="store_true")
    audit(**vars(p.parse_args()))
