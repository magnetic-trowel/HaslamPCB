# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Radio modules that carry their own antenna, and the section of the module it sits in.

Which module (`integrated`): a part of six pads or more that is a radio (its part number
or its library's name) and whose RF pins, if it has any, go nowhere: the board connects no
antenna to it, so it brings one. A part whose footprint shows no antenna section is claimed only when its name is one of a
module sold with an antenna (`NAMED`): bare radio chips have pads on every side.

Where (`section`), library frame, in this order:
  1. the footprint's own rule area that keeps copper out: the vendor's drawing (basis "keepout");
  2. the pad-free end of the body: a castellated or land-grid module has pads along every side it can, and the one
     deep end without them is where the antenna is printed (basis "pad_free_end", assumed). The end counts when it is
     no deeper than the pads reach along the module (a breakout board on one pin header is all pad-free end),
     at least twice as deep as the next largest pad-free margin and deeper than an electrically short antenna needs,
     a twentieth of the wavelength in the laminate (3 mm at 2.45 GHz);
  3. else None: the footprint does not say, and the board's report says so (haslam.place.antenna.hazards).
On 700 random corpus boards this found the antenna end of 20 modules without a rule area, and no other part.
"""
from __future__ import annotations

import math
import re

import numpy as np
import shapely
from shapely.geometry import box

RF_LIB = re.compile(r"RF_?Module|(?<![A-Za-z])Bluetooth|Wi-?Fi", re.I)
# modules sold with a printed or chip antenna (value, library or description)
NAMED = re.compile(r"WROOM|WROVER|MINI-1|C3-MINI|SUPERMINI|NORA-B1|BL54L|XBEE|XB24|ESP-\d\d|"
                   r"SC14CVMDECT|Pico\s*W|PicoW|XIAO.*(ESP32|nRF)|nRF52\d+-\w*module", re.I)
RF_FN = re.compile(r"(^|[^A-Z])(ANT|RF)")
MIN_PADS = 6
EPS_BOARD = 3.0          # effective permittivity of a line on FR-4, for the wavelength on the module


def frequency(text):
    """(Hz, assumed): the band of a radio by its text (haslam.circuit.roles.radio_kind); 2.45 GHz when unknown."""
    from haslam.physics.rfline import F_BAND
    from .roles import radio_kind
    if re.search(r"868", text or ""):
        return 868e6
    return F_BAND.get(radio_kind(text), 2.45e9)


def _to_lib(geom, fp):
    from haslam.board import transform

    def f(c):
        u, v = transform.to_local(c[:, 0], c[:, 1], fp.x, fp.y, fp.rot, fp.side)
        return np.column_stack([u, v])
    return shapely.transform(geom, f)


def to_board(geom, fp, pose=None):
    """A library-frame geometry of `fp` at `pose` (x, y, rot, side), or where the board has it."""
    from haslam.board import transform
    x, y, rot, side = pose if pose is not None else (fp.x, fp.y, fp.rot, fp.side)

    def f(c):
        u, v = transform.to_board(c[:, 0], c[:, 1], x, y, rot, side)
        return np.column_stack([u, v])
    return shapely.transform(geom, f)


def pad_free_end(fp, f_hz):
    """The deep pad-free end of the part's body as a library-frame box, or None (module docstring, 2)."""
    pads = [p for p in fp.pads if p.kind != "np_thru_hole"]
    # the courtyard, else the body: a shape drawn past the module on every side adds the same to each margin
    shapes = [g for g in (fp.courtyard or fp.body or []) if g is not None and not g.is_empty]
    if not pads or not shapes:
        return None
    x0, y0, x1, y1 = shapely.total_bounds(np.asarray(shapes, dtype=object))
    px0 = min(p.lx - _half(p, 0) for p in pads)
    px1 = max(p.lx + _half(p, 0) for p in pads)
    py0 = min(p.ly - _half(p, 1) for p in pads)
    py1 = max(p.ly + _half(p, 1) for p in pads)
    ends = sorted([(px0 - x0, (x0, y0, px0, y1)), (x1 - px1, (px1, y0, x1, y1)),
                   (py0 - y0, (x0, y0, x1, py0)), (y1 - py1, (x0, py1, x1, y1))], key=lambda e: -e[0])
    depth, b = ends[0]
    span = (px1 - px0) if b[1] == y0 and b[3] == y1 and depth in (px0 - x0, x1 - px1) else (py1 - py0)
    if depth > span:
        return None         # a breakout on one pin header: its whole body is without pads, the antenna anywhere on it
    short = 299.792458 / (f_hz * 1e-9) / math.sqrt(EPS_BOARD) / 20.0
    return box(*b) if depth >= short and depth >= 2.0 * max(ends[1][0], 0.0) else None


def _half(p, axis):
    a = math.radians(p.lrot or 0.0)
    w, h = p.size
    c, s = abs(math.cos(a)), abs(math.sin(a))
    return (w * c + h * s if axis == 0 else w * s + h * c) / 2.0


def section(fp, keepouts, f_hz):
    """(library-frame shape, basis) of the antenna's section of a module, or (None, None). keepouts: the board's rule
    areas that belong to the footprint."""
    pads = shapely.box(*shapely.total_bounds(np.array([shapely.Point(p.lx, p.ly) for p in fp.pads], dtype=object)))
    # the largest of its rule areas (a Pico W's others clear its test points); one far from the pads was left behind
    # when the part moved (KiCad stores it in board coordinates) and says nothing
    own = [g for g in (_to_lib(k.outline, fp) for k in keepouts if k.copperpour or k.tracks)
           if g.distance(pads) <= max(pads.bounds[2] - pads.bounds[0], pads.bounds[3] - pads.bounds[1])]
    if own:
        return max(own, key=lambda g: g.area), "keepout"
    end = pad_free_end(fp, f_hz)
    return (end, "pad_free_end") if end is not None else (None, None)


def integrated(board, nl=None):
    """{footprint uuid: dict(ref, why, f_Hz, section (library frame) or None, basis)} of the board's radio modules with
    their own antenna."""
    from .netlist import Netlist
    from .roles import RF_PIN, radio_kind
    nl = nl or Netlist.from_board(board)
    by = {fp.uuid: fp for fp in board.footprints}
    own = {}
    for k in board.keepouts or []:
        if getattr(k, "footprint", ""):
            own.setdefault(k.footprint, []).append(k)
    out = {}
    for ref, part in nl.parts.items():
        fp = by.get(part.uuid)
        if fp is None or part.npads < MIN_PADS or part.prefix.startswith(("J", "P", "CN", "X")):
            continue
        # without the library's own name: one library per project ('ESP32 PROJECT LIBRARY') holds its USB jack too
        text = part.text().replace(part.lib_id, part.fpname) if part.lib_id else part.text()
        named = NAMED.search(text)
        radio = radio_kind(text)
        rf_pins = [p for p in part.pins if RF_FN.search(p.fn) or RF_PIN.search(p.fn)]
        if not (named or radio or RF_LIB.search(part.lib_id)):
            continue
        if any(p.net and len(nl.nets[p.net].refs) > 1 and RF_FN.search(p.fn) for p in rf_pins):
            continue        # the board connects its antenna pin: that antenna or connector carries the structure
        f = frequency(text)
        shape, basis = section(fp, own.get(part.uuid, ()), f)
        if shape is None and not named:
            continue
        why = f"module '{part.value}' by its name" if named else f"radio module '{part.lib_id}', no antenna connected"
        out[part.uuid] = dict(ref=ref, why=why, f_Hz=f, section=shape, basis=basis)
    return out


def drawn_keepouts(board, found=None):
    """Rule areas (haslam.board.model.Keepout, not written to the board) for the antenna sections no footprint rule
    area states: no other part, track, via or pour inside, on any copper layer, at the board's present poses."""
    from haslam.board.model import Keepout
    by = {fp.uuid: fp for fp in board.footprints}
    out = []
    for u, m in (integrated(board) if found is None else found).items():
        if m["basis"] != "pad_free_end":
            continue
        out.append(Keepout(uuid=f"antenna-{u}", name=f"antenna of {m['ref']}", layers=list(board.stackup.copper),
                           outline=to_board(m["section"], by[u]), tracks=True, vias=True, pads=True, copperpour=True,
                           footprints=True, footprint=u))
    return out


def routing_keepouts(board):
    """drawn_keepouts the routing can honour: not where another part's connected pad lies inside (a fixed part, or a
    placement that found no other room), which the router then has to reach."""
    out = []
    for k in drawn_keepouts(board):
        if not any(p.net and k.outline.contains(shapely.Point(p.x, p.y))
                   for fp in board.footprints if fp.uuid != k.footprint and getattr(fp, "on_board", True) for p in fp.pads):
            out.append(k)
    return out
