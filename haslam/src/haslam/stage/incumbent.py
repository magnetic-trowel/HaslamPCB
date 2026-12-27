# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Re-admit prior routed artifacts only after replay on the current host."""
from collections import Counter
import json
from pathlib import Path
import shutil
import shapely as sh
from . import dispatch,mechanics


def compatible(a,b):
    def pins(board):
        return Counter((f.ref,f.lib_id,f.value,p.number,p.net,p.shape,tuple(p.size),
                        round(p.lx,5),round(p.ly,5)) for f in board.footprints for p in f.pads)
    def restrictions(board):
        return Counter((tuple(k.layers),k.tracks,k.vias,k.pads,k.copperpour,k.footprints,
                        k.outline.normalize().wkb) for k in board.keepouts)
    return (restrictions(a)==restrictions(b) and pins(a)==pins(b) and a.stackup==b.stackup and
            sh.union_all(a.outline).equals(sh.union_all(b.outline)))


def admit(root,tag,path,offers,expected):
    from .population import save,evaluate_member
    if dispatch.digest(path)!=expected:
        raise ValueError("modified incumbent")
    base=root/"in.kicad_pcb"
    a,b=map(dispatch.load,(base,path))
    if not compatible(a,b):
        raise ValueError("changed host contract")
    anchors=mechanics.anchor_parts(a)
    check=mechanics.inspect(b,anchors)
    selected={}
    for file in offers:
        m=json.loads(file.read_text())
        if not dispatch.measure(b,m)["retained"]:
            raise ValueError("lost specialist geometry")
        selected[m["source"]["cell"]]=file.name
    required={c["cell"] for c in json.loads((root/"dispatch.json").read_text())["cells"] if c.get("offers")}
    if not selected or not required.issubset(selected):
        raise ValueError("incomplete incumbent")
    d=root/tag
    if d.exists():
        if dispatch.digest(d/"out.kicad_pcb")!=expected:
            raise ValueError("incumbent collision")
    else:
        (d/"offers").mkdir(parents=True)
        shutil.copyfile(path,d/"out.kicad_pcb")
        for file in offers:
            shutil.copyfile(file,d/"offers"/file.name)
        for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
            if base.with_suffix(ext).exists():
                shutil.copyfile(base.with_suffix(ext),d/("out"+ext))
    save(d/"member.json",dict(tag=tag,selected=selected,input=dispatch.digest(base),
         retained=True,mechanical=check,output=expected,plane=False,focus=None,incumbent=True))
    return evaluate_member(root,tag)


def restore(root,archives):
    records={}
    for folder in archives:
        data=json.loads((folder/"population.json").read_text())
        for r in data["members"]:
            if r["tag"] not in data["front"] or r["output"] in records:
                continue
            d=folder/r["tag"]
            if d.resolve().parent!=folder.resolve():
                raise ValueError("invalid population member path")
            records[r["output"]]=admit(root,"keep-"+r["output"][:16],d/"out.kicad_pcb",
                list((d/"offers").glob("*.module.json")),r["output"])
            limits=data.get("bounds",{}).get(r["tag"],{})
            if limits:
                records[r["output"]]["uncertainty"]={k:(v[1]-v[0])/2 for k,v in limits.items()}
    return list(records.values())
