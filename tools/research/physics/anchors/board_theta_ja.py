# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Anchor check 4: haslam.em.thermal against the measured junction-to-air resistance of 15 boards.

Measurements: Texas Instruments application report SLVAE85A (Feb 2019, rev. Sep 2025), "An empirical analysis of the
impact of board layout on LDO thermal performance": three regulators (WSON-6, TO-252, SOT-23-5), each on five boards of
3 x 3 in with more and more copper. This file holds numbers only: the measured values, the dimensions the report states,
and main dimensions read off its layer drawings to about 0.1 mm (planes, pours, lands, tracks to the connectors, via
arrays). It holds none of the report's drawings. Left out: component lands other than the regulator's, the jumper block,
solder, the parts' bodies.

Criteria (fixed before the run, docs/research/physics/anchors-2611.md, check 4):
  order   for each package, every pair of layouts whose measured values differ by more than 10 % is ranked as measured
  PASS    order holds and every case is within +-20 %
  FAIL    a pair is misordered or a case is beyond +-30 %
  between undecided
Nothing is fitted: h, the laminate and the copper are haslam.materials' values, the junction path is the datasheet value
haslam.excite.heat.JUNCTION_KEYS takes first. What the report does not state is in UNSTATED, each varied alone.

Run:  PYTHONPATH=haslam/src python tools/research/physics/anchors/board_theta_ja.py [--pitch 0.25] [--sensitivity]
Exit code: 0 pass, 1 fail, 2 undecided. About a minute per layout set at 0.25 mm.
"""
from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "haslam" / "src"))

from shapely.geometry import LineString, Point, Polygon, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

from haslam import materials as MAT  # noqa: E402
from haslam.em import thermal as TH  # noqa: E402
from haslam.em.mesh import Layer, Mesh, Via  # noqa: E402

LAYOUTS = ("1S0P", "disconnected", "high-K", "enhanced", "saturated")
# theta_JA, K/W: report Figs. 3-2, 3-3, 3-4 (WSON 1S0P: Fig. 3-1 and text)
MEASURED = {
    "WSON": (169.2, 83.1, 61.3, 46.8, 43.2),
    "TO-252": (91.2, 46.1, 31.9, 26.8, 26.3),
    "SOT-23": (227.0, 156.0, 155.0, 108.0, 104.0),
}
# (P_D W, highest ambient C before thermal shutdown): report Table B-1. theta_JA is minus the slope.
TABLE_B1 = {
    "WSON": (((0, 175), (.26, 130), (.51, 88), (.90, 23)), ((0, 178), (.59, 129), (1.14, 83)),
             ((0, 178), (.74, 130), (1.49, 87)), ((0, 179), (.83, 135), (1.73, 98)), ((0, 177), (.84, 139), (1.64, 106))),
    "TO-252": (((0, 182), (.51, 135), (1.00, 90), (1.70, 27)), ((0, 178), (1.00, 134), (1.95, 88)),
               ((0, 180), (1.53, 133), (3.01, 84)), ((0, 178), (1.77, 129), (3.51, 84)), ((0, 177), (1.81, 128), (3.62, 82))),
    "SOT-23": (((0, 165), (.20, 124), (.39, 80), (.62, 24)), ((0, 164), (.25, 126), (.49, 88)),
               ((0, 163), (.27, 122), (.53, 81)), ((0, 166), (.36, 128), (.69, 91)), ((0, 164), (.38, 127), (.76, 85))),
}
# junction to pads, K/W: the first of heat.JUNCTION_KEYS each datasheet states (Thermal Information tables)
R_JP = {"WSON": (20.8, "theta_JC(bottom), TPS745"), "TO-252": (2.8, "theta_JC(bottom), TPS7B82-Q1 KVU"),
        "SOT-23": (63.8, "psi_JB, TLV755P DBV, JEDEC board")}

# stated by the report: 3 in square, 2 oz outer and 1 oz inner copper, vias 10 mil hole, 17 um plating
SIZE, CU, DRILL, PLATING = 76.2, (.070, .035, .035, .070), .254, 17e-6
PLANE = (1.0, 1.0, 75.2, 75.2)        # 2.92 in square: the stated 8.53 in2
SLIT, GAP, ANTIPAD, THIN = .13, .19, .77, .2
# not stated: the dielectric split (the project's default for an unknown stackup, JLC04161H-7628), the cooling (an oven
# just switched off, 23-139 C: haslam's still-air value), where the die sits (heat enters by all the part's pads)
GAPS = (.2104, 1.065, .2104)
UNSTATED = {
    "h = 8 W/m2K": dict(h=8.0), "h = 15 W/m2K": dict(h=15.0), "h = 20 W/m2K": dict(h=20.0),
    "dielectric 0.36/0.78/0.36 mm": dict(gaps=(.36, .78, .36)),
    "dielectric 0.5/0.5/0.5 mm": dict(gaps=(.5, .5, .5)),
    "all heat by the exposed pad": dict(pads="exposed"),
    "laminate k 0.4/1.06": dict(k_fr4=.4, k_fr4_in=1.06),
}


def mirror(pts):
    return [(SIZE - x, y) for x, y in pts]


def grid(x0, y0, nx, ny, p=.762):
    return [(x0 + i * p, y0 + j * p) for j in range(ny) for i in range(nx)]


def stitch(rows, p=6.35):
    """Staggered stitching vias: (y, x of the first) per row, to the plane's edge."""
    return [(x, y) for y, x0 in rows for x in np.arange(x0, 74.8, p)]


def lands(ys_top, ys_bot, tops, bots, ys_j=((25.7, 31.4), (44.8, 50.5))):
    """The connector lands (5.7 x 8.2 mm) and test points (4.8 x 3.5 mm)."""
    out = [box(x, a, x + 8.2, b) for a, b in ys_j for x in (.6, 67.4)]
    out += [box(x, ys_top, x + 4.8, ys_top + 3.5) for x in tops]
    return out + [box(x, ys_bot, x + 4.8, ys_bot + 3.5) for x in bots]


# per package: pads {name: box} ("EP" exposed), tracks [(net, points, width)] on the top, signal links on the bottom (on
# inner layer 2 where the bottom is a plane), their vias, the pad's own vias, pours and via arrays of the richer layouts
WSON = dict(
    pads={"EP": box(37.36, 37.1, 38.52, 38.8), **{f"L{k}": box(36.75, y - .15, 37.2, y + .15) for k, y in enumerate((37.3, 37.95, 38.7))},
          **{f"R{k}": box(38.7, y - .15, 39.15, y + .15) for k, y in enumerate((37.3, 37.95, 38.7))}},
    gnd=("EP",),
    lands=lands(2.9, 69.8, (12.9, 28.1, 43.3, 58.6), (12.9, 28.1, 43.3, 58.6)),
    tracks=[("GND", [(8.8, 28.6), (67.4, 28.6)], .39), ("GND", [(38.0, 28.6), (38.0, 37.1)], THIN),
            ("VIN", [(36.95, 38.8), (19.8, 38.8), (11.4, 47.4), (8.8, 47.4)], .56),
            ("VOUT", [(38.95, 38.8), (56.2, 38.8), (64.6, 47.4), (67.4, 47.4)], .56),
            ("VIN", [(36.9, 38.8), (36.9, 60.5), (30.5, 66.9), (30.5, 69.8)], THIN),
            ("VOUT", [(38.9, 38.8), (38.9, 60.5), (45.6, 66.9), (45.6, 69.8)], THIN),
            ("GND", [(15.2, 6.4), (15.2, 8.9), (4.8, 19.0), (4.8, 25.7)], THIN),
            ("GND", [(61.0, 6.4), (61.0, 8.9), (71.4, 19.0), (71.4, 25.7)], THIN),
            ("EN", [(30.4, 6.4), (30.4, 24.2)], THIN), ("PG", [(45.7, 6.4), (45.7, 24.2)], THIN),
            ("GND", [(31.4, 44.9), (31.4, 50.8), (15.2, 66.9), (15.2, 69.8)], THIN),
            ("GND", [(44.6, 44.9), (44.6, 50.8), (61.0, 66.9), (61.0, 69.8)], THIN),
            ("EN", [(8.0, 37.95), (33.0, 37.95), (33.9, 37.3), (36.9, 37.3)], THIN)],
    links=[[(30.4, 24.1), (30.4, 38.1)], [(45.7, 24.1), (34.5, 34.0), (34.5, 44.9)], [(31.5, 37.1), (31.5, 44.9)],
           [(41.0, 36.2), (44.7, 40.0), (44.7, 44.9)], [(34.5, 50.8), (49.5, 50.8)]],
    own=[(38.05, 37.75), (38.05, 38.5)],
    small=(35.4, 33.6, 40.6, 42.5), bottom=(21.7, 21.6, 54.0, 54.0), island=(35.4, 33.9, 40.8, 42.6),
    pour=(29.2, 33.7, 47.0, 42.6),
    array=grid(36.2, 35.1, 6, 3) + grid(36.96, 39.85, 4, 3),
    vin=[(37.0, 38.5), (1.0, 38.5), (1.0, 50.5), (18.6, 50.5), (36.4, 40.1)],
    stitch=[(7.3, 1.5), (13.7, 4.65), (20.0, 1.5), (26.4, 4.65), (32.7, 1.5), (51.8, 4.65), (58.2, 1.5), (64.5, 4.65), (70.9, 1.5)])
TO252 = dict(
    pads={"EP": box(35.3, 32.4, 40.9, 38.4), **{f"P{k}": box(x, 40.5, x + .82, 43.3) for k, x in enumerate((34.9, 36.1, 38.3, 39.5))}},
    gnd=("EP",),
    lands=lands(3.1, 69.9, (28.1, 43.4), (12.9, 28.1, 43.4, 58.6)),
    tracks=[("GND", [(8.8, 28.5), (67.4, 28.5)], .59), ("GND", [(38.1, 28.5), (38.1, 32.5)], THIN),
            ("VIN", [(35.3, 41.9), (17.4, 41.9), (12.2, 47.2), (8.8, 47.2)], .5),
            ("VOUT", [(39.9, 41.9), (58.8, 41.9), (64.0, 47.2), (67.4, 47.2)], .5),
            ("VIN", [(35.3, 43.0), (35.3, 61.4), (30.1, 66.6), (30.1, 69.9)], THIN),
            ("VOUT", [(39.9, 43.0), (39.9, 61.4), (45.2, 66.6), (45.2, 69.9)], THIN),
            ("GND", [(35.4, 35.3), (33.7, 35.3), (32.4, 36.6), (32.4, 40.4), (30.5, 40.4)], THIN),
            ("GND", [(40.8, 35.3), (42.6, 35.3), (43.9, 36.6), (43.9, 40.4), (45.7, 40.4)], THIN),
            ("GND", [(30.5, 49.8), (30.5, 51.4), (15.2, 66.4), (15.2, 69.9)], THIN),
            ("GND", [(45.7, 49.8), (45.7, 51.4), (61.0, 66.4), (61.0, 69.9)], THIN),
            ("GND", [(48.1, 4.8), (59.6, 4.8), (71.0, 16.0), (71.0, 25.7)], THIN), ("EN", [(30.5, 6.6), (30.5, 8.9)], THIN)],
    links=[[(30.5, 8.9), (30.5, 38.2)], [(8.9, 38.2), (30.5, 38.2), (32.2, 40.0), (37.0, 40.0)], [(30.5, 40.4), (30.5, 49.8)],
           [(45.7, 40.4), (45.7, 49.8)]],
    own=grid(35.8, 32.9, 7, 8),
    small=(35.4, 31.8, 41.1, 39.7), bottom=(21.4, 21.4, 54.6, 54.6), island=(35.3, 30.6, 41.1, 38.8),
    pour=(31.1, 30.6, 45.0, 40.3),
    array=grid(35.8, 31.4, 7, 2),
    vin=[(35.0, 40.7), (1.0, 40.7), (1.0, 50.4), (18.2, 50.4), (34.5, 43.9)],
    stitch=[(5.3, 6.0), (11.7, 2.85), (18.0, 6.0), (24.4, 2.85), (30.7, 6.0), (37.1, 2.85), (56.2, 6.0), (62.5, 2.85), (68.9, 6.0)])
SOT23 = dict(
    pads={"IN": box(36.25, 37.0, 37.2, 37.6), "GND": box(36.25, 37.95, 37.2, 38.55), "EN": box(36.25, 38.9, 37.2, 39.5),
          "OUT": box(39.05, 37.0, 40.0, 37.6), "NC": box(39.05, 38.9, 40.0, 39.5)},
    gnd=("GND",),
    lands=lands(2.9, 70.1, (12.9, 28.1, 43.4, 58.6), (28.1, 43.4)),
    tracks=[("GND", [(8.8, 47.8), (67.4, 47.8)], .51), ("GND", [(38.15, 47.8), (38.15, 38.25)], THIN),
            ("GND", [(34.7, 38.25), (41.5, 38.25)], THIN),
            ("VIN", [(36.7, 37.3), (21.7, 37.3), (13.3, 28.6), (8.8, 28.6)], .57),
            ("VOUT", [(39.5, 37.3), (54.6, 37.3), (62.9, 28.6), (67.4, 28.6)], .57),
            ("VIN", [(36.4, 37.0), (36.4, 14.9), (30.5, 9.0), (30.5, 6.4)], THIN),
            ("VOUT", [(39.8, 37.0), (39.8, 14.9), (45.7, 9.0), (45.7, 6.4)], THIN),
            ("GND", [(34.7, 31.4), (34.7, 28.6), (15.2, 9.0), (15.2, 6.4)], THIN),
            ("GND", [(41.5, 31.4), (41.5, 28.6), (61.0, 9.0), (61.0, 6.4)], THIN),
            ("GND", [(48.2, 71.8), (58.2, 71.8), (71.5, 58.4), (71.5, 50.5)], THIN),
            ("EN", [(34.7, 40.0), (35.6, 39.2), (36.4, 39.2)], THIN), ("EN", [(30.5, 67.7), (30.5, 70.1)], THIN)],
    links=[[(8.9, 38.2), (33.0, 38.2), (34.7, 40.0), (34.7, 63.5), (30.5, 67.7)], [(34.7, 31.4), (34.7, 38.25)],
           [(41.5, 31.4), (41.5, 38.25)]],
    own=[], tie=[(34.7, 38.25), (41.5, 38.25)], extra=[(38.1, 38.25)],
    small=(35.5, 33.9, 40.7, 42.7), bottom=(21.6, 21.7, 54.7, 54.8), island=(35.5, 33.9, 40.8, 42.7),
    pour=(29.2, 33.8, 47.1, 42.7),
    array=grid(36.96, 34.5, 4, 3) + grid(36.2, 40.45, 6, 3),
    vin=[(37.0, 37.7), (1.0, 37.7), (1.0, 25.7), (18.6, 25.7), (35.9, 36.0)],
    stitch=[(3.5, 2.05), (9.8, 5.3), (16.2, 2.05), (22.6, 5.3), (28.9, 2.05), (48.0, 5.3), (54.4, 2.05), (60.7, 5.3), (67.1, 2.05), (73.5, 5.3)])
PACKAGES = {"WSON": WSON, "TO-252": TO252, "SOT-23": SOT23}


def _net_of(d, name, g):
    """The net of a pad or a land: that of the top-side track that touches it (heat crosses only copper of one net),
    else its own name."""
    nets = {net for net, pts, w in d["tracks"] if LineString(pts).buffer(w / 2).intersects(g)}
    if len(nets) > 1:
        raise ValueError(f"{name}: tracks of {sorted(nets)} touch it")
    return nets.pop() if nets else name


def copper(pk, layout):
    """([{net: shapely geometry}] per layer, [(net, layer, points, width)] tracks, [(x, y)] vias) of one board."""
    d, k = PACKAGES[pk], LAYOUTS.index(layout)
    per = [{} for _ in range(4)]

    def add(layer, net, g):
        per[layer].setdefault(net, []).append(g)
    tracks = [(net, 0, pts, w) for net, pts, w in d["tracks"]]
    links = [(f"S{i}", 3 if k < 2 else 2, pts, THIN) for i, pts in enumerate(d["links"])]
    vias = list(d["own"]) + sorted({p for pts in d["links"] for p in (pts[0], pts[-1])})
    ground = list(d["own"]) + list(d.get("tie", []))       # the vias at ground
    if k == 1:
        vias += d.get("extra", [])
        ground += d.get("extra", [])
    for i, (name, g) in enumerate([*d["pads"].items(), *((f"J{i}", g) for i, g in enumerate(d["lands"]))]):
        add(0, "GND" if name in d["gnd"] else _net_of(d, name, g), g)
    holes = lambda vs: unary_union([Point(x, y).buffer(ANTIPAD / 2) for x, y in vs]) if vs else Polygon()
    rest = lambda vs: [v for v in vias if v not in set(vs)]
    slots = lambda layer: unary_union([LineString(p).buffer(w / 2 + (SLIT if layer else GAP)) for _n, l, p, w in tracks + links
                                       if l == layer and not (layer == 0 and _n == "GND")] or [Polygon()])
    if k >= 3:
        vias += d["array"]
        ground += d["array"]
    if k == 4:
        st = stitch(d["stitch"])
        vias += st
        ground += st
    plane = box(*PLANE)
    if k == 1:
        xs = [1.0, 10.3, 19.55, 28.8, 38.05, 47.5, 56.8, 66.05, 75.2]
        for layer in (1, 2):
            for i, (a, b) in enumerate(zip(xs[:-1], xs[1:])):
                for j, (y0, y1) in enumerate(((1.0, 38.15), (38.15, 75.2))):
                    add(layer, f"I{layer}{i}{j}", box(a, y0, b, y1).buffer(-SLIT / 2, join_style="mitre") - holes(vias))
        add(3, "GND", box(*d["small"]))
    if k == 2:
        add(1, "GND", plane - holes(rest(ground)))
        add(2, "NC2", plane - slots(2) - holes(vias))
        add(3, "GND", box(*d["bottom"]) - holes(rest(ground)))
    if k == 3:
        isl = box(*d["island"])
        add(1, "GND", isl - holes(rest(ground)))
        for i, half in enumerate((box(1.0, 1.0, 38.05 - SLIT / 2, 75.2), box(38.05 + SLIT / 2, 1.0, 75.2, 75.2))):
            add(1, f"I{i}", half - isl.buffer(SLIT, join_style="mitre") - holes(rest(ground)))
        add(2, "GND", plane - slots(2) - holes(rest(ground)))
        add(3, "GND", box(*d["bottom"]) - holes(rest(ground)))
    if k == 4:
        for layer in (1, 2, 3):
            add(layer, "GND", plane - (slots(2) if layer == 2 else Polygon()) - holes(rest(ground)))
    if k >= 3:
        others = unary_union([g for n, g in d["pads"].items() if n not in d["gnd"]]).buffer(GAP, join_style="mitre")
        top = box(*d["pour"]) if k == 3 else plane
        if k == 4:
            for net, poly in (("VIN", d["vin"]), ("VOUT", mirror(d["vin"]))):
                add(0, net, Polygon(poly))
                others = others.union(Polygon(poly).buffer(GAP, join_style="mitre"))
            wide = [t for t in tracks if t[3] > THIN and t[0] != "GND"]
            tracks = [t for t in tracks if t not in wide]
        add(0, "GND", top - slots(0) - others)
    out = [{n: unary_union(gs) for n, gs in p.items()} for p in per]
    return out, tracks + links, vias


def theta_ja(pk, layout, pitch=.25, h=MAT.H_AIR, gaps=GAPS, k_fr4=MAT.K_FR4_THROUGH, k_fr4_in=MAT.K_FR4_IN, pads="all", r_jp=None):
    """Junction rise per watt (K/W) of haslam.em.thermal on one board, painted as haslam.em.kicad.BoardMesh paints one."""
    per, tracks, vias = copper(pk, layout)
    z = [sum(gaps[k:]) + sum(CU[k + 1:]) for k in range(4)]
    m = Mesh.over(0, 0, SIZE, SIZE, pitch, [Layer(n, z[k], CU[k]) for k, n in enumerate(("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"))])
    for layer, nets in enumerate(per):
        for net, g in nets.items():
            m.paint(layer, net, g)
    for net, layer, pts, w in tracks:
        if w >= 3 * pitch:
            m.paint(layer, net, LineString(pts).buffer(w / 2))
        else:
            m.paint_line(layer, net, pts, w)
    m.vias = [Via(x, y, [0, 1, 2, 3], 0, DRILL, PLATING) for x, y in vias]
    p = PACKAGES[pk]["pads"]
    cells = [(0, j, i) for n, g in p.items() if pads == "all" or n == "EP" or "EP" not in p
             for j, i in zip(*np.nonzero(m.coverage(g) >= m.MIN_COV))]
    r = R_JP[pk][0] if r_jp is None else r_jp
    th = TH.Thermal(m, list(gaps), h=h, k_fr4=k_fr4, k_fr4_in=k_fr4_in, junctions=[(cells, 1.0 / r, 0.0)])
    return float(th.solve_j(np.zeros(m.lab.shape), np.array([1.0]))[1][0])


def misordered(measured, model, apart=.10):
    """Pairs (i, j) the measurement separates by more than `apart` of the smaller and the model ranks the other way."""
    return [(i, j) for i, j in itertools.combinations(range(len(measured)), 2)
            if abs(measured[i] - measured[j]) > apart * min(measured[i], measured[j])
            and (measured[i] - measured[j]) * (model[i] - model[j]) <= 0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pitch", type=float, default=.25)
    ap.add_argument("--sensitivity", action="store_true", help="vary each input the report does not state, alone")
    a = ap.parse_args(argv)
    worst, wrong = 0.0, []
    for pk, meas in MEASURED.items():
        got = [theta_ja(pk, l, a.pitch) for l in LAYOUTS]
        wrong += [(pk, LAYOUTS[i], LAYOUTS[j]) for i, j in misordered(meas, got)]
        print(f"{pk}: R_jp {R_JP[pk][0]} K/W ({R_JP[pk][1]})")
        for l, t, g in zip(LAYOUTS, meas, got):
            worst = max(worst, abs(g / t - 1))
            print(f"  {l:13s} measured {t:6.1f}  model {g:6.1f} K/W  {g / t - 1:+5.0%}", flush=True)
        if a.sensitivity:
            for name, kw in UNSTATED.items():
                alt = [theta_ja(pk, l, a.pitch, **kw) for l in LAYOUTS]
                print(f"    {name:30s}" + "  ".join(f"{x / t - 1:+5.0%}" for x, t in zip(alt, meas)), flush=True)
    verdict = 1 if wrong or worst > .30 else 0 if worst <= .20 else 2
    print(f"largest error {worst:.0%}, misordered {wrong or 'none'}: {('pass', 'fail', 'undecided')[verdict]}")
    return verdict


if __name__ == "__main__":
    raise SystemExit(main())
