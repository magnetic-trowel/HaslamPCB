# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw small multiples from signed field rows and native vector artwork."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import re

from edits14 import validated
from copper14 import collect as qualified

NAMES={"human":"Published human","raw":"Astra · first","retry":"Astra · revision",
       "fit":"R13 · first","hybrid":"R13 · revision","capacity":"R14 · first",
       "capacity2":"R14 · revision","parent":"Original route","astra-plain":"Astra edit",
       "astra-origin":"Astra edit with context","r13-forecast":"R13 · loss forecast",
       "r14-forecast":"R14 · loss forecast","r14-quiet":"R14 · quiet proposal",
       "r14-joint":"R14 · joint proposal","model-plain-extended":"Astra + R14 extension",
       "model-plain-projected":"Astra + R14 subset","alternate":"R14 · alternate",
       "autonomous":"Software only","instruct":"Instructed Astra","both":"Instructed + R14"}

FIELDS={
 "loss":("Copper",1e6,"µW","dc_W","peec"),
 "j":("Concentration",1,"A/mm²","concentration_A_mm2","peec"),
 "drive":("Drive loop",1e9,"nH","loop_H","peec"),
 "pickup":("Mutual",1e9,"nH","copper_mutual_H","peec"),
 "sense":("Sense",1e6,"µV","sense_V","peec"),
 "heat":("Board rise",1,"K","thermal_rise_K","steady"),
 "charge":("Victim",1e15,"fF","victim_F","panel"),
 "escape":("Exterior",1e12,"pF","world_F","panel"),
 "drop":("Drop",1e6,"µV","max_drop_V","peec"),
}


def value(q,selector):
    field,_,key=selector.partition("=")
    title,scale,unit,prefix,method=FIELDS[field]
    section="electric" if method=="panel" else "axes"
    readings=[m[method] for name,m in q.get(section,{}).items() if method in m and
              (name==key if key else prefix==name.partition("/")[0])]
    if key and key.partition("/")[0]!=prefix:
        raise ValueError("wrong physical axis")
    if not readings:
        return title,"—"
    if len(readings)!=1:
        raise ValueError(f"specify one probe for {prefix}")
    r=readings[0]
    if r["count"]<2 or len(set(q.get("probe_mm") or []))<2:
        return title,"—"
    x,y=r["low"]*scale,r["high"]*scale
    return title,f"{x:.4g}–{y:.4g} {unit}"


def artwork(svg,i,x,y,w,h):
    # Place the referee's native top view without rotation or independent
    # rescaling between the axes. Namespace its clipping and text IDs.
    desc,_,body=svg.partition(">")
    a,b,c,d=map(float,re.search(r'viewBox="([^"]+)"',desc)[1].split())
    zoom=min(w/c,h/d)
    body=body.rsplit("</svg>",1)[0]
    if re.search(r'<(?:script|image|foreignObject)\b|\shref=|\bon\w+=',body,re.I):
        raise ValueError("unexpected active content in vector drawing")
    body=body.replace('id="',f'id="b{i}-').replace("url(#",f"url(#b{i}-")
    return (f'<g transform="translate({x+(w-c*zoom)/2} {y+(h-d*zoom)/2}) '
            f'scale({zoom}) translate({-a} {-b})">{body}</g>')


def label(x,y,text,size,color="#142d35",bold=False,right=False):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{"end" if right else "start"}" '
            f'font-family="DejaVu Sans">{escape(text)}</text>')


def render(study,seed,arms,fields,title):
    signed=validated(study/"judgments.json")
    lookup={x["arm"]:x for x in signed["records"] if int(x["seed"])==seed}
    rows=[lookup[a] for a in arms]
    if not 2<=len(rows)<=4 or len(set(arms))!=len(rows):
        raise ValueError("use two to four distinct offers")
    if len({r["case"] for r in rows})!=1 or len({r["board"] for r in rows})!=1:
        raise ValueError("different circuit/probe set")
    for r in rows:
        if not r["strict"] and not (r["arm"]=="human" and r["submitted_clean"] and r["mechanical"]):
            raise ValueError("unverified artwork")
    probes=[r["measurements"]["paired"] for r in rows]
    supports={tuple(v.get("probe_mm") or []) for v in probes}
    if len(supports)!=1 or len(set(next(iter(supports))))<2:
        raise ValueError("incompatible supports")
    grid=", ".join(f"{v:g}" for v in next(iter(supports)))
    board=rows[0]["board"].title()
    col=624 if len(rows)<=3 else 510
    width=col*len(rows)+36
    aux = "aux" in fields
    auxiliary = {}
    if aux:
        for v in qualified(study):
            if v["seed"] != seed:
                continue
            key = v["artifact_sha"], v["arm"]
            if key in auxiliary:
                raise ValueError("duplicate drawing")
            auxiliary[key] = v
    height=710+len(fields)*45
    figures=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             f'<rect width="{width}" height="{height}" fill="#edf3f3"/>',
             label(30,45,title,30,bold=True),
             label(width-30,45,f"{board}  /  {seed}",23,right=True),
             label(30,84,"Top copper in orange  ·  Bottom in cyan  ·  Inner layers in violet  ·  Component outlines in white",20)]
    for i,(r,q) in enumerate(zip(rows,probes)):
        arm=r["arm"]
        x=30+i*col
        w=col-24
        state="strict" if r["strict"] else "as saved"
        figures.extend([f'<rect x="{x}" y="106" width="{w}" height="{height-222}" fill="white"/>',
                        label(x+15,143,NAMES.get(arm,arm),24,bold=True),
                        label(x+w-15,143,state,19,"#11654d" if r["strict"] else "#854c1a",right=True),
                        f'<rect x="{x}" y="160" width="{w}" height="405" fill="#091826"/>'])
        file=study/"gallery"/"boards"/(r["artifact_sha"][:24]+".svg")
        figures.append(artwork(file.read_text(),i,x+5,165,w-10,395))
        for j,key in enumerate(fields):
            if key == "aux":
                data = auxiliary[r["artifact_sha"], arm]
                name, number = "Aux. board rise", "—"
                if "aux_rise_K_low" in data:
                    low, high = data["aux_rise_K_low"], data["aux_rise_K_high"]
                    number = f"{low:.4g}–{high:.4g} K"
            else:
                name,number=value(q,key)
            y=598+j*45
            figures.extend([label(x+15,y,name,21),label(x+w-15,y,number,21,bold=True,right=True)])
    note = ("Auxiliary heat uses a separate contact and area sensitivity test. It cannot clear a primary hold."
            if aux else "Ranges over the tested grids  ·  Missing values shown as —")
    figures.extend([label(30,height-72,f"Field pitches {grid} mm  ·  {note}",17 if aux else 20),
                    label(30,height-33,"Strict requires clean native checks and stable refill. As saved denotes a changed refill. No combined score.",19),
                    "</svg>"])
    return "".join(figures)


def main(study,seed,out,title,fields,arms):
    import ctypes as lib
    from ctypes.util import find_library
    # Use the same system renderer as the referee, with no browser.
    svg=lib.CDLL(find_library("rsvg-2"))
    cairo=lib.CDLL(find_library("cairo"))
    ptr=lib.c_void_p
    txt=lib.c_char_p
    num=lib.c_int
    def func(dll,name,returns,*args):
        fn=getattr(dll,name)
        fn.argtypes=list(args)
        fn.restype=returns
        return fn
    s=render(study,seed,arms,fields.split(","),title)
    out.parent.mkdir(exist_ok=True,parents=True)
    out.with_suffix(".svg").write_text(s,encoding="utf8")
    src=s.encode()
    width,height=map(int,re.search('width="([0-9]+)" height="([0-9]+)"',s).groups())
    handle=func(svg,"rsvg_handle_new_from_data",ptr,txt,lib.c_size_t,ptr)(src,len(src),None)
    if not handle:
        raise ValueError("malformed vector")
    surface=func(cairo,"cairo_image_surface_create",ptr,num,num,num)(0,width,height)
    ctx=func(cairo,"cairo_create",ptr,ptr)(surface)
    try:
        draw=func(svg,"rsvg_handle_render_cairo",num,ptr,ptr)
        write=func(cairo,"cairo_surface_write_to_png",num,ptr,txt)
        if not draw(handle,ctx) or write(surface,str(out.with_suffix(".png")).encode()):
            raise ValueError("render failed")
    finally:
        func(cairo,"cairo_destroy",None,ptr)(ctx)
        func(cairo,"cairo_surface_destroy",None,ptr)(surface)
        func(svg,"g_object_unref",None,ptr)(handle)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("study",type=Path)
    p.add_argument("seed",type=int)
    p.add_argument("out",type=Path)
    p.add_argument("title")
    p.add_argument("fields")
    p.add_argument("arms",nargs="+")
    main(**vars(p.parse_args()))
