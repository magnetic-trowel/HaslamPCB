# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power copper: a post-pass that gives power and ground nets the free space a routed board leaves.

    from haslam.route import power_copper
    rep = power_copper.run("routed.kicad_pcb", "out.kicad_pcb")        # widen, ground vias, stitch, DRC-gated

    python -m haslam.route.power_copper IN.kicad_pcb OUT.kicad_pcb [--no-widen] [--no-vias] [--no-stitch]

The bridge routes every net at its net-class width and only ever narrows; it never adds ground
vias. This pass changes only routing, and only on power and ground nets:

1. Widen. Each straight track of a rail or ground net (a switch node: see below) is cut into runs and
   each run is widened to the widest ladder step its surroundings allow (`width_ladder`). Copper
   only grows in place: no track moves and no other net is touched, so signals are never pushed.
   Beyond the board's own clearance, the grown copper keeps `signal_gap` from ordinary signal
   copper (a 3W-like rule: twice the board clearance and twice the signal's width) and
   `victim_gap` from sensitive nets (clocks, high-speed, analog, RF, crystals, feedback and sense
   nodes, antennas), on its own layer and on the adjacent ones. A net whose routed copper
   dissipates under widen_min_loss_uW at the DC plan's typical point (`quiet_nets`) is not
   widened (it would save less than that), and nothing grows inside the rule areas the
   minimal_copper setting names (haslam.route.constraints.DEFAULTS). A switch node whose design
   states a current (netlist.json) and whose routed copper fails the width gate is the exception:
   it grows to the narrowest width at which that gate passes (`rated_widths`). Rule sources: the crosstalk
   budget K = 1/(1+(D/h)^2) of docs/topics/rules/si-fundamentals.md (D = h*sqrt(1/K-1)), the
   power-copper waveform classes of docs/topics/physics/power-copper.md (pour freely on quiet
   nodes, keep SW copper small).
2. Ground vias. Every SMD ground pad of a capacitor or of a decoupled IC ground pin without a
   ground barrel within `via_reach` mm gets one through via, as close as it is legal, where the
   same ground has fill on another layer, with a short pad-to-via track (PDN-01 and LearnEMC's
   "via adjacent to the pad" in docs/topics/rules/decoupling-pdn.md).
3. Stitching. Ground fill pieces other than a layer's largest that hold ground pads and fewer
   than `stitch_want` barrels get vias `stitch_pitch` apart into another layer's ground fill
   (the stitch_ground rule of haslam.route.critical).

No pours are added (si-fundamentals: "guard traces and ground fill are never defaults").

The result is DRC-gated (`run`): KiCad's DRC on the written board must show no error type and no
unconnected count above the input's; violations naming an added item revert that item, and if
the board is still worse the pass falls back stage by stage to the input.
"""
from __future__ import annotations
from haslam import settings as _settings

from haslam.budget import now as clock_now
import argparse
import json
import math

from haslam.intent.facts import interval as _fact_interval, FactsError as _FactsError, typical
import re
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam import materials as MAT

from . import arcs as A
from . import tombstone as TS
from . import critical_write as W

DEFAULTS = dict(
    widen=True,
    optimization="auto",      # route.copper_opt: "auto" (efficiency search on every rail and return with a known
                              # current and voltage), "off", or a JSON policy path or dict
    vias=True,
    stitch=True,
    max_width=3.0,            # mm: widest power/ground track (sweep 1/2/3/20 mm on 10 boards: 3 mm ties 20 mm
                              # on every term and beats it on loop loss; was 1.0, the feed width of 0603-1206 passives;
                              # power-copper.md: area efficiency peaks at feed width)
    ladder=(20.0, 15.0, 12.0, 10.0, 8.0, 6.0, 5.0, 4.0, 3.0, 2.5, 2.0, 1.5, 1.2, 1.0, 0.8, 0.6, 0.5, 0.4, 0.3),
    mode="widen",             # "widen": constant-width runs centred on each track; "vector": the free region
                              # around the net's copper on each layer, filled with overlapping track strips
    vector_out="strips",      # vector copper as "strips" (tracks: all a route task may add today) or "zones"
                              # (one KiCad zone per piece, priority above the layer's zones, solid pad
                              # connection; thermal reliefs when hand soldered; KiCad's refill sets the
                              # exact clearance)
    zone_above_a=None,        # A: a power/ground net whose operating current is above this gets vector copper
                              # written as zones (pours) instead of widened tracks; haslam.route.finish passes 5
                              # (pours, not tracks, above ~5 A: critical_rails' rail_max_mm); None: never
    vector_strip=0.5,         # mm: strip width of the vector fill (pitch 0.8 x that)
    vector_min_gain=0.5,      # mm^2: a vector piece adding less copper than this is dropped
    into_pours=False,         # vector: may grow into other nets' zone fills (False: those fills are obstacles,
                              # so a rail never cuts a ground pour)
    neck=True,                # necks at the pads of small two-terminal parts (tombstoning; see neck_rule):
                              # within neck_len of such a pad, grown copper is at most the neck width. True or
                              # "all": every such land; False or "none": none (nor land_cap); "selective": only the
                              # parts whose predicted copper without necks fails the tombstone judge (vector mode;
                              # PowerCopper.select_necks), every other land gets copper up to the pad
    neck_len=0.5,             # mm from the pad edge
    tht_loss_frac=0.002,      # the necks at THT pads of a net together add at most this share of the net's routed
                              # copper loss under the DC plan (the evaluator's noise floor is ~0.6 %); a pad whose
                              # neck would need to be wider than a relief's webs keeps its copper (tht_pad_kept_wide)
    tht_heat_dK=20.0,         # K: THT pads where a hot part holds the board this far above ambient (fin model) are on
                              # its heat path and keep their copper (tht_pad_kept_wide)
    tht_heat_fill=0.5,        # copper fill per layer of that fin model
    tht_gap=0.25,             # mm: grown copper of a track that passes a necked THT pad of its net (does not end in
                              # it) keeps this gap from the pad, a relief's gap (IPC-2222 9.1.2 air gap); the run
                              # is not necked
    neck_via="own",           # ground via at a necked land: "own" (its own pad-to-via track, no wider than the
                              # neck, via edge >= neck_via_gap from the land: IPC-7351's "narrow conductor between
                              # the land area and the via") or "track" (on the land's routed track, neck_len away,
                              # no second entry; see docs/research/routing/haslam-power-copper.md)
    neck_via_gap=0.25,        # mm, via edge to a necked land (Eurocircuits)
    land_cap=True,            # every other SMD land: grown copper within neck_len at most the land's width
    share=True,               # competing power/ground nets share room at w ~ I (False: first come, first served,
                              # highest current first)
    current_margin=3.0,       # a net's operating current x this sizes its IPC width (when above max_width)
    current_cap=3.0,          # mm: the widest any current asks for
    operating=None,           # operating facts JSON (haslam.intent operating: parts.<ref>.I_A / I_sustained_A);
                              # default: the HASLAM_OPERATING text variable of the board's .kicad_pro
    sample=0.1,               # mm between sample points along a track
    min_run=1.0,              # mm: a wider run shorter than this is merged into its narrower neighbour
    signal_clr_mult=2.0,      # grown copper keeps >= this x the board clearance from signal copper
    signal_w_mult=2.0,        # and >= this x the signal track's width (3W centre to centre)
    victim_k=0.05,            # crosstalk budget to sensitive nets: D = h*sqrt(1/K - 1)
    victim_gap_min=0.5,       # mm, bounds of that gap
    victim_gap_max=2.0,
    antenna_gap=3.0,          # mm from an antenna part's pads
    via_reach=1.0,            # mm: a ground pad with a ground barrel this close needs no via
    via_track_max=0.5,        # mm: width of the pad-to-via track at most
    stitch_want=3,
    stitch_pitch=2.0,
    stitch_min_area=0.3,
    drc_budget=80,            # KiCad DRC runs the gate may spend (attribution and bisection)
    to_class=False,           # PROTOTYPE (gfix-auto-widen): also widen switch nodes and every other net drawn narrower
                              # than its class width, up to that class width and no wider (the router's intended
                              # width); necks at small lands as for rails. Rails and grounds keep max_width.
    plan_currents=True,       # test switch: a power/ground net the operating facts give no current takes the
                              # evaluator's DC plan's (haslam.excite.dc.planned_injections, per net, typical point;
                              # class priors marked assumed), and tracks grow in order of the watts each saves per
                              # mm2 of copper (I^2 R_s / (w w')). False: operating facts only (as before)
    pour_rails="loaded",      # rails grown as pours (vector copper written as zones along their routed copper,
                              # their tracks widened too as the fallback where a pour piece is not kept), no current
                              # threshold: "loaded" every rail the DC plan loads (source and a load) whose own pour
                              # does not already join them in one piece; "stranded" only rails with an inherited
                              # pour that no longer does (test switch); "off" none (test switch)
)

VICTIM_ROLES = ("clock", "high_speed", "analog", "rf")
TOL = 0.002
VTOL = 0.03          # mm: vector mode's margin over each requirement (polygonal shapes, simplification)


# ----------------------------------------------------------------------------- pure rules
def ipc_width(current_a, dt_k=10.0, t_mm=MAT.CU_1OZ_MM, external=True):
    """IPC-2221 track width (mm) for `current_a` at a `dt_k` rise: I = k*dT^0.44*A^0.725, A in mil^2."""
    if current_a <= 0:
        return 0.0
    k = 0.048 if external else 0.024
    area_mil2 = (current_a / (k * dt_k ** 0.44)) ** (1.0 / 0.725)
    return area_mil2 / (t_mm / 0.0254) * 0.0254


def _area_on(k, layer):
    """Whether rule area `k` (haslam.board.model.Keepout) covers copper `layer`: "*.Cu" and "F&B.Cu" cover theirs."""
    ls = k.layers or []
    return layer in ls or "*.Cu" in ls or ("F&B.Cu" in ls and layer in ("F.Cu", "B.Cu"))
def _fact_hi(v):
    """The top of a fact's value (a number, [lo, hi] or [lo, typ, hi]), or None: copper is sized for the most it
    carries."""
    if v is None:
        return None
    try:
        return _fact_interval(list(v) if isinstance(v, tuple) else v)[2]
    except _FactsError:
        return None


def stated_net_currents(operating):
    """{net: A} the facts state for nets themselves (nets.<net>.I_A, the upper end)."""
    out = {}
    for n, f in ((operating or {}).get("nets") or {}).items():
        a = _fact_hi((f or {}).get("I_A")) if isinstance(f, dict) else None
        if isinstance(a, (int, float)) and a > 0:
            out[n] = float(a)
    return out


def net_currents(operating, pads_by_ref, power, ground):
    """{net: A} from operating facts: a power or ground net's own stated current (nets.<net>.I_A) at least, and each
    part's current (the upper end of I_A, else I_sustained_A)
    on every power net it has a pad on. Charge a unique local return when known.
    With ambiguous or missing returns retain the conservative all-ground fallback.
    pads_by_ref: {ref: set of nets of its pads}."""
    out = {}
    returns = dict.fromkeys(ground, 0.0)
    for ref, f in ((operating or {}).get("parts") or {}).items():
        a = _fact_hi(f.get("I_A"))
        if a is None:
            a = typical(f.get("I_sustained_A"))         # a number, [lo, hi] or [lo, typ, hi] (a list was dropped)
        if not isinstance(a, (int, float)) or a <= 0:
            continue
        rails = (pads_by_ref.get(ref) or set()) & set(power)
        for n in rails:
            out[n] = out.get(n, 0.0) + float(a)
        if rails:
            local = set(pads_by_ref[ref]) & returns.keys()
            for g in (local if len(local) == 1 else returns):
                returns[g] += float(a)
    out.update(returns)
    for n, a in stated_net_currents(operating).items():
        if n in power or n in ground:
            out[n] = max(a, out.get(n, 0.0))
    return out


def design_currents(path, operating, pads_by_ref, power, ground):
    """Merge the design's rated currents before forming the automatic policy."""
    from .electrical import loads
    currents = net_currents(operating, pads_by_ref, power, ground) if operating else {}
    for net, amps in loads(path).items():
        if net in power or net in ground:
            currents[net] = max(amps, currents.get(net, 0.0))
    return currents


def width_cap(max_width, current_a, margin=DEFAULTS["current_margin"], cap=DEFAULTS["current_cap"]):
    """Widest width (mm) to grow a net to: max_width, or the IPC width of margin x its current
    when that is wider, at most `cap`."""
    return max(max_width, min(cap, ipc_width(margin * (current_a or 0.0))))


def track_content_key(t):
    """A track's order among equals by what it is (net, layer, width, ends, arc midpoint), not by its uuid: uuids
    are drawn afresh on every import, so ordering by them made the widening differ between identical runs."""
    a, b = tuple(t.start), tuple(t.end)
    return (t.net, t.layer, t.width, min(a, b), max(a, b), tuple(t.mid) if t.mid else ())


def share(i_own, i_other):
    """This net's share of the room it contests with another power/ground net: total copper loss
    sum(I^2 R), R ~ 1/w, under sum(w) fixed is least at w ~ |I|. Without both currents: equal."""
    a, b = abs(i_own or 0.0), abs(i_other or 0.0)
    if a <= 0 or b <= 0:
        return 0.5
    return a / (a + b)


# Package classes of two-terminal SMD parts by land width (the pad's short side, IPC-7351 nominal
# lands): 01005/0201, 0402, 0603/0805, 1206 and larger.
PKG_CLASSES = ((0.35, "0201"), (0.65, "0402"), (1.05, "0603-0805"), (math.inf, "1206+"))
# Neck width (mm) at the land per process and class; None: no neck. Reflow (and unknown process, the
# common case): the tombstone-prone classes are 0201-0805 (torque ratio 49..4, hv-and-manufacturing-
# physics); vapour phase wets faster and tombstones more, so 1206 is necked too; hand soldering: an
# iron has to beat the copper's drain on every small land; wave: chips are glued, no tombstoning.
NECK_TABLE = {
    "reflow": {"0201": 0.15, "0402": 0.25, "0603-0805": 0.3, "1206+": None},
    "vapour_phase": {"0201": 0.15, "0402": 0.25, "0603-0805": 0.3, "1206+": 0.5},
    "hand": {"0201": 0.15, "0402": 0.25, "0603-0805": 0.3, "1206+": 0.5},
    "wave": {"0201": None, "0402": None, "0603-0805": None, "1206+": None},
}


def pkg_class(land_w):
    return next(name for lim, name in PKG_CLASSES if land_w <= lim)


def process_of(assembly):
    """Soldering process from the operating facts' requirements.assembly: 'reflow' (also when it is
    unknown or missing), 'vapour_phase', 'hand' or 'wave'."""
    a = assembly or {}
    p = str(a.get("process") or "").lower().replace(" ", "_").replace("-", "_")
    if a.get("hand_solder_ok") or p in ("hand", "hand_solder", "manual"):
        return "hand"
    if p in ("vapour_phase", "vapor_phase", "vps"):
        return "vapour_phase"
    if p in ("wave", "selective_wave"):
        return "wave"
    return "reflow"


# Plated through-hole pads (tht=True in neck_rule): wide copper into a THT pad drains the heat a wave,
# a selective nozzle or an iron must bring to fill the barrel; that is what thermal reliefs are for
# (hv-and-manufacturing-physics: "reliefs remain physics for hand and wave soldering of THT pins";
# derivation-audit D7: a relief cuts the joint's drain 1.8-4.2x). IPC-2222 9.1.2 sizes a relief's webs
# together at 60 % of the land diameter: the widest copper a relieved THT land is joined by. The rule
# holds whatever the board's declared process: THT parts on a reflow board are still wave, selective or
# hand soldered unless they are pin-in-paste.
THT_RELIEF_FRAC = 0.6
THT_NECK_MIN = 1e-3     # mm: a THT neck with no current to carry; the routed track (never narrowed) is the floor


def neck_rule(land_w, process, series_current_a=0.0, margin=DEFAULTS["current_margin"], tht=False):
    """Width (mm) grown copper may have within neck_len of a two-terminal part's land, or None (no
    limit). The neck is the land class's NECK_TABLE width for the process, never below what the
    part's own series current needs (IPC-2221 at margin x I): a fuse, ferrite or shunt in a rail
    keeps its width. A part to ground (a decap) carries no DC and is necked. A class the process does
    not neck (1206 and up in reflow, every class in wave) is capped at its land width.

    tht: a plated through-hole pad (land_w: its short side, the diameter of a round pad), whose
    current is series_current_a. The neck is the width that current needs and nothing more: grown
    copper stays at the routed track's width (power copper never narrows a track) or the current's
    width, whichever is wider. None when the current needs more than a relief's webs give
    (THT_RELIEF_FRAC x land_w): the copper keeps its width (tht_pad_heatsunk)."""
    need = current_need(series_current_a, margin)
    if tht:
        if need > THT_RELIEF_FRAC * land_w:
            return None
        return max(need, THT_NECK_MIN)
    w = NECK_TABLE.get(process, NECK_TABLE["reflow"]).get(pkg_class(land_w))
    if need >= land_w:
        return None           # the current needs more than the land: no neck (land_enlarged_by_track)
    if w is None:
        # a class the process does not neck still gets no copper wider than its land near it: copper
        # beside the land is exposed land under the mask opening or a heat sink under mask, and on one
        # terminal of two it unbalances the joint (1206 caps fed by 3 mm rails: 9-11 mm^2 per land)
        return land_w
    return max(min(w, land_w), need)


def neck_mode(v):
    """The neck setting as "all", "none" or "selective" (True and None: "all"; False: "none")."""
    if v is True or v is None:
        return "all"
    if v is False:
        return "none"
    s = str(v).strip().lower()
    if s in ("all", "true", "on", "yes", "1"):
        return "all"
    if s in ("none", "false", "off", "no", "0"):
        return "none"
    if s == "selective":
        return "selective"
    raise ValueError(f"neck {v!r}: all, none or selective")


# Spoke widths (mm, all spokes together) a thermal relief's attachment is counted at: power copper's own zones
# (zone_sexpr: thermal_bridge_width 0.3, 2 spokes at least) and a board's existing zone (KiCad's default 0.5 mm)
PC_SPOKES_MM, BOARD_SPOKES_MM = 0.6, 1.0


def pair_necks(att_a, att_b, land_w):
    """Selective necks for one two-terminal part: True when its predicted copper with no neck fails the tombstone
    judge (haslam.route.tombstone; the rule tombstone_check applies to the finished board), so both lands keep
    their necks; False when it passes and both lands get copper up to the pad. att_a, att_b: attachment records
    of the two lands as power copper would leave them unnecked; land_w: the lands' smaller short side (mm)."""
    return TS.judge(att_a, att_b, land_w) is not None


def current_need(current_a, margin=DEFAULTS["current_margin"]):
    """Width (mm) a current asks of copper: IPC-2221 at margin x I (0 without a current)."""
    return ipc_width(margin * current_a) if current_a else 0.0


def land_necks(lands, power, ground, current, process, margin=DEFAULTS["current_margin"], tht_current=None):
    """The neck rule over a board's parts: ({key: neck width}, {key: series current A}) for the
    lands of two-terminal SMD parts. `lands`: {part: [(key, smd, net, land width)]}, one entry per
    copper pad; `current`: {net: A} (net_currents). A part with no ground pad and a power pad is in
    series with a rail (fuse, ferrite, shunt, jumper) and carries the rail's current; a land whose
    neck_rule is None (a series current that needs more than the land) gets no neck. The one implementation PowerCopper._necks and constraints.plan both use.

    tht_current: {key: A} for the plated through-hole pads to neck (neck_rule tht=True; the caller
    leaves out the pads the rule does not apply to: unsoldered, hot or heat-sunk parts, pads joined to
    a zone, pads kept wide by the tht_wide setting). Their current goes into the second dict too, so a
    key there with no neck is a pad whose current needs more than a relief (tht_pad_heatsunk)."""
    necks, series_a = {}, {}
    tht_w = {k: w for cu in lands.values() for k, smd, _n, w in cu if not smd} if tht_current else {}
    for key, amps in (tht_current or {}).items():
        land_w = tht_w.get(key)
        if land_w is None:
            continue
        series_a[key] = amps
        w = neck_rule(land_w, process, amps, margin, tht=True)
        if w is not None:
            necks[key] = w
    for _part, cu in lands.items():
        if len(cu) != 2 or not all(smd for _k, smd, _n, _w in cu):
            continue
        nets = {n for _k, _s, n, _w in cu}
        series = 0.0
        if not nets & set(ground) and nets & set(power):
            series = max(current.get(n, 0.0) for n in nets)
        for key, _smd, _net, land_w in cu:
            series_a[key] = series
            w = neck_rule(land_w, process, series, margin)
            if w is not None:
                necks[key] = w
    return necks, series_a


UNSOLDERED_KINDS = ("mounting_hole", "heatsink", "mechanical", "fiducial")


def tht_wide_set(v):
    """The tht_wide setting as a set of refs and ref.pad names: a list, or a string split at commas,
    semicolons or spaces ("J1, J3.2")."""
    items = v if isinstance(v, (list, tuple, set)) else re.split(r"[,;\s]+", str(v or ""))
    return {str(x).strip() for x in items if str(x).strip()}


def tht_exempt(ref, number, kind, attrs, hot, zone_joined, wide):
    """Why the THT neck leaves a plated pad alone, or None when it applies (PowerCopper._tht_pads has
    each reason's case): "tht_wide", "unsoldered", "hot" or "zone"."""
    if ref and (ref in wide or f"{ref}.{number}" in wide):
        return "tht_wide"
    if kind in UNSOLDERED_KINDS or "board_only" in set(attrs or ()):
        return "unsoldered"
    if ref in hot:
        return "hot"
    if zone_joined:
        return "zone"
    return None


def branch_currents(net, tracks, vias, pads, fills, inj, link=1e6, stats=None):
    """{pad token: A}: the largest current in a track that enters (or runs through) each pad of `net`, from a resistive solve
    of the net's routed copper under the injections `inj` ({"REF.NUM": A}, haslam.excite.dc.planned_injections).
    Tracks are conductances w/L; pads, vias and fill pieces (`fills`: {layer: [polygons]}) join what touches
    them at `link`. Each connected piece is balanced (a piece whose loads' source is off it, or unrouted,
    shares the imbalance over its injected pads). `pads`: [(token, geometry, layers)]. A pad a current
    flows through (a chain of headers or LEDs) carries the current of what is beyond it, not its own."""
    import scipy.sparse as SP
    import scipy.sparse.linalg as SPL
    from scipy.sparse.csgraph import connected_components
    from shapely.strtree import STRtree
    nodes, edges, ends = {}, [], []

    def node(k):
        return nodes.setdefault(k, len(nodes))
    pads = list(pads)
    ptree = STRtree([g for _t, g, _l in pads]) if pads else None
    mine = [t for t in tracks if t.net == net]
    lines = [LineString([t.start, t.end]) for t in mine]
    ltree = STRtree(lines) if lines else None
    # T-junctions: a track ending on another's run (not at its ends) joins it there
    tees, of_track, span = {}, {}, {}
    for t in mine:
        for xy in (t.start, t.end):
            q = Point(xy)
            for j in ltree.query(q.buffer(max(t.width, 1e-3) / 2), predicate="intersects"):
                u = mine[j]
                if u is t or u.layer != t.layer or math.dist(xy, u.start) < 1e-3 or math.dist(xy, u.end) < 1e-3:
                    continue
                if lines[j].distance(q) <= u.width / 2 + 1e-6:
                    tees.setdefault(j, []).append((lines[j].project(q), ("e", t.layer, round(xy[0], 3), round(xy[1], 3))))
    for ti, t in enumerate(mine):
        a = node(("e", t.layer, round(t.start[0], 3), round(t.start[1], 3)))
        b = node(("e", t.layer, round(t.end[0], 3), round(t.end[1], 3)))
        ends += [(t.layer, t.start, a), (t.layer, t.end, b)]
        L = math.dist(t.start, t.end)
        # pads the track runs through without ending in them (a bus through a row of pins): a node there
        cuts = []
        if ptree is not None and L > 1e-6:
            line = LineString([t.start, t.end])
            for j in ptree.query(line, predicate="intersects"):
                tok, g, lys = pads[j]
                if lys and t.layer not in set(lys):
                    continue
                gb = g.buffer(1e-3)
                if gb.contains(Point(t.start)) or gb.contains(Point(t.end)):
                    continue
                cuts.append((line.project(g.centroid), tok))
        seq = sorted([(x, node(("c", tok, id(t)))) for x, tok in cuts] + [(x, node(k)) for x, k in tees.get(ti, ())])
        seq = [(0.0, a)] + seq + [(L, b)]
        for (x0, n0), (x1, n1) in zip(seq, seq[1:]):
            if n0 != n1:
                of_track[len(edges)] = ti
                span[len(edges)] = (x0, x1)
                edges.append((n0, n1, t.width / max(x1 - x0, 1e-3), "track"))
        for x, tok in cuts:
            edges.append((node(("p", tok)), node(("c", tok, id(t))), link, tok))
    if not ends:
        return {}
    tree = STRtree(shapely.points([e[1] for e in ends]))

    def attach(geom, layers, k, tag=None):
        done = set()
        for i in tree.query(geom, predicate="intersects"):
            if (layers is None or ends[i][0] in layers) and ends[i][2] not in done:
                done.add(ends[i][2])
                edges.append((k, ends[i][2], link, tag))
    pad_nodes = []
    for tok, g, layers in pads:
        k = node(("p", tok))
        pad_nodes.append((tok, g, set(layers or ()), k))
        attach(g.buffer(1e-3), set(layers or ()), k, tok)
    via_nodes = []
    for v in vias:
        if v.net != net:
            continue
        k = node(("v", v.uuid or (v.x, v.y)))
        g = Point(v.x, v.y).buffer(v.size / 2)
        via_nodes.append((g, k))
        attach(g, None if (v.type or "through") == "through" else set(v.layers or ()), k)
    for layer, geoms in (fills or {}).items():
        for i, fg in enumerate(geoms or ()):
            k = node(("f", layer, i))
            attach(fg, {layer}, k)
            for _tok, g, lys, pk in pad_nodes:
                if layer in lys and fg.intersects(g):
                    edges.append((k, pk, link, None))
            for g, vk in via_nodes:
                if fg.intersects(g):
                    edges.append((k, vk, link, None))
    n = len(nodes)
    I = np.array([e[0] for e in edges]); J = np.array([e[1] for e in edges]); G = np.array([e[2] for e in edges])
    L = SP.coo_matrix((np.r_[-G, -G, G, G], (np.r_[I, J, I, J], np.r_[J, I, I, J])), shape=(n, n)).tocsc()
    b = np.zeros(n)
    for tok, _g, _l, k in pad_nodes:
        b[k] = inj.get(tok, 0.0)
    _nc, comp = connected_components(L, directed=False)
    active = set(comp[b != 0])
    if stats is not None and stats.get("check_flow"):
        # Balancing isolated pieces below can turn a disconnected source
        # and load into two zero-current islands. That is no loss estimate.
        stats["complete_flow"] = (len(active) == 1 and b.min() < 0 < b.max()
                                  and abs(b.sum()) <= 1e-6 * abs(b).sum())
    for c in active:
        m = (comp == c) & (b != 0)
        b[m] -= b[comp == c].sum() / m.sum()
    V = SPL.spsolve(L + SP.identity(n, format="csc") * 1e-9, b)
    at = {}                     # track end node -> the pads it lies in
    for a, k, g, tag in edges:
        if tag not in (None, "track"):
            at.setdefault(k, set()).add(tag)
    out, n_in, loss = {}, {}, 0.0
    t_i = {}
    for e, (a, k, g, tag) in enumerate(edges):
        if tag == "track":
            i = abs(g * (V[a] - V[k]))
            loss += g * (V[a] - V[k]) ** 2
            t_i[of_track[e]] = max(t_i.get(of_track[e], 0.0), i)
            for tok in at.get(a, set()) | at.get(k, set()):
                out[tok] = max(out.get(tok, 0.0), i)
                n_in[tok] = n_in.get(tok, 0) + 1
    if stats is not None:
        # loss_sq: the tracks' I^2 R in units of the sheet resistance (squares); entries: tracks into each pad
        stats["loss_sq"] = stats.get("loss_sq", 0.0) + float(loss)
        stats.setdefault("entries", {}).update(n_in)
        # each track's current (for the pads that grown copper of a loaded track would reach)
        stats["track_i"] = stats.get("track_i", []) + [(lines[ti], i) for ti, i in t_i.items() if i > 0]
        stats.setdefault("by_uuid", {}).update({mine[ti].uuid: i for ti, i in t_i.items() if mine[ti].uuid})
        if stats.get("want_graph"):
            # the solved network, for a caller that needs more than currents (synth's width gate: drop to each load
            # and a conduction model of the copper). V is in units of the sheet resistance (volts = V * rho / t);
            # tracks: (node a, node b, track, x0, x1) per piece of a track between its nodes (x along the track, mm);
            # links: (node a, node b, tag) for pads ("p" keys), vias ("v") and fill pieces ("f") joined at `link`.
            stats["graph"] = dict(
                keys=dict(nodes), V=V,
                tracks=[(a, k, mine[of_track[e]], *span[e]) for e, (a, k, _g, tag) in enumerate(edges)
                        if tag == "track"],
                links=[(a, k, tag) for a, k, g, tag in edges if tag != "track"])
    return out


def _tht_narrow_fix(ref):
    """The fix text of tht_pad_kept_wide: which setting necks the pins anyway."""
    who = f"'{ref}'" if ref else "the connectors"
    return (f"If {who} carries little current (a signal header, a programming port) and is wave or hand soldered, add it "
            f"to the project text variable HASLAM_THT_NARROW (comma-separated refs or ref.pad), or opts tht_narrow, to neck "
            f"its pins; or give the operating facts the rail's loads.")


def _tht_fix(ref, pad):
    """The fix text of tht_pad_necked: which setting keeps the copper wide."""
    if ref:
        what = f"'{ref}' (all its pads)" + (f" or '{pad}' (this pad)" if pad else "")
        return (f"If this copper must stay wide (a heat path, selective soldering, preheat): add {what} to the "
                f"project text variable HASLAM_THT_WIDE (comma-separated refs or ref.pad), or opts tht_wide; "
                f"HASLAM_THT_NECK=off (project, opts tht_neck or env) turns the THT neck off board-wide.")
    return ("Name parts or pads to keep wide in the project text variable HASLAM_THT_WIDE (comma-separated refs or "
            "ref.pad), or opts tht_wide; HASLAM_THT_NECK=off (project, opts tht_neck or env) turns it off board-wide.")


def pad_currents(operating, pads, power, ground):
    """{(ref, net): A} through each pad, from operating facts, by the rules of the neck: a part's own
    current (I_A's upper end, else I_sustained_A) on its power and (when it has a power pad) ground
    pads, shared over its pads on that net; a two-terminal part in series with a rail (no ground pad)
    carries the rail's current (net_currents), as power_copper._necks; a part to ground with no power
    pad (a decap) carries none; signal pads none. `pads`: iterable of (ref, net), one per pad."""
    by_ref = {}
    for ref, net in pads:
        if ref and net:
            by_ref.setdefault(ref, []).append(net)
    parts = (operating or {}).get("parts") or {}
    rail = net_currents(operating, {r: set(n) for r, n in by_ref.items()}, power, ground) if operating else {}
    out = {}
    for ref, nets in by_ref.items():
        f = parts.get(ref) or {}
        own = _fact_hi(f.get("I_A"))
        if own is None:
            own = typical(f.get("I_sustained_A"))
        own = float(own) if isinstance(own, (int, float)) and own > 0 else 0.0
        s = set(nets)
        pw = s & set(power)
        # in series with a rail: no ground pad, and its pads on two nets (one of them power), or on two power nets
        # beside others (a P-FET's source and drain with its gate). Pads were counted, not nets: a 4-pad fuse holder
        # (VIN, VIN, +5V, +5V) or a FET's tab beside its drain pin carried 0 A and was necked as a signal part
        two = len(s) == 2 and pw
        series = not s & set(ground) and (two or len(pw) == 2)
        for net in s:
            if series:
                i = max(rail.get(n, 0.0) for n in pw) if (two or net in pw) else 0.0
            elif net in power or (net in ground and s & set(power)):
                i = own
            else:
                i = 0.0
            out[(ref, net)] = i / nets.count(net) if i else 0.0
    return out


def neck_half(dist, neck_w, neck_len):
    """Largest half-width (mm) copper centred `dist` mm from a necked land may have: the neck's half
    width, or more only where the wider copper stays neck_len clear of the land."""
    return np.maximum(neck_w / 2, np.asarray(dist) - neck_len)


def strips(region, w, pitch=None, angle=0.0):
    """Track centrelines [(a, b)] that cover `region` (a shapely polygon) with strips w wide: the
    contour of region shrunk by w/2, and parallel lines `pitch` apart (default 0.8 w) clipped to it.
    Every strip of width w lies inside `region`."""
    from shapely import affinity
    inner = region.buffer(-w / 2, join_style=2)
    if inner.is_empty:
        return []
    out = []
    polys = getattr(inner, "geoms", [inner])
    for pg in polys:
        for ring in [pg.exterior, *pg.interiors]:
            c = list(ring.coords)
            out += [(c[i], c[i + 1]) for i in range(len(c) - 1) if math.dist(c[i], c[i + 1]) > 1e-4]
    pitch = pitch or 0.8 * w
    rot = affinity.rotate(inner, -angle, origin=(0, 0)) if angle else inner
    x0, y0, x1, y1 = rot.bounds
    y = y0 + pitch / 2
    while y < y1:
        ln = LineString([(x0 - 1, y), (x1 + 1, y)]).intersection(rot)
        for g in getattr(ln, "geoms", [ln]):
            if g.geom_type == "LineString" and g.length > 1e-4:
                if angle:
                    g = affinity.rotate(g, angle, origin=(0, 0))
                c = list(g.coords)
                out.append((c[0], c[-1]))
        y += pitch
    return out


def width_ladder(orig, cap, ladder=DEFAULTS["ladder"]):
    """Widths to try for a track now `orig` wide, widest first: the ladder steps above `orig` and
    at most `cap`. Never narrower than `orig` (empty: nothing to widen)."""
    return sorted({w for w in ladder if orig + 1e-6 < w <= cap + 1e-9}, reverse=True)


def victim_gap(h, k=DEFAULTS["victim_k"], lo=DEFAULTS["victim_gap_min"], hi=DEFAULTS["victim_gap_max"]):
    """Spacing (mm) from a sensitive net for copper at height h over its reference: the crosstalk
    budget K = 1/(1+(D/h)^2) solved for D, clipped to [lo, hi]."""
    d = h * math.sqrt(1.0 / k - 1.0) if 0 < k < 1 else hi
    return min(hi, max(lo, d))


def signal_gap(base, victim_w, clr_mult=DEFAULTS["signal_clr_mult"], w_mult=DEFAULTS["signal_w_mult"]):
    """Spacing (mm) grown power copper keeps from an ordinary signal item: the board's clearance
    `base`, times clr_mult, and at least w_mult x the signal's width (0 for pads)."""
    return max(base, clr_mult * base, w_mult * victim_w)


def runs(widths, xs, orig, min_run):
    """Group per-sample widths along a track into runs [(x0, x1, w)] of the least resistance.

    widths[i] is the widest legal width at abscissa xs[i] (orig where none is), xs evenly spaced. A run is no
    wider than any of its samples, so every point of a run is legal at it. A run wider than a run beside it is at
    least `min_run` long; one narrower than both neighbours (a pinch) and one at the original width have any length.
    Among those partitions the one whose copper resists least, sum of dx / w, is taken (dynamic programming over the
    samples), so a corridor that opens gradually is climbed in steps of min_run: lowering each short run to its
    narrower neighbour in turn took such a track down to its narrowest point from end to end.
    Adjacent runs share their end point."""
    n = len(widths)
    if n == 0:
        return []
    w_at = np.maximum(np.asarray(widths, float), 1e-9)
    lv = np.unique(np.append(w_at, min(orig, w_at.min())))
    if len(lv) == 1 or w_at.max() - w_at.min() < 1e-9:
        seg = [[0, n - 1, widths[0]]]
    else:
        # a state: the run's width lv[k], its length so far in sample steps (m: min_run or more), and whether it was
        # entered from a narrower run (up); free: a run at the original width ends at any length
        K = len(lv)
        m = max(0, int(math.ceil(min_run / ((xs[-1] - xs[0]) / (n - 1)) - 1e-6)))
        free = lv <= orig + 1e-9
        ok = lv[None, :] <= w_at[:, None] + 1e-9
        step = 1.0 / lv + 0.0
        tie = 1e-9 / lv[-1]                     # of two equal partitions the one with fewer runs
        cost = np.full((K, m + 1, 2), np.inf)
        cost[:, 0, 0] = np.where(ok[0], step, np.inf)
        wider = lv[:, None] > lv[None, :]       # [to, from]
        came = []                               # per sample: (the full state was full before, entry's previous state)
        for i in range(1, n):
            # leaving a run: at full length or the original width to any other, else only a pinch, up to a wider one
            done = cost.copy()
            done[~free, :m, :] = np.inf
            full = done.reshape(K, -1)
            pinch = cost[:, :, 0]
            fa, pa = full.argmin(1), pinch.argmin(1)
            fc, pc_ = full[np.arange(K), fa], pinch[np.arange(K), pa]
            into = np.full((K, 2), np.inf)
            src = np.zeros((K, 2, 3), int)
            for up in (0, 1):
                ways = np.where(wider if up else wider.T, fc[None, :], np.inf)
                if up:
                    short = np.where(wider, pc_[None, :], np.inf)
                    use = short < ways
                    ways = np.minimum(ways, short)
                q = ways.argmin(1)
                into[:, up] = ways[np.arange(K), q]
                for k in range(K):
                    if up and use[k, q[k]]:
                        src[k, up] = q[k], pa[q[k]], 0
                    else:
                        src[k, up] = q[k], *divmod(int(fa[q[k]]), 2)
            new = np.full_like(cost, np.inf)
            stay = np.zeros((K, 2), bool)
            if m:
                new[:, 1:, :] = cost[:, :-1, :]
                stay = cost[:, m, :] < new[:, m, :]
                new[:, m, :] = np.minimum(new[:, m, :], cost[:, m, :])
                new[:, 0, :] = into + tie
            else:
                stay = cost[:, 0, :] <= into + tie
                new[:, 0, :] = np.minimum(cost[:, 0, :], into + tie)
            cost = np.where(ok[i][:, None, None], new + step[:, None, None], np.inf)
            came.append((stay, src))
        end = cost.copy()
        end[~free, :m, 1] = np.inf              # a run wider than the one before it, cut short by the track's end
        k, a, up = (int(v) for v in np.unravel_index(end.argmin(), end.shape))
        at = [k]
        for stay, src in reversed(came):
            if a == m and stay[k, up]:
                pass
            elif a > 0:
                a -= 1
            else:
                k, a, up = (int(v) for v in src[k, up])
            at.append(k)
        at.reverse()
        seg = [[0, 0, float(lv[at[0]])]]
        for i in range(1, n):
            if at[i] == at[i - 1]:
                seg[-1][1] = i
            else:
                seg.append([i, i, float(lv[at[i]])])
    res = []
    for k, (a, b, w) in enumerate(seg):
        x0 = xs[a] if k == 0 else res[-1][1]
        x1 = xs[b] if k == len(seg) - 1 else 0.5 * (xs[b] + xs[b + 1])
        res.append((x0, x1, w))
    return res


def ring_candidates(pad_geom, r_via, reach, step=0.1, n_ang=24):
    """Via centres around a pad, nearest first: on offsets of the pad outline from r_via + step to
    reach + r_via (the via's edge clear of the pad, its centre within `reach` of the pad edge)."""
    out = []
    d = r_via + step
    while d <= reach + r_via + 1e-9:
        ring = pad_geom.buffer(d, quad_segs=8).exterior
        L = ring.length
        m = max(n_ang, int(L / step))
        for k in range(m):
            p = ring.interpolate(k * L / m)
            out.append((d, p.x, p.y))
        d += step
    return out


# ----------------------------------------------------------------------------- nets
def classify(brief, board_nets):
    """(power, ground, switch, victims): net-name sets from the physics brief (haslam.circuit.brief)."""
    nets = brief.get("nets") or {}
    power = {n for n, r in nets.items() if (r or {}).get("role") == "rail"}
    ground = {n for n, r in nets.items() if (r or {}).get("role") == "ground"}
    switch = {n for n, r in nets.items() if (r or {}).get("role") == "switch_node"}
    victims = {n for n, r in nets.items() if (r or {}).get("role") in VICTIM_ROLES}
    for s in brief.get("structures") or []:
        if s.get("kind") in ("victim", "crystal"):
            victims |= set(s.get("nets") or [])
        if s.get("kind") == "commutation_cell":
            if isinstance(s.get("sw"), str):
                switch.add(s["sw"])
            switch |= {x for x in s.get("sw_nets") or [] if isinstance(x, str)}
    power -= switch | ground
    victims -= power | ground
    return power & set(board_nets), ground & set(board_nets), switch, victims


# ----------------------------------------------------------------------------- ground vias (also haslam.route.lastmile's arm E)
def ground_fill(fills, cache, net, layer, r):
    """The fill of `net` on `layer` shrunk by r (where a via of radius r lies wholly inside),
    prepared; cached in `cache`."""
    key = (net, layer, r)
    if key not in cache:
        g = unary_union((fills.get(net) or {}).get(layer) or [])
        if not g.is_empty:
            g = g.buffer(-r)
            shapely.prepare(g)
        cache[key] = g
    return cache[key]


def barrels_near(sp, net, geom, reach):
    """Whether a via or plated hole of `net` lies within `reach` of `geom`."""
    x0, y0, x1, y1 = geom.bounds
    for l in sp.cu:
        for it in sp.query(l, (x0, y0, x1, y1), reach + 1.0):
            if it.net != net:
                continue
            if it.kind == "via" and it.geom.distance(geom) <= reach:
                return True
            if it.kind == "pad" and it.hole is not None and it.geom.distance(geom) <= reach:
                return True
    return False


def ground_via_pads(sp, brief, ground):
    """SMD ground pads (Space items) of capacitors and of decoupled ICs' ground pins: the pads
    that get a ground via (PDN-01, docs/topics/rules/decoupling-pdn.md)."""
    parts = brief.get("parts") or {}
    want = set()
    for s in brief.get("structures") or []:
        if s.get("kind") == "decap" and s.get("ic"):
            for p in s.get("ground_pins") or []:
                want.add((s["ic"], str(p)))
    out = []
    for it in sp.pads:
        if it.kind != "pad" or not it.smd or it.net not in ground or not it.fp:
            continue
        kind = (parts.get(it.fp) or {}).get("kind")
        num = str(it.owner[1]) if it.owner else ""
        if kind == "capacitor" or (it.fp, num) in want:
            out.append(it)
    return out


def lay_ground_vias(sp, pads, fills, necks, o, cache=None, owner="pc-via", held=None):
    """One through via per pad of `pads` (ground_via_pads) with no ground barrel within
    o["via_reach"], as close as is legal, where the same ground has fill on another layer, with
    a pad-to-via track no wider than o["via_track_max"], the land and its neck (`necks`: {id(pad
    Item): width}; a necked land's via keeps o["neck_via_gap"] from it, or with neck_via "track"
    sits on the land's routed track). Committed to `sp` as found. Yields (pad, (x, y), D, d,
    track) with track (layer, width, a, b) or None."""
    from .stage_fill import HeldFill
    held = held or HeldFill(sp, fills)
    cache = {} if cache is None else cache
    for pad in pads:
        net = pad.net
        if barrels_near(sp, net, pad.geom, o["via_reach"]):
            continue
        D, d = sp.via_size(net)
        rv = D / 2
        layer = next(iter(sorted(pad.layers, key=sp.cu.index)), None)
        others = [l for l in sp.cu if l != layer]
        fl = [ground_fill(fills, cache, net, l, rv) for l in others]
        fl = [f for f in fl if not f.is_empty]
        if not fl:
            continue
        own = ground_fill(fills, cache, net, layer, rv)
        pos = pad.pos or (pad.geom.centroid.x, pad.geom.centroid.y)
        wt = sp.clamp_width(net, layer, min(o["via_track_max"], _short_side(pad.geom), necks.get(id(pad), math.inf)))
        entries = []
        if id(pad) in necks and o["neck_via"] == "track":
            # a necked land keeps one entry (balance with its sister land): the via sits on the
            # land's own routed track, at least neck_len from the land, and no second track enters
            entries = [it for it in sp.items[layer] if it.kind == "track" and it.net == net
                       and it.geom.distance(pad.geom) <= it.r + 1e-6]
            if not entries:
                continue
            cands = _via_on_tracks(entries, pad.geom, rv, o["neck_len"], o["via_reach"])
        elif id(pad) in necks:
            cands = [c for c in ring_candidates(pad.geom, rv, o["via_reach"])
                     if c[0] >= rv + o["neck_via_gap"] - 1e-9]
        else:
            cands = ring_candidates(pad.geom, rv, o["via_reach"])
        for dist, x, y in cands:
            p = Point(x, y)
            if not any(f.contains(p) for f in fl):
                continue
            if sp.via_violations(net, x, y, first=True):
                continue
            track_ok = not entries and not sp.track_violations(net, layer, wt, pos, (x, y), first=True)
            if not entries and not track_ok and not (not own.is_empty and own.contains(p)):
                continue
            if held.blocks(net, x, y, D):
                continue
            if track_ok and held.blocks(net, x, y, D, (layer, wt, pos, (x, y))):
                if own.is_empty or not own.contains(p):
                    continue
                track_ok = False
            sp.add_via(net, x, y, owner=(owner, pad.uuid))
            track = None
            if track_ok:
                sp.add_track(net, layer, wt, pos, (x, y), owner=(owner, pad.uuid))
                track = (layer, wt, pos, (x, y))
            yield pad, (x, y), D, d, track
            break


# ----------------------------------------------------------------------------- the pass
class PowerCopper:
    """Plans the copper for one board: `widen()`, `ground_vias()`, `stitch()`, then `write(dst)`."""

    def __init__(self, board_path, opts=None, info=None, brief=None, fills=None, log=print, project=None):
        from haslam.board import pcbnew_io
        from haslam.board.kicad_file import load
        from .critical_space import Space
        from .bridge import severities
        t0 = clock_now()
        self.path = Path(board_path).resolve()
        self.project = Path(project).resolve() if project else self.path     # its folder holds the netlist
        self.o = _settings.merge("power_copper", DEFAULTS, opts)
        self.log = log
        self.board = load(self.path)
        if brief is None:
            from haslam.circuit.brief import build
            brief = build(self.board)
        self.brief = brief
        if info is None:
            with tempfile.TemporaryDirectory(prefix="haslam-pc-") as d:
                info = pcbnew_io.export_dsn(self.path, Path(d) / "board.dsn")
        self.sp = Space(self.board, info, sev=severities(self.path), opts=dict(no_corridors=False))
        A.fix_space_arcs(self.sp, self.board.tracks)      # arcs as sampled arcs, not two chords
        if fills is None:
            from .critical_recheck import fills_of
            fills = fills_of(self.path)
        self.fills = fills
        from .stage_fill import HeldFill
        self.core = HeldFill(self.sp, fills, core=True)
        self.power, self.ground, self.switch, self.victims = classify(brief, self.board.nets)
        self.paired = {d[k] for d in brief.get("diff_pairs") or [] for k in ("p", "n") if d.get(k)}
        self.antenna_fps = {s.get("part") for s in brief.get("structures") or [] if s.get("kind") == "antenna"}
        cu = self.sp.cu
        z = self.sp.z
        self.h = {l: (min(abs(z[l] - z[m]) for m in cu if m != l) if len(cu) > 1 else self.sp.thickness) for l in cu}
        self.adj = {l: [cu[i] for i in (k - 1, k + 1) if 0 <= i < len(cu)] for k, l in enumerate(cu)}
        op = _operating(self.path, self.o.get("operating"))
        nets_of = {}
        for f in self.board.footprints:
            nets_of.setdefault(f.ref, set()).update(p.net for p in f.pads if p.net)
        self.current = net_currents(op, nets_of, self.power, self.ground) if op else {}
        self.current_src = {n: "operating" for n in self.current}
        declared = design_currents(self.project, op, nets_of, self.power, self.ground)   # + the design's rated loads
        for n, a in declared.items():
            if a > self.current.get(n, 0.0):
                self.current[n], self.current_src[n] = a, "declared"
        for n, a in stated_net_currents(op or self._intent_facts()).items():
            if (n in self.switch or n in self.power or n in self.ground) and a > self.current.get(n, 0.0):
                self.current[n], self.current_src[n] = a, "declared"
        self.plan_inj, self.plan_src = {}, {}   # the evaluator's DC plan: {"REF.NUM": A}, {"REF.NUM": sources}
        self.track_amps = {}      # {track uuid: A} through each routed track under the plan (branch_currents)
        if self.o.get("plan_currents", True):
            self._plan_currents(op)
        self._gate_currents()
        self.rated = {}           # {net: what the width gate asks of a net that is no rail or ground} (rated_widths)
        opt = self.o.get("optimization")
        if opt in (None, "auto"):
            from .copper_opt import auto_policy
            self.o["optimization"] = auto_policy(self) if self.o["widen"] else None
        elif opt in ("off", False):
            self.o["optimization"] = None
        else:
            from .copper_opt import parse_policy
            if not self.o["widen"]:
                raise ValueError("Copper optimization requires the widening pass")
            policy = parse_policy(opt, self.power | self.ground)
            self.o["optimization"] = policy
            self.current.update({n: spec["amps"] for n, spec in policy["nets"].items()})
        asm = ((op or {}).get("requirements") or {}).get("assembly") or {}
        self.hand_solder = bool(asm.get("hand_solder_ok")) or asm.get("process") == "hand"
        self.process = process_of(asm)
        self.op = op
        self.caps = {}
        self.tht_necks = {}       # {id(pad Item): width} for plated THT pads (neck_rule tht=True)
        self.tht_necked = {}      # {id(pad Item): planned widths} where the THT neck bound (tht_pad_necked)
        self.tht_skipped = {}     # {reason: n} THT power/ground pads the rule leaves alone
        self.tht_amps, self._tht_geom = {}, {}
        self.tht_unknown = []     # THT pads left wide: no DC plan (connectors) or a neck over the loss budget
        self.tht_unknown_why = {} # {id(pad): (A, width the loss budget asks)} for the latter
        self.tht_unknown_heat = {}  # {id(pad): (hot part, W, radius mm)} for pads on a hot part's heat path
        self.tht_heat = {}        # {ref: W} linear regulators' dissipation from the DC plan
        self.tht_plan = 0         # injections in the DC plan the THT currents came from (0: none)
        self._entering = None     # ids of the THT pads the track being widened enters (None: not widening a track)
        self.neck_mode = neck_mode(self.o.get("neck", True))
        self.necks = self._necks() if self.neck_mode != "none" else {}
        za = self.o.get("zone_above_a")
        self.zone_nets = ({n for n in self.power | self.ground if self.current.get(n, 0.0) > float(za)}
                          if za is not None else set())
        self.stranded = self.pour_rails(str(self.o.get("pour_rails") or "off"))
        self.zone_nets |= set(self.stranded)
        self.vector = []       # (net, layer, [(a, b, w, uuid)]) strips of the vector mode, one group each
        self.zones = []        # (net, layer, polygon, uuid) pieces of the vector mode written as zones
        self.optimized = set()
        self.array_vias = []  # added vias, each rolled back with the widened tracks under it (copper_opt._bearers)
        self.replacements = {}  # original track/via UUID -> inseparable topology edit group
        self.edits = {}        # orig track uuid -> [(a, b, w)]
        self.vias = []         # (net, x, y, size, drill, uuid, kind)
        self.tracks = []       # (net, layer, w, a, b, uuid, owner)
        self.stats = dict(widened=0, widened_mm=0.0, ground_vias=0, stitch_vias=0)
        self._quiet = None        # {net: W} nets too quiet to widen (quiet_nets; computed when growing)
        self.min_cu, self.min_cu_names = self._minimal_copper()
        if self.min_cu_names:
            self.stats["minimal_copper_areas"] = self.min_cu_names
        self.t_setup = clock_now() - t0
        if any(s != "operating" for s in self.current_src.values()):
            self.stats["currents_from_plan"] = {n: [round(self.current[n], 4), self.current_src[n]]
                                                for n in sorted(self.current) if self.current_src[n] != "operating"}
        if self.stranded:
            self.stats["stranded_rails"] = self.stranded
        log(f"[power-copper] currents {dict((k, round(v, 3)) for k, v in self.current.items())}")
        log(f"[power-copper] {len(self.power)} rails, {len(self.ground)} grounds, {len(self.switch)} switch nodes, "
            f"{len(self.victims)} victim nets; setup {self.t_setup:.1f}s")

    # ---------------------------------------------------------------- currents
    def _intent_facts(self):
        """The facts of the board's own intent file ({} without one, or where it cannot be read: said)."""
        from haslam.excite.beliefs import board_facts
        try:
            return board_facts(None, str(self.path)) or {}
        except Exception as e:      # noqa: BLE001 - no facts: the plan's currents alone, never a failed pass
            self.log(f"[power-copper] intent facts unread ({type(e).__name__}: {e})")
            return {}

    def _switch_widths(self):
        """{net: dict(amps, from_mm, to_mm)} as rated_widths, of the switch nodes with a planned or stated current whose
        routed copper is narrower than its IPC-2221 width: the ladder width that carries it (None: above current_cap, the
        widest track; the rest is a pour, stranded_rails). Copper of a switch node is grown to its current's need and no
        further: its area couples into its neighbours."""
        out = {}
        for n in sorted(self.switch):
            need = ipc_width(self.current.get(n, 0.0))
            ws = [t.width for t in self.board.tracks if t.net == n]
            if ws and min(ws) < need - 1e-6:
                steps = [w for w in self.o["ladder"] if need <= w <= self.o["current_cap"]]
                out[n] = dict(amps=self.current[n], from_mm=min(ws), to_mm=min(steps) if steps else None,
                              src=self.current_src.get(n))
        return out

    def _plan_currents(self, op):
        """The evaluator's DC plan (haslam.excite.dc.planned_injections, per net, at the typical point) of this board
        under its operating facts, else its intent file, else the class priors the evaluator itself uses: every
        power/ground net the operating facts give no current takes the plan's (the sum of what enters its copper).
        A net whose load currents rest on a class prior is marked "plan (assumed)": a prior, estimated from the
        parts, that the evaluator scores the same way; "plan" when every load is a stated fact or a curated part.
        A switch node takes the plan's inductor current alike (_switch_widths, stranded_rails).
        No plan (no rail with a source and a load): nothing changes."""
        from haslam.board.kicad_file import load
        from haslam.excite import dc as DC
        from haslam.excite.beliefs import board_facts
        try:
            src = {}
            inj = DC.planned_injections(load(self.path), board_facts(op, str(self.path)), sources=src, per_net=True)
        except Exception as e:      # noqa: BLE001 - no plan: operating facts alone, never a failed pass
            self.log(f"[power-copper] no DC plan ({type(e).__name__}: {e})")
            return
        if not inj:
            return
        self.plan_inj, self.plan_src = inj, src
        net_of = {}
        for f in self.board.footprints:
            for p in f.pads:
                if p.net:
                    net_of[f"{f.ref}.{p.number}"] = p.net
        amps, known = {}, {}
        for tok, a in inj.items():
            n = net_of.get(tok)
            if n in self.power or n in self.ground or n in self.switch:
                if a > 0:
                    amps[n] = amps.get(n, 0.0) + float(a)
                known[n] = known.get(n, True) and (src.get(tok) or {"intent"}) <= {"intent", "part_table"}
        for n, a in amps.items():
            if self.current.get(n, 0.0) <= 0 < a:     # no stated or rated current (a return given 0 A)
                self.current[n] = a
                self.current_src[n] = "plan" if known.get(n) else "plan (assumed)"

    def _gate_currents(self):
        """With a design netlist: the currents the width gate will judge each rail and return at
        (haslam.physics.width_check.netlist_with_estimates), so both stages use one current per net. A low-confidence
        estimate (a part rating) only warns there and changes nothing here."""
        from haslam.physics import width_check as WC
        from .electrical import netlist
        nl = netlist(self.project)
        if not nl:
            return
        try:
            nets = WC.netlist_with_estimates(self.path, json.loads(nl.read_text()))["nets"]
        except Exception as e:      # noqa: BLE001 - the gate then has no estimate either
            self.log(f"[power-copper] no gate currents ({type(e).__name__}: {e})")
            return
        for d in nets:
            n, a = d.get("name"), float(d.get("i_max") or 0.0)
            if (n in self.power or n in self.ground) and d.get("confidence") != "low" and a > self.current.get(n, 0.0):
                self.current[n], self.current_src[n] = a, f"width gate ({d.get('tier', 'declared')})"

    def rated_widths(self):
        """{net: dict(amps, from_mm, to_mm)} of the nets with a declared current that are neither rail nor ground (a
        converter's switch node) and whose routed copper fails the width gate: the narrowest ladder width at which
        the gate passes (to_mm None: none does, the net gets the widest). A switch node takes no more copper than that:
        its area couples into its neighbours. widen() then grows it where the board has room. A switch node the design
        states no rated current for takes the DC plan's (_switch_widths)."""
        from dataclasses import replace
        from haslam.physics import width_check as WC
        from .electrical import injections, loads, netlist
        amps = {n: a for n, a in loads(self.project).items() if n not in self.power | self.ground}
        amps = {n: a for n, a in amps.items() if any(t.net == n for t in self.board.tracks)}
        own = {n: r for n, r in self._switch_widths().items() if n not in amps}
        if not amps:
            return own
        nl = netlist(self.project)
        inj = injections(self.project, nl)
        inj = json.loads(inj.read_text()) if inj else None
        routed, out = self.board.tracks, {}

        def fails(nets, w=0.0):
            self.board.tracks = [replace(t, width=max(t.width, w)) if t.net in nets else t for t in routed]
            try:
                return set(WC.check(self.path, nl, injections=inj, pc=self, nets=nets)["fail"])
            finally:
                self.board.tracks = routed
        try:
            todo = fails(set(amps))
            for n in todo:
                out[n] = dict(amps=amps[n], from_mm=min(t.width for t in routed if t.net == n), to_mm=None)
            for w in sorted(w for w in self.o["ladder"] if w <= self.o["current_cap"]):
                if not todo:
                    break
                if w <= min(out[n]["from_mm"] for n in todo) + 1e-6:
                    continue
                left = fails(todo, w)
                for n in todo - left:
                    out[n]["to_mm"] = w
                todo = left
        except Exception as e:      # noqa: BLE001 - the gate itself says why it cannot judge this board
            self.log(f"[power-copper] rated nets not judged ({type(e).__name__}: {e})")
            return own
        return {**own, **out}

    def beside(self, net, x, y, layer):
        """(text, gap mm) of the nearest copper or keepout of another net to (x, y) on `layer`, or None."""
        best = None
        reach = self.o["max_width"]
        for it in self.sp.query(layer, (x, y, x, y), reach) if layer in self.sp.items else ():
            if it.net == net:
                continue
            d = it.geom.distance(Point(x, y)) - it.r
            if best is None or d < best[1]:
                own = f" {it.owner[0]}.{it.owner[1]}" if it.kind == "pad" and isinstance(it.owner, tuple) else ""
                best = (f"{it.kind}{own}" + (f" of {it.net}" if it.net else ""), d)
        return best

    def _plan_pads(self, nets):
        """{net: [(token, geometry, layers)]} of the pads of `nets` (branch_currents' pads)."""
        pads = {}
        for fps in self.sp.pads_by_fp.values():
            for p in fps:
                if p.kind == "pad" and p.net in nets and isinstance(p.owner, tuple):
                    pads.setdefault(p.net, []).append((f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers))
        return pads

    def plan_track_amps(self, nets):
        """{track uuid: A} through the routed tracks of `nets` under the DC plan (branch_currents: a resistive solve
        of each net's copper, fills and vias joined), {} without a plan."""
        if not self.plan_inj:
            return {}
        pads = self._plan_pads(nets)
        vias = getattr(self.board, "vias", []) or []
        out = {}
        for net in sorted(nets):
            if not any(abs(self.plan_inj.get(tok, 0.0)) > 0 for tok, _g, _l in pads.get(net, [])):
                continue
            st = {}
            try:
                branch_currents(net, self.board.tracks, vias, pads.get(net, []), self.fills.get(net) or {},
                                self.plan_inj, stats=st)
            except Exception as e:      # noqa: BLE001 - a net the solve cannot take keeps its net current
                self.log(f"[power-copper] {net}: no branch currents ({type(e).__name__}: {e})")
                continue
            k = 1.0
            if self.current_src.get(net, "operating") not in ("operating", "plan", "plan (assumed)"):
                # the plan gives the shape; the net's current is the declared one (or the gate's), above the plan's
                total = sum(a for tok, _g, _l in {p[0]: p for p in pads[net]}.values()
                            if (a := self.plan_inj.get(tok, 0.0)) > 0)
                k = max(1.0, self.current[net] / total) if total > 0 else 1.0
            out.update({u: k * a for u, a in (st.get("by_uuid") or {}).items()})
        return out

    def pour_rails(self, mode):
        """{net: [loaded pads its own pour misses]}: the rails grown as pours (pour_rails setting). "loaded": every
        rail the DC plan loads that no pour of its own already carries (stranded_rails with poured_only=False);
        "stranded": only rails with an inherited pour that no longer spans their loads; otherwise none."""
        if mode == "loaded":
            return self.stranded_rails(poured_only=False)
        if mode == "stranded":
            return self.stranded_rails()
        return {}

    def stranded_rails(self, poured_only=True):
        """{net: [loaded pads its pour misses]}: the rails the DC plan loads that have a zone of their own on the
        input (a pour the board's designer drew) whose fill does not join every loaded pad in one piece. After
        re-placement such a pour no longer spans its source and loads (the parts moved, the zone did not), and the
        router joins the moved pads with track beside it; vector copper written as zones (pours) along the net's
        routed copper bridges them. No current threshold: the gate keeps what DRC allows, and the copper costs
        nothing but free room."""
        if not self.plan_inj:
            return {}
        poured = {z.net for z in getattr(self.board, "zones", []) or []
                  if z.net and not str(getattr(z, "name", "") or "").startswith("haslam-")}
        nets = ((self.power & poured) if poured_only else set(self.power)) - self.switch
        if not poured_only:
            # a switch node whose current asks for more copper than the widest track: a pour carries the rest
            nets |= {n for n in self.switch if ipc_width(self.current.get(n, 0.0)) > self.o["current_cap"]}
        if not nets:
            return {}
        out = {}
        for net, pads in self._plan_pads(nets).items():
            loaded = [(tok, g, set(lys or ())) for tok, g, lys in pads if abs(self.plan_inj.get(tok, 0.0)) > 0]
            if len(loaded) < 2:
                continue
            pieces = [(l, g) for l, gs in (self.fills.get(net) or {}).items() for g in gs]
            if any(all((not lys or l in lys) and g.intersects(pg) for _t, pg, lys in loaded) for l, g in pieces):
                continue                     # one piece of its pour joins every loaded pad: it carries the rail
            miss = sorted(tok for tok, pg, lys in loaded
                          if not any((not lys or l in lys) and g.intersects(pg) for l, g in pieces))
            out[net] = miss or [tok for tok, _g, _l in loaded]
        return out

    def watts_key(self, t, cap):
        """Watts saved per mm2 of copper by growing track t from its width to `cap`: I^2 R_s (1/w - 1/w') / (w' - w)
        = I^2 R_s / (w w'), I the track's current under the DC plan (else its net's)."""
        i = self.track_amps.get(t.uuid)
        if i is None:
            i = self.current.get(t.net, 0.0)
        return float(i) ** 2 * (MAT.RHO_CU_OHM_MM / MAT.CU_1OZ_MM) / max(t.width * max(cap, t.width), 1e-9)

    # ---------------------------------------------------------------- spacing
    def _extra(self, it, layer, own_layer, own=None):
        """Extra spacing (mm, edge to edge) grown power copper of net `own` keeps from item `it`, None when the
        board's clearance is all: the same group, not a signal, or a ground beside a switch node or an ordinary signal.
        Ground is the reference their charge and current return to, no aggressor and no victim. Beside the nets
        whose impedance or quiet it can still change (victims: clocks, fast, analog and RF nets; pairs) it keeps the gap."""
        net = it.net or ""
        if it.kind not in ("track", "via", "pad"):
            return None
        if it.kind == "pad" and it.fp in self.antenna_fps:
            return self.o["antenna_gap"]
        if not net or net in self.power or net in self.ground:
            return None
        if own in self.ground and net not in self.victims and net not in self.paired:
            return None
        if net in self.switch:
            return self.o["victim_gap_max"]
        if net in self.victims:
            return victim_gap(self.h[own_layer], self.o["victim_k"], self.o["victim_gap_min"], self.o["victim_gap_max"])
        if layer != own_layer:
            return None
        base = self.sp.need(it, "__power__", "track", layer) or 0.0
        return signal_gap(base, it.width if it.kind == "track" else 0.0, self.o["signal_clr_mult"], self.o["signal_w_mult"])

    def _constraints(self, net, layer, geom, reach, ignore, *, pour=False):
        """[(geometry, radius, required gap, share f, floor)] around `geom` for grown copper of `net` on `layer`.

        floor is None where the gap is the board's own requirement (clearance, keepouts, necks); where this pass's
        own crosstalk spacing (_extra: a victim's, a switch node's, an antenna's or a signal's gap) asks for more than
        the board, floor is the board's requirement (0 on another layer) and the gap is soft: copper the router already
        laid closer than it does not have to move away (_allowed_half with `orig`, _legal), it only must not come
        closer (the coupling K = 1/(1+(D/h)^2) of victim_gap is a function of that edge gap D)."""
        x0, y0, x1, y1 = geom.bounds
        out = []
        seen = set()
        mc = self.min_cu.get(layer)
        if getattr(self, "core", None) and self.core.pieces:
            for piece, gap in self.core.obstacles(net, layer, pour=pour):
                if piece.distance(geom) <= reach + gap:
                    out.append((piece, 0.0, gap, 1.0, None))
        if mc is not None and mc.intersects(shapely.box(x0 - reach, y0 - reach, x1 + reach, y1 + reach)):
            # a minimal-copper rule area (setting minimal_copper): grown copper keeps out of it entirely; the routed
            # track inside keeps its width (power copper never narrows)
            out.append((mc, 0.0, 0.0, 1.0, None))
        for l in [layer] + self.adj[layer]:
            for it in self.sp.query(l, (x0, y0, x1, y1), reach):
                if id(it) in seen or it in ignore:
                    continue
                seen.add(id(it))
                if l == layer and it.kind == "pad" and it.net == net and id(it) in self.tht_necks \
                        and self._entering is not None and self._tht_geom[id(it.geom)] not in self._entering:
                    # a THT pad this track only passes (it ends elsewhere): no neck along the run; the grown
                    # copper keeps a relief-like gap from the pad, so the pad's only joint stays its own entries
                    out.append((it.geom, 0.0, self.o["tht_gap"], 1.0, None))
                    continue
                if l == layer and it.kind == "pad" and it.net == net and (
                        id(it) in self.necks or id(it) in self.caps or id(it) in self.tht_necks):
                    # necked land: f < 0 carries the neck width (see _allowed_half, _legal)
                    w = self.necks.get(id(it), self.tht_necks.get(id(it), self.caps.get(id(it))))
                    out.append((it.geom, 0.0, self.o["neck_len"], -w, None))
                    continue
                if it.net == net and it.kind in ("track", "via", "pad"):
                    continue                # own copper (a switch node's own pads are no victim of it)
                ex = self._extra(it, l, layer, net)
                floor = None
                if l == layer:
                    nd = self.sp.need(it, net, "track", layer)
                    if nd is None and ex is None:
                        continue
                    req = max(nd or 0.0, ex or 0.0)
                    if it.kind in ("keepout", "corridor"):
                        req = 0.0
                    elif ex is not None and ex > (nd or 0.0):
                        floor = nd or 0.0
                elif ex is None or it.kind == "pad" and it.fp not in self.antenna_fps:
                    continue
                else:
                    req, floor = ex, 0.0
                f = 1.0
                if self.o["share"] and l == layer and it.kind == "track" and it.net != net \
                        and it.net in self.power | self.ground \
                        and not (isinstance(it.owner, tuple) and str(it.owner[0]).startswith("pc-")):
                    # a competing power/ground track that has not grown yet: this net takes its
                    # current-proportional share of the room between them (min sum I^2 R at w ~ I)
                    f = share(self.current.get(net), self.current.get(it.net))
                out.append((it.geom, it.r, req, f, floor))
        return out

    def _allowed_half(self, pts, cons, net, layer, h0=0.0, orig=None):
        """Per sample point: the largest half-width the copper may have there (h0: the track's own
        half-width; a competing net's ungrown track leaves this net only its share of the gap).
        orig: the routed track's centre points matching `pts` (copper centred off the track, copper_opt._sided):
        a soft gap (_constraints) is then held at no more than the routed copper's own gap there, h0 wide at orig."""
        a = np.full(len(pts), np.inf)
        if cons:
            P = shapely.points(pts)
            P0 = shapely.points(orig) if orig is not None else None
            for g, r, req, f, floor in cons:
                if f < 0:
                    a = np.minimum(a, neck_half(shapely.distance(g, P) - TOL, -f, req))
                    continue
                if P0 is not None and floor is not None:
                    req = np.maximum(floor, np.minimum(req, shapely.distance(g, P0) - r - h0))
                d = shapely.distance(g, P) - r - req - TOL
                if f < 1.0:
                    d = np.where(d > h0, h0 + f * (d - h0), d)
                a = np.minimum(a, d)
        if self.sp.outline is not None:
            e = self.sp.edge_need(net, "track", layer)
            d = shapely.distance(self.sp.outline_boundary, shapely.points(pts)) - e - TOL
            inside = shapely.contains(self.sp.outline, shapely.points(pts))
            a = np.minimum(a, np.where(inside, d, -1.0))
        return a

    def _legal(self, net, layer, w, a, b, ignore, coords=None):
        """Whether a piece of width w is legal: a segment a-b, or the sampled arc `coords` (every
        requirement raised by the sampling's sagitta, arcs.polyline_violations)."""
        sag = 0.0
        if coords is not None:
            if A.polyline_violations(self.sp, net, layer, w, coords, ignore=ignore, first=True):
                return False
            seg = LineString(coords)
            sag = A.SAG
        elif self.sp.track_violations(net, layer, w, a, b, ignore=ignore, first=True):
            return False
        else:
            seg = LineString([a, b])
        own = None
        for g, r, req, f, floor in self._constraints(net, layer, seg, w / 2 + self.o["victim_gap_max"] + self.o["antenna_gap"], ignore):
            if f < 0:
                if w > -f + 1e-9 and g.distance(seg) - w / 2 < req - TOL:
                    return False
                continue
            if floor is not None:
                if own is None:
                    own = self._routed_beside(net, layer, seg, w, ignore)
                if own:
                    # a soft gap: no closer than the routed copper alongside already is (_constraints); where that
                    # binds, copper level with the routed edge is legal (the routed track's own end points are)
                    held = min(g.distance(q) - r - h for q, h in own)
                    if held < req:
                        if g.distance(seg) - r - w / 2 < max(floor + TOL, held - TOL) + sag:
                            return False
                        continue
            if g.distance(seg) - r - w / 2 < req + TOL + sag:
                return False
        return True

    @staticmethod
    def _routed_beside(net, layer, seg, w, ignore):
        """[(geometry, half-width)]: the parts of the routed tracks being replaced (`ignore`: own tracks of `net` on
        `layer`) that the copper `seg` (w wide) covers, i.e. the routed copper it lies alongside."""
        cover = seg.buffer(w / 2)
        out = []
        for it in ignore:
            if getattr(it, "kind", None) != "track" or it.net != net or layer not in it.layers:
                continue
            part = it.geom.intersection(cover)
            if not part.is_empty:
                out.append((part, it.r))
        return out

    # ---------------------------------------------------------------- 1. widen
    def widen(self, only=None):
        """only: these nets alone (rated_widths' nets), before the rails take the room."""
        sp = self.sp
        extra = self._class_nets() if only is None else set(only)
        if only is None:
            self.stats["class_nets"] = len(extra)
        nets = ((self.power | self.ground) - set(self.quiet_nets())) | extra if only is None else extra
        by_uuid = {it.uuid: it for it in sp.existing if it.kind == "track"}
        ladder = self.o["ladder"]
        if self.plan_inj and not self.track_amps:
            self.track_amps = self.plan_track_amps((self.power | self.ground) & nets)
        if self.plan_inj:
            # contested room goes to the copper that saves the most watts per mm2 (the DC plan's branch currents)
            order = sorted(self.board.tracks, key=lambda t: (t.net in extra, -self.watts_key(t, self._cap(t))
                                                             if t.net in self.power | self.ground else 0.0,
                                                             track_content_key(t)))
        else:
            order = sorted(self.board.tracks, key=lambda t: (t.net in extra, -self.current.get(t.net, 0.0),
                                                             t.net in self.ground))
        for t in order:
            if (t.locked or t.net in self.optimized or t.net not in nets
                    or (t.net in self.zone_nets and t.net not in self.stranded) or t.layer not in sp.items):
                continue
            if t.mid is not None:
                self._widen_arc(t, by_uuid.get(t.uuid), ladder)
                continue
            it = by_uuid.get(t.uuid)
            if it is None:
                continue
            cap = self._cap(t)
            steps = width_ladder(t.width, cap, ladder)
            if extra and cap > t.width + 1e-6 and not any(abs(w - cap) < 1e-9 for w in steps):
                steps = sorted(set(steps) | {cap}, reverse=True)      # the class width itself is a step
            if not steps:
                continue
            L = math.dist(t.start, t.end)
            if L < 1e-6:
                continue
            n = max(2, int(math.ceil(L / self.o["sample"])) + 1)
            xs = np.linspace(0.0, L, n)
            ux, uy = (t.end[0] - t.start[0]) / L, (t.end[1] - t.start[1]) / L
            pts = np.c_[t.start[0] + ux * xs, t.start[1] + uy * xs]
            seg = LineString([t.start, t.end])
            self._entering = self._entered(t)
            cons = self._constraints(t.net, t.layer, seg, steps[0] / 2 + self.o["victim_gap_max"] + self.o["antenna_gap"]
                                     + sp.max_need, {it})
            half = self._allowed_half(pts, cons, t.net, t.layer, t.width / 2)
            self._note_tht(pts, cons, half, t, steps)
            ws = [next((w for w in steps if w / 2 <= h), t.width) for h in half]
            rs = runs(ws, xs, t.width, self.o["min_run"])
            if all(w <= t.width + 1e-9 for _, _, w in rs):
                continue
            pieces = []
            for x0, x1, w in rs:
                a = (t.start[0] + ux * x0, t.start[1] + uy * x0)
                b = (t.start[0] + ux * x1, t.start[1] + uy * x1)
                if w > t.width + 1e-9:
                    for w2 in [s for s in steps if s <= w + 1e-9] + [t.width]:
                        if w2 <= t.width + 1e-9 or self._legal(t.net, t.layer, w2, a, b, {it}):
                            w = w2
                            break
                pieces.append((a, b, w))
            # merge equal neighbours again after the exact check
            merged = [list(pieces[0])]
            for a, b, w in pieces[1:]:
                if abs(w - merged[-1][2]) < 1e-9:
                    merged[-1][1] = b
                else:
                    merged.append([a, b, w])
            if all(w <= t.width + 1e-9 for _, _, w in merged):
                continue
            merged[0][0], merged[-1][1] = t.start, t.end
            sp.remove([it])
            for a, b, w in merged:
                sp.add_track(t.net, t.layer, w, a, b, owner=("pc-widen", t.uuid))
            self.edits[t.uuid] = [(tuple(a), tuple(b), w, t.uuid if i == 0 else W.new_uuid())
                                  for i, (a, b, w) in enumerate(merged)]
            self.stats["widened"] += 1
            self.stats["widened_mm"] += sum(math.dist(a, b) for a, b, w in merged if w > t.width + 1e-9)
        self.stats["widened_mm"] = round(self.stats["widened_mm"], 2)
        self._entering = None
        return self.stats["widened"]

    def _cap(self, t):
        """Widest width a track of t.net may grow to: rails and grounds max_width (or their current's need);
        with to_class, switch nodes and other nets their class width (opt) on the layer."""
        if t.net in self.power or t.net in self.ground:
            return self.sp.clamp_width(t.net, t.layer, width_cap(self.o["max_width"], self.current.get(t.net),
                                                                  self.o["current_margin"], self.o["current_cap"]))
        if t.net in self.rated:
            return self.rated[t.net]["to_mm"] or self.o["current_cap"]
        return self.sp.width_limits(t.net, t.layer)[1]

    def _class_nets(self):
        """to_class: the nets other than rails and grounds with a track narrower than its class width there."""
        if not self.o.get("to_class"):
            return set()
        out = set()
        for t in self.board.tracks:
            if t.net and t.net not in self.power | self.ground and t.layer in self.sp.items \
                    and t.width + 1e-6 < self.sp.width_limits(t.net, t.layer)[1]:
                out.add(t.net)
        return out

    def _entered(self, t):
        """The THT pads (main pad Items) track t ends in or runs through: the necks that apply to it."""
        if not self._tht_geom:
            return set()
        line = LineString(A.track_coords(t)) if t.mid is not None else LineString([t.start, t.end])
        out = set()
        for it in self.sp.query(t.layer, line.bounds, 0.01):
            if it.kind == "pad" and id(it.geom) in self._tht_geom and it.geom.distance(line) < 1e-3:
                out.add(self._tht_geom[id(it.geom)])
        return out

    def _note_tht(self, pts, cons, half, t, steps):
        """Record, per THT pad whose neck bounds this track's planned width, the width the track
        would have been planned at without the neck and the width it is planned at (tht_pad_necked)."""
        if not self.tht_necks or not cons:
            return
        th = [c for c in cons if c[3] < 0 and id(c[0]) in self._tht_geom]
        if not th:
            return
        free = self._allowed_half(pts, [c for c in cons if not (c[3] < 0 and id(c[0]) in self._tht_geom)],
                                  t.net, t.layer, t.width / 2)
        P = shapely.points(pts)

        def w_of(h):
            return next((w for w in steps if w / 2 <= h), t.width)

        for g, _r, req, f, _ in th:
            # the samples within neck_len of the pad, where the neck holds the copper below what it had room for
            d = shapely.distance(g, P)
            nh = neck_half(d - TOL, -f, req)
            bind = (d <= req) & (nh < free - 1e-9) & (half < free - 1e-9)
            if not bind.any():
                continue
            would = max(w_of(h) for h in free[bind])
            got = max(w_of(h) for h in half[bind])
            if would <= got + 1e-9:
                continue
            p = self._tht_geom[id(g)]
            rec = self.tht_necked.setdefault(id(p), dict(pad=p, would=0.0, got=0.0, layers=set()))
            rec["would"] = max(rec["would"], would)
            rec["got"] = max(rec["got"], got)
            rec["layers"].add(t.layer)

    def _widen_arc(self, t, it, ladder):
        """widen() for an arc track: the same sampling, runs and ladder along its arc length; each
        run becomes an arc of the same circle at its own width, checked exactly (sampled arc)."""
        sp = self.sp
        if it is None:
            return
        got = A.sme_to_csa(t.start, t.mid, t.end)
        if got is None:
            return
        c, rad, a0, sw = got
        cap = self._cap(t)
        steps = width_ladder(t.width, cap, ladder)
        if not steps:
            return
        L = abs(rad * sw)
        if L < 1e-6:
            return
        n = max(2, int(math.ceil(L / self.o["sample"])) + 1)
        xs = np.linspace(0.0, L, n)
        ang = a0 + sw * xs / L
        pts = np.c_[c[0] + rad * np.cos(ang), c[1] + rad * np.sin(ang)]
        geom = LineString(A.track_coords(t))
        self._entering = self._entered(t)
        cons = self._constraints(t.net, t.layer, geom, steps[0] / 2 + self.o["victim_gap_max"] + self.o["antenna_gap"]
                                 + sp.max_need, {it})
        half = self._allowed_half(pts, cons, t.net, t.layer, t.width / 2)
        self._note_tht(pts, cons, half, t, steps)
        ws = [next((w for w in steps if w / 2 <= h), t.width) for h in half]
        rs = runs(ws, xs, t.width, self.o["min_run"])
        if all(w <= t.width + 1e-9 for _, _, w in rs):
            return

        def sub(x0, x1):
            b0, b1 = a0 + sw * x0 / L, a0 + sw * x1 / L
            return (c, rad, b0, b1 - b0)

        pieces = []
        for x0, x1, w in rs:
            cc, rr, b0, bs = sub(x0, x1)
            coords = A.arc_coords(cc, rr, b0, bs)
            if w > t.width + 1e-9:
                for w2 in [s for s in steps if s <= w + 1e-9] + [t.width]:
                    if w2 <= t.width + 1e-9 or self._legal(t.net, t.layer, w2, None, None, {it}, coords=coords):
                        w = w2
                        break
            pieces.append([x0, x1, w])
        merged = [pieces[0]]
        for x0, x1, w in pieces[1:]:
            if abs(w - merged[-1][2]) < 1e-9:
                merged[-1][1] = x1
            else:
                merged.append([x0, x1, w])
        if all(w <= t.width + 1e-9 for _, _, w in merged):
            return
        sp.remove([it])
        out = []
        # joints computed once, so neighbouring pieces share their end points exactly
        joints = [tuple(t.start)] + [A.point_at(c, rad, a0 + sw * x1 / L) for _, x1, _ in merged[:-1]] + [tuple(t.end)]
        for i, (x0, x1, w) in enumerate(merged):
            cc, rr, b0, bs = sub(x0, x1)
            _, m_, _ = A.csa_to_sme(cc, rr, b0, bs)
            s_, e_ = joints[i], joints[i + 1]
            nit = sp.add_track(t.net, t.layer, w, s_, e_, owner=("pc-widen", t.uuid))
            nit.geom = LineString(A.arc_coords(cc, rr, b0, bs))
            x0_, y0_, x1_, y1_ = nit.geom.bounds
            nit.bbox = (x0_ - w / 2, y0_ - w / 2, x1_ + w / 2, y1_ + w / 2)
            out.append((tuple(s_), tuple(e_), w, t.uuid if i == 0 else W.new_uuid(), tuple(m_)))
        sp.invalidate(t.layer)
        self.edits[t.uuid] = out
        self.stats["widened"] += 1
        self.stats["widened_arcs"] = self.stats.get("widened_arcs", 0) + 1
        self.stats["widened_mm"] += sum(abs(rad * sw * (x1 - x0) / L) for x0, x1, w in merged if w > t.width + 1e-9)

    def _minimal_copper(self):
        """({layer: shape}, [names]) of the rule areas the minimal_copper setting names (glob patterns, comma-separated:
        project text variable HASLAM_MINIMAL_COPPER, opts, else none): power copper grows nothing inside them."""
        import fnmatch
        from . import constraints as CN
        v = CN.setting("minimal_copper", self.path, self.o)
        pats = [p.strip() for p in (v if isinstance(v, (list, tuple)) else str(v or "").split(",")) if p.strip()]
        if not pats:
            return {}, []
        hit = [k for k in getattr(self.board, "keepouts", []) or []
               if k.name and any(fnmatch.fnmatch(k.name, p) for p in pats)
               and k.outline is not None and not k.outline.is_empty]
        if not hit:
            self.log(f"[power-copper] minimal_copper {pats}: no rule area of that name")
            return {}, []
        out = {}
        for layer in self.sp.cu:
            shapes = [k.outline for k in hit if _area_on(k, layer)]
            if shapes:
                out[layer] = unary_union(shapes)
        names = sorted({k.name for k in hit})
        self.log(f"[power-copper] minimal copper in rule areas {names}: no growth there")
        return out, names

    def quiet_nets(self):
        """{net: W}: the power and ground nets whose routed copper dissipates less than widen_min_loss_uW under the
        evaluator's DC plan of the board's facts (haslam.excite.dc.planned_injections at the typical point; operating
        facts, else the board's intent file): widening saves at most that loss, so they are not grown. The loss is
        sum I^2 R over each net's tracks (branch_currents, 1 oz copper; vias and fills join at no resistance). A net
        without planned current, or a board without a plan, is not quiet (grown as before). Nor is a net where any load
        current rests on a class prior (not a stated fact or the curated part table): a prior can understate a real
        power net, and then it would be left narrow (review of bf7a5de)."""
        if self._quiet is not None:
            return self._quiet
        self._quiet = {}
        from . import constraints as CN
        thr = float(CN.setting("widen_min_loss_uW", self.path, self.o)) * 1e-6
        if thr <= 0:
            return self._quiet
        from haslam.board.kicad_file import load
        from haslam.excite import dc as DC
        from haslam.excite.beliefs import board_facts
        try:
            facts = board_facts(self.op, str(self.path))
            src = {}
            # per_net: every net balances on its own (series parts conduct): without it a rail behind a sense
            # resistor or a switch had no balanced current, solved to no loss, and was left narrow as "quiet"
            inj = DC.planned_injections(load(self.path), facts, sources=src, per_net=True) if facts else {}
        except Exception as e:      # noqa: BLE001 - no plan: grow as before, never a failed pass
            self.log(f"[power-copper] quiet nets: no DC plan ({type(e).__name__}: {e})")
            return self._quiet
        if not inj:
            return self._quiet
        nets = self.power | self.ground
        pads = {}
        for fps in self.sp.pads_by_fp.values():
            for p in fps:
                if p.kind == "pad" and p.net in nets and isinstance(p.owner, tuple):
                    pads.setdefault(p.net, []).append((f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers))
        r_sq = MAT.RHO_CU_OHM_MM / MAT.CU_1OZ_MM         # ohm per square of 1 oz copper
        vias = getattr(self.board, "vias", []) or []
        for net in sorted(nets):
            if not any(abs(inj.get(tok, 0.0)) > 0 for tok, _g, _l in pads.get(net, [])):
                continue
            known = {"intent", "part_table"}
            if any(not (src.get(tok) or set()) <= known for tok, _g, _l in pads.get(net, []) if tok in src):
                continue                 # a load on this net rests on a prior: widen it as before
            st = {"check_flow": True}
            branch_currents(net, self.board.tracks, vias, pads.get(net, []), self.fills.get(net) or {}, inj, stats=st)
            if not st.get("complete_flow") or "loss_sq" not in st:
                self.stats.setdefault("unresolved_flow", []).append(net)
                continue
            w = st["loss_sq"] * r_sq
            if w < thr:
                self._quiet[net] = w
        if self._quiet:
            self.stats["quiet_nets"] = {n: round(w * 1e6, 4) for n, w in sorted(self._quiet.items())}
            self.log(f"[power-copper] not widened, routed loss under {thr * 1e6:g} uW (uW): {self.stats['quiet_nets']}")
        return self._quiet

    def _pour_keepouts(self, layer):
        """The rule areas on `layer` that forbid copper pours (haslam.board.model.Keepout.copperpour), grown by VTOL,
        as one shape; None when there are none. A rule area on "*.Cu" or "F&B.Cu" covers its layers."""
        shapes = [k.outline for k in getattr(self.board, "keepouts", []) or []
                  if k.copperpour and _area_on(k, layer) and k.outline is not None and not k.outline.is_empty]
        return unary_union(shapes).buffer(VTOL) if shapes else None

    # ---------------------------------------------------------------- 1b. vector growth
    def grow_vector(self, nets=None, out=None, dry=False):
        """Vector mode: per power/ground net and layer, the free region around the net's copper
        (the layer minus every foreign item grown by its required gap, the board edge, and other
        nets' fills unless into_pours), clipped to a corridor max_width/2 around the net's tracks
        and pads. Nets competing for the same room share it by current: all grow together, each
        at a speed proportional to its current (a multiplicatively weighted Voronoi split, by
        repeated buffering), keeping the board clearance between them; the boundary sits where
        d_i/I_i = d_j/I_j, so widths come out proportional to current (least sum I^2 R). Each
        connected piece that touches the net's copper and adds at least vector_min_gain mm2 is
        filled with overlapping track strips (or written as one zone: vector_out, or `out`). `nets`:
        the nets grown (default every power and ground net). dry: plan only, change nothing, and return
        {(net, layer): [piece polygons]} (select_necks' prediction)."""
        sp = self.sp
        reach = self.o["victim_gap_max"] + self.o["antenna_gap"] + sp.max_need + 0.1
        n_strips = 0
        area = 0.0
        pieces_out = {}
        if not dry:
            self.vector_share = {}
        if (out or self.o["vector_out"]) == "zones" and _no_outline(self.board):
            if dry:
                return pieces_out
            # a zone on a board without an Edge.Cuts outline is never legal (the route scorer's zone integrity:
            # "board has no outline"; a zone needs a board to lie inside), so none is written
            self.stats["zones_no_outline"] = True
            self.log("[power-copper] vector zones: the board has no outline; no zones written")
            return 0
        for layer in sp.cu:
            cand = {}
            for net in sorted(nets if nets is not None else (self.power | self.ground) - set(self.quiet_nets())):
                own = [it for it in sp.items[layer] if it.net == net and it.kind in ("track", "pad")]
                if not any(it.kind == "track" for it in own):
                    continue
                # a pour is as wide as its net's current asks for where that is more than the widest track; a switch
                # node's no wider than that (its area couples)
                heat = ipc_width(self.current.get(net) or 0.0)
                cap = heat if net in self.switch else max(heat, width_cap(
                    self.o["max_width"], self.current.get(net), self.o["current_margin"], self.o["current_cap"]))
                seeds = unary_union([it.geom.buffer(it.r) if it.r else it.geom for it in own])
                corridor = seeds.buffer(cap / 2)
                if sp.outline is not None:
                    corridor = corridor.intersection(sp.outline.buffer(-(sp.edge_need(net, "track", layer) + VTOL)))
                if corridor.is_empty:
                    continue
                # polygon margin: chord sag of round shapes (pads are already polygons inscribed in their
                # arcs) and the 0.01 mm simplification below
                obs = [g.buffer(r + req + VTOL, quad_segs=8) for g, r, req, *_ in
                       self._constraints(net, layer, corridor, reach, (), pour=True)]
                # (a necked land comes back as (land, 0, neck_len, -w): grown copper stays neck_len
                # away and only the routed track, no wider than the neck, enters the land)
                fills = []
                for n2, byl in self.fills.items():
                    for g in byl.get(layer) or []:
                        if n2 == net:
                            fills.append(g)
                        elif not self.o["into_pours"] and g.intersects(corridor):
                            obs.append(g.buffer(sp._generic_need(net, "track", layer) + VTOL))
                free = corridor.difference(unary_union(obs)) if obs else corridor
                own_fill = unary_union(fills) if fills else None
                if own_fill is not None and not own_fill.is_empty:
                    free = free.difference(own_fill.buffer(-0.3))
                cand[net] = dict(seeds=seeds, free=free, cap=cap, fill=own_fill, claim=None)
            if not cand:
                continue
            claims = self._share_room(cand, layer)
            no_pour = self._pour_keepouts(layer) if (out or self.o["vector_out"]) == "zones" else None
            for net, c in cand.items():
                claim = claims.get(net)
                if claim is None or claim.is_empty:
                    continue
                if no_pour is not None and claim.intersects(no_pour):
                    # a zone may not lie in a rule area that forbids copper pours (the router's keep-outs hold
                    # only the areas that forbid tracks or vias): the piece is clipped to stay out of it. Only a
                    # piece that meets one is touched, so a board without such an area writes the same copper
                    claim = claim.difference(no_pour)
                    if claim.is_empty:
                        continue
                w = sp.clamp_width(net, layer, self.o["vector_strip"])
                seeds, own_fill = c["seeds"], c["fill"]
                for piece in getattr(claim, "geoms", [claim]):
                    if piece.is_empty or piece.geom_type != "Polygon" or not piece.intersects(seeds):
                        continue
                    gain = piece.difference(seeds)
                    if own_fill is not None and not own_fill.is_empty:
                        gain = gain.difference(own_fill)
                    if gain.area < self.o["vector_min_gain"]:
                        continue
                    piece = piece.simplify(0.01)
                    if dry:
                        pieces_out.setdefault((net, layer), []).append(piece)
                        continue
                    if (out or self.o["vector_out"]) == "zones":
                        gid = W.new_uuid()
                        self.zones.append((net, layer, piece, gid))
                        sp.add_track(net, layer, 0.0, *_any_segment(piece), owner=("pc-vector", gid))
                        n_strips += 1
                        area += gain.area
                        self.vector_share[net] = self.vector_share.get(net, 0.0) + gain.area
                        continue
                    segs = strips(piece, w)
                    if not segs:
                        continue
                    caps = [LineString([a, b]).buffer(w / 2, quad_segs=4) for a, b in segs]
                    U = unary_union(caps + [seeds.intersection(piece.buffer(0.01))])
                    keep_comp = [k for k in getattr(U, "geoms", [U]) if k.intersects(seeds)]
                    if not keep_comp:
                        continue
                    K = unary_union(keep_comp)
                    gid = W.new_uuid()
                    kept = [(a, b, w, W.new_uuid()) for (a, b), cp in zip(segs, caps) if cp.intersects(K)]
                    if not kept:
                        continue
                    for a, b, ww, u in kept:
                        sp.add_track(net, layer, ww, a, b, owner=("pc-vector", gid))
                    self.vector.append((net, layer, kept, gid))
                    n_strips += len(kept)
                    area += gain.area
                    self.vector_share.setdefault(net, 0.0)
                    self.vector_share[net] += gain.area
        if dry:
            return pieces_out
        self.stats["vector_pieces"] = len(self.vector)
        self.stats["vector_strips"] = n_strips
        self.stats["vector_mm2"] = round(area, 1)
        self.stats["vector_mm2_by_net"] = {k: round(v, 1) for k, v in sorted(self.vector_share.items())}
        return len(self.vector)

    def _gap(self, a, b, layer):
        c = self.sp._pair(a, b, layer)
        return (c.track_track if c is not None else self.sp.max_need) + VTOL

    def _share_room(self, cand, layer, steps=30):
        """{net: claimed region}: every net grows from its copper inside its own free region, at a
        speed proportional to its current (equal without currents; weights floored at 1/10 of the
        largest), never within the pair clearance of another net's claim; after `steps` rounds each
        net takes what is left of its corridor."""
        nets = list(cand)
        cur = {n: abs(self.current.get(n) or 0.0) for n in nets}
        top = max(cur.values()) if cur else 0.0
        wt = {n: (max(cur[n] / top, 0.1) if top > 0 and cur[n] > 0 else (1.0 if top <= 0 else 0.1)) for n in nets}
        order = sorted(nets, key=lambda n: -wt[n])
        claim = {n: None for n in nets}

        def others(n):
            gs = [claim[m].buffer(self._gap(n, m, layer), quad_segs=4) for m in nets
                  if m != n and claim[m] is not None and not claim[m].is_empty]
            return unary_union(gs) if gs else None

        def grow(n, radius):
            c = cand[n]
            g = c["seeds"].buffer(radius, quad_segs=4).intersection(c["free"])
            o = others(n)
            if o is not None:
                g = g.difference(o)
            claim[n] = g

        if len(nets) > 1 and self.o["share"]:
            R = max(cand[n]["cap"] / 2 for n in nets)
            for s in range(1, steps + 1):
                t = R * s / steps
                for n in order:
                    grow(n, min(cand[n]["cap"] / 2, t * wt[n]))
        for n in order:
            grow(n, cand[n]["cap"] / 2)
        return claim

    # ---------------------------------------------------------------- 2. ground vias at pads
    def _ground_fill(self, net, layer, r):
        c = getattr(self, "_gf", {})
        self._gf = c
        return ground_fill(self.fills, c, net, layer, r)

    def _barrels_near(self, net, geom, reach):
        return barrels_near(self.sp, net, geom, reach)

    def _target_pads(self):
        return ground_via_pads(self.sp, self.brief, self.ground)

    def ground_vias(self):
        from .stage_fill import HeldFill
        held = HeldFill(self.sp, self.fills, include_ground=True)
        cache = getattr(self, "_gf", {})
        self._gf = cache
        n = 0
        for pad, (x, y), D, d, track in lay_ground_vias(self.sp, self._target_pads(), self.fills, self.necks, self.o,
                                                        cache=cache, held=held):
            self.vias.append((pad.net, x, y, D, d, W.new_uuid(), "pad"))
            if track is not None:
                layer, wt, a, b = track
                self.tracks.append((pad.net, layer, wt, a, b, W.new_uuid(), self.vias[-1][5]))
            n += 1
        self.stats["ground_vias"] = n
        if held.pieces:
            self.stats["stage_fill_pad_sites_skipped"] = held.rejected
        return n

    # ---------------------------------------------------------------- 3. stitch weak pour pieces
    def stitch(self):
        from .stage_fill import HeldFill
        held = HeldFill(self.sp, self.fills, include_ground=True)
        sp = self.sp
        added = 0
        nk = [it.geom for it in sp.pads if id(it) in self.necks]
        necked = unary_union(nk) if nk else None
        for net in sorted(self.ground):
            byl = self.fills.get(net) or {}
            unions = {l: unary_union(v) for l, v in byl.items() if v}
            D, d = sp.via_size(net)
            for l, u in unions.items():
                pieces = [g for g in getattr(u, "geoms", [u]) if g.area >= self.o["stitch_min_area"]]
                if len(pieces) < 2:
                    continue
                big = max(pieces, key=lambda g: g.area)
                others = [self._ground_fill(net, k, D / 2) for k in unions if k != l]
                others = [o for o in others if not o.is_empty]
                if not others:
                    continue
                for g in pieces:
                    if g is big:
                        continue
                    pads = [it for it in sp.pads if it.net == net and l in it.layers and it.geom.intersects(g)]
                    if not pads:
                        continue
                    bar = sum(1 for it in sp.pads if it.net == net and it.hole is not None and it.geom.intersects(g))
                    bar += sum(1 for it in sp.routed + sp.existing if it.kind == "via" and it.net == net and g.contains(it.geom))
                    if bar >= self.o["stitch_want"]:
                        continue
                    inner = g.buffer(-(D / 2 + 0.1))
                    if inner.is_empty:
                        continue
                    # candidates near the piece's pads (within 3 mm), nearest first
                    near = unary_union([p.geom for p in pads]).buffer(3.0).intersection(inner)
                    if near.is_empty:
                        continue
                    x0, y0, x1, y1 = near.bounds
                    step = max(0.25, D / 2)
                    gx, gy = np.meshgrid(np.arange(x0, x1 + 1e-9, step), np.arange(y0, y1 + 1e-9, step))
                    gx, gy = gx.ravel(), gy.ravel()
                    shapely.prepare(near)
                    ok = shapely.contains_xy(near, gx, gy)
                    for o in others:
                        shapely.prepare(o)
                    ok &= np.any([shapely.contains_xy(o, gx, gy) for o in others], axis=0)
                    gx, gy = gx[ok], gy[ok]
                    if not len(gx):
                        continue
                    padu = unary_union([p.geom for p in pads])
                    dist = shapely.distance(padu, shapely.points(np.c_[gx, gy]))
                    order = np.argsort(dist, kind="stable")
                    cands = [(float(gx[i]), float(gy[i])) for i in order]
                    placed = []
                    for x, y in cands:
                        if bar + len(placed) >= self.o["stitch_want"]:
                            break
                        if any(math.dist((x, y), q) < self.o["stitch_pitch"] for q in placed):
                            continue
                        if necked is not None and necked.distance(Point(x, y)) < self.o["neck_len"] + D / 2:
                            continue        # vias keep off small lands (thermal balance)
                        if sp.via_violations(net, x, y, first=True):
                            continue
                        if held.blocks(net, x, y, D):
                            continue
                        sp.add_via(net, x, y, owner=("pc-stitch", l))
                        self.vias.append((net, x, y, D, d, W.new_uuid(), "stitch"))
                        placed.append((x, y))
                    added += len(placed)
        self.stats["stitch_vias"] = added
        if held.pieces:
            self.stats["stage_fill_stitch_sites_skipped"] = held.rejected
        return added

    # ---------------------------------------------------------------- writing
    def write(self, dst, skip=frozenset(), kinds=("widen", "vector", "pad", "stitch")):
        """dst = the input with the planned copper; `skip`: uuids (original track or added item)
        left out; `kinds`: the stages written. Returns {uuid of a written item: its group}."""
        text = self.path.read_text(encoding="utf-8")
        groups = {}
        skipped = set(skip) | {self.replacements[u] for u in skip if u in self.replacements}
        skipped.update(v[6] for v in self.array_vias if v[5] in skip)
        widen = {u: p for u, p in self.edits.items() if "widen" in kinds and self.replacements.get(u, u) not in skipped}
        for u, parent in self.replacements.items():
            if parent in widen:
                widen.setdefault(u, [])  # remove the old barrels only with their entire replacement
        out, pos = [], 0
        tracks = {}
        for head, a, b in W._blocks(text, ("segment", "arc", "via")):
            blk = text[a:b]
            u = W._uuid_of(blk)
            if u not in widen:
                continue
            m_net = re.search(r'\(net\s+("(?:[^"\\]|\\.)*"|\S+?)\)', blk)
            m_layer = re.search(r'\(layer\s+"?([^"\s)]+)"?\)', blk)          # KiCad 5 writes it unquoted
            locked = "(locked yes)" in blk
            net = self._net_name(m_net.group(1)) if m_net else None
            out.append(text[pos:a])
            pos = W._eat_newline(text, b)
            for piece in widen[u]:
                pa, pb, w, nu = piece[:4]
                groups[nu] = self.replacements.get(u, u)
                if len(piece) > 4 and piece[4] is not None:
                    out.append(A.arc_sexpr(net, m_layer.group(1), w, pa, piece[4], pb, uid=nu, locked=locked))
                else:
                    out.append(W.track_sexpr(net, m_layer.group(1), w, pa, pb, uid=nu, locked=locked))
            tracks[u] = True
        out.append(text[pos:])
        text = "".join(out)
        chunks = []
        for net, x, y, size, drill, uid, owner in self.array_vias:
            if "widen" in kinds and owner not in skipped:
                groups[uid] = owner
                chunks.append(W.via_sexpr(net, x, y, size, drill, uid=uid, locked=False))
        if "vector" in kinds:
            for net, layer, kept, gid in self.vector:
                for a, b, w, u in kept:
                    if u in skip:
                        continue
                    groups[u] = u           # one strip per group: a violation reverts only its strip
                    chunks.append(W.track_sexpr(net, layer, w, a, b, uid=u, locked=False))
        if "vector" in kinds and self.zones:
            prio = {}
            for z in self.board_zone_priorities():
                prio[z[0]] = max(prio.get(z[0], 0), z[1])
            for net, layer, poly, u in self.zones:
                if u in skip:
                    continue
                groups[u] = u
                chunks.append(zone_sexpr(net, layer, poly, u, priority=prio.get(layer, 0) + 1,
                                         solid=self.process != "hand",
                                         min_thickness=max(0.1, self.sp.width_limits(net, layer)[0])))
        vias = [v for v in self.vias if v[6] in kinds and v[5] not in skip]
        keep = {v[5] for v in vias}
        for v in vias:
            groups[v[5]] = v[5]
            chunks.append(W.via_sexpr(v[0], v[1], v[2], v[3], v[4], uid=v[5], locked=False))
        for net, layer, w, a, b, u, owner in self.tracks:
            if owner in keep:
                groups[u] = owner
                chunks.append(W.track_sexpr(net, layer, w, a, b, uid=u, locked=False))
        Path(dst).write_text(W._insert(text, chunks), encoding="utf-8")
        for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
            s, t = self.path.with_suffix(ext), Path(dst).with_suffix(ext)
            if s.exists() and s.resolve() != t.resolve():
                shutil.copy2(s, t)
        return groups

    def group_geoms(self):
        """{group: shapely geometry} of every planned change (a widened track's pieces, a via
        with its pad-to-via track)."""
        out = {}
        for u, pieces in self.edits.items():
            gs = []
            for pc in pieces:
                a, b, w = pc[:3]
                if len(pc) > 4 and pc[4] is not None:
                    gs.append(LineString(A.arc_coords(*A.sme_to_csa(a, pc[4], b))).buffer(w / 2))
                else:
                    gs.append(LineString([a, b]).buffer(w / 2))
            key = self.replacements.get(u, u)
            if key in out:
                gs.append(out[key])
            out[key] = unary_union(gs)
        for net, x, y, size, drill, uid, owner in self.array_vias:
            disk = Point(x, y).buffer(size / 2)
            out[owner] = out[owner].union(disk) if owner in out else disk
        for net, layer, kept, gid in self.vector:
            for a, b, w, u in kept:
                out[u] = LineString([a, b]).buffer(w / 2, quad_segs=4)
        for net, layer, poly, u in self.zones:
            out[u] = poly
        for v in self.vias:
            out[v[5]] = Point(v[1], v[2]).buffer(v[3] / 2)
        for net, layer, w, a, b, u, owner in self.tracks:
            if owner in out:
                out[owner] = out[owner].union(LineString([a, b]).buffer(w / 2))
        return out

    def _necks(self):
        """{id(pad Item): neck width} for the lands of two-terminal SMD parts (land_necks). Lands that get
        no neck because their series current needs more than the land go to self.unnecked (hazards)."""
        lands = {fp: [(id(p), p.smd, p.net, _short_side(p.geom)) for p in pads if p.kind == "pad"]
                 for fp, pads in self.sp.pads_by_fp.items()}
        self.caps = {}
        tht_cur = self._tht_pads(lands)
        necks, series = land_necks(lands, self.power, self.ground, self.current, self.process, self.o["current_margin"],
                                   tht_current=tht_cur)
        if self.o.get("land_cap", True):
            # every other SMD land (IC pins, parts with alternate pads) gets no grown copper wider than
            # itself within neck_len: a 2.5 mm ground track into a 0.6 mm SOIC pin is a bridge and
            # wicking risk (route-finish-ab stage 1: 16 mm^2 on one pin); the land's own copper and
            # the router's track are untouched
            for fp, pads in self.sp.pads_by_fp.items():
                for p in pads:
                    if p.kind == "pad" and p.smd and id(p) not in necks and id(p) not in series:
                        self.caps[id(p)] = _short_side(p.geom)
        self.unnecked = []
        for fp, pads in self.sp.pads_by_fp.items():
            for p in pads:
                if p.kind == "pad" and id(p) in series and id(p) not in necks:
                    self.unnecked.append((fp, p, series[id(p)]))
        # plated THT pads: their necks go to tht_necks (ground vias and stitching only see SMD necks); the
        # barrel copy of a pad on a layer where it has no ring (critical_space) gets its pad's neck
        self.tht_necks, self.tht_amps = {}, {}
        self._tht_geom = {}
        for fp, pads in self.sp.pads_by_fp.items():
            for p in pads:
                if id(p) in tht_cur:
                    self.tht_amps[id(p)] = tht_cur[id(p)]
                    if id(p) in necks:
                        self.tht_necks[id(p)] = max(necks.pop(id(p)), getattr(self, "tht_floor", {}).get(id(p), 0.0))
                        self._tht_geom[id(p.geom)] = p
        for fp, hbs in getattr(self.sp, "barrels_by_fp", {}).items():
            for hb in hbs:
                main = next((p for p in self.sp.pads_by_fp.get(fp, ()) if p.idx == hb.idx and p is not hb), None)
                if main is not None and id(main) in self.tht_necks:
                    self.tht_necks[id(hb)] = self.tht_necks[id(main)]
                    self._tht_geom[id(hb.geom)] = main
        return necks

    def tht_stats(self):
        """THT pads necked (planned), pads where the neck bound grown copper, pads left alone by reason."""
        return dict(necked_pads=len({id(p) for p in self._tht_geom.values()}), bound_pads=len(self.tht_necked),
                    unnecked_for_current=sum(1 for _f, p, _a in getattr(self, "unnecked", []) if not p.smd),
                    skipped=dict(self.tht_skipped), dc_plan_pads=self.tht_plan)

    def _tht_pads(self, lands):
        """{id(pad Item): A} for the plated through-hole pads of power and ground nets the THT neck
        applies to, and self.tht_skipped counts the others by reason. Left alone, each for its reason:
        - "off": the tht_neck setting is off (board-wide);
        - "tht_wide": the pad or its part is in the tht_wide setting (the commanding LLM knows it is a
          heat path or selectively soldered);
        - "unsoldered": mounting holes, heat sinks, mechanical parts and fiducials (haslam.circuit.brief's
          part kinds), board-only footprints: no joint whose heat the copper could drain;
        - "hot": parts the operating facts give at least heat_min_W (P_sustained_W), a heat sink on the
          part, or a thermal resistance (theta_jb / jc / ja): copper spreading their heat is wanted (thermal_vias' and pcb-cooling's rule: no relief
          on heat-carrying pins);
        - "zone": pads joined to a fill of their own net: the zone's own pad connection (thermal relief
          or solid, the zone's setting) already sets the joint's drain, and the plane dominates any track.
        A pad's current: the largest current in a track entering it (branch_currents) under the physics
        evaluator's DC plan (_tht_flows): a feed pin carries its rail's loads, a pad in a chain what lies
        beyond it. Without a plan: a connector's pins keep their copper ("no_current", tht_pad_kept_wide,
        unless named in tht_narrow); other parts' pads take their part's own current (pad_currents)."""
        from . import constraints as CN
        from haslam.place import heat
        on = str(CN.setting_env("tht_neck", self.path, self.o)).strip().lower() not in ("0", "0.0", "off", "no", "false")
        wide = tht_wide_set(CN.setting_env("tht_wide", self.path, self.o))
        nets = self.power | self.ground
        cand = []
        for fp, pads in self.sp.pads_by_fp.items():
            for p in pads:
                if p.kind != "pad" or p.smd or p.hole is None or p.net not in nets:
                    continue
                pd = (self.sp.info.get("pads") or [])[p.idx] if p.idx is not None else {}
                if pd.get("attr") != "pth":
                    continue
                cand.append((fp, p))
        skipped = {}
        if not cand:
            self.tht_skipped = skipped
            return {}
        if not on:
            self.tht_skipped = {"off": len(cand)}
            return {}
        kinds = {u: (d or {}).get("kind") for u, d in ((self.brief or {}).get("parts") or {}).items()}
        attrs = {f.uuid: set(f.attrs or ()) for f in self.board.footprints}
        op = self.op or {}
        w_min = float(CN.setting("heat_min_W", self.path, self.o))
        # hot: dissipating heat_min_W or more, a heat sink on the part, or a thermal path the facts give (theta_jb /
        # theta_jc / theta_ja: the compiler gives them for parts whose heat matters, e.g. an LM7805's TO-220 pins)
        hot = ({r for r, w in heat.watts(op).items() if w >= w_min} | {h.get("part") for h in heat.sinks(op) if h.get("part")}
               | {r for r, f in (op.get("parts") or {}).items() if isinstance(f, dict)
                  and any(f.get(k) is not None for k in ("theta_jb_C_W", "theta_jc_C_W", "theta_ja_C_W"))})
        keep = []
        for fp, p in cand:
            ref, num = p.owner if isinstance(p.owner, tuple) else (None, None)
            why = tht_exempt(ref, num, kinds.get(fp), attrs.get(fp, ()), hot, self._zone_joined(p), wide)
            if why:
                skipped[why] = skipped.get(why, 0) + 1
                continue
            keep.append((fp, p, ref, num))
        narrow = tht_wide_set(CN.setting_env("tht_narrow", self.path, self.o))
        flows = self._tht_flows({p.net for _f, p, _r, _n in keep}) if keep else None
        own = {}
        if flows is None and keep:
            all_pads = [(p.owner[0] if isinstance(p.owner, tuple) else None, p.net)
                        for pads in self.sp.pads_by_fp.values() for p in pads if p.kind == "pad"]
            own = pad_currents(op, all_pads, self.power, self.ground) if op else {}
        heat_near = self._heat_paths(hot, op, w_min) if keep else set()
        out = {}
        floor = self._loss_floor(keep, flows) if flows is not None else {}
        self.tht_floor = {}
        for fp, p, ref, num in keep:
            if id(p) in heat_near and not (ref in narrow or f"{ref}.{num}" in narrow):
                # within a hot part's spreading radius: its copper carries that part's heat (any net); the
                # pad keeps it and the commanding LLM decides (tht_pad_kept_wide, HASLAM_THT_NARROW)
                skipped["heat_path"] = skipped.get("heat_path", 0) + 1
                self.tht_unknown.append(p)
                self.tht_unknown_heat[id(p)] = heat_near[id(p)]
                continue
            if flows is not None:
                fl = floor.get(id(p), 0.0)
                if fl >= THT_RELIEF_FRAC * _short_side(p.geom) and not (ref in narrow or f"{ref}.{num}" in narrow):
                    # a neck narrow enough to act as a relief would cost more copper loss than the budget: the
                    # pad keeps its copper and the commanding LLM decides (tht_pad_kept_wide, HASLAM_THT_NARROW)
                    skipped["loss"] = skipped.get("loss", 0) + 1
                    self.tht_unknown.append(p)
                    self.tht_unknown_why[id(p)] = (flows.get(f"{ref}.{num}", 0.0), fl)
                    continue
                if fl and not (ref in narrow or f"{ref}.{num}" in narrow):
                    self.tht_floor[id(p)] = fl
                out[id(p)] = flows.get(f"{ref}.{num}", 0.0)
                continue
            if kinds.get(fp) == "connector" and not (ref in narrow or f"{ref}.{num}" in narrow):
                # no DC plan: a connector pin on a rail may feed the board with any current; it keeps its copper
                # and the commanding LLM decides (tht_pad_kept_wide, HASLAM_THT_NARROW)
                skipped["no_current"] = skipped.get("no_current", 0) + 1
                self.tht_unknown.append(p)
                continue
            out[id(p)] = own.get((ref, p.net), 0.0)
        self.tht_skipped = skipped
        return out

    def _tht_flows(self, nets):
        """{pad token: A} through the tracks into the pads of `nets` (branch_currents) under the physics
        evaluator's DC plan (haslam.excite.dc.planned_injections) of this board and its operating facts; None
        when there is no plan (no rail with a source and a load), so callers do not read 0 A into it."""
        from haslam.board.kicad_file import load
        from haslam.excite import dc as DC
        from shapely.strtree import STRtree
        self.tht_heat = {}
        try:
            inj = DC.planned_injections(load(self.path), self.op, heat=self.tht_heat)
        except Exception as e:      # noqa: BLE001 - no plan: the caller's fallback, never a failed pass
            self.log(f"[power-copper] THT neck: no DC plan ({type(e).__name__}: {e})")
            return None
        if not inj:
            return None
        pads = {}
        for fps in self.sp.pads_by_fp.values():
            for p in fps:
                if p.kind == "pad" and p.net in nets and isinstance(p.owner, tuple):
                    pads.setdefault(p.net, []).append((f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers))
        out = {}
        self.tht_flow_stats = {}
        for net in nets:
            st = self.tht_flow_stats.setdefault(net, {})
            out.update(branch_currents(net, self.board.tracks, getattr(self.board, "vias", []) or [], pads.get(net, []),
                                       self.fills.get(net) or {}, inj, stats=st))
        self.tht_plan = len(inj)
        # a pad within reach of a loaded track's grown copper (max_width / 2 + neck_len) is part of that path once
        # the copper grows (wide rails merge into neighbouring pads of their net): it counts that current too
        reach = self.o["max_width"] / 2 + self.o["neck_len"]
        for net, plist in pads.items():
            tr = (self.tht_flow_stats.get(net) or {}).get("track_i") or []
            if not tr:
                continue
            tree = STRtree([ln for ln, _i in tr])
            for tok, g, _l in plist:
                for j in tree.query(g.buffer(reach)):
                    ln, i = tr[j]
                    if i > out.get(tok, 0.0) and ln.distance(g) <= reach:
                        out[tok] = i
        return out

    def _heat_paths(self, hot, op, w_min):
        """{id(pad): (ref, W, radius)} for the THT pads within a hot part's heat-spreading radius. A part is hot
        as in _tht_pads (the "hot" exemption covers its own pads) or by the DC plan's linear-regulator drop of
        at least heat_min_W. Radius: where the part's dissipation P holds an infinite board fin (kernels.fin_point:
        the board's copper layers at tht_heat_fill, k_Cu 390, FR-4 0.8, h 10 W/m^2K a face) tht_heat_dK above
        ambient; a hot part without a known P (theta or a heat sink only) has no heat path beyond its own pads.
        Copper there carries that part's heat (pcb-cooling: the pour within ~1.5-2 lambda is what cools it)."""
        from haslam.physics import kernels as KN
        from scipy.special import k0
        watts = {}
        for r, f in (op.get("parts") or {}).items():
            w = typical((f or {}).get("P_sustained_W")) if isinstance(f, dict) else None
            if isinstance(w, (int, float)) and w > 0:
                watts[r] = float(w)
        for r, w in (getattr(self, "tht_heat", {}) or {}).items():
            watts[r] = max(watts.get(r, 0.0), w)
        refs = set(hot) | {r for r, w in watts.items() if w >= w_min}
        if not refs:
            return {}
        n = len(self.sp.cu)
        gs, lam = KN.fin_params([MAT.CU_1OZ_MM] * n, [self.o["tht_heat_fill"]] * n, self.sp.thickness)
        dk = float(self.o["tht_heat_dK"])
        radius = {}
        for r in refs:
            P = watts.get(r)
            if not P:
                continue          # no dissipation known (theta or a heat sink only): its own pads only ("hot")
            # P K0(x) / (2 pi gs) = dK, K0 decreasing: bisect x = r / lambda
            lo, hi = 1e-4, 20.0
            if P * k0(lo) / (2 * math.pi * gs) < dk:
                continue
            for _ in range(60):
                mid = 0.5 * (lo + hi)
                lo, hi = (mid, hi) if P * k0(mid) / (2 * math.pi * gs) > dk else (lo, mid)
            radius[r] = lo * lam
        pads_of = {}
        for fps in self.sp.pads_by_fp.values():
            for p in fps:
                if p.kind == "pad" and isinstance(p.owner, tuple) and p.owner[0] in radius:
                    pads_of.setdefault(p.owner[0], []).append(p.geom)
        src = {r: unary_union(g) for r, g in pads_of.items()}
        out = {}
        for fps in self.sp.pads_by_fp.values():
            for p in fps:
                if p.kind != "pad" or p.smd or p.hole is None:
                    continue
                for r, g in src.items():
                    if (not isinstance(p.owner, tuple) or p.owner[0] != r) and g.distance(p.geom) <= radius[r]:
                        out[id(p)] = (r, round(watts.get(r, 0.0), 3), round(radius[r], 1))
                        break
        return out

    def _routed_w(self, p):
        """Widest routed track of p's net that ends in or runs through pad Item p (0 without one)."""
        w = 0.0
        for t in self.board.tracks:
            if t.net == p.net and t.layer in p.layers and t.mid is None \
                    and LineString([t.start, t.end]).distance(p.geom) < 1e-3:
                w = max(w, t.width)
        return w

    def _loss_floor(self, keep, flows):
        """{id(pad): width} the neck may not go below so that the necks of a net together add at most
        tht_loss_frac of the net's routed copper loss under the DC plan. A neck of width w where grown copper
        would be w_f wide adds I^2 R_sq L (1/w - 1/w_f) per track entering the pad, L = neck_len + w_f / 2 (the
        neck and the taper the round-capped wider copper needs to keep its edge neck_len off the pad). Within a
        net the pads neck cheapest first while the budget lasts; the rest get an infinite floor (kept wide)."""
        frac = float(self.o["tht_loss_frac"])
        wf = self.o["max_width"]
        L = self.o["neck_len"] + wf / 2
        stats = getattr(self, "tht_flow_stats", {}) or {}
        # each pad's cost to neck: I^2 n L (1/w - 1/w_f), w its neck (the routed track or the current's width);
        # within a net the cheapest pads neck first until the budget is spent (the most necks for the loss),
        # so idle pins neck and the busiest keep their copper
        cost = {}
        for _f, p, ref, num in keep:
            tok = f"{ref}.{num}"
            i = flows.get(tok, 0.0)
            if i <= 0:
                continue
            n = max(1, ((stats.get(p.net) or {}).get("entries") or {}).get(tok, 1))
            w = max(self._routed_w(p), current_need(i, self.o["current_margin"]), 1e-3)
            cost.setdefault(p.net, []).append((i * i * n * L * max(0.0, 1.0 / w - 1.0 / wf), id(p)))
        out = {}
        for net, cs in cost.items():
            budget = frac * (stats.get(net) or {}).get("loss_sq", 0.0)
            spent = 0.0
            for c, k in sorted(cs):
                if spent + c <= budget:
                    spent += c
                else:
                    out[k] = math.inf
        return out

    def _zone_joined(self, p):
        """Whether pad Item p touches a fill of its own net on one of its layers."""
        byl = self.fills.get(p.net) or {}
        return any(g.intersects(p.geom) for l in p.layers for g in byl.get(l) or [])

    def tht_hazards(self):
        """tht_pad_necked (info): per part, the THT pads whose neck kept planned copper narrower than
        it would have been, with the setting that keeps them wide; at most MAX_PER_CODE entries (the
        parts with the most width taken first, the rest in one entry). tht_pad_heatsunk (warn): a THT
        pad whose current needs more than a relief's webs, entered by grown copper wider than them."""
        from haslam import hazards as H
        out = []
        by_ref = {}
        for rec in self.tht_necked.values():
            p = rec["pad"]
            ref, num = p.owner if isinstance(p.owner, tuple) else (None, None)
            amps = self.tht_amps.get(id(p), 0.0)
            by_ref.setdefault(ref or "?", []).append(dict(
                pad=f"{ref}.{num}", net=p.net, would_w_mm=round(rec["would"], 3), got_w_mm=round(rec["got"], 3),
                current_a=round(amps, 4), need_w_mm=round(current_need(amps, self.o["current_margin"]), 3),
                land_w_mm=round(_short_side(p.geom), 3)))
        order = sorted(by_ref.items(), key=lambda kv: -sum(x["would_w_mm"] - x["got_w_mm"] for x in kv[1]))
        nl = self.o["neck_len"]
        limit = H.MAX_PER_CODE
        head = order if len(order) <= limit else order[:limit - 1]
        for ref, pads in head:
            pads.sort(key=lambda x: x["pad"])
            nets = sorted({x["net"] for x in pads})
            w0, w1 = max(x["would_w_mm"] for x in pads), max(x["got_w_mm"] for x in pads)
            one = pads[0]["pad"] if len(pads) == 1 else None
            out.append(H.make(
                "tht_pad_necked", "info", "assembly",
                f"{ref}: power copper kept {len(pads)} through-hole pad(s) on {', '.join(nets)} at {w1:.2f} mm within "
                f"{nl} mm instead of {w0:.2f} mm, so wave, selective or iron soldering is not starved of heat.",
                objects=[ref] + [x["pad"] for x in pads], fix=_tht_fix(ref, one),
                evidence=dict(pads=pads[:12], n_pads=len(pads), neck_len_mm=nl,
                              source="thermal relief: IPC-2222 9.1.2 (webs 60% of the land); power_copper.neck_rule tht")))
        rest = order[len(head):]
        if rest:
            refs = [r for r, _ in rest]
            out.append(H.make(
                "tht_pad_necked", "info", "assembly",
                f"Power copper also necked the through-hole pads of {len(refs)} more parts "
                f"({sum(len(p) for _, p in rest)} pads), same rule.",
                objects=refs, fix=_tht_fix(None, None),
                evidence=dict(parts=len(refs), pads=sum(len(p) for _, p in rest))))
        # no DC plan: connector pins on rails keep their copper; the LLM may neck them
        unk = {}
        for p in self.tht_unknown:
            ref, num = p.owner if isinstance(p.owner, tuple) else ("?", "?")
            unk.setdefault(ref, []).append((f"{ref}.{num}", p.net))
        refs = sorted(unk)
        for i, ref in enumerate(refs):
            if i == H.MAX_PER_CODE - 1 and len(refs) > H.MAX_PER_CODE:
                rest = refs[i:]
                out.append(H.make("tht_pad_kept_wide", "info", "assembly",
                                  f"{len(rest)} more connectors' power pins keep wide copper for want of a DC plan.",
                                  objects=rest, fix=_tht_narrow_fix(None)))
                break
            pads = unk[ref]
            why = [self.tht_unknown_why.get(id(p)) for p in self.tht_unknown
                   if isinstance(p.owner, tuple) and p.owner[0] == ref]
            loss = any(w is not None for w in why)
            hp = [self.tht_unknown_heat.get(id(p)) for p in self.tht_unknown
                  if isinstance(p.owner, tuple) and p.owner[0] == ref and id(p) in self.tht_unknown_heat]
            out.append(H.make(
                "tht_pad_kept_wide", "info", "assembly",
                f"{ref}: {len(pads)} through-hole power pin(s) on {', '.join(sorted({n for _, n in pads}))} keep wide "
                + (f"copper: they are on {hp[0][0]}'s heat path ({hp[0][1]} W, within {hp[0][2]} mm)." if hp else
                   "copper: a neck narrow enough to relieve the joint would add more copper loss than the budget."
                   if loss else "copper: no DC plan says what current they carry, and a neck could starve a feed."),
                objects=[ref] + [x for x, _ in pads], fix=_tht_narrow_fix(ref),
                evidence=dict(pads=[dict(pad=x, net=n) for x, n in pads][:12], n_pads=len(pads),
                              current_a=[round(w[0], 3) for w in why if w][:12] or None,
                              loss_width_mm=[round(w[1], 3) for w in why if w][:12] or None,
                              heat_path=[dict(part=h[0], W=h[1], radius_mm=h[2]) for h in hp][:4] or None,
                              reason=("on a hot part's heat path (tht_heat_dK)" if hp else
                                      "neck over tht_loss_frac of the net's copper loss (DC plan)" if loss else
                                      "no rail with a source and a load in the operating facts (haslam.excite.dc plan)"))))
        # current needs more than a relief: the copper stays wide, and the joint pays for it
        net_of = {t.uuid: t.net for t in self.board.tracks}
        for fp, p, amps in getattr(self, "unnecked", []):
            if p.smd:
                continue
            land_w = _short_side(p.geom)
            relief = THT_RELIEF_FRAC * land_w
            widest = 0.0
            for u, pieces in self.edits.items():
                if net_of.get(u) != p.net:
                    continue
                for pc_ in pieces:
                    a, b, w = pc_[:3]
                    if w > relief + 1e-9 and LineString([a, b]).buffer(w / 2).distance(p.geom) < self.o["neck_len"]:
                        widest = max(widest, w)
            # vector copper written as zones (rails above zone_above_a) joins the pad solid unless hand soldered
            zoned = [z for z in self.zones if z[0] == p.net and z[1] in p.layers and z[2].distance(p.geom) < 1e-6]
            if zoned and not self.hand_solder:
                widest = max(widest, max(_short_side(z[2]) for z in zoned))
            if widest:
                ref, num = p.owner if isinstance(p.owner, tuple) else (None, None)
                need = current_need(amps, self.o["current_margin"])
                out.append(H.make(
                    "tht_pad_heatsunk", "warn", "assembly",
                    f"{ref}.{num} ({p.net}): its {amps:.2f} A needs {need:.2f} mm of copper, more than a thermal "
                    f"relief's {relief:.2f} mm; the {widest:.2f} mm copper stays and drains soldering heat.",
                    objects=[f"{ref}.{num}", ref, p.net],
                    evidence=dict(track_w_mm=round(widest, 3), need_w_mm=round(need, 3), relief_w_mm=round(relief, 3),
                                  land_w_mm=round(land_w, 3), current_a=round(amps, 4),
                                  source="IPC-2221 width at current_margin x the pad's current; relief webs IPC-2222 9.1.2"),
                    fix="Preheat or a selective/iron profile for this joint, a larger pad or more pins in parallel; or "
                        "accept it if the joint is checked after soldering."))
        return out

    def land_hazards(self):
        """land_enlarged_by_track for each unnecked two-terminal land a widened track enters wider than it."""
        from . import pad_entry as PE
        out = []
        for fp, p, amps in getattr(self, "unnecked", []):
            if not p.smd:
                continue          # a THT pad: tht_hazards (tht_pad_heatsunk)
            land_w = _short_side(p.geom)
            widest = 0.0
            for pieces in self.edits.values():
                for pc_ in pieces:
                    a, b, w = pc_[:3]
                    if w > land_w + 1e-9 and LineString([a, b]).buffer(w / 2).intersects(p.geom):
                        widest = max(widest, w)
            if widest:
                ref, num = p.owner if isinstance(p.owner, tuple) else (None, None)
                out.append(PE.land_hazard(ref, num, p.net, widest, land_w,
                                          current_need(amps, self.o["current_margin"]), amps))
        return out

    # ---------------------------------------------------------------- selective necks
    def _neck_parts(self):
        """[(fp, (pad, pad))]: the two-terminal SMD parts with a neck on a land (the parts select_necks decides)."""
        out = []
        for fp, pads in self.sp.pads_by_fp.items():
            cu = [p for p in pads if p.kind == "pad"]
            if len(cu) == 2 and all(p.smd for p in cu) and any(id(p) in self.necks for p in cu):
                out.append((fp, (cu[0], cu[1])))
        return out

    def predict_attachment(self, p, pieces):
        """The attachment record (haslam.route.tombstone) of SMD land `p` once the planned `pieces`
        ({(net, layer): [polygon]}, grow_vector dry) are written: a piece of its net over the pad centre is a solid
        pour (power copper's zones connect solid; thermal reliefs when hand soldered); else an existing fill of its
        net over the centre is solid, one that only touches the pad a thermal relief; and the routed tracks of its
        net ending in the pad. Strips (vector_out strips) over the pad count as a solid pour: heavy copper either
        way."""
        layer = next((l for l in self.sp.cu if l in p.layers), None)
        pt = Point(p.pos) if p.pos else p.geom.centroid
        rec = TS.attachment()
        for poly in pieces.get((p.net, layer), ()):
            if poly.covers(pt):
                hand = self.process == "hand" and (self.o["vector_out"] == "zones")
                rec.update(zone="thermal" if hand else "solid", zone_name=f"haslam-pc:{p.net}",
                           spokes_w_mm=PC_SPOKES_MM if hand else 0.0)
                break
        if rec["zone"] != "solid":
            for g in (self.fills.get(p.net) or {}).get(layer) or []:
                if g.covers(pt):
                    rec.update(zone="solid", zone_name="board zone", spokes_w_mm=0.0)
                    break
                if rec["zone"] is None and g.distance(p.geom) < 1e-3:
                    rec.update(zone="thermal", zone_name="board zone", spokes_w_mm=BOARD_SPOKES_MM)
        hit = p.geom.buffer(1e-3)
        for it in self.sp.items.get(layer, ()):
            if it.kind != "track" or it.net != p.net or (isinstance(it.owner, tuple) and str(it.owner[0]).startswith("pc-")):
                continue
            c = list(it.geom.coords)
            if hit.contains(Point(c[0])) or hit.contains(Point(c[-1])):
                rec["tracks"] += 1
                rec["track_w_mm"] = round(rec["track_w_mm"] + 2 * it.r, 4)
        return rec

    def select_necks(self, rounds=3):
        """neck="selective": keep the necks (neck_rule) only at the two-terminal parts whose copper without them
        would fail the tombstone judge (pair_necks); every other part's lands get copper up to the pad. Each round
        plans the vector copper (grow_vector dry) with the parts decided so far necked and the rest not, predicts
        both lands' attachment (predict_attachment), and necks the parts that fail; it stops when no part is
        added (a neck only takes copper away, so a later round finds few). Vector mode only: widened tracks are
        not predicted, so in widen mode every land keeps its neck. Sets self.necks and stats["neck_selective"]."""
        if self.o.get("mode") != "vector":
            self.stats["neck_selective"] = dict(skipped="widen mode: every land necked")
            return
        full = dict(self.necks)
        parts = self._neck_parts()
        ids = {id(p) for _fp, ps in parts for p in ps}
        necked, why = set(), {}
        r = 0
        for r in range(1, rounds + 1):
            self.necks = {k: w for k, w in full.items() if k not in ids or k in necked}
            pieces = self.grow_vector(dry=True)
            new = set()
            for fp, (pa, pb) in parts:
                if id(pa) in necked:
                    continue
                a, b = self.predict_attachment(pa, pieces), self.predict_attachment(pb, pieces)
                w = min(_short_side(pa.geom), _short_side(pb.geom))
                if pair_necks(a, b, w):
                    new |= {id(pa), id(pb)}
                    why[pa.owner[0] if isinstance(pa.owner, tuple) else fp] = TS.judge(a, b, w)
            if not new:
                break
            necked |= new
        self.necks = {k: w for k, w in full.items() if k not in ids or k in necked}
        n_necked = sum(1 for _fp, (pa, pb) in parts if id(pa) in necked)
        self.stats["neck_selective"] = dict(parts=len(parts), necked=n_necked, open=len(parts) - n_necked, rounds=r,
                                            why=dict(sorted(why.items())[:50]))
        self.log(f"[power-copper] selective necks: {n_necked} of {len(parts)} two-terminal parts necked "
                 f"({r} rounds)")

    def vector_or_widen(self):
        if self.neck_mode == "selective":
            self.select_necks()
        self.rated = self.rated_widths()
        if self.rated:
            self.widen(only=set(self.rated))
        if self.o.get("optimization") is not None:
            from .copper_opt import optimize
            self.optimized = optimize(self, self.o["optimization"])
            # an optimized net takes no zone_above_a pour. Under the automatic policy (objective efficiency, no copper
            # or via price: free room costs nothing) a rail grown as a pour (pour_rails) keeps its pour: it seeds from
            # the live Space, so it grows from the optimized copper into the room left and only lowers the loss the
            # search measured, and the optimized tracks stand in for the plain widening as its fallback where a pour
            # piece is not kept. A prescribed policy prices copper itself, so it alone decides that net's copper
            keep = set(self.stranded) if self.o["optimization"].get("auto") else set()
            self.zone_nets -= self.optimized - keep
        if self.o.get("mode") == "vector":
            if self.optimized:
                remaining = (self.power | self.ground) - set(self.quiet_nets()) - self.optimized
                return self.stats["widened"] + (self.grow_vector(nets=remaining) if remaining else 0)
            return self.grow_vector()
        n = self.widen()
        if self.zone_nets:
            # rails above zone_above_a: pours, not tracks (their tracks stay as routed, the zone joins them); stranded
            # rails (stranded_rails): their widened tracks and a pour along them, gated apart
            n += self.grow_vector(nets=self.zone_nets, out="zones")
            self.stats["zone_nets"] = sorted(self.zone_nets)
        return n

    def board_zone_priorities(self):
        """[(layer, priority)] of the input's zones."""
        out = []
        for z in self.sp.info.get("zones") or []:
            for l in z.get("layers") or []:
                out.append((l, int(z.get("priority") or 0)))
        return out

    def group_kind(self, g):
        if g in self.edits or any(v[6] == g for v in self.array_vias):
            return "widen"
        return next((v[6] for v in self.vias if v[5] == g), None)

    def _net_name(self, tok):
        if tok.startswith('"'):
            return json.loads(tok)
        if tok.isdigit():
            # KiCad <= 9 (net N "name"): resolve the number
            nm = {str(i): n for i, n in enumerate(self.board.nets)} if isinstance(self.board.nets, list) else {}
            return nm.get(tok, tok)
        return tok


def _operating(board_path, path=None):
    """Operating facts: `path`, else the HASLAM_OPERATING text variable of the board's .kicad_pro."""
    if not path:
        pro = Path(board_path).with_suffix(".kicad_pro")
        try:
            path = (json.loads(pro.read_text()).get("text_variables") or {}).get("HASLAM_OPERATING")
        except (OSError, ValueError):
            path = None
    if not path:
        return None
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def _via_on_tracks(tracks, land, rv, neck_len, reach, step=0.05):
    """Via centres on the centrelines of `tracks` (Space items) whose via edge is at least neck_len
    and its centre at most reach + rv from the land, nearest first: (distance, x, y)."""
    out = []
    for it in tracks:
        g = it.geom
        n = max(2, int(g.length / step) + 1)
        for k in range(n):
            q = g.interpolate(k * g.length / (n - 1))
            d = q.distance(land)
            if neck_len + rv - 1e-9 <= d <= reach + rv + 1e-9:
                out.append((d, q.x, q.y))
    return sorted(out)


def _no_outline(board):
    """Whether the board has no closed Edge.Cuts outline (Board.outline: its polygons; none when not closed)."""
    o = getattr(board, "outline", None)
    if o is None:
        return True
    pieces = o if isinstance(o, (list, tuple)) else [o]
    return not any(p is not None and not p.is_empty and p.area > 0 for p in pieces)


def _any_segment(poly):
    c = list(poly.exterior.coords)
    return c[0], c[1]


def zone_sexpr(net, layer, poly, uid, priority=0, solid=True, min_thickness=0.2):
    """A copper zone of `net` on `layer` over shapely `poly` (holes as further polygon blocks, which
    KiCad reads as holes of the first), named haslam-pc:<net>; solid pad connection, or thermal reliefs."""
    def pts(ring):
        c = list(ring.coords)[:-1]
        return " ".join(f"(xy {W.fmt(x)} {W.fmt(y)})" for x, y in c)
    conn = "(connect_pads yes\n\t\t\t(clearance 0)\n\t\t)" if solid else "(connect_pads\n\t\t\t(clearance 0)\n\t\t)"
    polys = "".join(f"\t\t(polygon\n\t\t\t(pts {pts(r)})\n\t\t)\n" for r in [poly.exterior, *poly.interiors])
    return (f"\t(zone\n\t\t(net {W.q(net)})\n\t\t(layer {W.q(layer)})\n\t\t(uuid {W.q(uid)})\n"
            f"\t\t(name {W.q('haslam-pc:' + net)})\n\t\t(hatch edge 0.5)\n\t\t(priority {int(priority)})\n"
            f"\t\t{conn}\n\t\t(min_thickness {W.fmt(min_thickness)})\n\t\t(filled_areas_thickness no)\n"
            f"\t\t(fill\n\t\t\t(thermal_gap 0.3)\n\t\t\t(thermal_bridge_width 0.3)\n\t\t)\n{polys}\t)\n")


def _short_side(g):
    r = g.minimum_rotated_rectangle
    xs, ys = r.exterior.coords.xy
    e = [math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(len(xs) - 1)]
    return min(e) if e else 0.2


# ----------------------------------------------------------------------------- DRC gate
def _drc(board, out_json, timeout):
    from . import drc
    rep = drc.run(board, out_json, timeout=timeout)
    return rep, drc.summary(rep)


def _worse(s, base):
    """Error types (and 'unconnected') where summary `s` exceeds `base`."""
    out = {t: n - base["by_type"].get(t, 0) for t, n in s["by_type"].items() if n > base["by_type"].get(t, 0)}
    if s["unconnected"] > base["unconnected"]:
        out["unconnected"] = s["unconnected"] - base["unconnected"]
    return out


def _new_violations(rep, base_rep):
    from . import drc

    def key(v):
        return (v.get("type"), tuple(sorted((i.get("description") or "") for i in v.get("items") or [])))
    old = {key(v) for v in drc.errors(base_rep)} | {key(v) for v in base_rep.get("unconnected_items") or []}
    return [v for v in drc.errors(rep) + list(rep.get("unconnected_items") or []) if key(v) not in old]


def _culprits(rep, base_rep, groups, geoms, near=1.0):
    """Groups behind violations of `rep` not in `base_rep`: named by uuid (`groups`: written uuid
    -> group), else within `near` mm of a reported position (zones' anchors aside)."""
    bad = set()
    for v in _new_violations(rep, base_rep):
        named = {groups[i.get("uuid")] for i in v.get("items") or [] if i.get("uuid") in groups}
        if named:
            bad |= named
            continue
        pts = [i.get("pos") for i in v.get("items") or [] if i.get("pos") and not (i.get("description") or "").startswith("Zone")]
        for p in pts:
            q = Point(p["x"], p["y"])
            bad |= {g for g, geo in geoms.items() if g in set(groups.values()) and geo.distance(q) <= near}
    return bad


def journal_keys(pc, kinds):
    """{uuid: group} of every item the plan writes or replaces, by haslam.route.journal's grouping:
    a widened track's pieces under the track, a via with its pad-to-via track, a strip or zone alone."""
    keys = {}
    for u, pieces in pc.edits.items():
        keys[u] = pc.replacements.get(u, u)
        for pc_ in pieces:
            keys[pc_[3]] = keys[u]
    keys.update(pc.replacements)
    keys.update({v[5]: v[6] for v in pc.array_vias})
    for net, layer, kept, gid in pc.vector:
        for a, b, w, u in kept:
            keys[u] = u
    for z in pc.zones:
        keys[z[3]] = z[3]
    for v in pc.vias:
        keys[v[5]] = v[5]
    for net, layer, w, a, b, u, owner in pc.tracks:
        keys[u] = owner
    return keys


def plan_operations(pc, options, log=print):
    """Execute the public route contract with independent receipts before rollback."""
    from haslam.optimization import Operator, Registry

    def invoke(name, method):
        def call(board):
            method()
            counts = dict(tracks=len(board.edits), arrays=len(board.array_vias),
                          zones=len(board.zones), strips=len(board.vector), vias=len(board.vias))
            if name == 'widen':
                counts['search'] = {n: result.get('coverage', {'status':result.get('status')})
                                    for n,result in board.stats.get('optimization',{}).items()}
            return counts
        return Operator(name, call, (name,))

    plan = Registry().register(invoke('widen',pc.vector_or_widen),
                               invoke('vias',pc.ground_vias),invoke('stitch',pc.stitch))
    required = ('widen','vias','stitch')
    receipt = plan.execute(pc, required=required,
                           unavailable={k:'Disabled by route settings' for k in required if not options[k]})
    for name,event in receipt['operators'].items():
        if event['status']=='ran':
            log(f"[power-copper] {name}: {event['seconds']:.1f}s")
    return receipt


def run(input_path, output_path, opts=None, workdir=None, timeout=1800, log=print, gate=True, project=None):
    """The DRC-gated pass: plan, write, check, revert what made DRC worse. Returns a report.
    `gate=False` (haslam.route.finish): no DRC; the whole plan is written and returned as
    haslam.route.journal entries in rep["_entries"] (one per group: a widened track, a via with its
    track, a strip, a zone)."""
    t0 = clock_now()
    o = _settings.merge("power_copper", DEFAULTS, opts)
    inp = Path(input_path).resolve()
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-pc-"))
    wd.mkdir(parents=True, exist_ok=True)
    staged = W.stage(inp, wd / "in", "board")
    pc = PowerCopper(staged, o, log=log, project=project or inp)
    vec = o.get("mode") == "vector"
    coverage = plan_operations(pc, o, log)
    t_plan = clock_now() - t0
    log(f"[power-copper] planned {pc.stats} in {t_plan:.1f}s")
    kinds = ["vector" if vec else "widen", "pad", "stitch"] + (["vector"] if pc.zone_nets and not vec else [])
    if vec and pc.edits:
        kinds.append("widen")
    if not gate:
        from . import journal as J
        out = Path(output_path)
        groups = pc.write(out, kinds=tuple(kinds))
        J.write(out.read_text(encoding="utf-8"), out, inp)
        kind_of = {}
        for u in set(groups.values()):
            kind_of[u] = dict(kind=pc.group_kind(u) or ("zone" if any(z[3] == u for z in pc.zones) else "vector"))
        return dict(board=str(inp), coverage=coverage, planned=pc.stats, kept=dict(pc.stats), kinds=kinds, reverted=0, gate=False,
                    hazards=pc.land_hazards() + pc.tht_hazards(), tht=pc.tht_stats(),
                    nets=dict(power=sorted(pc.power), ground=sorted(pc.ground), switch=sorted(pc.switch),
                              victims=sorted(pc.victims), zones=sorted(pc.zone_nets)),
                    plan_s=round(t_plan, 2), total_s=round(clock_now() - t0, 2),
                    _entries=J.diff_entries("power", staged.read_text(encoding="utf-8"),
                                            out.read_text(encoding="utf-8"), journal_keys(pc, kinds), kind_of))
    base_rep, base = _drc(staged, wd / "in.drc.json", timeout)
    skip = set()
    rounds = []
    cand = wd / "out" / "board.kicad_pcb"
    cand.parent.mkdir(parents=True, exist_ok=True)
    geoms = pc.group_geoms()
    final = None
    budget = [int(o["drc_budget"])]
    best = {}                  # the no-worse board with the fewest changes left out, from any check

    def check(skip_set, tag):
        groups = pc.write(cand, skip=skip_set, kinds=tuple(kinds))
        if not groups:
            return None, None, groups
        budget[0] -= 1
        rep, s = _drc(cand, wd / f"out.{tag}.json", timeout)
        worse = _worse(s, base)
        rounds.append(dict(tag=tag, skipped=len(skip_set), summary=s, worse=worse))
        if not worse and (not best or len(skip_set) < best["skipped"]):
            shutil.copy2(cand, wd / "best.kicad_pcb")
            best.update(skipped=len(skip_set), skip=set(skip_set), summary=s)
        log(f"[power-copper] {tag}: {s['errors']} errors, {s['unconnected']} unconnected "
            f"(input {base['errors']}, {base['unconnected']}); skipped {len(skip_set)}; worse {worse or 'none'}")
        return rep, worse, groups

    r = 0
    near = 1.0
    while budget[0] > 0:
        rep, worse, groups = check(skip, f"r{r}")
        r += 1
        if rep is None:
            break
        if not worse:
            final = rounds[-1]["summary"]
            break
        bad = _culprits(rep, base_rep, groups, geoms) - skip
        if bad:
            skip |= bad
            near = 1.0
            continue
        # nothing within 1 mm: widen the search once (a mask bridge or starved spoke is reported
        # against neighbouring items, not the copper that caused it)
        if near < 2.5:
            near = 2.5
            bad = _culprits(rep, base_rep, groups, geoms, near=near) - skip
            if bad:
                skip |= bad
                continue
        # not attributable (several changes together, e.g. two tracks that between them starve a
        # pad's spokes): build up from the input, batch by batch, keeping each batch that leaves
        # DRC no worse and splitting the ones that do not (ddmin-style; finds a maximal set)
        allg = sorted(set(groups.values()) - skip)
        accepted = set()
        queue = [allg[i:i + max(1, len(allg) // 4)] for i in range(0, len(allg), max(1, len(allg) // 4))]
        k = 0
        while queue and budget[0] > 0:
            batch = queue.pop(0)
            _, w2, _ = check(skip | (set(allg) - accepted - set(batch)), f"r{r}a{k}")
            k += 1
            if w2 is None or not w2:
                accepted |= set(batch)
            elif len(batch) > 1:
                queue[:0] = [batch[:len(batch) // 2], batch[len(batch) // 2:]]
        skip |= set(allg) - accepted
        break           # the best checked board below is the accepted set (or better)
    if final is None and best:
        # out of DRC budget: the best no-worse board any check saw (a bisection probe is a whole board)
        shutil.copy2(wd / "best.kicad_pcb", cand)
        skip, final = best["skip"], best["summary"]
        log(f"[power-copper] budget spent: keeping the best checked board ({len(skip)} changes left out)")
    electrical = None
    retention = None
    if final is not None and pc.core.pieces:
        from .stage_fill import verify_core
        retention = verify_core(staged, cand)
        if not retention["ok"]:
            log(f"[power-copper] held fill rollback: {retention}")
            final = None
    if final is not None:
        from .electrical import Gate
        # what is left of this pass's own timeout, not the whole of it
        electrical = Gate(project or inp, o.get("optimization")).check(
            staged, cand, lambda: timeout - (clock_now() - t0))
        if electrical.get("unverified"):
            log(f"[power-copper] electrical check could not run, DRC verdict kept: {electrical.get('error')}")
        if not electrical["accepted"]:
            log(f"[power-copper] electrical rollback: {electrical}")
            final = None
    if final is None:
        kinds = []
    widths = width_report(pc, electrical, skip if final is not None else None)
    for line in widths["lines"]:
        log(f"[power-copper] {line}")
    out = Path(output_path)
    if final is not None:
        shutil.copy2(cand, out)
    else:
        shutil.copy2(staged, out)
    for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        s_ = inp.with_suffix(ext)
        if s_.exists() and s_.resolve() != out.with_suffix(ext).resolve():
            shutil.copy2(s_, out.with_suffix(ext))
    kept = dict(widened=sum(1 for u in pc.edits if pc.replacements.get(u, u) not in skip) if "widen" in kinds else 0,
                array_vias=sum(1 for v in pc.array_vias if v[6] not in skip) if "widen" in kinds else 0,
                ground_vias=sum(1 for v in pc.vias if v[6] == "pad" and v[5] not in skip) if "pad" in kinds else 0,
                stitch_vias=sum(1 for v in pc.vias if v[6] == "stitch" and v[5] not in skip) if "stitch" in kinds else 0,
                vector_strips=sum(1 for x in pc.vector for k in x[2] if k[3] not in skip) if "vector" in kinds else 0,
                vector_zones=sum(1 for z in pc.zones if z[3] not in skip) if "vector" in kinds else 0)
    for net, decision in pc.stats.get("optimization", {}).items():
        decision["reverted"] = any(t.net == net and t.uuid in pc.edits and
                                   ("widen" not in kinds or t.uuid in skip) for t in pc.board.tracks)
        decision["reverted"] |= any(v[0] == net and ("widen" not in kinds or v[6] in skip) for v in pc.array_vias)
        if decision["reverted"]:
            decision["status"] = ("recheck after electrical rollback" if electrical and not electrical["accepted"]
                                  else "recheck after DRC rollback")
    return dict(board=str(inp), coverage=coverage, planned=pc.stats, kept=kept, kinds=kinds, reverted=len(skip), hazards=pc.land_hazards() + pc.tht_hazards(), tht=pc.tht_stats(),
                drc_in=base, drc_out=final or base, rounds=rounds, electrical=electrical, widths=widths, held_fill=retention,
                nets=dict(power=sorted(pc.power), ground=sorted(pc.ground), switch=sorted(pc.switch),
                          victims=sorted(pc.victims)),
                plan_s=round(t_plan, 2), total_s=round(clock_now() - t0, 2))


def width_report(pc, electrical, skip):
    """What this pass did about the nets the width gate judges: {"rated": {net: rated_widths' row + widened, reverted
    mm}, "fail": {net: row}, "lines": [text]}. `electrical`: Gate.check's result on the written board; skip: the
    groups its DRC rollback left out (None: the whole pass was rolled back)."""
    rated = {}
    for n, r in pc.rated.items():
        grown = {u: sum(math.dist(p[0], p[1]) for p in ps if p[2] > r["from_mm"] + 1e-6)
                 for u, ps in pc.edits.items() if any(t.uuid == u and t.net == n for t in pc.board.tracks)}
        kept = {u: mm for u, mm in grown.items() if skip is not None and u not in skip}
        rated[n] = dict(r, widened_mm=round(sum(kept.values()), 2),
                        reverted_mm=round(sum(grown.values()) - sum(kept.values()), 2))
    e = electrical or {}
    rows = (e.get("after_rows") if e.get("accepted") else e.get("before_rows")) or {}
    fail, lines = {}, []
    for n, row in rows.items():
        at = row.get("j_at" if row.get("physics_fail") == ["current_density"] else "hot_at") or {}
        near = pc.beside(n, at["x"], at["y"], at["layer"]) if at.get("layer") else None
        fail[n] = dict(row, at=at, **(dict(beside=near[0], gap_mm=round(near[1], 3)) if near else {}))
    for n in sorted(set(rated) | set(fail)):
        r, f = rated.get(n), fail.get(n)
        t = f"{n}: {'still fails' if f else 'passes'} the width gate at {(r or f).get('amps', (f or {}).get('i_max')):g} A"
        if r and r.get("src") and not f:
            t = f"{n}: a switch node at {r['amps']:.3g} A ({r['src']})"       # no design current: the gate judged none
        if r:
            t += (f"; routed {r['from_mm']:g} mm, needs {r['to_mm']:g} mm" if r["to_mm"] else
                  f"; routed {r['from_mm']:g} mm, no width up to {pc.o['current_cap']:g} mm passes")
            t += f"; widened {r['widened_mm']:g} mm of track" + (
                f", {r['reverted_mm']:g} mm undone for DRC" if r["reverted_mm"] else "")
        elif f:
            own = {x.uuid for x in pc.board.tracks if x.net == n}
            t += (f"; {len(own & set(pc.edits))} of its {len(own)} tracks widened" if own else
                  "; all of its copper is pours, which this stage does not widen")
        if f and f.get("at"):
            t += f"; worst at ({f['at']['x']:.2f}, {f['at']['y']:.2f}) {f['at']['layer']}"
            if f.get("beside"):
                t += f", {f['gap_mm']:g} mm from {f['beside']}"
        lines.append(t)
    return dict(rated=rated, fail=fail, lines=lines)


def hook(output_path, project_board, workdir, opts=None, timeout=900, log=print):
    """The router's final-stage hook (bridge opts power_copper=True): runs the pass on the routed
    `output_path` (staged with `project_board`'s .kicad_pro/.kicad_dru) and replaces it only when
    something was kept. Returns the pass's report, without the per-round detail."""
    from . import drc
    wd = Path(workdir)
    staged = drc.stage_board(output_path, project_board, wd / "routed")
    try:
        rep = run(staged, wd / "out.kicad_pcb", opts=opts, workdir=wd / "pass", timeout=timeout, log=log,
                  project=project_board)
    except Exception as e:      # noqa: BLE001 - a post-pass never costs the routed board
        from haslam import hazards as H
        log(f"[power-copper] skipped: {type(e).__name__}: {e}")
        return dict(error=f"{type(e).__name__}: {e}", hazards=[H.make(
            "power_copper_failed", "warn", "data", f"Power copper failed and was skipped: {type(e).__name__}: {e}"[:300],
            objects=["power_copper"], fix="Report the board; rails and grounds keep their routed widths.")])
    if any(rep["kept"].values()):
        text = (wd / "out.kicad_pcb").read_text(encoding="utf-8")
        Path(output_path).write_text(text, encoding="utf-8")
    rep.pop("rounds", None)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.route.power_copper", description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--no-widen", action="store_true")
    ap.add_argument("--no-vias", action="store_true")
    ap.add_argument("--no-stitch", action="store_true")
    ap.add_argument("--max-width", type=float, default=DEFAULTS["max_width"])
    ap.add_argument("--current-cap", type=float, default=DEFAULTS["current_cap"])
    ap.add_argument("--mode", choices=("widen", "vector"), default=DEFAULTS["mode"])
    ap.add_argument("--into-pours", action="store_true")
    ap.add_argument("--vector-out", choices=("strips", "zones"), default=DEFAULTS["vector_out"],
                    help="vector copper as track strips (route tasks today) or KiCad zones")
    ap.add_argument("--no-share", action="store_true", help="first come, first served between power/ground nets")
    ap.add_argument("--no-neck", action="store_true", help="no necks at small two-terminal lands (= --neck none)")
    ap.add_argument("--neck", choices=("all", "none", "selective"), default=None,
                    help="necks at small two-terminal lands: every one (default), none, or only the parts whose "
                         "copper without them would fail the tombstone judge (vector mode)")
    ap.add_argument("--to-class", action="store_true",
                    help="also widen switch nodes and other nets drawn narrower than their class, up to the class width")
    ap.add_argument("--neck-via", choices=("own", "track"), default=DEFAULTS["neck_via"])
    ap.add_argument("--optimization", help="auto (default), off, or a JSON file prescribing objective and per-net limits")
    ap.add_argument("--operating", help="operating facts JSON (default: HASLAM_OPERATING of the .kicad_pro)")
    ap.add_argument("--project", help="the design's board whose folder holds netlist.json (default: INPUT)")
    ap.add_argument("--workdir")
    ap.add_argument("--report")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args(argv)
    rep = run(a.input, a.output, dict(widen=not a.no_widen, vias=not a.no_vias, stitch=not a.no_stitch,
                                      max_width=a.max_width, current_cap=a.current_cap, mode=a.mode, optimization=a.optimization,
                                      into_pours=a.into_pours, neck="none" if a.no_neck else (a.neck or "all"), to_class=a.to_class, neck_via=a.neck_via, share=not a.no_share, vector_out=a.vector_out, operating=a.operating), workdir=a.workdir, timeout=a.timeout, project=a.project)
    txt = json.dumps(rep, indent=1)
    if a.report:
        Path(a.report).write_text(txt)
    print(json.dumps(dict(planned=rep["planned"], kept=rep["kept"], drc_in=rep["drc_in"], drc_out=rep["drc_out"],
                          total_s=rep["total_s"])))


if __name__ == "__main__":
    main()
