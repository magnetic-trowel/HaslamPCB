# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract matched ranges without inventing confidence, clearance or ranking."""
from pathlib import Path
import argparse
import csv
import math

import gates12 as gate
import lock10 as lock
from score10 import interval


def standalone(root, study, row, scope="paired"):
    """Require both original sealed terminals. Recover no FV axis here."""
    pitches=row["measurements"][scope]["probe_mm"]
    if len(set(pitches))!=2 or len(pitches)!=2:
        return {}
    samples=[]
    for p in pitches:
        path=root/row["job"]/("probe-"+str(p)+".json")
        point=gate.readpacket(path)
        stamp=point["binding"]
        if (stamp["job"]!=row["job"] or stamp["board"]!=row["board"]
                or stamp["fieldplan"]!=study["fieldplan"] or p!=point["pitch_mm"]):
            raise ValueError("stale probe")
        if "terminal" not in point:
            return {}
        samples.append(point)
    a,b=samples
    if (a["mesh_sha256"]==b["mesh_sha256"] or any(a[k]!=b[k] for k in
            ("inputs","stackup","window_mm")) or a["inputs"]["drives"]):
        raise ValueError("incompatible or non-DC grids")
    rows=[s["terminal"] for s in samples]
    metrics={}
    def add(name, values):
        metrics[name]={"peec":interval(list(values))}
    add("dc_W",(q["dc"]["loss_W"] for q in rows))
    add("max_drop_V",(max(q["dc"]["drop_V"].values()) for q in rows))
    add("concentration_A_mm2",(q["dc"]["concentration"]["loss_weighted_rms_A_mm2"] for q in rows))
    for name in a["inputs"]["sense"]:
        add("sense_V/"+name,(abs(q["dc"]["sense_V"][name]) for q in rows))
    for name,spec in a["inputs"]["loops"].items():
        drive=[q["loops"][name] for q in rows]
        add("loop_H/"+name,(q["drive"]["copper_H"] for q in drive))
        add("loop_area_mm2/"+name,(q["drive"]["moment"]["norm_mm2"] for q in drive))
        if "receiver" in spec:
            for key in ("copper_mutual_H","shared_ohm"):
                add(key+"/"+name,(abs(q["coupling"][key]) for q in drive))
    return metrics


def rows(root):
    study=gate.readpacket(root/"judgments.json")
    if study["manifest"]!=lock.read(root/"manifest.json")["manifest_sha256"]:
        raise ValueError("unbound judgment")
    thermal={}
    if (root/"heat.csv").exists():
        with (root/"heat.csv").open() as f:
            for r in csv.DictReader(f):
                thermal[r["board"],int(r["seed"]),r["arm"],r["artifact"]]=r
    for row in study["records"]:
        measurement=row["measurements"].get("paired")
        if not measurement:
            continue
        p=measurement["probe_mm"]
        common=dict(study=root.name,board=row["board"],seed=row["seed"],arm=row["arm"],
                    artifact=row["artifact_sha"],nominee=row["chosen"],strict=row["strict"],
                    human_as_saved=row.get("submitted_human"),paired_complete=measurement["complete"],
                    pitches_mm=" ".join(map(str,p)))
        for group in ("axes","electric","extra"):
            for key,methods in measurement[group].items():
                for method,d in methods.items():
                    yield dict(**common,group=group,key=key,method=method,**d)
        separate=standalone(root,study,row)
        for key,value in separate.items():
            matched=measurement["axes"].get(key,{}).get("peec")
            if matched is not None:
                if value["peec"]!=matched:
                    raise ValueError("PEEC readout differs")
            else:
                yield dict(**common,group="supplement-only",key=key,method="peec",**value["peec"])
        if thermal:
            warm=thermal[row["board"],row["seed"],row["arm"],row["artifact_sha"]]
            if warm["median"]:
                if list(map(float,[warm["pitch1"],warm["pitch2"]]))!=p:
                    raise ValueError("changed heat sampling")
                yield dict(**common,group="supplement-only",key="thermal_rise_K",
                           method="area-split" if warm["split"]=="True" else "area",
                           **{k:warm[k] for k in ("low","median","high","grid_span","contact_span")})


def export(roots,path):
    fields=["study","board","seed","arm","artifact","nominee","strict","human_as_saved",
            "paired_complete","pitches_mm","group","key","method","low","median","high","count",
            "grid_span","contact_span"]
    seen=set()
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for root in roots:
            if root.name in seen:
                raise ValueError("duplicate study")
            seen.add(root.name)
            for item in rows(root):
                lo,m,hi=(float(item[k]) for k in ("low","median","high"))
                if not (math.isfinite(lo) and lo<=m<=hi and math.isfinite(hi)):
                    raise ValueError("invalid numerical interval")
                w.writerow(item)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("path",type=Path)
    p.add_argument("roots",type=Path,nargs="+")
    a=p.parse_args()
    export(a.roots,a.path)
