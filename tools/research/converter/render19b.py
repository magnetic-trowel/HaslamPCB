# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Top view of final paired host boards. Uses actual lands, tracks, vias and fills."""
import sys
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch, Circle
import shapely as sh
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import pad_poly, fills_of

TOP,BACK,PART = "#d96939","#328bb3","#f6c458"
DARK,INK = "#142739","#183449"


def paint(ax,geom,color,alpha=1):
    for p in sh.get_parts(geom):
        if p.geom_type!="Polygon" or p.is_empty:
            continue
        path = MPath.make_compound_path(*[MPath(r.coords) for r in [p.exterior,*p.interiors]])
        ax.add_patch(PathPatch(path,facecolor=color,edgecolor="none",alpha=alpha))


def draw(ax,folder,row,title=None):
    file=folder/(row["host"]+".kicad_pcb")
    b=load(file)
    ax.set_aspect("equal")
    ax.set_xlim(-.15,29.15)
    ax.set_ylim(20.15,-.15)
    ax.axis("off")
    paint(ax,sh.box(0,0,29,20),DARK)
    fills=fills_of(file)
    for layer,color in [("B.Cu",BACK),("F.Cu",TOP)]:
        for layers in fills.values():
            for g in layers.get(layer,[]):
                paint(ax,g,color,.38)
        for t in b.tracks:
            if t.layer==layer:
                paint(ax,sh.LineString([t.start,t.end]).buffer(t.width/2),color,.95)
    for v in b.vias:
        for radius,col in [(v.size/2,TOP),(v.drill/2,"white")]:
            ax.add_patch(Circle((v.x,v.y),radius,color=col,lw=0))
    labels=[]
    for f in b.footprints:
        shapes = [pad_poly(f,p) for p in f.pads]
        body=sh.union_all(shapes).convex_hull
        paint(ax,body,PART,.55)
        for p,g in zip(f.pads,shapes):
            paint(ax,g,PART)
            if p.drill:
                ax.add_patch(Circle((p.x,p.y),p.drill/2,color=DARK,lw=0))
        labels.append((body.centroid.x,body.centroid.y,f.ref))
    for j,(x,y,ref) in enumerate(sorted(labels)):
        target = 1 if y<=10 else 19
        ax.annotate(ref,(x,y),xytext=(2.1+j*24.8/(len(labels)-1),target),
                    ha="center",va="center",fontsize=10,weight="bold",color="white",
                    bbox=dict(fc=DARK,ec="none",pad=.9),arrowprops=dict(arrowstyle="-",color="white",alpha=.72,lw=.85))
    loop=row.get("cell") or json.loads((folder/"eval/status.json").read_text())["cells"][0]
    ax.text(0,-1.6,title or ("Converter module" if row["arm"]=="module" else "Ordinary placement"),
            color=INK,fontsize=15,weight="bold",va="bottom")
    ax.text(0,-.55,f'{row["feed_uW"]:.1f} µW feeds    /    {loop["L_loop_nH"]:.2f} nH loop    /    {loop["R_loop_mohm"]:.2f} mΩ loop    /    {row["vias"]} vias',
            color=INK,fontsize=10,va="bottom")


def render(a,b,out):
    fig,axes=plt.subplots(1,2,figsize=(13,5.85))
    fig.subplots_adjust(left=.025,right=.975,bottom=.075,top=.795,wspace=.055)
    for ax,folder in zip(axes,[a,b]):
        draw(ax,folder,json.loads((folder/"score19b.json").read_text()))
    name="Split load   ·   2 × 72 Ω" if a.name.startswith("split") else "Single load   ·   36 Ω"
    fig.text(.027,.92,name,fontsize=20,color=INK,weight="bold")
    for i,(title,c) in enumerate([("Top copper",TOP),("Bottom copper",BACK),("Components",PART)]):
        fig.text(.576+i*.139,.931,"●",color=c,fontsize=14)
        fig.text(.596+i*.139,.93,title,fontsize=10,color=INK)
    fig.text(.027,.03,"HaslamPCB   /   M19b      •      29 × 20 mm      •      Top view      •      1.8 V, 50 mA      •      Component outlines approximate",color=INK,fontsize=10)
    fig.savefig(out,dpi=160)
    plt.close(fig)


def gallery(root,out):
    """Show both physical minima and the module with the lowest external feed loss."""
    entries = []
    for folder in sorted(root.iterdir()):
        if (folder/"score19b.json").is_file():
            row = json.loads((folder/"score19b.json").read_text())
            if not all(ok for ok,_ in row['gates'].values()):
                continue
            row['cell'], = json.loads((folder/"eval/status.json").read_text())['cells']
            entries.append((folder,row))
    fig,axes=plt.subplots(2,3,figsize=(19,12))
    fig.subplots_adjust(left=.02,right=.98,bottom=.05,top=.862,wspace=.06,hspace=.33)
    for i,host in enumerate(("edge","split")):
        group=[(f,r) for f,r in entries if r["host"]==host]
        by_feed=lambda e:e[1]['feed_uW']
        by_loop=lambda e:e[1]['cell']['L_loop_nH']
        picks = [min(group,key=by_feed),min(group,key=by_loop),
                 min((e for e in group if e[1]['arm']=='module'),key=by_feed)]
        for ax,(f,r),title in zip(axes[i],picks,["Lowest feed loss","Lowest loop inductance","Lowest feed loss among modules"]):
            draw(ax,f,r,title)
            ax.text(0,21.12,f"{r['arm'].capitalize()}   /   seed {r['seed']}",fontsize=11,color=INK)
        fig.text(.02,[.925,.465][i],["Single load   ·   36 Ω","Split load   ·   2 × 72 Ω"][i],fontsize=21,color=INK,weight="bold")
    for i,(title,c) in enumerate([("Top copper",TOP),("Bottom copper",BACK),("Components",PART)]):
        fig.text(.69+i*.10,.93,"●",color=c,fontsize=14)
        fig.text(.704+i*.10,.93,title,fontsize=11,color=INK)
    fig.text(.02,.014,"HaslamPCB    /    M19b       •       29 × 20 mm       •       1.8 V, 50 mA       •       Loop resistance at 1.5 MHz       •       Component outlines approximate",color=INK,fontsize=12)
    fig.savefig(out,dpi=135)
    plt.close(fig)


if __name__=="__main__":
    if len(sys.argv)==3:
        gallery(*map(Path,sys.argv[1:]))
    else:
        render(*map(Path,sys.argv[1:]))
