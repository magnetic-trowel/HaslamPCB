# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproducible checks on mathematical conducting sheets in millimetres."""
import argparse
from collections import Counter
import inspect
import json
from math import pi
from statistics import median

import numpy as np
from scipy.special import ellipk
import shapely as sh

from haslam.review import charge, electric

EPS = electric.EPS_PF_MM * 1000
PATCHED = "receivers" in inspect.signature(charge._common).parameters


def disc(x, y, r):
    return sh.Point(x, y).buffer(r, quad_segs=48)


def trace(x, y, u, v, w):
    return sh.LineString([(x, y), (u, v)]).buffer(w/2)


def field(copies, depth, er):
    """Return one set of three direct and reciprocal readings per copy, in fF."""
    n = int(any(code == -1 for code, z, g in copies[0]))
    r = any(code == -2 for code, z, g in copies[0])
    opts = {"receivers": n} if PATCHED else {}
    try:
        grids = charge._common(copies, True, **opts)
    except ValueError as err:
        if "no distinct finer charge mesh" in str(err):
            return ["mesh"] * len(copies)
        raise
    out = []
    for i in range(len(copies)):
        data = []
        for h, origin, panels in grids:
            col = charge._column(panels[i], depth, er, ["B"] if n else [], ["G"] if r else [])
            if col["invalid_sign"]:
                data = "sign"
                break
            values = col["values"]
            data.append([h, 1000*values["source_pF"][0],
                         *[1000*v for v in values.get("victim_pF/B", [])]])
        out.append(data)
    return out


def apertures():
    for kind in ("flat", "small", "wide", "plate"):
        h = (12.5 if kind == "plate" else 10)/9
        side = {"small": .67, "wide": 5.5}.get(kind, 1.8)
        x, y = 20.5*h, .5*h
        for r in (.12, .22, .32):
            for dx in (0., .12, .24, .36):
                pad = disc(x+dx*h, y+.4*dx*h, r)
                guard = sh.box(x-side, y-side, x+side, y+side) - pad.buffer(.1)
                sheets = [(1, 0., sh.box(-5, -5, 5, 5)), (-1, 0., pad), (-2, 0., guard)]
                if kind == "plate":
                    sheets.append((-2, 1.5, sh.box(-10, -10, x+10, 10)))
                yield f"{kind}_{r:g}_{dx:g}", sheets, 1.5, 1.


def strips():
    for length in (24., 64., 128.):
        for gap in (.025, .05, .1, .2, .5, 1., 2.):
            a = length/2
            sheets = [(1, 0., sh.box(-a, -1-gap/2, a, -gap/2)),
                      (-1, 0., sh.box(-a, gap/2, a, 1+gap/2))]
            yield f"strip_{length:g}_{gap:g}", sheets, 1., 1.


def shield(h, l):
    return [(1, 0., disc(0, 0, 1)), (-1, 2*h, disc(.2, .1, .7)),
            (-2, h, sh.box(-l, -l, l, l))]


def controls():
    yield "disc", [(1, 0., disc(0, 0, 1))], 1., 1.
    for length in (4., 12., 48.):
        yield f"free_{length:g}", [(1, 0., disc(0, 0, .5)), (-1, 0., disc(length, 0, .5))], 1., 1.
    for gap in (1., .5, .25, .125):
        plate = sh.box(0, 0, 10, 10)
        yield f"plate_gap_{gap:g}", [(1, 0., plate), (-1, gap, plate)], gap, 1.
    for h in (.2, 1., 2.):
        for l in (4, 8, 16):
            yield f"shield_{h:g}_{l}", shield(h, l), 2*h, 1.


def extra():
    for gap in (.05, .2, .8):
        w = .25
        yield f"pair_{gap}", [(1, 0., trace(-10, 0, 10, 0, w)),
              (-1, 0., trace(-10, w+gap, 10, w+gap, w)), (-2, 1.5, sh.box(-30,-12,30,12))], 1.5, 4.3
    for x in (5, 15, 35, 65):
        for h in (.25, 1.5):
            yield f"image_{x}_{h}", [(1, 0., disc(0,0,.5)), (-1, 0., disc(x,0,.5)),
                  (-2, h, sh.box(-2*x,-2*x,3*x,2*x))], h, 1.
    for l in (8, 20, 40, 80):
        for s in (1., 4.):
            yield f"guard_{l}_{s}", [(1,0.,disc(0,0,2)), (-1,0.,disc(l,.05,.4)),
                  (0,0.,sh.box(l-2,-2,l+2,2)-disc(l,.05,.6)),
                  (-2,1.5,sh.box(-l*s,-l*s,l*(1+s),l*s))], 1.5, 4.3
    for l in (12, 30, 60, 100):
        for w in (.1, .4):
            yield f"traces_{l}_{w}", [(1,0.,trace(-3,0,3,0,1)), (-1,0.,trace(l-w,-10,l+w,10,w)),
                  (0,0.,sh.box(l-4,-12,l+4,12)-trace(l-w,-10,l+w,10,w+.4)),
                  (-2,1.5,sh.box(-40,-25,l+20,25))], 1.5, 4.
    for x in (6., 10., 18., 30.):
        for r in (.12, .38):
            source = (1,0.,sh.box(-2,-12,2,12))
            pad = disc(x,.35,r) | trace(x,.35,x,4.35,.1)
            guard = (-2,0.,sh.box(2.2,-15,42,15)-pad.buffer(.14))
            base = sh.box(-14,-15,42,15)
            back = (-2,1.5,base-pad.buffer(.14))
            yield f"front_{x}_{r}", [source,(-1,0.,pad),guard,(-2,1.5,base)], 1.5, 4.
            yield f"back_{x}_{r}", [source,(-1,1.5,pad),guard,back], 1.5, 4.
            yield f"straddle_{x}_{r}", [source,(-1,1.5,pad),back], 1.5, 4.
    for h in (.25, 1.6):
        for w in (.2, 1.):
            for delta in (.07, .39, .8, 1.4):
                t = sh.box(-.5,2+delta-.1,.5,2+delta+.1)
                yield f"slot_{h}_{w}_{delta}", [(1,0.,trace(-10,0,10,0,w)), (-1,h,t),
                      (-2,h,sh.box(-12,-10,12,10)-t.buffer(.2))], h, 4.


def run(full):
    results = {}
    for group in (apertures, strips, controls) + ((extra,) if full else ()):
        for name, sheets, depth, er in group():
            results[name] = field([sheets], depth, er)[0]
    count = Counter(v if isinstance(v, str) else "physical" for v in results.values())
    out = dict(patched=PATCHED, count=len(results), status=dict(count),
               holds={k:v for k,v in results.items() if isinstance(v, str)})
    errors = []
    for length in (24, 64, 128):
        series = []
        for gap in (.025, .05, .1, .2, .5, 1., 2.):
            rows = results[f"strip_{length}_{gap:g}"]
            val = median((r[1]+r[2])/(2*length) for r in rows)
            k = gap/(2+gap)
            exact = EPS*ellipk(1-k*k)/ellipk(k*k)
            errors.append(100*abs(val/exact-1))
            series.append(val)
        assert all(a>b for a,b in zip(series,series[1:]))
    out["strip_abs_pct_median_p90_max"] = np.quantile(errors,[.5,.9,1.]).tolist()
    out["disc_fF"] = [8*EPS, median(r[1] for r in results["disc"])]
    out["free48_fF"] = [(4*EPS)**2/(4*pi*EPS*48), median(r[2] for r in results["free_48"])]
    out["plate_ratios"] = [median(r[2] for r in results[f"plate_gap_{g:g}"])*g/(100*EPS)
                           for g in (1.,.5,.25,.125)]
    out["isolated_shield_fF"] = [[r[2] for r in results[f"shield_0.2_{v}"]] for v in (4,8,16)]
    shared = field([shield(.2, v) for v in (4,8,16)], .4, 1.)
    out["shared_shield_fF"] = [[r[2] for r in rows] for rows in shared]
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    run(parser.parse_args().full)
