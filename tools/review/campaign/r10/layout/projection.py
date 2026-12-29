# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate developer diagnostic. Never supplies a score to the live fitter.

The drive closes at the pad centres across component bodies. Non-plane
runs use straight segments on the front face. A return on the back face
can use a straight chord or an ideal, unbroken Neumann sheet. All moments
are for a unit current. These are geometry predictions before routing.
"""
import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import median

import numpy as np
from haslam.review.dc import Snapshot
from tandem import Experiment, read


def dual(x,y,width,height,terms=100):
    """Harmonic potential whose gradient tests signed area on an ideal sheet.

    For counterclockwise field (-y,x) centred on the sheet, require a
    matching boundary-normal derivative. Subtracting centred x*y leaves
    homogeneous horizontal boundaries. Expand in odd vertical cosines.
    For unit flow from a to b the signed integral is dual(b) - dual(a).
    """
    if not (0<=x<=width and 0<=y<=height and min(width,height)>0 and terms>0):
        raise ValueError("need a point on a finite sheet and a positive series length")
    if height>width:
        return -dual(y,x,height,width,terms)
    n = np.arange(1,terms*2,2)
    k = n*(math.pi/height)
    correction = np.cos(k*y)*(np.exp(-k*(width-x))-np.exp(-k*x))/(1+np.exp(-k*width))
    return (x-width/2)*(y-height/2)+8*height**2/math.pi**3*float(np.sum(correction/(n**3)))


def forecast(q,first):
    info = q if (q/"plan.json").exists() else first/q.parent.name/"fit"
    obj = Snapshot(q/"placed.kicad_pcb")
    exp = Experiment(obj,read(info/"plan.json"),read(info/"checks.json"))
    if not exp.loops:
        return None
    legs = exp.loops[0]["drive"]
    boxes = exp.m.boxes(exp.scene.origin)
    coords = (boxes[:,:2]+boxes[:,2:])/2
    x,y,u,v = exp.scene.bounds
    cx,cy = (x+u)/2,(y+v)/2

    def xy(n,p):
        return coords[exp.idx[n][p]]

    def segment(a,b):
        return (a[0]-cx)*(b[1]-cy)-(a[1]-cy)*(b[0]-cx)

    def phi(z):
        return dual(z[0]-x,z[1]-y,u-x,v-y)

    stack = obj.board.stackup
    copper = stack.cu_thickness
    depth = sum(stack.gaps)+sum(copper)-(copper[0]+copper[-1])/2
    fixed = chord = sheet = dx = dy = 0.
    for (net,a,b),(other,c,_) in zip(legs,legs[1:]+legs[:1]):
        p,r = xy(net,a),xy(net,b)
        fixed += segment(r,xy(other,c))
        if net in exp.m.planes:
            chord += segment(p,r)
            sheet += phi(r)-phi(p)
            dx += p[0]-r[0]
            dy += p[1]-r[1]
        else:
            fixed += segment(p,r)
    return dict(flat=abs(fixed+chord)/2,wire=math.hypot((fixed+chord)/2,dx*depth,dy*depth),
                dual=math.hypot((fixed+sheet)/2,dx*depth,dy*depth))


def project(manifest,first):
    results = {}
    for r in read(manifest):
        key = r["board"]+"-"+str(r["seed"])
        name = {"retry-fit":"refit","retry-raw":"retry"}.get(r["arm"],r["arm"])
        q = Path(r["file"]).parent
        if q.parent.name!=key or not (q/"placed.kicad_pcb").exists():
            continue
        prediction = forecast(q,first)
        if prediction:
            choices = results.setdefault(key,{})
            if name in choices:
                raise ValueError("duplicate source trial")
            choices[name] = prediction
    return results


def assess(predictions,scores):
    candidates = {(r["board"]+"-"+str(r["seed"]),r["id"]):r
                  for r in read(scores)["candidates"] if r["strict"]}
    counts = {k:Counter() for k in ("flat","wire","dual")}
    errors = {k:[] for k in counts}
    for key,plans in read(predictions).items():
        seen,options = set(),[]
        for name,prediction in plans.items():
            r = candidates.get((key,name))
            if not r or r["job"] in seen:
                continue
            seen.add(r["job"])
            targets = [v for k,v in r["axes"].items() if k.startswith("loop_area_mm2/")]
            if len(targets)!=1 or not targets[0]:
                continue
            supports, = targets
            options.append((prediction,supports))
            middle = median((v["high"]+v["low"])/2 for v in supports.values())
            if middle:
                for method in counts:
                    errors[method].append(abs(prediction[method]-middle)/middle)
        for (a,left),(b,right) in combinations(options,2):
            if left.keys()!=right.keys():
                continue
            direction = int(all(left[u]["low"]>right[u]["high"] for u in left))
            direction -= int(all(right[u]["low"]>left[u]["high"] for u in left))
            for method,stats in counts.items():
                x,y = a[method],b[method]
                if not direction:
                    stats["unclear"] += 1
                elif math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-12):
                    stats["abstain"] += 1
                else:
                    stats["right" if (x-y)*direction>0 else "wrong"] += 1
    return {k:dict(counts[k],jobs=len(v),median_absolute_relative_error=median(v))
            for k,v in errors.items()}


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode",required=True)
    predict = sub.add_parser("predict")
    predict.add_argument("manifest",type=Path)
    predict.add_argument("first",type=Path)
    predict.add_argument("out",type=Path)
    audit = sub.add_parser("audit")
    audit.add_argument("out",type=Path)
    audit.add_argument("scores",type=Path)
    args = parser.parse_args()
    if args.mode=="predict":
        result = project(args.manifest,args.first)
        with args.out.open("x") as stream:
            json.dump(result,stream,allow_nan=False,sort_keys=True)
    else:
        print(json.dumps(assess(args.out,args.scores),allow_nan=False,indent=2))
