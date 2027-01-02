# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw read-only Video native refits, on the same axes and scale."""
from pathlib import Path
import csv
from collections import defaultdict
from hashlib import sha256
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from matplotlib import patheffects
from shapely.plotting import patch_from_polygon
import shapely as sh
from haslam.review.dc import Snapshot


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def draw(ax,s,extent):
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_xlim(extent[0]-.35,extent[2]+.35)
    ax.set_ylim(extent[3]+.35,extent[1]-.35)
    def copper(g,fill,edge="none",w=0,alpha=1):
        for body in sh.get_parts(g):
            if body.geom_type=="Polygon" and not body.is_empty:
                ax.add_patch(patch_from_polygon(body,facecolor=fill,edgecolor=edge,lw=w,alpha=alpha))
    copper(sh.union_all(s.board.outline),"#102936","#183949",1)
    for layer,col in [("B.Cu","#53CAE9"),("F.Cu","#FFA950")]:
        for _,shape,_ in s._shapes[layer]:
            copper(shape,col)
    for v in s.board.vias:
        ax.add_patch(Circle((v.x,v.y),v.size/2,facecolor="#f6f5d7",edgecolor="#122a36",lw=.48))
        ax.add_patch(Circle((v.x,v.y),v.drill/2,facecolor="#102936",edgecolor="none"))
    pads=defaultdict(list)
    for group in s.pads.values():
        for name,g,_ in group:
            pads[name.rsplit(".",1)[0]].append(g)
    placed=[]
    for f in sorted(s.board.footprints,key=lambda x:(x.ref[0] not in "UPLJ",x.ref)):
        if not f.pads or "*" in f.ref:
            continue
        if pads[f.ref]:
            outline=sh.union_all(pads[f.ref]).convex_hull.buffer(.075)
            copper(outline,"none","#d6e6ef",.45,.8)
        width=.19*len(f.ref)+.18
        def box(x,y):
            return sh.box(x-width/2,y-.215,x+width/2,y+.215)
        x,y=f.x,f.y
        for dx,dy in [(0,0),(0,-.48),(0,.48),(-.70,0),(.70,0),(0,.96),(0,-.96)]:
            b=box(f.x+dx,f.y+dy)
            if not any(b.intersects(z) for z in placed):
                x,y=f.x+dx,f.y+dy
                break
        placed.append(box(x,y))
        if (x,y)!=(f.x,f.y):
            ax.plot((x,f.x),(y,f.y),color="white",lw=.6,zorder=3)
        ax.text(x,y,f.ref,fontsize=6.7,weight="bold",color="#fcfffe",va="center",ha="center",
                path_effects=[patheffects.withStroke(linewidth=1.8,foreground="#0a1923")],zorder=4)


def render(refit,out):
    records={(str(r["seed"]),r["arm"]):r for r in json.loads((refit/"video.json").read_bytes())}
    gates={r["sha256"]:r for r in csv.DictReader((refit/"gates.csv").open())}
    details={r["sha256"]:r for r in csv.DictReader((refit.parent/"refit.csv").open())}
    arms=[("41843","retry"),("41843","capacity2"),("79357","capacity2")]
    fig=plt.figure(figsize=(24.3,8.15),dpi=150,facecolor="#F4F7F8")
    def text(x,y,msg,size,color="#143648",bold=False):
        fig.text(x,y,msg,fontsize=size,color=color,weight=("bold" if bold else "normal"))
    text(.019,.928,"Video interface and boost supply",26,bold=True)
    text(.019,.875,"R21  /  Recovered placements   ·   Top view of saved outer copper   ·   Equal scale",13)
    text(.732,.929,"●",17,"#E57A17")
    text(.746,.929,"Front",13)
    text(.799,.929,"●",17,"#1597C1")
    text(.813,.929,"Back",13)
    text(.866,.929,"●",17,"#657476")
    text(.88,.929,"Via drills",13)
    extent=None
    for i,key in enumerate(arms):
        r=records[key]
        p=Path(r["file"])
        if sha(p)!=r["sha256"]:
            raise ValueError("changed saved copper")
        proof=gates[r["sha256"]]
        if proof["strict"]!="True" or proof["mechanical"]!="True" or proof["primary_credit"]!="False":
            raise ValueError("held or unbound diagnostic")
        info=details[r["sha256"]]
        s=Snapshot(p)
        bounds=sh.union_all(s.board.outline).bounds
        if extent and extent!=bounds:
            raise ValueError("changed outline")
        extent=bounds
        x=.017+i*.326
        name="Unaided revision" if key[1]=="retry" else "Coached revision"
        text(x+.003,.806,name+"  ·  "+key[0],16,bold=True)
        ax=fig.add_axes([x,.225,.314,.56])
        draw(ax,s,bounds)
        text(x+.003,.176,"PASS   Native DRC   ·   Connectivity   ·   Mechanics",12,"#076756",True)
        text(x+.003,.128,f'Placement errors   {info["initial_errors"]} → 0    /    0 opens    /    {len(s.board.vias)} vias',12)
    text(.019,.051,"Diagnostic only   ·   0.19.2 placement refit and new routing   ·   Supplementary DC only, no winner credit   ·   Inner planes omitted",13,"#6e4827",True)
    out.parent.mkdir(exist_ok=True,parents=True)
    fig.savefig(out,dpi=150)
    plt.close(fig)
    print(sha(out))


if __name__=="__main__":
    render(Path(sys.argv[1]),Path(sys.argv[2]))
