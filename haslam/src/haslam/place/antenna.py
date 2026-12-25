"""Parts that carry an antenna, from the board's own facts.

An antenna is tuned for the space around it as the designer drew it: a part placed into that space detunes it, and
the match then has to be simulated again (openEMS). The placer covers an antenna part like any other (Problem._part:
its courtyard and custom copper by their shape), so it may place parts into that space; `hazards` then tells the
caller, per antenna part, which parts now sit in the free space the input left around it (the boxes of its courtyard
and copper) and that the antenna must be re-simulated.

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

import numpy as np
import shapely

from haslam.circuit import roles

CODES = ("antenna_space_changed", "antenna_section_unknown", "antenna_over_board")     # the hazards of this module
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


def _to_board(g, fp, pose):
    """Library-frame geometry of `fp` at `pose` (x, y, rot, side; None: the footprint's own) in board coordinates."""
    from haslam.board import transform
    x, y, rot, side = pose if pose is not None else (fp.x, fp.y, fp.rot, fp.side)

    def f(c):
        u, v = transform.to_board(c[:, 0], c[:, 1], x, y, rot, side)
        return np.column_stack([u, v])
    return shapely.transform(g, f)


def _copper(fp):
    """The footprint's copper, library frame: its pads' shapes and its copper graphics."""
    from .legalize import pad_shape
    out = []
    for p in fp.pads:
        try:
            out.append(pad_shape(p))
        except Exception:       # noqa: BLE001 - a pad without a shape takes no room here
            pass
    out += [g for ly in ("F.Cu", "B.Cu") for g in (getattr(fp, "graphics", None) or {}).get(ly, ()) if not g.is_empty]
    return out


def _reserved(fp):
    """The free space the antenna part's drawing leaves around its antenna, library frame: the box of its courtyard
    (or body) and the box of its copper; the copper itself and a courtyard drawn tight round a meander leave that
    space between its turns."""
    gs = list(fp.courtyard or fp.body or []) + _copper(fp)
    return shapely.union_all([shapely.box(*g.bounds) for g in gs if g is not None and not g.is_empty]) if gs else None


def _body(fp):
    """What a part takes on the board, library frame: its courtyard (or body) and its copper."""
    gs = [g for g in list(fp.courtyard or fp.body or []) + _copper(fp) if g is not None and not g.is_empty]
    return shapely.union_all(gs) if gs else None


def _intruders(board, ant, poses):
    """{uuid: area mm2} of the other on-board parts inside the antenna part's reserved space, at `poses`."""
    region = _reserved(ant)
    if region is None:
        return {}
    region = _to_board(region, ant, poses.get(ant.uuid))
    out = {}
    for fp in board.footprints:
        if fp.uuid == ant.uuid or (fp.uuid not in poses and not getattr(fp, "on_board", True)):
            continue
        g = _body(fp)
        if g is None:
            continue
        a = _to_board(g, fp, poses.get(fp.uuid)).intersection(region).area
        if a > 1e-6:
            out[fp.uuid] = a
    return out


def hazards(board, poses):
    """antenna_space_changed (haslam.hazards schema), one per part carrying an antenna (antenna_parts) whose reserved
    space holds a part at the placed `poses` ({uuid: (x, y, rot, side)} of the parts placed; the rest stay as in
    `board`, the input) that was not in it in the input, or holds more of one: the antenna must be re-simulated."""
    ants = antenna_parts(board)
    if not ants:
        return module_hazards(board, poses)
    by = {fp.uuid: fp for fp in board.footprints}
    out = []
    for u, why in sorted(ants.items(), key=lambda kv: by[kv[0]].ref):
        ant = by[u]
        if u not in poses and not getattr(ant, "on_board", True):
            continue
        before = _intruders(board, ant, {})
        after = _intruders(board, ant, poses)
        new = {k: a for k, a in after.items() if a > before.get(k, 0.0) + 1e-3}
        if not new:
            continue
        refs = sorted(by[k].ref for k in new)
        area = sum(new[k] - before.get(k, 0.0) for k in new)
        out.append(dict(
            code="antenna_space_changed", severity="warn", category="electrical",
            message=(f"{ant.ref} carries an antenna ({why}); the placement put {', '.join(refs[:8])}"
                     f"{' and more' if len(refs) > 8 else ''} into the free space around it that the input left "
                     f"clear ({area:.1f} mm2 more occupied): the antenna's tuning may have changed"),
            objects=[ant.ref] + refs,
            evidence=dict(antenna=ant.ref, reason=why, parts=refs, added_mm2=round(area, 2),
                          source="haslam.place.antenna: the boxes of the antenna part's courtyard and copper"),
            fix=(f"re-simulate {ant.ref}'s match and pattern in openEMS with the placed board; if it detunes, hold "
                 f"those parts out of its space (fix their poses, or draw a keepout rule area round the antenna)")))
    return out + module_hazards(board, poses)


def module_hazards(board, poses):
    """Radio modules with their own antenna (haslam.circuit.radio_module) at the placed `poses`: antenna_section_unknown
    where the footprint does not show the antenna's section, so nothing kept copper out of it; antenna_over_board where
    the estimated loss of the antenna to the board around it exceeds the budget of an antenna's feed
    (haslam.physics.rfline)."""
    from haslam.circuit import radio_module as RM
    from haslam.physics import priors, rfline
    outline = shapely.union_all([p for p in board.outline or [] if p is not None and not p.is_empty])
    by = {fp.uuid: fp for fp in board.footprints}
    budget = priors.feed_budget().value
    out = []
    for u, m in RM.integrated(board).items():
        fp, ref = by[u], m["ref"]
        if u not in poses and not getattr(fp, "on_board", True):
            continue
        if m["section"] is None:
            out.append(dict(
                code="antenna_section_unknown", severity="warn", category="electrical",
                message=(f"{ref} ({fp.value}) is sold with an antenna on the module, but its footprint has no rule area "
                         f"or pad-free end that shows where: placement and pours do not keep clear of it"),
                objects=[ref], evidence=dict(module=ref, footprint=fp.lib_id, reason=m["why"]),
                fix=(f"draw the datasheet's keep-out as a rule area in {ref}'s footprint; ignore this if the variant "
                     f"has an antenna connector instead")))
            continue
        if outline.is_empty:
            continue
        x, y, rot, side = poses.get(u) or (fp.x, fp.y, fp.rot, fp.side)
        a = np.radians(rot)
        sp = rfline.AntennaSpace(m["section"], outline, m["f_Hz"])
        loss = sp.loss_db(x, y, float(np.cos(a)), float(np.sin(a)), 1.0 if side == "F" else -1.0)
        if loss <= budget:
            continue
        out.append(dict(
            code="antenna_over_board", severity="warn", category="electrical",
            message=(f"{ref}'s antenna has board copper around it (about {loss:.1f} dB of its power by an estimate of "
                     f"its near field; budget {budget:g} dB)"),
            objects=[ref], evidence=dict(module=ref, loss_dB=round(loss, 2), budget_dB=budget, f_GHz=m["f_Hz"] / 1e9,
                                         basis=m["basis"], source="haslam.physics.rfline.AntennaSpace"),
            fix=f"put {ref} at the board edge with its antenna end outward or over the edge, or cut the board around it"))
    return out
