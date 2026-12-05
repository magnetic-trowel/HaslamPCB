# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verification: haslam.place.exact.ExactModel's pad, hole and courtyard findings against a brute force.

The model polygonizes pads (legalize.pad_shape), places them with shapely affine transforms and finds
pairs through two prefilters (clearance envelopes, shapely.dwithin). The brute force here uses neither:
every pad is a skeleton (point, segment, rectangle) plus a radius placed with KiCad's RotatePoint written
out again (board = origin + R(rot)(lx, s ly), pad angle = rot + s lrot), distances are skeleton distance
minus radii (exact for circles, ovals and rounded rectangles), and every pair of parts and pads is tested.
Pads get random shapes, sizes, offsets and angles, parts random poses at any angle on both sides; each
trial also draws .kicad_dru net and footprint clearances up to 4 mm, pad-local clearances, mask expansions
and a mask web, which the prefilters must follow (the mask test reuses the model's polygon distance, so
it tries the prefilter only).

Prints, per finding type, the findings only one side reports, and the largest gap between the model's
polygon distance and the exact one. A finding only the brute force reports within 2 x ARC_ERR of its
threshold is the stated polygon error, not a prefilter miss.

Run from the repo root: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_exact_pad_clearance.py [trials]
"""
import math
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

from haslam.board.kicad_file import load
from haslam.place import exact
from haslam.place.legalize import ARC_ERR
from haslam.place.problem import Problem
from haslam.place.state import State

FIXTURE = Path(__file__).resolve().parents[3] / "haslam" / "tests" / "data" / "board" / "fixture.kicad_pcb"


def rot(u, v, deg):
    a = math.radians(deg)
    return u * math.cos(a) + v * math.sin(a), -u * math.sin(a) + v * math.cos(a)


def skeletons(pd, pose):
    """[(skeleton geometry in board mm, radius)] of a pad's copper and of its hole."""
    x, y, r, side = pose
    s = 1.0 if side == "F" else -1.0
    cu, cv = rot(pd.lx, s * pd.ly, r)
    cx, cy = x + cu, y + cv
    ang = r + s * pd.lrot

    def brd(u, v):
        a, b = rot(u, s * v, ang)
        return (cx + a, cy + b)
    w, h = pd.size
    ox, oy = pd.offset or (0.0, 0.0)
    out = []
    if pd.shape == "circle":
        out.append((Point(brd(ox, oy)), max(w, h) / 2))
    elif pd.shape == "oval":
        rr = min(w, h) / 2
        if abs(w - h) <= 1e-9:
            out.append((Point(brd(ox, oy)), w / 2))
        elif w > h:
            out.append((LineString([brd(ox - (w / 2 - rr), oy), brd(ox + (w / 2 - rr), oy)]), rr))
        else:
            out.append((LineString([brd(ox, oy - (h / 2 - rr)), brd(ox, oy + (h / 2 - rr))]), rr))
    else:
        rr = min(0.5, float(pd.rratio)) * min(w, h) if pd.shape == "roundrect" and pd.rratio > 0 else 0.0
        a, b = w / 2 - rr, h / 2 - rr
        if a < 1e-12 and b < 1e-12:
            out.append((Point(brd(ox, oy)), rr))
        elif a < 1e-12 or b < 1e-12:
            out.append((LineString([brd(ox - a, oy - b), brd(ox + a, oy + b)]), rr))
        else:
            out.append((Polygon([brd(ox - a, oy - b), brd(ox + a, oy - b), brd(ox + a, oy + b), brd(ox - a, oy + b)]), rr))
    hole = None
    if pd.drill:
        if pd.slot and abs(pd.slot[0] - pd.slot[1]) > 1e-9:
            sw, sh = pd.slot
            rr = min(sw, sh) / 2
            e = (sw / 2 - rr, 0.0) if sw > sh else (0.0, sh / 2 - rr)
            hole = (LineString([brd(-e[0], -e[1]), brd(e[0], e[1])]), rr)
        else:
            hole = (Point(cx, cy), pd.drill / 2)
        out.append(hole)
    return out, hole


def dist(A, B):
    return max(0.0, min(ga.distance(gb) - ra - rb for ga, ra in A for gb, rb in B))


def mutate(P, rng):
    for p in P.parts:
        for pd in p.fp.pads:
            if getattr(pd, "outline", None) is not None:
                continue
            w, h = rng.uniform(0.25, 2.0), rng.uniform(0.25, 2.0)
            pd.lrot = rng.choice([0.0, 90.0, 180.0, 270.0, rng.uniform(0, 360)])
            if pd.drill:
                pd.shape = rng.choice(["circle", "oval", "rect", "roundrect"])
                d = rng.uniform(0.3, 1.0)
                pd.drill, pd.slot = d, None
                if rng.random() < 0.3:
                    pd.slot = (d, d * rng.uniform(1.2, 2.5)) if rng.random() < 0.5 else (d * rng.uniform(1.2, 2.5), d)
                m = max(pd.slot) if pd.slot else d
                w, h = m + rng.uniform(0.2, 0.8), m + rng.uniform(0.2, 0.8)
                pd.offset = (0.0, 0.0)
            else:
                pd.shape = rng.choice(["circle", "oval", "rect", "roundrect"])
                pd.offset = (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)) if rng.random() < 0.3 else (0.0, 0.0)
            if pd.shape == "circle":
                h = w
            pd.size = (w, h)
            pd.rratio = rng.choice([0.0, 0.1, 0.25, 0.5, rng.uniform(0, 0.5)])


def stress(P, rng, base_custom):
    """Rules that reach past every net class: net and footprint .kicad_dru clearances, pad-local clearances,
    solder-mask expansions and a minimum mask web (the prefilters must widen with each)."""
    rules = P.board.rules
    extra = []
    if rng.random() < 0.6:
        extra.append(dict(name="n1", condition="A.NetName == 'SIG1' && B.NetName == 'GND'", layer="",
                          constraints=[dict(type="clearance", min=round(rng.uniform(0.5, 4.0), 3))]))
    if rng.random() < 0.4:
        extra.append(dict(name="f1", condition="A.memberOfFootprint('U2')", layer="",
                          constraints=[dict(type="clearance", min=round(rng.uniform(0.05, 1.5), 3))]))
    if rng.random() < 0.4:
        extra.append(dict(name="n2", condition="A.NetName == 'SIG2'", layer=rng.choice(["", "F.Cu", "B.Cu"]),
                          constraints=[dict(type="clearance", min=round(rng.uniform(0.3, 2.5), 3))]))
    rng.shuffle(extra)
    rules.custom = list(base_custom) + extra
    rules.mask_margin = rng.choice([0.0, 0.05, rng.uniform(0, 0.3)])
    rules.mask_min_width = rng.choice([0.0, 0.1, rng.uniform(0, 0.4)])
    for p in P.parts:
        for pd in p.fp.pads:
            pd.clearance = rng.uniform(0.3, 1.5) if rng.random() < 0.1 else 0.0
            pd.mask_margin = rng.uniform(-0.05, 0.5) if rng.random() < 0.2 else None


def main(trials=300, seed=0):
    rng = random.Random(seed)
    P = Problem.build(load(FIXTURE))
    st = State(P)
    only_model, only_brute, both = Counter(), Counter(), Counter()
    near_thr = Counter()
    worst_poly = 0.0          # model distance - exact distance (>= 0: the polygons are inscribed)
    worst_neg = 0.0
    worst_miss = None
    n = len(P.parts)
    base_custom = list(P.board.rules.custom or [])
    for t in range(trials):
        mutate(P, rng)
        stress(P, rng, base_custom)
        E = exact.ExactModel(P, st)
        span = rng.choice([4.0, 8.0, 15.0])
        poses = {}
        for p in P.parts:
            ang = rng.choice([0.0, 90.0, 180.0, 270.0, rng.uniform(0, 360), rng.uniform(0, 360)])
            poses[p.i] = (round(30 + rng.uniform(-span, span), 4), round(20 + rng.uniform(-span, span), 4), ang, p.side)
            E.sh[p.i] = E._shapes(p.i, poses[p.i])
            E.env[p.i] = E.sh[p.i]["env"]
        found = E.check(parts=range(n), max_items=10 ** 6)
        model = Counter()
        for v in found:
            if v["type"] == "clearance" and "<" in v["detail"]:
                a, b = v["detail"].split(" ")[0].split("-")
                model[("clearance", v["parts"][0], v["parts"][1], a, b)] += 1
            elif v["type"] == "hole_clearance":
                d = v["detail"].replace("hole ", "").split(" - pad ")
                model[("hole_clearance", v["parts"][0], v["parts"][1], d[0], d[1])] += 1
            elif v["type"] == "solder_mask_bridge" and v["detail"].startswith("mask openings of "):
                d = v["detail"][len("mask openings of "):].split(" ")
                model[("mask_bridge", v["parts"][0], v["parts"][1], d[0], d[2])] += 1
            elif v["type"] == "hole_to_hole":
                model[("hole_to_hole", v["parts"][0], v["parts"][1], "", "")] += 1
        sk = {p.i: [skeletons(pd, poses[p.i]) for pd in p.fp.pads] for p in P.parts}
        rules = P.board.rules
        hc, hh = float(rules.hole_clearance or 0), float(rules.hole_to_hole or 0)
        brute, margin = Counter(), {}
        for i in range(n):
            for j in range(i + 1, n):
                pi, pj = P.parts[i].fp.pads, P.parts[j].fp.pads
                rule = E._rule_best(i, E.sh[i], j, E.sh[j])
                for a, da in enumerate(pi):
                    for b, db in enumerate(pj):
                        d = dist(sk[i][a][0], sk[j][b][0])
                        # the model's own distance for the same pads: the polygon error
                        dm = E.sh[i]["pads"][a][0].distance(E.sh[j]["pads"][b][0])
                        worst_poly = max(worst_poly, dm - d)
                        worst_neg = min(worst_neg, dm - d)
                        if not (da.net and da.net == db.net):
                            for side in (0, 1):
                                if side in E.cs[i][a] and side in E.cs[j][b]:
                                    r = rule
                                    nr = E._net_rule(i, da, j, db, side)
                                    if nr is not None and (r is None or nr[0] > r[0]):
                                        r = nr
                                    base = r[1] if r is not None else max(E._net_clr(da.net), E._net_clr(db.net))
                                    need = max(base, exact._local_clr(da), exact._local_clr(db))
                                    if d < need - E.tol:
                                        k = ("clearance", i, j, str(da.number), str(db.number))
                                        brute[k] += 1
                                        margin[k] = min(margin.get(k, 9), need - E.tol - d)
                        if E.mask_on and not (da.net and da.net == db.net) and not exact._npth_without_copper(da) \
                                and not exact._npth_without_copper(db):
                            web = max(E.mask_web, 1e-4)
                            for side in (0, 1):
                                if side in E.ms[i][a] and side in E.ms[j][b]:
                                    gap = dm - E.mm[i][a] - E.mm[j][b]      # the model's polygons: the prefilter is on trial
                                    if gap < web - 1e-6:
                                        k = ("mask_bridge", i, j, str(da.number), str(db.number))
                                        brute[k] += 1
                                        margin[k] = min(margin.get(k, 9), web - 1e-6 - gap + 1.0)
                        for (X, Y, pa, pb, ka, kb, rx, ry) in ((i, j, da, db, a, b, i, j), (j, i, db, da, b, a, j, i)):
                            hole = sk[X][ka][1]
                            if hole is None or not hc or (pa.net and pa.net == pb.net) or exact._no_copper(pb):
                                continue
                            d2 = dist([hole], sk[Y][kb][0])
                            if d2 < max(hc, exact._local_clr(pa), exact._local_clr(pb)) - E.tol:
                                k = ("hole_clearance", rx, ry, str(pa.number), str(pb.number))
                                brute[k] += 1
                                margin[k] = min(margin.get(k, 9), hc - E.tol - d2)
                        ha, hb = sk[i][a][1], sk[j][b][1]
                        if ha is not None and hb is not None and hh and dist([ha], [hb]) < hh - E.tol:
                            k = ("hole_to_hole", i, j, "", "")
                            brute[k] += 1
                            margin[k] = min(margin.get(k, 9), hh - E.tol - dist([ha], [hb]))
        for k in set(model) | set(brute):
            if model[k] == brute[k]:
                both[k[0]] += model[k]
            elif model[k] > brute[k]:
                only_model[k[0]] += model[k] - brute[k]
            else:
                only_brute[k[0]] += brute[k] - model[k]
                if margin[k] <= 2 * ARC_ERR + 1e-9:
                    near_thr[k[0]] += brute[k] - model[k]
                elif worst_miss is None or margin[k] > worst_miss[0]:
                    worst_miss = (margin[k], t, k)
    print(f"{trials} random placements of {n} parts, random pad shapes, any angle, both sides")
    for kind in ("clearance", "hole_clearance", "hole_to_hole", "mask_bridge"):
        print(f"  {kind:15s} agreed {both[kind]:7d}   model only {only_model[kind]:4d}   brute only {only_brute[kind]:4d} "
              f"(of them within 2 x ARC_ERR = {2 * ARC_ERR} mm of the threshold: {near_thr[kind]})")
    print(f"  model polygon distance - exact distance: max {worst_poly:.6f} mm, min {worst_neg:.2e} mm "
          f"(inscribed polygons: expected 0 .. {2 * ARC_ERR})")
    print(f"  worst miss beyond the polygon error: {worst_miss}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 300)
