# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Display matched finalists from independently verified KiCad geometry."""
from pathlib import Path
import json
import sys
import render19n14 as draw
from compare19n15 import read


def compromise(rows):
    keys=("loss.copper","loop_nH","pickup.peak")
    best={k:min(v[k] for v in rows.values()) for k in keys}
    def order(tag):
        r=rows[tag]
        diffs=[(r[k]-best[k])/(r[k]+best[k]) if r[k] else 0 for k in keys]
        return max(diffs),sum(diffs),tag
    return min(rows,key=order)


def render(base,out,name):
    rank=read(base/name/"rank.json")
    tags=[(base/name/rank["balanced"],"Archived balanced layout")]
    front=read(out/"results.json")["audit"][name]["projected_after"]
    for arm,label in (("old","M19n.14"),("new","M19n.15")):
        choices={}
        for f in out.glob(f"{arm}-{name}-*.axes.json"):
            data=read(f)
            if data:
                choices[f.name[:-len(".axes.json")]]=data[-1]
        if choices:
            survivors={k:v for k,v in choices.items() if k in front}
            if survivors:
                k=compromise(survivors)
                tags.append((out/k,label+"   /   seed "+k.split("-")[-1]))
            if arm=="new" and len(choices)>1:
                quiet=min(choices,key=lambda k:choices[k]["pickup.peak"])
                if all(path.name!=quiet for path,_ in tags):
                    tags.append((out/quiet,label+"   /   seed "+quiet.split("-")[-1]+"  ·  lower peak"))
    for path in sorted((out/"retry").glob(f"new-{name}-*.axes.json")):
        if read(path):
            tags.append((path.with_suffix("").with_suffix(""),"Separate retry   /   "+path.name.split("-")[-1][:4]))
    return panels(base,out,name,tags)


def panels(base,out,name,tags):
    b=draw.load(str(base/name/"human.kicad_pcb"))
    draw.left,draw.top,right,bot=draw.sh.union_all([b.outline[0]]+
        [p for f in b.footprints if f.pads for p in draw.courtyard(f,which="extent")]).bounds
    draw.scale=min(1340/(right-draw.left),1370/(bot-draw.top))
    draw.H=round((bot-draw.top)*draw.scale)
    im=draw.Image.new("RGB",(1450*len(tags)+40,490+2*draw.H),"#F7F8F9")
    draw.d=draw.ImageDraw.Draw(im)
    draw.label(58,60,dict(buck6="XT30 buck",buck5="Terminal-block buck",boost5="Display boost",wide="Reversed terminals",shift="Shifted headers")[name],43)
    draw.label(im.width-55,60,"Copper loss   /   Loop inductance   /   Peak pickup   /   Vias",30,draw.ink,"rm")
    for i,(p,label) in enumerate(tags):
        draw.panel(str(p),i,label,{},peak=True)
    im.save(out/(name+".png"))
    w=min(1850,im.width)
    im.resize((w,round(im.height*w/im.width)),draw.Image.Resampling.LANCZOS).save(out/(name+"-preview.png"))
    return [p.name for p,label in tags]


if __name__=="__main__":
    base,out=map(Path,sys.argv[1:])
    winners={n:render(base,out,n) for n in ("buck5","buck6","boost5")}
    (out/"winners.json").write_text(json.dumps(winners,indent=2))
