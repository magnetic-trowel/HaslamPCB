# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The copper of the two passive physics coupons, as plain data (no KiCad, no haslam).

panel.py turns it into KiCad boards, peec.py and heat3d.py read it for the independent predictions, predict.py names
the pads the solvers drive. Lengths in mm, y down (KiCad). One structure is a dict(name, at, rot, factor, tracks, vias,
rects, keepouts, zones, parts), in its own frame; place() moves it onto the board.

    board "em"   a tee between two U.FL launches with the device under test (DUT) on its stem: 2-port shunt-through
    board "th"   six thermally separated cells: a 4-wire trace or a meander heater over different planes
"""
from __future__ import annotations

import math

# JLC04161H-3313 as published (jlcpcb.com/impedance, read 2026-12-24); Dk from the same page
STACK = [("F.Cu", 0.035), ("prepreg", 0.0994, 4.1, "3313"), ("In1.Cu", 0.0152), ("core", 1.265, 4.6, "FR4"),
         ("In2.Cu", 0.0152), ("prepreg", 0.0994, 4.1, "3313"), ("B.Cu", 0.035)]
CU = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
BOARD = 100.0
VIA = (0.6, 0.3)                # diameter, drill: no surcharge class
LEN = 25.0                      # length of every loop's DUT track, tee to the far-end tie
LAUNCH_W = 0.17                 # launch track, near 50 ohm over In1; it drops out of a shunt-through reading
LAUNCH_D = 4.5                  # tee to the connector's centre


def _s(name, factor, **k):
    d = dict(name=name, factor=factor, at=(0, 0), rot=0.0, tracks=[], vias=[], rects=[], keepouts=[], zones=[], parts=[])
    d.update(k)
    return d


def launches(s, net):
    """Two U.FL connectors facing each other across the tee at (0, 0), their grounds stitched to In1."""
    for k, sg in ((1, -1), (2, 1)):
        # the footprint's signal pad is at (-1.525, 0): turn it to face the tee
        s["parts"].append(dict(kind="ufl", ref=f"J_{s['name']}_{k}", x=0.0, y=sg * LAUNCH_D, rot=90.0 * sg, nets=(net, "GND")))
        s["tracks"].append((net, "F.Cu", (0, 0), (0, sg * (LAUNCH_D - 1.525)), LAUNCH_W))
        for gx in (-1.475, 1.475):
            o = math.copysign(1, gx)
            s["tracks"].append(("GND", "F.Cu", (gx, sg * LAUNCH_D), (gx + o * 1.1, sg * LAUNCH_D), 0.6))
            s["vias"].append(("GND", gx + o * 1.1, sg * LAUNCH_D))
            s["tracks"].append(("GND", "F.Cu", (gx, sg * (LAUNCH_D - 0.8)), (gx + o * 1.1, sg * (LAUNCH_D - 0.8)), 0.5))
            s["vias"].append(("GND", gx + o * 1.1, sg * (LAUNCH_D - 0.8)))


def loop(name, factor, w=0.5, length=LEN, rot=0.0, slot=None, deep=False, tie_h=1.6):
    """Tee, a track w wide and `length` long, a net tie with two or more vias to the return plane."""
    s = _s(name, factor, rot=rot, dut=dict(w=w, length=length, slot=slot, deep=deep, tie_h=tie_h))
    launches(s, name)
    left = max(0.35, w / 2 + 0.1)                 # the track's round end stays inside the tie's first pad
    if length > 1.0:
        s["tracks"].append((name, "F.Cu", (0, 0), (length - left, 0), w))
    n = 4 if tie_h > 3 else 2
    ys = [(-tie_h / 2 + tie_h * (k + 0.5) / n) for k in range(n)]
    s["parts"].append(dict(kind="tie", ref=f"NT_{name}", x=length, y=0.0, rot=0.0, nets=(name, "GND"), left=left, right=0.85, h=tie_h))
    s["vias"] += [("GND", length + 0.45, y) for y in ys]
    if slot:
        s["keepouts"].append(("In1.Cu", (length / 2 - slot / 2, -5.0, length / 2 + slot / 2, 5.0)))
    if deep:                                     # return on In2: In1 cleared under the DUT, stitched beside the tee
        s["keepouts"].append(("In1.Cu", (1.9, -6.0, length + 1.8, 6.0)))
        s["zones"].append(("GND", "In2.Cu", (-3.5, -6.4, length + 2.6, 6.4)))
        s["vias"] += [("GND", 1.3, y) for y in (-3.0, -2.0, -1.0, 1.0, 2.0, 3.0)]
    return s


def thru(name, factor, part=False):
    s = _s(name, factor, dut=None)
    launches(s, name)
    if part:                                     # an 0402 from the tee to ground: 49.9 ohm on one board, 1 ohm on another
        s["parts"].append(dict(kind="r0402", ref=f"R_{name}", x=0.95, y=0.0, rot=0.0, nets=(name, "GND"), value="1R0 / 49R9 1%"))
        s["tracks"].append((name, "F.Cu", (0, 0), (0.44, 0), 0.5))
        s["tracks"] += [("GND", "F.Cu", (1.46, 0), (2.2, y), 0.5) for y in (-0.45, 0.45)]
        s["vias"] += [("GND", 2.2, -0.45), ("GND", 2.2, 0.45)]
    return s


DECAP_VIA_X = 2.37              # the (first) power via of every mount: one distance from the ports, so only the mount differs


def decap(name, factor, vias="end", extra=0.0, short=True):
    """An In2 power patch fed by both launches through a via each, and one 0402 site from it to the In1 ground.
    vias: "end" one via beyond each pad (extra: more track to it), "side" one beside each pad, "both" one each side;
    None: no site, the bare patch."""
    s = _s(name, factor, decap=dict(vias=vias, extra=extra, short=short))
    launches(s, name)
    s["tracks"] = [t for t in s["tracks"] if t[0] == "GND"]
    for sg in (-1, 1):
        s["tracks"].append((name, "F.Cu", (0, sg * 2.0), (0, sg * (LAUNCH_D - 1.525)), LAUNCH_W))
        s["vias"].append((name, 0.0, sg * 2.0))
    s["zones"].append((name, "In2.Cu", (-1.2, -3.0, 8.2, 3.0)))
    if vias:
        x0 = DECAP_VIA_X + 0.51 + (0.72 + extra if vias == "end" else 0.0)
        s["parts"].append(dict(kind="short0402" if short else "r0402", ref=f"{'NT' if short else 'C'}_{name}", x=x0, y=0.0,
                               rot=0.0, nets=(name, "GND"), value="tie" if short else "0R or 100n"))
        for sg, net in ((-1, name), (1, "GND")):
            xp = x0 + sg * 0.51
            if vias == "end":
                xv = xp + sg * (0.72 + extra)
                s["tracks"].append((net, "F.Cu", (xp, 0), (xv, 0), 0.4))
                s["vias"].append((net, xv, 0.0))
            else:
                for y in ((-0.78,) if vias == "side" else (-0.78, 0.78)):
                    s["tracks"].append((net, "F.Cu", (xp, 0), (xp, y), 0.4))
                    s["vias"].append((net, xp, y))
    return s


def strip(name, layer, w=1.0, gauge=20.0):
    """A 4-wire sheet-resistance strip of one layer: force at the ends, sense taps `gauge` apart."""
    s = _s(name, "sheet resistance of " + layer)
    a, b = 0.0, gauge + 6.0
    s["tracks"].append((name, layer, (a, 0), (b, 0), w))
    s["parts"] += [dict(kind="tht", ref=f"{name}_{t}", x=x, y=y, rot=0.0, nets=(name,), drill=0.9, dia=1.8)
                   for t, x, y in (("F1", a, 0), ("F2", b, 0), ("S1", 3.0, 2.6), ("S2", 3.0 + gauge, 2.6))]
    s["tracks"] += [(name, layer, (x, 0), (x, 2.6), 0.15) for x in (3.0, 3.0 + gauge)]
    return s


CELL_W, CELL_H = 48.0, 31.33    # one thermal cell of the "th" board, between 2 mm milled slots


def trace_cell(name, factor, plane=None, w=1.0, gauge=24.0):
    s = _s(name, factor, heat=dict(kind="trace", w=w, gauge=gauge, plane=plane))
    x0 = 19.5
    s["tracks"].append((name, "F.Cu", (-x0, 0), (x0, 0), w))
    s["parts"] += [dict(kind="tht", ref=f"{name}_F{k}", x=x, y=0.0, rot=0.0, nets=(name,), drill=1.3, dia=2.8)
                   for k, x in ((1, -x0), (2, x0))]
    for k, x in ((1, -gauge / 2), (2, gauge / 2)):
        s["tracks"].append((name, "F.Cu", (x, 0), (x, 9.0), 0.15))
        s["parts"].append(dict(kind="tht", ref=f"{name}_S{k}", x=x, y=9.0, rot=0.0, nets=(name,), drill=0.9, dia=1.8))
    _plane(s, plane)
    return s


MEANDER = dict(w=0.15, pitch=0.30, side=10.0)


def meander_path():
    """[(x, y)] of the serpentine, centred on (0, 0): vertical legs, `side` square."""
    n = int(MEANDER["side"] / MEANDER["pitch"])
    n -= n % 2                                                        # even: both ends on the same (lower) edge
    x0, h, pts = -(n - 1) * MEANDER["pitch"] / 2, MEANDER["side"] / 2, []
    for k in range(n):
        x = x0 + k * MEANDER["pitch"]
        pts += [(x, h), (x, -h)] if k % 2 == 0 else [(x, -h), (x, h)]
    return pts


def meander_cell(name, factor, plane=None):
    s = _s(name, factor, heat=dict(kind="meander", plane=plane))
    p = meander_path()
    s["tracks"] += [(name, "F.Cu", a, b, MEANDER["w"]) for a, b in zip(p[:-1], p[1:])]
    for k, ((x, y), sg) in enumerate(((p[0], -1), (p[-1], 1)), 1):
        s["tracks"] += [(name, "F.Cu", (x, y), (x, y + 0.6), 0.15), (name, "F.Cu", (x, y + 0.6), (sg * 19.5, y + 0.6), 0.6),
                        (name, "F.Cu", (x, y + 0.6), (x, 12.0), 0.15)]
        s["parts"] += [dict(kind="tht", ref=f"{name}_F{k}", x=sg * 19.5, y=y + 0.6, rot=0.0, nets=(name,), drill=1.3, dia=2.8),
                       dict(kind="tht", ref=f"{name}_S{k}", x=x, y=12.0, rot=0.0, nets=(name,), drill=0.9, dia=1.8)]
    _plane(s, plane)
    return s


PLANE_HALF = (22.5, 14.2)


def _plane(s, layer):
    if layer:
        a, b = PLANE_HALF
        s["zones"].append(("PL_" + s["name"], layer, (-a, -b, a, b)))
        # a tooth of the plane to solder to is not needed: the plane floats, and only its heat spreading is used


def structures(board):
    if board == "em":
        col, row = [5.5, 38.5, 71.0], [8.0 + 13.9 * k for k in range(7)]
        out = [("S050", 0, 0, loop("S050", "reference: 0.5 mm wide, straight, solid In1")),
               ("S070", 0, 1, loop("S070", "width, just under 3 cells of 0.25 mm", w=0.70)),
               ("S080", 0, 2, loop("S080", "width, just over 3 cells of 0.25 mm", w=0.80)),
               ("S300", 0, 3, loop("S300", "width 3 mm: the inductive gauge of the prepreg height", w=3.0, tie_h=3.4)),
               ("SL03", 0, 4, loop("SL03", "slot 0.3 x 10 mm in In1", slot=0.3)),
               ("H3", 0, 5, loop("H3", "height: return on In2", deep=True)),
               ("S050R", 2, 6, loop("S050R", "repeat of S050 (within-board scatter)"))]
        res = []
        for n, c, r, s in out:
            s["at"] = (col[c], row[r])
            res.append(s)
        d45 = loop("D45", "angle: S050 turned 45 degrees as a whole", rot=45.0)
        d45["at"] = (74.0, 9.5)
        res.append(d45)
        small = [thru("SHORT", ""), thru("OPEN", "calibration: through (no shunt)"),
                 thru("LOAD", "calibration: known shunt", part=True),
                 decap("DOPEN", "bare patch: launch and patch only", vias=None),
                 decap("DEND", "reference mount: one via beyond each 0402 pad"),
                 decap("DFAR", "1.5 mm more track to each via", extra=1.5),
                 decap("DSIDE", "one via beside each pad", vias="side"),
                 decap("DBOTH", "two vias per pad, one each side", vias="both"),
                 decap("DPART", "reference mount with real 0402 lands", short=False)]
        small[0] = loop("SHORT", "calibration: the tee tied straight to ground", length=0.35)
        for k, s in enumerate(small):
            s["at"] = (col[1] + 11.2 * (k % 3) - 0.5, row[k // 3])
            res.append(s)
        for k, (n, l) in enumerate((("RS1", "F.Cu"), ("RS2", "In1.Cu"), ("RS3", "In2.Cu"))):
            s = strip(n, l)
            s["at"] = (39.0, row[3] + 3.0 + 9.0 * k)
            if l == "In1.Cu":
                s["keepouts"].append(("In1.Cu", (-1.6, -1.2, 27.6, 4.2)))
            res.append(s)
        return res
    if board == "th":
        cells = [trace_cell("T0", "1 mm trace, no other copper"), meander_cell("P0", "10 x 10 mm heater, no other copper"),
                 trace_cell("T2", "1 mm trace over a plane on In1", "In1.Cu"), meander_cell("P2", "heater over a plane on In1", "In1.Cu"),
                 trace_cell("T4", "1 mm trace over a plane on B.Cu", "B.Cu"), meander_cell("P4", "heater over a plane on B.Cu", "B.Cu")]
        for k, s in enumerate(cells):
            s["at"] = (25.0 + 50.0 * (k % 2), CELL_H / 2 + 1.0 + (CELL_H + 1.67) * (k // 2))
        return cells
    raise KeyError(board)


def xy(s, p):
    """A point of the structure's frame on the board."""
    a = math.radians(s["rot"])
    c, n = math.cos(a), math.sin(a)
    return s["at"][0] + p[0] * c - p[1] * n, s["at"][1] + p[0] * n + p[1] * c


def box_pts(s, b):
    x0, y0, x1, y1 = b
    return [xy(s, q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def slots_th():
    """Milled slots (Edge.Cuts rectangles) between the thermal cells, with 6 mm bridges at the crossings and 3 mm at the rim."""
    pitch = CELL_H + 1.67
    out = [(49.0, 1.0 + pitch * r + 3.0, 51.0, 1.0 + pitch * r + CELL_H - 3.0) for r in range(3)]
    for r in (1, 2):
        y = 1.0 + pitch * r - 0.835
        out += [(4.0, y - 0.8, 46.0, y + 0.8), (54.0, y - 0.8, 96.0, y + 0.8)]
    return out
