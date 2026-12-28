# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-measurement sensitivity of pulse loss to frequency interpolation.

This script does not run the field solver, choose a board or alter any ranking.
Keep the original comparator. Evaluating alternative extrapolations only tests
whether a decision relies on the nominal resistance curve between or above the
measured grid. None of these extrapolations bounds the true response.
"""
import argparse
from collections import defaultdict
from itertools import product
import json
from math import fsum, isclose, log, pi, sin
from pathlib import Path

from replay9 import collect, bounds, direction, require
from rank9 import METHODS, observables


SCENARIOS = tuple(product(("log","linear"),("skin","constant","last_slope")))
OFFICIAL = ("log","skin")


def spectrum(c, samples, count):
    """Reconstruct a two-edge pulse from its complex Fourier coefficients."""
    first,second,third = samples
    require(0<first[0]<second[0]<third[0] and min(v for _,v in samples)>0,
            "expected three positive ordered response samples")
    slope = log(third[1]/second[1])/log(third[0]/second[0])
    terms = defaultdict(list)
    excess = []
    for n in range(1,count+1):
        h = n*c["frequency_Hz"]
        r,s = [sin(x)/x for x in (pi*h*c["rise_s"],pi*h*c["fall_s"])]
        # 2 |I_n|^2 for a real-valued trapezoidal pulse, with edge centers
        # separated by one duty fraction, regrouped to avoid cancellation.
        weight = ((r-s)**2+4*r*s*sin(pi*n*c["duty"])**2)*.5*(c["current_A"]/(pi*n))**2
        if h>third[0]:
            ratio = h/third[0]
            high = dict(skin=ratio**.5,constant=1.,last_slope=ratio**slope)
            excess.append(weight*third[1]*high["skin"])
            for mode in SCENARIOS:
                terms[mode].append(weight*third[1]*high[mode[1]])
        else:
            base,top = (first,second) if h<=second[0] else (second,third)
            x,y = base
            f,z = top
            h = max(h,x)
            value = dict(linear=y+(z-y)*(h-x)/(f-x),
                         log=y*(z/y)**(log(h/x)/log(f/x)))
            for mode in SCENARIOS:
                terms[mode].append(weight*value[mode[0]])
    total = {k:fsum(t) for k,t in terms.items()}
    return total,fsum(excess)/total[OFFICIAL],slope


def evaluate(evidence,board):
    sw, = evidence["config"]["drives"]
    q = evidence["config"]["points"]["nominal"][sw]
    base = evidence["full"][evidence["conditions"]["nominal"]]
    source = "cell:"+evidence["recognition"][sw]["id"]
    loss,tail,slopes = defaultdict(list),defaultdict(list),defaultdict(list)
    for pitch,grid in evidence["static"].items():
        cell, = [c for c in base["samples"][pitch]["cells"] if c["source"]==source]
        local = [(v["f_MHz"]*1e6,v["R_mohm"]*.001) for v in cell["R_harmonics"]]
        fixed = grid["fixed_terminals"]["drives"][sw]
        whole = [(v["Hz"],v["watts"]) for v in fixed["harmonics"]]
        for method,impulse,counts in (("cell",local,(199,799)),("terminal",whole,(199,))):
            for count in counts:
                values,outside,slope = spectrum(q,impulse,count)
                tail[method].append(outside)
                slopes[method].append(slope)
                for name,value in values.items():
                    loss[name,method].append(value)
    axes = observables(board)
    for method in ("cell","terminal"):
        expected = axes[method+"_pulse_W"]
        actual = bounds(loss[OFFICIAL,method])
        require(all(isclose(v,w,rel_tol=1e-10) for v,w in zip(actual,expected)),
                "nominal pulse convention differs from independent comparator")
    results = {}
    for name in SCENARIOS:
        entry = results["/".join(name)] = {}
        for method in ("cell","terminal"):
            entry["pulse/"+method] = bounds(loss[name,method])
        for contact in METHODS:
            if "dc_W/"+contact not in axes:
                continue
            ac = entry["pulse/"+("terminal" if contact=="terminal" else "cell")]
            for label,key in (("fixed","charge_W"),("tracking","tracking_cycle_W")):
                if key in axes:
                    entry[label+"/"+contact] = [fsum(row) for row in zip(axes["dc_W/"+contact],ac,axes[key])]
    return dict(curves_W=results,tail_fraction={k:bounds(v) for k,v in tail.items()},
                slope={k:bounds(v) for k,v in slopes.items()})


def directions(a,b):
    """Compare like with like. Hold interpolation and tail model common to both layouts."""
    labels = {}
    for path,left in a["curves_W"].items():
        right = b["curves_W"][path]
        require(set(left)==set(right),"unmatched spectral projection")
        labels[path] = {key:dict(point=direction([left[key][1]]*3,[right[key][1]]*3),
                                 envelope=direction(left[key],right[key])) for key in left}
    fixed = labels["/".join(OFFICIAL)]
    changes = [dict(mode=path,axis=key,statistic=attr,official=fixed[key][attr],other=value)
               for path,case in labels.items() for key,row in case.items() for attr,value in row.items()
               if value!=fixed[key][attr]]
    return dict(directions=labels,changes=changes)


def analyze(indices,cache,allow,target,baselines):
    runs,boards = collect(indices,cache,allow,nominal_only=True)
    result = {}
    for token in sorted(set(allow)):
        name,seed = token.rsplit("-",1)
        selected = {arm:r["code"] for (b,s,arm),r in runs.items()
                    if (b,s)==(name,int(seed)) and r["chosen"] and arm in (target,*baselines)}
        data = result[token] = dict(selected=selected,measurements={},vs={},unavailable=[])
        for arm in [target,*baselines]:
            code = selected.get(arm)
            if code not in boards or not boards[code]["admissible"]:
                data["unavailable"].append(arm)
                continue
            evidence = json.loads((cache/code/"evidence.json").read_bytes())
            data["measurements"][arm] = evaluate(evidence,boards[code])
        measured = data["measurements"]
        for arm in baselines:
            if arm not in measured or target not in measured:
                continue
            require(boards[selected[target]]["contract"]==boards[selected[arm]]["contract"],
                    "unmatched solver or probe support")
            data["vs"][arm] = directions(measured[target],measured[arm])
    return dict(schema="haslam.review.r9.interpolation/1",target=target,groups=result,
                scope="Nominal sensitivity only. The original comparison is unchanged.")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache",type=Path)
    p.add_argument("indices",nargs="+",type=Path)
    p.add_argument("--allow",required=True,nargs="+")
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--target",default="r9")
    p.add_argument("--against",nargs="+",default=["ordinary","retry","r8"])
    a = p.parse_args()
    result = analyze(a.indices,a.cache,a.allow,a.target,a.against)
    a.out.write_text(json.dumps(result,allow_nan=False,sort_keys=True,indent=2)+"\n")
    for name,group in result["groups"].items():
        print(name,{k:len(v["changes"]) for k,v in group["vs"].items()},group["unavailable"])
