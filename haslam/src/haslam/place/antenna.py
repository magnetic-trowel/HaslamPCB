"""Parts that carry an antenna, from the board's own facts.

An antenna is tuned for the space around it as the designer drew it: a part placed into that space detunes it, and
the match then has to be simulated again (openEMS). The placer models such a part as its boxes do (Problem._part),
not by the tighter cover of its courtyard and custom copper, so the free space it reserves stays free.

A part carries an antenna when
  - its own text classes it as one (haslam.circuit.roles.classify_part: an antenna reference, value or library, a
    chip antenna's part number), or its footprint's name starts with ANT or Antenna as a word (a chip antenna
    imported as easyeda2kicad:ANT-SMD_L3.2-W1.6 under reference U6) and it is no connector, or
  - it holds a radiator's copper: copper mostly beyond a pad's land (a custom pad's primitives past its anchor, or a
    copper graphic drawn in the footprint with an open end: touching one such pad and otherwise ground only) on a
    net that carries RF, by its name
    (haslam.circuit.roles.RF_NET) or by the antenna whose pin KiCad named it after ("Net-(AE1-Pad1)"): a meander
    or inverted-F trace folded into a module or into a passive at the feed.
Copper beyond a land on any other net (a heat spreader, a touch pad's comb, an inductor's or a connector's shaped
lands) is no radiator, nor is a graphic joining two signal nets (a net tie, a bridged jumper on GPS_VCCRF).
"""
from __future__ import annotations

import re

import shapely

from haslam.circuit import roles

# a footprint name (after the library) that starts with an antenna word: ANT-SMD_L3.2-W1.6, ANT_2450, Antenna_Chip
_NAME = re.compile(r'^(ANT|Antenna|ANTENNA)([-_ .]|\d|$)')
# KiCad's generated name of a net named after one pin: Net-(<ref>-Pad<n>), Net-(<ref>-<pin name>)
_AUTO_NET = re.compile(r'(?:^|/)(?:Net|unconnected)-\(([A-Za-z_#]+)\d*-')


def _short(net):
    return (net or "").rsplit("/", 1)[-1]


def _prefix_kind(prefix):
    """The kind a reference prefix names most strongly (haslam.circuit.roles.PREFIX), else None."""
    w = roles.PREFIX.get(prefix.upper().rstrip("_"), {})
    return max(w, key=w.get) if w else None


def _rf_net(net, kinds):
    """Why a net carries RF ('' when it does not): its name, or the antenna whose pin it is named after."""
    if not net:
        return ""
    if roles.RF_NET.search(_short(net)):
        return f"RF net {net}"
    m = _AUTO_NET.search(net)
    if m:
        ref = m.group(0)[m.group(0).index("(") + 1:-1]
        kind = kinds.get(ref) or _prefix_kind(m.group(1))
        if kind == "antenna":
            return f"net {net} of antenna {ref}"
    return ""


def _beyond_land(p):
    """Most of a custom pad's copper lies past its anchor, the land it solders to (a trace, not a shaped land)."""
    if p.shape != "custom" or getattr(p, "outline", None) is None or p.outline.is_empty:
        return False
    w, h = p.size
    return p.outline.area - w * h > w * h


def _graphic_radiator(fp, kinds):
    """Why a copper graphic drawn in the footprint is a radiator ('' when none is): it touches one pad on a net
    that carries RF and no pad of any other net but ground (an inverted-F's short); a net tie or a bridged jumper
    joins two signal nets, and copper tying several pads of one part is a land, not a radiator."""
    gr = [g for ly in ("F.Cu", "B.Cu") for g in (getattr(fp, "graphics", None) or {}).get(ly, ()) if not g.is_empty]
    if not gr:
        return ""
    from .legalize import pad_shape
    lands = []
    for p in fp.pads:
        try:
            lands.append((p, pad_shape(p).buffer(1e-3)))
        except Exception:       # noqa: BLE001 - no shape: not known to touch
            pass
    for g in gr:
        for part in getattr(g, "geoms", [g]):
            touch = [(p, land) for p, land in lands if part.intersects(land)]
            # most of it past the lands it touches: a trace, not copper drawn over a land
            if not touch or part.difference(shapely.union_all([land for _, land in touch])).area <= \
                    sum(land.area for _, land in touch):
                continue
            touch = [p for p, _ in touch]
            rf = [p for p in touch if _rf_net(p.net, kinds)]
            other = [p for p in touch if p not in rf and not roles.GND_NET.search(_short(p.net))]
            if len(rf) == 1 and not other:
                return f"copper graphic at pad {rf[0].number} on {_rf_net(rf[0].net, kinds)}"
    return ""


def antenna_parts(board):
    """{footprint uuid: reason} for every part that carries an antenna (module docstring)."""
    from haslam.circuit.netlist import Netlist
    try:
        nl = Netlist.from_board(board)
        kinds = {ref: roles.classify_part(part)[0] for ref, part in nl.parts.items()}
        by_uuid = {part.uuid: (ref, kinds[ref]) for ref, part in nl.parts.items() if part.uuid}
    except Exception:       # noqa: BLE001 - no netlist: the copper facts alone
        kinds, by_uuid = {}, {}
    out = {}
    for fp in board.footprints:
        ref, kind = by_uuid.get(fp.uuid, (fp.ref, kinds.get(fp.ref)))
        if kind == "antenna":
            out[fp.uuid] = "classed an antenna by its reference, value or library"
            continue
        if kind != "connector" and _NAME.match((fp.lib_id or "").rsplit(":", 1)[-1]):
            out[fp.uuid] = f"footprint {fp.lib_id} names an antenna"
            continue
        why = ""
        for p in fp.pads:
            if _beyond_land(p):
                why = _rf_net(p.net, kinds)
                if why:
                    why = f"pad {p.number}'s custom copper on {why}"
                    break
        if not why:
            why = _graphic_radiator(fp, kinds)
        if why:
            out[fp.uuid] = why
    return out
