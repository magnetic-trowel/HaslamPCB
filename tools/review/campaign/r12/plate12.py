# SPDX-License-Identifier: GPL-3.0-or-later
"""Render two related engineering drawings directly from the sealed gallery."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont, ImageOps

from effects12 import bind,inspect_pair,packet
from referee.sheet12 import raster


LABELS={"unaided":"Unaided","r12":"Assisted","r11":"R11",
        "parent":"Routed input","control":"Plain review",
        "guided":"Guided review","deterministic":"Automatic edit",
        "native":"Unaided","hybrid":"Assisted","human":"Published reference"}


def illustration(root,group,board,seed,first,second,scope):
    grade=packet(root/"sealed12"/group/"judgments.json")
    heat=packet(root/"area12"/(group+"-balance.json"))
    sides=bind(grade,heat)
    gallery=root/"sealed12"/group/"gallery"
    images=json.loads((gallery/"pareto.json").read_bytes())
    if images["manifest"]!=grade["manifest"] or images["fieldplan"]!=grade["fieldplan"]:
        raise ValueError("mismatched labels")
    menu=[v for v in grade["records"] if v["board"]==board and v["seed"]==seed]
    def option(arm):
        if arm=="parent":
            parents=[r for r in menu if r["id"]=="input"]
            if len({s["job"] for s in parents})!=1:
                raise ValueError("ambiguous parent")
            return parents[0]
        choice,=[v for v in menu if v["arm"]==arm and v["chosen"]]
        return choice
    old,new=option(first),option(second)
    state,values=inspect_pair(new,old,scope,sides)
    if not values:
        raise ValueError("ineligible or no matched electrical comparison")
    data=[]
    def add(title,k,model,factor):
        items=sorted(key for key in values if key==k or key.startswith(k+"/"))
        if not items:
            return
        key=items[0]
        axis,verdict,a,b=values[key]
        if model not in a or model not in b or verdict=="unavailable":
            return
        if len(items)>1:
            title+=" · "+key[len(k)+1:]
        def fmt(v):
            return f'{factor*v[model]["median"]:.4g}'
        data.append((title,fmt(b),fmt(a),verdict))
    add("Copper loss    mW  ·  PEEC","dc_W","peec",1e3)
    add("Copper loss    mW  ·  finite volume","dc_W","wall",1e3)
    add("Current density    A/mm²  ·  RMS","concentration_A_mm2","peec",1.)
    add("Peak drop    mV","max_drop_V","peec",1.e3)
    add("Via loss    µW","copper/via_W","peec",1.e6)
    add("Loop inductance    nH","loop_H","peec",1.e9)
    add("Mutual inductance    pH  ·  magnitude","copper_mutual_H","peec",1.e12)
    add("Shared resistance    µΩ","shared_ohm","peec",1.e6)
    add("Receiver coupling    fF  ·  coverage","victim_F","coverage",1.e15)
    add("Exterior charge per volt    fF","world_F","coverage",1.e15)
    add("Board rise    K  ·  primary","thermal_rise_K","steady",1.)
    add("Board rise    K  ·  supplemental","cut_cell_K","area",1.)
    width,height=1632,1150+len(data)*58
    canvas=Image.new("RGB",(width,height),"#f2f6f6")
    pen=ImageDraw.Draw(canvas)
    def text(x,y,label,size=26,*,bold=False,color="#12303a",maxlen=1500):
        font="DejaVuSans"+("-Bold" if bold else "")
        while size>=15:
            face=ImageFont.truetype(font+".ttf",size)
            if pen.textlength(label,font=face)<=maxlen:
                pen.text((x,y),label,font=face,fill=color)
                return
            size-=1
        raise ValueError("unreadable label")
    teal="#006760"
    text(46,30,"HASLAMPCB   /   R12     ·     INDEPENDENT COMPARISON",23,bold=True,color=teal)
    fields="primary" if state["complete"]!="held" and scope=="nominal" else "supplemental"
    text(44,76,board.title()+"   /   "+LABELS[first]+" and "+LABELS[second],47,bold=True)
    grids=old["measurements"][scope]["probe_mm"]
    text(46,151,f'Seed {seed}    ·    {grids[0]:g} and {grids[1]:g} mm field grids    ·    {fields} evidence    ·    Saved geometry',25)
    with TemporaryDirectory() as tmp:
        for i,(role,record) in enumerate(((first,old),(second,new))):
            info=images["images"][record["artifact_sha"]]
            src=gallery/"boards"/info["filename"]
            if (info["board"]!=board or not src.resolve().is_relative_to(gallery.resolve())
                    or sha256(src.read_bytes()).hexdigest()!=info["sha256"]):
                raise ValueError("different illustration")
            png=Path(tmp)/"art.png"
            raster(src.read_text(),png,info["width"],info["height"])
            photo=ImageOps.contain(Image.open(png).convert("RGB"),(741,582),Image.Resampling.LANCZOS)
            x=46+782*i
            pen.rounded_rectangle((x,215,x+757,817),16,fill="#0b1926")
            canvas.paste(photo,(x+(757-photo.width)//2,215+(602-photo.height)//2))
            count=sum(v["via"] for v in record["inventory"].values())
            text(x,834,LABELS[role]+f'    ·    {count} vias',30,bold=True,color=teal)
    text(46,890,"Orange front     ·     Cyan back     ·     Gold pads     ·     Purple inner copper where present",23,color="#426069")
    for x,v in zip((52,790,1050,1324),("Probe",LABELS[first],LABELS[second],"Right vs left")):
        text(x,955,v,24,bold=True,maxlen=250)
    for i,row in enumerate(data):
        y=1004+i*58
        if i%2==0:
            pen.rectangle((44,y-8,1587,y+48),fill="#ffffff")
        for column,(x,v) in enumerate(zip((52,790,1050,1324),row)):
            text(x,y,v,27,bold=column==3,maxlen=717 if not column else 239,
                 color=teal if column==3 else "#12303a")
    text(46,height-122,"Medians under the declared test loads. Directions require separation across like models. Overlap is unresolved.",23)
    text(46,height-80,"Supplemental heat uses cut cells. Charge is a field proxy. No product or emissions qualification.",23)
    return canvas


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("group")
    p.add_argument("board")
    p.add_argument("seed",type=int)
    for k in ("first","second"):
        p.add_argument(k,choices=LABELS)
    p.add_argument("output",type=Path)
    p.add_argument("--scope",choices=["nominal","paired","nominated","all"],default="nominal")
    args=p.parse_args()
    plate=illustration(args.root,args.group,args.board,args.seed,args.first,args.second,args.scope)
    with args.output.open("xb") as f:
        plate.save(f,format="PNG")
