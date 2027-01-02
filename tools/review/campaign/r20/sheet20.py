# SPDX-License-Identifier: GPL-3.0-or-later
"""Render physical, saved copper on all four layers. Use only hash-bound files."""
from pathlib import Path
import json
import sys

import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path as Trace
import shapely as sh

from haslam.review.dc import Snapshot
from select19 import read,stamp,check


def patch(ax,g,color):
    for p in sh.get_parts(g):
        if not isinstance(p,sh.Polygon) or p.is_empty:
            continue
        p=sh.geometry.polygon.orient(p)
        trace=Trace.make_compound_path(*[Trace(r.coords) for r in (p.exterior,*p.interiors)])
        ax.add_patch(PathPatch(trace,facecolor=color,edgecolor="none",lw=0))


def draw(ax,s,layer,rail,ground,sites):
    outline=sh.union_all(s.board.outline)
    x,y,u,v=outline.bounds
    ax.set(xlim=(x-.4,u+.4),ylim=(v+.4,y-.4),aspect="equal")
    ax.set_axis_off()
    patch(ax,outline,"#102832")
    for net,shape,_ in s._shapes[layer]:
        patch(ax,shape,"#f8a149" if net==rail else "#319e99" if net==ground else "#b0bdc9")
    for _,hole in s._plated.get(layer,()):
        patch(ax,hole,"#091722")
    for px,py in sites:
        ax.add_patch(plt.Circle((px,py),(u-x)*.017,color="#ef4281",fill=False,lw=1.6))


def render(src,out):
    rows=read(src)
    board=rows[0]["board"]
    for seed in sorted({r["seed"] for r in rows}):
        cases=[r for r in rows if r["seed"]==seed]
        cases.sort(key=lambda r:r["arm"])
        folder=src.parent/board/str(seed)
        data=read(folder/"trial.json")
        rail=data["rail"]
        ground=read(folder/"checks.json")["layer_trials"]["replace_inner"]["In2.Cu"]
        v,=[v for v in read(folder/"batch/report.json")["assist"]["variants"]
            if v["id"]==read(folder/"batch/plane/receipt.json")["variant"]]
        fig,axs=plt.subplots(2,4,figsize=(15,6.9),facecolor="#edf3f3")
        fig.subplots_adjust(left=.025,right=.975,bottom=.10,top=.82,hspace=.31,wspace=.045)
        fig.text(.025,.93,f"{board.title()}   /   {seed}     •     Layer assignment",size=19,weight="bold",color="#16364b")
        fig.text(.025,.875,f"Top view of saved copper    •    {rail} in amber    •    {ground} in teal    •    other copper in gray    •    access sites circled in pink",size=12,color="#294e61")
        for i,r in enumerate(cases):
            f=Path(r["file"])
            check(stamp(f)==r["sha256"])
            s=Snapshot(f)
            for j,l in enumerate(s.z):
                ax=axs[i,j]
                draw(ax,s,l,rail,ground,v["landings"] if i else [])
                title=("Supply trial" if i else "Original route") if not j else l
                if j==2:
                    title+="    /    "+(rail if i else ground)
                if not j:
                    title+="    /    F.Cu"
                ax.set_title(title,size=11,loc="left",weight="bold",color="#16364b")
        fig.text(.025,.035,"Identical component poses and outer traces. Plane replacement and access are a separate experiment. See paired measurements for tradeoffs.",size=10,color="#284656")
        fig.savefig(out/f"{board}-{seed}-planes.png",dpi=150)
        plt.close(fig)


if __name__=="__main__":
    render(Path(sys.argv[1]),Path(sys.argv[2]))
