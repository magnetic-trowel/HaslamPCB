# SPDX-License-Identifier: GPL-3.0-or-later
"""Sensitivity only. Keep matched field meshes and evaluate refined FV separately."""
import csv
import math
from pathlib import Path
import sys

import grade21
import gates12 as g
import lock10 as lock
import grade_contacts as cv
import grade_evidence
import rate12 as rate
from verify import plain


def rows(root):
    folder=root.parent/"plan"
    plan=g.pin(folder)
    expected=grade21.HEADER
    if root.parent.parent.name=="mount":
        expected="b6b445a3f1ed2e37d8a3c564aa84ff03f6215c3d4f0818d379b6e1a61435a6d5"
    if lock.digest(plan)!=expected:raise ValueError("unexpected field plan")
    study=g.readpacket(root/"judgments.json")
    ledger=g.frozen(root,root/"audit.json")
    if study["manifest"]!=lock.read(root/"manifest.json")["manifest_sha256"] or study["fieldplan"]!=expected:
        raise ValueError("unbound judgment")
    sources=lock.read(folder/"sources.json")
    saved={(r["board"],r["seed"],r["arm"]):r for r in study["records"]}
    if len(saved)!=len(ledger):raise ValueError("repeated judgment")
    thermal={}
    if (root/"heat.csv").exists():
        proof=g.readpacket(root/"balance-split.json")
        if proof["primary"]!=study["manifest"]:
            raise ValueError("changed area study")
        for v in proof["records"]:
            key=v["board"],v["seed"],v["arm"]
            match=saved[key]
            if v["id"]!=match["id"] or v["job"]!=match["job"] or v["artifact"]!=match["artifact_sha"]:
                raise ValueError("changed area identity")
            details=v["scopes"].get("all",{})
            d=details.get("secondary")
            if not d or not v["strict"] or v["arm"]=="human":continue
            if not all(math.isfinite(t) and t>=0 for t in d.values()):raise ValueError("invalid heat value")
            thermal["all",key]=dict(group="supplement-only",key="thermal_rise_K",
                                    method="area-split" if details.get("includes_split") else "area",
                                    artifact=v["artifact"],pitches_mm=" ".join(map(str,details["pitches"])),**d)
        for r in grade_evidence.rows(root):
            if r["group"]=="supplement-only" and r["key"]=="thermal_rise_K":
                thermal["paired",(r["board"],r["seed"],r["arm"])]=r
    for row,rec in ledger:
        board=rec["board"]
        label=board,rec["seed"],rec["arm"]
        info=saved[label]
        support=g.readpacket(root/"support"/(board+".json"))
        if (support["fieldplan"]!=expected or support["program"]!=lock.sha(g.__file__) or
                support["lock"]!=lock.digest([r for _,r in ledger if r["board"]==board])):
            raise ValueError("unbound support")
        prior=rate.one(root,folder,row,rec,plan,support,sources[board])
        if plain(prior)!=info:raise ValueError("original judgment changed")
        if not (info["submitted_clean"] if rec["arm"]=="human" else info["strict"]):continue
        binding,_=cv.identity(row,rec,root,folder)
        path=root.parent/"contacts"/(lock.digest(binding)+".json")
        pkt=g.readpacket(path)
        if pkt["binding"]!=binding or pkt["axes"]!=(rate.s.finite_volume(pkt["dc"]) if pkt["dc"]["complete"] else {}):
            raise ValueError("changed FV")
        home=root/rec["job"]
        native=rate.r.read_cached(home,plan["native"],rec["job"],"native")
        measurements=info["measurements"]
        scope="paired"
        if (not measurements.get("paired",{}).get("probe_mm") and
                rec["arm"]!="human" and len(measurements.get("all",{}).get("probe_mm",[]))==2):
            scope="all"
        original=measurements.get(scope,{})
        pitches=original.get("probe_mm",[])
        points=[g.readpacket(home/f"probe-{p}.json") for p in pitches]
        updated=rate.recalc(native,pkt["dc"],points,info["strict"] and rec["arm"]!="human",sources[board])
        if updated["electric"]!=original.get("electric",{}):raise ValueError("changed charge")
        if scope in measurements and pkt["axes"]:
            for key,value in grade_evidence.standalone(root,study,info,scope).items():
                if updated["axes"][key]["peec"]!=value["peec"]:raise ValueError("changed field")
        common=dict(study=root.name,board=board,seed=rec["seed"],arm=rec["arm"],
                    artifact=info["artifact_sha"],nominee=info["chosen"],strict=info["strict"],
                    human_as_saved=info.get("submitted_human"),paired_complete=measurements.get("paired",{}).get("complete",False),scope=scope,
                    pitches_mm=" ".join(map(str,pitches)),fv_mm=" ".join(map(str,pkt["dc"]["pitches_mm"])),
                    sensitivity_complete=updated["complete"],fv_complete=bool(pkt["axes"]),
                    job=rec["job"],pcb_sha256=binding["pcb"],contact_sha256=lock.sha(path))
        for group in ("axes","electric","extra"):
            for key,methods in updated[group].items():
                for method,d in methods.items():
                    yield dict(**common,group=group,key=key,method=method,**d)
        if (scope,label) in thermal:
            other=thermal[scope,label]
            if other["artifact"]!=common["artifact"] or other["pitches_mm"]!=common["pitches_mm"]:
                raise ValueError("changed heat support")
            yield dict(**common,**{k:other[k] for k in ("group","key","method","low","median","high","grid_span","contact_span")})


def export(dest,roots):
    keys=["study","board","seed","arm","artifact","nominee","strict","human_as_saved","paired_complete",
          "pitches_mm","group","key","method","low","median","high","count","grid_span","contact_span",
          "fv_mm","sensitivity_complete","fv_complete","job","pcb_sha256","contact_sha256","scope"]
    seen=set()
    with dest.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=keys)
        w.writeheader()
        for root in roots:
            for row in rows(root):
                k=tuple(row[t] for t in ("study","board","seed","arm","group","key","method"))
                if k in seen:raise ValueError("duplicate axis")
                seen.add(k)
                a,b,c=map(float,(row["low"],row["median"],row["high"]))
                if not (math.isfinite(a) and a<=b<=c and math.isfinite(c)):
                    raise ValueError("invalid interval")
                w.writerow(row)
    print(len(seen),lock.sha(dest))


if __name__=="__main__":
    export(Path(sys.argv[1]),[Path(d).resolve() for d in sys.argv[2:]])

