# SPDX-License-Identifier: GPL-3.0-or-later
"""Render a private, anonymized comparison from two exported module records."""
from pathlib import Path
import json
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from shapely.ops import unary_union
from stage_render import load, fills_of, geometry, _track_geom, pad_poly
from stage_polish import metrics
from haslam.stage.escape import _on


def draw(before, after, out):
    entry = next(e for e in after["escapes"] if "previous_port" in e)
    net, old, new = entry["net"], entry["previous_port"], entry["port"]
    frames = []
    points = []
    for m,port in [(before,old),(after,old),(after,new)]:
        path = m["source"]["stage_board"]
        board = load(path)
        layer = port["layer"]
        regions = []
        for n,d in fills_of(path).items():
            regions.extend((g,n,"fill") for g in d.get(layer,[]))
        regions.extend((_track_geom(t), t.net, "trace") for t in board.tracks if t.layer==layer)
        regions.extend((pad_poly(f,p,layer),p.net,"pad") for f in board.footprints for p in f.pads if _on(p,layer))
        frames.append((board, regions, m, port))
        points.extend(g for g,_,_ in regions)
    x,y,X,Y = unary_union(points).bounds
    margin = .08*max(X-x,Y-y)
    bg = "#0d1c29"
    fig=plt.figure(figsize=(12.8,7.5),facecolor=bg)
    fig.text(.05,.908,"A movable exit after copper growth",color="white",fontsize=23,weight="bold")
    fig.text(.05,.848,"All panels use the same scale. The highlighted net keeps its required width.",color="#b5cbd9",fontsize=13)
    for i,(board,regions,m,p) in enumerate(frames):
        left=.04+.325*i
        ax=fig.add_axes([left,.245,.275,.5])
        ax.set_aspect("equal")
        ax.set_axis_off()
        ax.set_xlim(x-margin,X+margin)
        ax.set_ylim(Y+margin,y-margin)
        for g,n,k in regions:
            geometry(ax,g, "#ffbf56" if n==net else {"trace":"#719aaf","fill":"#29516b","pad":"#99b4c4"}[k])
        for v in board.vias:
            for r,color in [(v.size/2,"#ffbf56" if v.net==net else "#aac3d0"), (v.drill/2,bg)]:
                ax.add_patch(Circle((v.x,v.y),r,color=color,linewidth=0))
        if i!=1:
            ax.scatter(p["x"],p["y"],s=185,facecolor="none",edgecolor="#55ffd2",lw=2.3,zorder=5)
        if i:
            ax.scatter(old["x"],old["y"],s=80,marker="x",color="#ffffff",lw=1.7,zorder=5)
        fig.text(left,.762,["Tree","Expanded fill","New exit"][i]+f'   /   {p["layer"]}',color="white",fontsize=13,weight="bold")
        stats=metrics(m)
        label = (f'Loop  {1000*stats["loop_W"]:.2f} mW   /   Rise  {stats["rise_K"]:.2f} K'
                 if i!=1 else 'Front layer of the final candidate')
        fig.text(left,.187,label,color="#d0e6ef",fontsize=11)
    fig.text(.05,.11,"●  Selected net",color="#ffbf56",fontsize=12)
    fig.text(.28,.11,f'○  Active exit   {new["w_mm"]:.2f} mm',color="#55ffd2",fontsize=12)
    fig.text(.58,.11,"×  Previous position in projection",color="white",fontsize=12)
    fig.text(.05,.046,"KiCad refill and isolated DC sheet estimates. Exit current is unknown. Peak rise excludes components and mutual heating.",color="#a7c3d5",fontsize=10)
    fig.savefig(out,dpi=155)
    plt.close(fig)


if __name__=="__main__":
    import sys
    base, change, output = map(Path,sys.argv[1:])
    after = json.loads(change.read_text())
    before = next(m for m in json.loads(base.read_text())["modules"] if m["cells"]==after["cells"])
    draw(before,after,output)
