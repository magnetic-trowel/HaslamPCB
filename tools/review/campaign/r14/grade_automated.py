# SPDX-License-Identifier: GPL-3.0-or-later
"""Alternate two-grid evidence among generated candidates. Never includes the human."""
from argparse import ArgumentParser
import csv
import math
from pathlib import Path
import grade_evidence as ev
import gates12 as gate
import lock10 as lock


def rows(root):
    path=root/"judgments.json"
    study=gate.readpacket(path)
    heat=gate.readpacket(root/"balance-split.json")
    if (study["manifest"]!=lock.read(root/"manifest.json")["manifest_sha256"]
            or heat["primary"]!=study["manifest"]):
        raise ValueError("unbound study")
    related={(a["id"],a["seed"],a["arm"]):a for a in heat["records"]}
    pitches=None
    for r in study["records"]:
        m=r["measurements"].get("all")
        if r["arm"]=="human" or not r["strict"] or not m:
            continue
        p=m["probe_mm"]
        if len(p)!=2 or len(set(p))!=2:
            continue
        if pitches is not None and p!=pitches:
            raise ValueError("different pitch sets")
        pitches=p
        h=related[r["id"],r["seed"],r["arm"]]
        if h["job"]!=r["job"] or h["artifact"]!=r["artifact_sha"]:
            raise ValueError("inconsistent thermal identity")
        scope=h["scopes"]["all"]
        if scope["pitches"]!=p:
            raise ValueError("inconsistent thermal mesh")
        common=dict(study=root.name,board=r["board"],seed=r["seed"],arm=r["arm"],
                    artifact=r["artifact_sha"],pitches_mm=" ".join(map(str,p)),
                    scope="generated-only",complete=m["complete"])
        for group in ("axes","electric","extra"):
            for key,methods in m[group].items():
                for method,d in methods.items():
                    yield dict(**common,group=group,key=key,method=method,**d)
        for key,methods in ev.standalone(root,study,r,"all").items():
            current=m["axes"].get(key,{}).get("peec")
            if current is not None and current!=methods["peec"]:
                raise ValueError("PEEC readout differs")
            if current is None:
                yield dict(**common,group="supplement-only",key=key,method="peec",**methods["peec"])
        if scope.get("secondary"):
            yield dict(**common,group="supplement-only",key="thermal_rise_K",
                       method="area-split" if scope["includes_split"] else "area",
                       **scope["secondary"])


def export(path,roots):
    fields=["study","board","seed","arm","artifact","pitches_mm","scope","complete",
            "group","key","method","low","median","high","count","grid_span","contact_span"]
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for root in roots:
            for item in rows(root):
                lo,m,hi=(item[k] for k in ("low","median","high"))
                if not all(map(math.isfinite,(lo,m,hi))) or not lo<=m<=hi:
                    raise ValueError("unusable interval")
                w.writerow(item)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("roots",type=Path,nargs="+")
    args=p.parse_args()
    export(args.out,args.roots)
