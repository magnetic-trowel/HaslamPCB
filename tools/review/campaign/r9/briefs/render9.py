# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Side-by-side inspection of saved layout snapshots. No edits, refills or ranking."""
import argparse
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import shapely as sh

from haslam.board.geom import track_line
from haslam.board.transform import courtyard, flip_layer, place_geom
from haslam.place.legalize import hole_shape, pad_shape
from haslam.review.fills import read_saved_copper

PAPER, WHITE, INK, DIM = "#eef2f4", "#ffffff", "#10283b", "#486476"
BOARD, TOP, BACK, PART, INNER = "#0c2031", "#f36c39", "#20b9ee", "#ffe198", "#bd93fe"
PALE, WARNING = "#d8e4e9", "#993622"
WIDTH, MARGIN, GAP, SS = 2360, 48, 22, 2


@lru_cache(None)
def face(size, bold=False):
    return ImageFont.truetype("DejaVuSans"+("-Bold" if bold else "")+".ttf", size)


def line(draw, x, y, text, size, bold=True, color=INK, anchor="lm", max_width=None):
    if max_width:
        while size > 12 and face(size,bold).getlength(text)>max_width:
            size -= 1
        if face(size,bold).getlength(text)>max_width:
            raise ValueError("label too long for panel")
    draw.text((x,y),text,anchor=anchor,font=face(size,bold),fill=color)


def wrap(text, width, size):
    rows, row = [], ""
    for word in text.split():
        if row and face(size).getlength(row+" "+word)>width:
            rows.append(row)
            row = ""
        row = (row+" "+word).strip()
    return rows+([row] if row else [])


@dataclass
class Scene:
    board: object
    digest: str
    layers: list
    inks: list
    refs: list
    holes: list
    pins: dict
    absent: int
    notes: int


def scene(path):
    saved,b = read_saved_copper(path,with_board=True)
    layers = b.stackup.copper
    outline = sh.union_all(b.outline)
    if outline.is_empty or not outline.is_valid:
        raise ValueError("valid board outline required")
    pours = {k:[] for k in layers}
    traces = {k:[] for k in layers}
    pads, rings, holes, refs, pins, bodies = [], [], [], [], {}, []
    for row in saved.layers:
        if row.status=="unavailable":
            raise ValueError("ambiguous zone fill")
        pours[row.layer].extend(row.polygons)
    if saved.layers and not any(pours.values()):
        raise ValueError("no saved zone fill, supply the refilled board")
    for layer_shapes in (saved.artwork,*b.copper.values()):
        for layer,items in layer_shapes.items():
            if layer in pours:
                pours[layer].extend(items)
    for track in b.tracks:
        traces[track.layer].append(track_line(track,tol=.0005).buffer(track.width/2))
    for fp in b.footprints:
        def place(shape):
            return place_geom(shape,fp.x,fp.y,fp.rot,fp.side)
        for name,shapes in fp.graphics.items():
            layer = flip_layer(name,len(layers)) if fp.side=="B" else name
            if layer in pours:
                pours[layer].extend(place(x) for x in shapes)
        centers=[]
        for p in fp.pads:
            hole=hole_shape(p)
            if hole is not None:
                holes.append(place(hole))
            if p.kind=="np_thru_hole":
                continue
            for layer in (k for k in layers if k in p.layers):
                pad=place(pad_shape(p,layer))
                pads.append(pad)
                pins.setdefault(fp.ref+"."+p.number,[]).append(pad)
                if not p.layer_shapes:
                    break
            centers.append((p.x,p.y))
        if fp.ref and centers:
            center=sh.MultiPoint(centers).centroid
            refs.append((fp.ref,center.x,center.y))
            if len(centers)>1:
                bodies.extend(courtyard(fp,which="extent"))
    for via in b.vias:
        point=sh.Point(via.x,via.y)
        rings.append(point.buffer(via.size/2))
        holes.append(point.buffer(via.drill/2))

    def channel(k,front,back,inner):
        return front if k=="F.Cu" else back if k=="B.Cu" else inner
    inks=[]
    for k in reversed(layers):
        inks.append((pours[k],channel(k,"#c44d2a","#1a6593","#7251a6"),158))
    for k in reversed(layers):
        inks.append((traces[k],channel(k,TOP,BACK,INNER),240))
    inks += [(bodies,PART,35), (pads,PART,235), (rings,"#fff0c9",255)]
    return Scene(outline,saved.board_sha256,layers,inks,refs,holes,pins,
                 sum(row.status=="absent" for row in saved.layers),len(saved.warnings))


def labels(refs, blocked, width, height, size):
    """Nearest clear candidate, avoiding labels, holes and other reference centers."""
    import itertools

    allocated=[]
    plan=[]
    def overlaps(a,b):
        x,y,u,v = a
        l,t,r,d = b
        return x<r and u>l and y<d and v>t
    for ref,x,y in sorted(refs,key=lambda a:(-len(a[0]),a[0])):
        half=math.ceil(face(size*SS,True).getlength(ref)/(2*SS))+5
        tall=math.ceil(.55*size)+2
        others=[(u-3,v-3,u+3,v+3) for r,u,v in refs if r!=ref]
        def fits(cx,cy):
            area=(cx-half-2,cy-tall-2,cx+half+2,cy+tall+2)
            if area[0]<0 or area[1]<0 or area[2]>width or area[3]>height:
                return False
            return not any(overlaps(area,q) for q in itertools.chain(allocated,blocked,others))
        candidates=[(x,y)]
        for radius in range(8,200,6):
            candidates.extend((x+radius*math.cos(i*math.pi/8),y+radius*math.sin(i*math.pi/8))
                              for i in range(16))
        hit=next(((u,v) for u,v in candidates if fits(u,v)),None)
        if hit is None:
            grid=itertools.product(range(half+2,width-half,7),range(tall+2,height-tall,7))
            hit=min(((u,v) for u,v in grid if fits(u,v)),key=lambda p:math.dist(p,(x,y)),default=None)
        if hit is None:
            raise ValueError("all reference labels do not fit the available canvas")
        cx,cy=hit
        box=(cx-half,cy-tall,cx+half,cy+tall)
        allocated.append(box)
        plan.append((ref,x,y,cx,cy,box))
    return plan


def polygons(g):
    if g.is_empty:
        return
    if g.geom_type=="Polygon":
        yield g
    elif hasattr(g,"geoms"):
        for member in g.geoms:
            yield from polygons(member)


def viewport(s, width, height, scale, center, focus=()):
    """Render one registered viewport at a shared px/mm ratio."""
    from PIL import ImageChops

    def xy(x,y):
        return ((x-center[0])*scale+width/2,(y-center[1])*scale+height/2)
    def pts(ring):
        return [(round(a*SS),round(b*SS)) for a,b in (xy(x,y) for x,y in ring.coords)]
    dim=(width*SS,height*SS)
    def mask(shapes):
        result=Image.new("L",dim)
        draw=ImageDraw.Draw(result)
        for g in shapes:
            for poly in polygons(g):
                if poly.interiors:
                    extra=Image.new("L",dim)
                    brush=ImageDraw.Draw(extra)
                    brush.polygon(pts(poly.exterior),fill=255)
                    for h in poly.interiors:
                        brush.polygon(pts(h),fill=0)
                    result.paste(255,mask=extra)
                else:
                    draw.polygon(pts(poly.exterior),fill=255)
        return result
    plate=Image.new("RGB",dim,WHITE)
    clip=mask([s.board])
    plate.paste(BOARD,mask=clip)
    for items,color,alpha in s.inks:
        if items:
            stencil=ImageChops.multiply(clip,mask(items))
            plate.paste(color,mask=stencil.point(lambda k:k*alpha//255))
    ink=ImageDraw.Draw(plate)
    for g in polygons(s.board):
        ink.line(pts(g.exterior),fill=INK,width=2*SS)
    for body in s.inks[-3][0]:
        for g in polygons(body.intersection(s.board)):
            ink.line(pts(g.exterior),fill="#dabd77",width=SS)
    blocked=[]
    for hole in s.holes:
        for g in polygons(hole):
            x1,y1,x2,y2=g.bounds
            blocked.append((*xy(x1,y1),*xy(x2,y2)))
    for pin in focus:
        for pad in s.pins[pin]:
            for g in polygons(pad):
                contour=pts(g.exterior)
                ink.line(contour,fill=INK,width=5*SS,joint="curve")
                ink.line(contour,fill=WHITE,width=2*SS,joint="curve")
    focus_refs={pin.rsplit(".",1)[0] for pin in focus}
    refs=[(ref,*xy(x,y)) for ref,x,y in s.refs if not focus or ref in focus_refs]
    refs=[t for t in refs if 0<=t[1]<=width and 0<=t[2]<=height]
    for size in (20,17,14):
        try:
            plan=labels(refs,blocked,width,height,size)
            break
        except ValueError:
            if size==14:
                raise
    for ref,x,y,cx,cy,box in plan:
        if math.dist((x,y),(cx,cy))>size/2:
            p=[(SS*x,SS*y),(SS*cx,SS*cy)]
            ink.line(p,fill=BOARD,width=4*SS)
            ink.line(p,fill=WHITE,width=2*SS)
    for hole in s.holes:
        for g in polygons(hole):
            ink.polygon(pts(g.exterior),fill=WHITE,outline=BOARD,width=SS)
    plate.paste(WHITE,mask=ImageChops.invert(clip))
    for ref,_,_,cx,cy,box in plan:
        ink.rounded_rectangle(tuple(round(u*SS) for u in box),radius=4*SS,fill=INK,outline="#fbe5aa",width=SS)
        line(ink,cx*SS,(cy-.5)*SS,ref,size*SS,True,WHITE,anchor="mm")
    return plate.resize((width,height),Image.Resampling.LANCZOS),[r[0] for r in plan]


def midpoint(bounds):
    x,y,u,v=bounds
    return ((x+u)/2,(y+v)/2)


def fit(bounds, w, h):
    return min(min(w/(u-x),h/(v-y)) for x,y,u,v in bounds)


def scale_rule(draw,x,y,scale,width=180):
    step=10**math.floor(math.log10(width/scale))
    mm=max(k*step for k in (1,2,5) if k*step*scale<=width)
    end=round(x+mm*scale)
    draw.line([(x,y-6),(x,y+6),(x,y),(end,y),(end,y-6),(end,y+6)], fill=INK,width=3)
    line(draw,end+12,y,f"{mm:g} mm",21)


def render(spec, out):
    spec, out = Path(spec), Path(out)
    if out.suffix.lower() != ".png" or spec.resolve() == out.resolve():
        raise ValueError("specify a separate PNG output")
    doc=json.loads(spec.read_text())
    panels=doc["panels"]
    if not 1<=len(panels)<=6:
        raise ValueError("supply one to six panels per page")
    scenes=[scene(spec.parent/p["path"]) for p in panels]
    bounds=[s.board.bounds for s in scenes]
    if len({tuple(s.layers) for s in scenes})!=1:
        raise ValueError("different layer stacks")
    for p,s in zip(panels,scenes):
        if p.get("sha256",s.digest)!=s.digest:
            raise ValueError("snapshot digest mismatch")
    mm_w=max(u-x for x,y,u,v in bounds)
    mm_h=max(v-y for x,y,u,v in bounds)
    wide=mm_w/mm_h>2
    cols=1 if wide else min(4,len(panels)) if len(panels)<=4 else 3
    cw=(WIDTH-2*MARGIN+GAP)//cols-GAP
    layout_w=1460 if wide else cw-40
    layout_h=round(min(930,layout_w*mm_h/mm_w))+20
    scale=fit(bounds,layout_w-38,layout_h-34)
    focuses=[p.get("focus",doc.get("focus",[])) for p in panels]
    zooms=[]
    zoom_w=420 if wide else layout_w
    zoom_h=layout_h-48 if wide else 365
    zscale=0
    if any(focuses) and not all(focuses):
        raise ValueError("focus pins must cover every panel")
    if all(focuses) and zoom_h>=150:
        for s,pins in zip(scenes,focuses):
            if not isinstance(pins,list) or set(pins)-s.pins.keys():
                raise ValueError("unknown focus terminal")
            pads=[g for pin in pins for g in s.pins[pin]]
            zooms.append(sh.union_all(pads).buffer(.35).bounds)
        zscale=min(3.0*scale,fit(zooms,zoom_w-16,zoom_h-16))
    zoom=zscale>=1.20*scale
    if wide and not zoom:
        layout_w+=zoom_w+24
        layout_h=round(layout_w*mm_h/mm_w)+20
        scale=fit(bounds,layout_w-38,layout_h-34)
    caps=[wrap(p.get("caption",""),300 if wide else cw-48,22) for p in panels]
    head=88+max(map(len,caps))*30
    ch=max(layout_h+32,head+60) if wide else head+layout_h+30+(zoom_h+62 if zoom else 0)
    header=167
    height=header+math.ceil(len(panels)/cols)*(ch+GAP)+MARGIN
    canvas=Image.new("RGB",(WIDTH,height),PAPER)
    draw=ImageDraw.Draw(canvas)
    line(draw,MARGIN,52,doc["title"],49,max_width=WIDTH-2*MARGIN-330)
    scale_rule(draw,WIDTH-MARGIN-300,54,scale)
    line(draw,MARGIN,119,doc.get("subtitle","Saved layouts"),25,False,DIM,max_width=1220)
    inner=scenes[0].layers[1:-1]
    legend=[(TOP,"Top copper"),(BACK,"Bottom copper"),(PART,"Components"),(WHITE,"Drills")]
    if inner:
        legend.append((INNER,"Inner copper"))
    right=WIDTH-MARGIN
    for color,label in reversed(legend):
        span=math.ceil(face(20,True).getlength(label))
        line(draw,right-span,119,label,20)
        right-=span+36
        draw.rounded_rectangle((right,106,right+22,129),5,fill=color,outline=DIM)
        right-=32
    checks=[]
    for i,(s,p) in enumerate(zip(scenes,panels)):
        left=MARGIN+(i%cols)*(cw+GAP)
        top=header+(i//cols)*(ch+GAP)
        draw.rounded_rectangle((left,top,left+cw,top+ch),20,fill=WHITE)
        lx,ly=left+24,top+46
        status=p["status"]
        tint=WARNING if "reject" in status.lower() else "#885419" if "condition" in status.lower() else DIM
        tag=math.ceil(face(21,True).getlength(status))+24
        tx,ty=(lx,ly+50) if wide else (left+cw-24-tag,ly)
        if tag>(300 if wide else cw-180):
            raise ValueError("use a short status")
        draw.rounded_rectangle((tx,ty-20,tx+tag,ty+20),8,fill=tint)
        line(draw,tx+tag/2,ty,status,21,color=WHITE,anchor="mm")
        line(draw,lx,ly,p["arm"],32,max_width=300 if wide else tx-lx-12)
        for n,row in enumerate(caps[i]):
            line(draw,lx,ly+(101 if wide else 48)+30*n,row,22,False,DIM,max_width=300 if wide else cw-48)
        ax,ay=(left+340,top+(ch-layout_h)//2) if wide else (left+20,top+head)
        plate,shown=viewport(s,layout_w,layout_h,scale,midpoint(bounds[i]))
        canvas.paste(plate,(ax,ay))
        if zoom:
            bx,by=(left+cw-20-zoom_w,ay) if wide else (ax,ay+layout_h+14)
            line(draw,bx,by+19,doc.get("zoom_title","Loop contacts")+f"   {zscale/scale:.1f}×",
                 20,color=DIM,max_width=zoom_w)
            detail,_=viewport(s,zoom_w,zoom_h,zscale,midpoint(zooms[i]),focuses[i])
            canvas.paste(detail,(bx,by+46))
            draw.rectangle((bx,by+46,bx+zoom_w,by+46+zoom_h),outline=PALE,width=2)
        checks.append({"arm":p["arm"],"status":status,"sha256":s.digest,
                       "layers":s.layers,"refs":sorted(shown),"drills":len(s.holes),
                       "unfilled_layers":s.absent,"reader_warnings":s.notes,
                       "zoom_pins":focuses[i] if zoom else []})
    msg="Top view   ·   Shared scale   ·   Saved copper, pads and component extents"
    if zoom:
        msg+="   ·   White outlines mark the selected terminals in each detail"
    if inner:
        msg+="   ·   Inner layers combined  "+", ".join(inner)
    if any(s.absent or s.notes for s in scenes):
        msg+="   ·   Inspect fill warnings in audit"
    line(draw,MARGIN,height-30,msg,21,False,DIM,max_width=WIDTH-2*MARGIN)
    out.parent.mkdir(parents=True,exist_ok=True)
    canvas.save(out)
    preview=canvas.resize((1590,round(height*1590/WIDTH)),Image.Resampling.LANCZOS)
    preview.save(out.with_name(out.stem+"-small.png"))
    audit={"title":doc["title"],"px_per_mm":scale,"zoom_px_per_mm":zscale if zoom else None,
           "panels":checks}
    out.with_name(out.stem+"-audit.json").write_text(json.dumps(audit,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    render(args.spec,args.output)
