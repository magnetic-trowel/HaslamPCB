# SPDX-License-Identifier: GPL-3.0-or-later
"""Pair only the named supports. No transfers between support groups or cohorts."""
import csv
from collections import defaultdict
from pathlib import Path
import sys

from paired21 import AXES, PAIRS, DC, compare, save


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def run(root,files):
    veto={r["artifact"] for r in read(root/"paired-gates.csv") if r["anchors"]=="False"}
    bands=defaultdict(dict)
    support=defaultdict(list)
    for path in files:
        for r in read(path):
            arm = r["arm"]
            if r["artifact"] in veto or r["study"]=="both-camera":
                continue
            if (r["human_as_saved"] if arm=="human" else r["strict"])!="True":
                continue
            if arm=="human" and r["scope"]!="paired":
                continue
            slot=r["study"],r["board"],r["seed"],r["key"]
            support[r["study"],r["seed"],arm,r["key"]].append(r)
            method=r["method"]
            mesh=r["fv_mm"] if method in DC[1:] else r["pitches_mm"]
            band=tuple(float(r[k]) for k in ("low","median","high"))+(mesh,)
            found=bands[slot].setdefault(arm,{})
            if method in found and found[method]!=band:
                raise ValueError("conflicting tables")
            if mesh:
                found[method]=band
    out=[]
    for (study,board,seed,key),arms in sorted(bands.items()):
        methods = []
        if key in AXES:
            methods.append(AXES[key])
            if AXES[key]==DC:
                methods.append(DC[1:])
            if key=="thermal_rise_K":
                methods.append(("area",))
        if key.startswith("victim_F/"):
            methods.append(("panel","coverage"))
        edits=tuple((p+kind,base) for p in ("retry","hybrid","capacity2")
                    for kind in ("combined","local","guarded","balanced") for base in (p,"human"))
        for a,b in PAIRS+edits+(("capacity","human"),("fit","human"),("raw","human"),
                                ("hybrid","retry"),("capacity2combined","hybridcombined")):
            if a not in arms or b not in arms:
                continue
            for required in methods:
                x,y=arms[a],arms[b]
                result=compare(x,y,required)
                if result=="missing" or (b=="human" and any(
                        r["scope"]!="paired" for r in support.get((study,seed,a,key),())
                        if r["method"] in required and r["method"] not in DC[1:])):
                    continue
                m=required[0]
                out.append(dict(study=study,board=board,seed=seed,trial=a,control=b,
                                key=key,methods=" ".join(required),direction=result,
                                display_method=m,trial_median=x[m][1],control_median=y[m][1],
                                mesh_mm=x[m][-1]))
    return out


if __name__=="__main__":
    root=Path(sys.argv[1])
    files=[Path(p) for p in sys.argv[3:]]
    save(Path(sys.argv[2]),run(root,files))
