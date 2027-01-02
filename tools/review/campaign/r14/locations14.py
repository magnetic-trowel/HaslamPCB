# SPDX-License-Identifier: GPL-3.0-or-later
"""Mark solver observations on the actual native top view.

No interpolated color fields or empty meshes. Peak density and heat are
sampling diagnostics. Never infer a track rating from a point value.
"""
import argparse
import math
from pathlib import Path
import re

from compare14 import paired,support,eligible,reference,validated
from showcase14 import artwork,label,paint,span,NAMES


def measurements(record):
    q=paired(record)
    grid=support(q)
    if not (eligible(record) or reference(record)) or grid is None:
        raise ValueError("missing qualified comparison")
    if "dc_W" not in q.get("axes",{}) or "peec" not in q["axes"]["dc_W"]:
        raise ValueError("missing reference conduction measurement")
    data=[]
    heat="steady" in q["axes"].get("thermal_rise_K",{})
    for mm in grid:
        p,=[v for k,v in record["fields"].items() if float(k)==mm]
        if p.get("terminal_error") or not p.get("concentration") or not p["by_net"]:
            raise ValueError("unavailable field")
        total=p["dc"]
        if not (total>0 and math.isclose(math.fsum(p["by_net"].values()),total,rel_tol=1.e-6)):
            raise ValueError("loss budget discrepancy")
        net=max(p["by_net"],key=p["by_net"].get)
        c=p["concentration"]
        neck=c["maximum_xy_mm"]
        hot=p["thermal"] if heat else None
        if heat and (not hot or p["thermal_error"]):
            raise ValueError("thermal support mismatch")
        data.append(dict(pitch=mm,net=net,share=100*p["by_net"][net]/total,electrical=neck,
                     density=c["maximum_A_mm2"],neck_net=c["maximum_net"],via=c["via_W"]*1e6,
                     rise=hot["rise_K"] if hot else None,heat=hot["location_mm"] if hot else None,
                     loss=total*1e6,hash=p["mesh"]))
    if len({e["hash"] for e in data})!=len(data):
        raise ValueError("repeated mesh")
    return data


def marks(svg,points):
    a,b,w,h=map(float,re.search(r'viewBox="([^"]+)"',svg.partition(">")[0])[1].split())
    d=max(w,h)/44.
    items=[]
    def overlay(p,hot,scale,weight):
        if p is None:
            return
        x,y=p
        if not (a<=x<=a+w and b<=y<=b+h):
            raise ValueError("probe outside the native frame")
        radius=d*scale
        color="#ff7395" if hot else "#d3fc5f"
        if hot:
            mark=f'<circle cx="{x}" cy="{y}" r="{radius}"'
        else:
            mark=f'<path d="M{x-radius},{y}l{radius},-{radius} {radius},{radius} -{radius},{radius}Z"'
        for stroke,size in [("#081926",weight*1.95),(color,weight)]:
            items.append(mark+f' fill="none" stroke="{stroke}" stroke-width="{d*size}" stroke-linejoin="round"/>')
    for k,r in reversed(list(enumerate(points))):
        for key in ("heat","electrical"):
            overlay(r[key],key=="heat",1 if k else .68,.11 if k else .26)
    return svg.rsplit("</svg>",1)[0]+"".join(items)+"</svg>"


def figure(folder,seed,arms,title):
    info=validated(folder/"judgments.json")
    jobs={v["arm"]:v for v in info["records"] if v["seed"]==seed}
    rows=[jobs[k] for k in arms]
    if not 2<=len(set(arms))==len(arms)<=3:
        raise ValueError("choose two or three layouts")
    values=[measurements(row) for row in rows]
    if len({tuple(q["pitch"] for q in points) for points in values})!=1:
        raise ValueError("different grids")
    n=len(rows)
    w=648
    width=w*n+36
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="1102" viewBox="0 0 {width} 1102">',
         f'<rect width="{width}" height="1102" fill="#edf3f3"/>',
         label(28,46,title,31,bold=True),
         label(width-30,46,f'{rows[0]["board"].title()}   /   {seed}',23,right=True),
         label(28,85,"Green diamonds mark current density peaks. Pink circles mark heat peaks. Thick strokes show the finer mesh.",20)]
    for k,(r,points) in enumerate(zip(rows,values)):
        x=30+w*k
        right=x+w-24
        mark="Strict" if r.get("strict") else "As saved"
        svg=(folder/"gallery"/"boards"/(r["artifact_sha"][:24]+".svg")).read_text()
        out.extend([f'<rect x="{x}" y="110" width="{w-24}" height="872" fill="white"/>',
                    label(x+16,150,NAMES.get(r["arm"],r["arm"]),25,bold=True),
                    label(right-16,150,mark,21,"#11534a" if r.get("strict") else "#854c1a",right=True),
                    f'<rect x="{x}" y="168" width="{w-24}" height="480" fill="#091826"/>',
                    artwork(marks(svg,points),k,x+7,175,w-38,466)])
        def interval(field,units,places=4):
            series=[r[field] for r in points]
            if None in series:
                return "—"
            return span(min(series),max(series),units,places)
        top=points[0]
        content=[("Net with most loss, fine grid",top["net"]+"   ·   "+f'{top["share"]:.2f}%'),
                 ("Total copper loss",interval("loss","µW")),
                 ("Via contribution",interval("via","µW",3)),
                 ("Highest density, fine grid",top["neck_net"]),
                 ("Peak density",interval("density","A/mm²")),
                 ("Peak board rise",interval("rise","K"))]
        for i,(key,v) in enumerate(content):
            out.extend([label(x+17,689+52*i,key,22),label(right-17,689+52*i,v,22,bold=True,right=True)])
    grids=" and ".join(f'{q["pitch"]:g}' for q in values[0])
    out.extend([label(30,1021,f"Conductor samples at {grids} mm on identical board coordinates. Top copper in orange, bottom in cyan.",19),
                label(30,1052,"Peaks can move with the mesh. A local maximum cannot establish a trace rating. A dash means missing evidence.",19),
                label(30,1082,"Strict includes a stable native refill. As saved marks a published board with a changed refill.",18),
                "</svg>"])
    return "".join(out)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("seed",type=int)
    ap.add_argument("out",type=Path)
    ap.add_argument("title")
    ap.add_argument("arms",nargs="+")
    a=ap.parse_args()
    paint(figure(a.folder,a.seed,a.arms,a.title),a.out)
