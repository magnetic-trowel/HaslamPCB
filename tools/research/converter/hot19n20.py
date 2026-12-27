# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Isolate the later-generation field weighting on a frozen local mutation."""
from pathlib import Path
import shutil
import sys
from audit19n20 import refine
from check19n16 import check,save
from compare19n16 import read
from haslam.stage import dispatch,shared,field_search


def run(source,work,*,follow=None):
    root=work/source.name
    out=work/"checked"
    out.mkdir(exist_ok=True,parents=True)
    board=source.name.split("-")[1]
    pins=Path("sources")/board/"human.kicad_pcb"
    (work/pins.parent).mkdir(exist_ok=True,parents=True)
    shutil.copyfile(source.parent/pins,work/pins)
    shutil.copyfile(source/"in.kicad_pcb",work/pins.parent/"in.kicad_pcb")
    root.mkdir()
    first=read(source/(follow or "p0")/"member.json")
    parent=follow or first["parent"] or "p0"
    for name in ("in.kicad_pcb","dispatch.json","plane.kicad_pcb","switching.sqlite",parent):
        f=source/name
        if f.is_dir():
            shutil.copytree(f,root/name)
        elif f.exists():
            shutil.copyfile(f,root/name)
    row=read(root/parent/"fitness.json")
    if row["output"]!=(first["parent_sha"] if first["parent"] and not follow else first["output"]):
        raise ValueError("changed control")
    field=field_search.Search(root).evaluate(row)["field"]
    widths=field_search.widths(dispatch.load(root/parent/"out.kicad_pcb"),field)
    r=shared.local(root,"hot",row,first["seed"]+int(bool(follow)),first["seconds"],
                   growth=first.get("local",{}).get("growth",True),field=field)
    key=out/(root.name+"-hot")
    save(key.with_suffix(".use.json"),dict(nonunit=sum(w!=1 for w in widths),tracks=len(widths),
         control=first["output"],result=r and r["output"],local=r and r["local"]))
    if r:
        c=check(root,root/"hot",out)
        save(key.with_suffix(".check.json"),c)
        if c["eligible"]:
            refine(key,source.parent/"checked")


def resume(source,work):
    """Check the normal scheduler against a cold-parent isolated edit."""
    from campaign19n20 import cpu
    from haslam.stage import population
    first=read(source/"p0/member.json")
    if first["parent"] or (source/"p2").exists():
        raise ValueError("expected a two-slot cold start")
    root=work/"resume"/source.name
    shutil.copytree(source,root)
    start=cpu()
    population.evolve(root,3,first["seed"],75,trials=12)
    elapsed=cpu()-start
    r=read(root/"p2/fitness.json")
    p=root/"p2/out.kicad_pcb"
    test=work/source.name/"hot/out.kicad_pcb"
    save(root.with_suffix(".json"),dict(cpu=elapsed,output=dispatch.digest(p),comparison=dispatch.digest(test),
        same=p.read_bytes()==test.read_bytes(),axes=r.get("axes"),local=r.get("local"),
        parent=r["parent"],opens=r["opens"],errors=r["errors"]))


if __name__=="__main__":
    operation=resume if sys.argv[1]=="--resume" else run
    kwargs=dict(follow=sys.argv[2]) if sys.argv[1]=="--follow" else {}
    operation(*map(lambda v:Path(v).resolve(),sys.argv[-2:]),**kwargs)
