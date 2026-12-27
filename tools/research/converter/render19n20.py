# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched CPU comparisons annotated from the independent fine-grid solves."""
import csv
import json
from pathlib import Path
import sys
import render19n14 as draw
from render19n15 import compromise
from compare19n16 import AXES

TITLES=dict(buck6="XT30 buck",buck5="Terminal-block buck",boost5="Display boost",
            wide="Reversed terminals",shift="Shifted headers",north="Offset inputs",
            left="West headers",right="East headers",display="Offset display",
            inner="XT30, four layers",stack="Terminal block, four layers",westfit="West headers, 1 mm")


def render(out,name,choices,*,pitch=.14,suffix=""):
    pts={k:r["fine"] for k,r in choices.items()}
    tags=[]
    for arm in ("m19","m20"):
        options={k:p for k,p in pts.items() if k.startswith(arm+"-")}
        if not options:
            continue
        label="M19n."+arm[1:]
        k=compromise(options)
        tags.append((k,label))
        if arm=="m20":
            for axis,caption in (("loss.copper","loss"),("pickup.peak","pickup")):
                alt=min(options,key=lambda key:(options[key][axis],key))
                if options[alt][axis]<options[k][axis] and not any(a==alt for a,_ in tags):
                    tags.append((alt,label+" "+caption))
    if name=="inner":
        tags=[(k,"M19n.20   /   "+("incremental" if k.endswith("local") else "initial"))
              for k in sorted(pts,reverse=True)]
    elif suffix=="-comparison":
        tags=[(k,"M19n."+k[1:3]+("   /   field" if k.endswith("-hot") else "")) for k in pts]
    elif suffix=="-frontier":
        tags=[(k,"M19n."+k[1:3]) for k in sorted(pts,key=lambda k:(pts[k]["loss.copper"],k))]
    elif suffix=="-holdout":
        tags=[(k,"M19n."+k[1:3]) for k in sorted(pts)]
    elif suffix.startswith("-field"):
        tags=[(k,"M19n.20   /   "+("field" if k.endswith("hot") else "control"))
              for k in sorted(pts,reverse=True)]
    elif suffix=="-resumed":
        tags=[(k,"M19n."+k[1:3]+"   /   resumed") for k in sorted(pts)]
    if not tags:
        return []
    b=draw.load(str(out/(tags[0][0]+".kicad_pcb")))
    extents=list(b.outline)
    for k,_ in tags:
        board=draw.load(str(out/(k+".kicad_pcb")))
        extents.extend(p for f in board.footprints if f.pads for p in draw.courtyard(f,which="extent"))
    draw.left,draw.top,right,bot=draw.sh.union_all(extents).bounds
    draw.scale=min(1340/(right-draw.left),1370/(bot-draw.top))
    draw.H=round((bot-draw.top)*draw.scale)
    im=draw.Image.new("RGB",(1450*len(tags)+40,260+len(b.stackup.copper)*(draw.H+115)),"#F7F8F9")
    draw.d=draw.ImageDraw.Draw(im)
    title=TITLES.get(name,name)
    if suffix=="-frontier":
        title+="   /   Checked subset"
    draw.label(58,60,title,42)
    draw.label(im.width-55,60,f"{pitch:.2f} mm    /    Loss    /    Loop L    /    Peak pickup    /    Vias",28,draw.ink,"rm")
    for i,(k,label) in enumerate(tags):
        draw.panel(str(out/k),i,label+"    "+" ".join(k.split("-")[2:]),dict(choices[k],show_stack=True),peak=True)
    name+=suffix
    im.save(out/(name+".png"))
    im.thumbnail((2000,1600),draw.Image.Resampling.LANCZOS)
    im.save(out/(name+"-preview.png"))
    im.thumbnail((1050,750),draw.Image.Resampling.LANCZOS)
    im.save(out/(name+"-small.png"))
    return [k for k,_ in tags]


def resumed(out):
    """Show all clean specialist deliveries on a larger requested budget."""
    options={}
    for f in sorted(out.glob("*-p3.probe.json")):
        k=f.name.split(".")[0]
        check=json.loads((out/(k+".check.json")).read_text())
        if not check["eligible"] or not check["retained"] or check["errors"] or check["opens"]:
            raise ValueError(k)
        board=k.split("-")[1]
        series=json.loads(f.read_text())
        if series["pitches"][-1]!=.14:
            raise ValueError(k)
        options.setdefault(board,{})[k]=dict(fine={a:v[-1] for a,v in series["values"].items()})
    for board,choices in options.items():
        render(out,board,choices,suffix="-resumed")


def comparisons(out,winners):
    """Keep the nomination order fixed, including when the finer mesh reverses it."""
    missing={}
    for name,keys in winners.items():
        if not keys:
            continue
        absent=[k for k in keys if not (out/(k+".holdout.json")).exists()]
        if absent:
            missing[name]=absent
            continue
        options={}
        for k in keys:
            check=json.loads((out/(k+".check.json")).read_text())
            sample=json.loads((out/(k+".holdout.json")).read_text())
            if not check["eligible"] or sample["pitch"]!=.10 or k.split("-")[1]!=name:
                raise ValueError(k)
            options[k]=dict(fine=sample["values"])
        render(out,name,options,pitch=.10,suffix="-comparison")
    return missing


def checked_front(out):
    """Show the sampled finer frontier independently of the search nominations."""
    report=json.loads((out/"replay.json").read_text())["post_selection"]
    for board,group in report.items():
        options={}
        for key in group["front_010"]:
            sample=json.loads((out/(key+".holdout.json")).read_text())
            receipt=json.loads((out/(key+".check.json")).read_text())
            if sample["pitch"]!=.10 or not receipt["eligible"] or key.split("-")[1]!=board:
                raise ValueError(key)
            options[key]=dict(fine=sample["values"])
        render(out,board,options,pitch=.10,suffix="-frontier")


def main(out):
    with (out/"campaign.csv").open() as f:
        rows=list(csv.DictReader(f))
    winners={}
    for board in sorted({r["board"] for r in rows}):
        options={r["run"]+"-"+r["tag"]:dict(fine={a:float(r["fine."+a]) for a in AXES})
                 for r in rows if r["eligible"]=="True" and r["board"]==board and r["within_route_cpu"]=="True"}
        winners[board]=render(out,board,options)
    extra={}
    for f in out.glob("m20-inner-*.probe.json"):
        values=json.loads(f.read_text())["values"]
        extra[f.name.split(".")[0]]=dict(fine={a:v[-1] for a,v in values.items()})
    if extra:
        winners["inner"]=render(out,"inner",extra)
    (out/"winners.json").write_text(json.dumps(winners,indent=2))
    missing=comparisons(out,{k:v for k,v in winners.items() if k!="inner"})
    (out/"unchecked_nominees.json").write_text(json.dumps(missing,indent=2))
    if (out/"replay.json").exists():
        checked_front(out)
    # Keep post-selection meshes separate. Never compare dissimilar pitches.
    samples={}
    for f in sorted(out.glob("*.holdout.json")):
        key=f.name.split(".")[0]
        name=key.split("-")[1]
        result=json.loads(f.read_text())
        if result["pitch"]!=.10 or not json.loads((out/(key+".check.json")).read_text())["eligible"]:
            raise ValueError(key)
        samples.setdefault(name,{})[key]=dict(fine=result["values"])
    for name,options in samples.items():
        render(out,name,options,pitch=.10,suffix="-holdout")
    for f in (out/"heat").glob("*-hot.probe.json"):
        key=f.name.split(".")[0]
        control=key.removesuffix("-hot")+"-p0"
        if not json.loads((out/"heat"/(key+".check.json")).read_text())["eligible"]:
            raise ValueError(key)
        options={}
        for k in (key,control):
            series=json.loads((out/"heat"/(k+".probe.json")).read_text())["values"]
            options[k]=dict(fine={a:v[-1] for a,v in series.items()})
        render(out/"heat",key.split("-")[1],options,suffix="-field")
        post={}
        for k,base in ((key,out/"heat"),(control,out)):
            path=base/(k+".holdout.json")
            if path.exists():
                sample=json.loads(path.read_text())
                if sample["pitch"]!=.10:
                    raise ValueError(k)
                post[k]=dict(fine=sample["values"])
        if len(post)==2:
            render(out/"heat",key.split("-")[1],post,pitch=.10,suffix="-field-holdout")


if __name__=="__main__":
    main(Path(sys.argv[1]))
