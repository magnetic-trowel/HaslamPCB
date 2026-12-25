# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent electrical and manufacturing recheck of a board haslam hands back, as hazards.

A project's .kicad_pro may set DRC checks such as shorting_items, clearance or
copper_edge_clearance to "warning" or "ignore". KiCad (and so haslam's repair loops and the
benchmark's scorer, which take severities from the board's project) then call a board clean
that has a short in it. KiCad's DRC does not run an ignored check at all: its JSON lists the
check under `ignored_checks` and reports none of its violations, even with --severity-all
(measured on KiCad 10.0.7, haslam/tests/test_board_hazards.py). Checks set to "warning" are
reported, at warning severity.

`recheck(output, project_board)` therefore runs one kicad-cli DRC (haslam.route.drc, as the
scorer runs it: zones refilled, all severities) on a scratch copy of the output board whose
project has every check in DRC_CHECKS forced to at least the severity KiCad ships with
(error for the block class), and turns every violation of those checks into a hazard with
the severity of DRC_CHECKS, whatever the project said. The board and its project are never
edited; scoring is untouched (the scorer still uses the board's own severities, register B1).

`static_hazards(board_path, brief)` needs no KiCad: checks the project downgrades, custom
rules that downgrade their own severity, a .kicad_dru KiCad drops, design minimums and component
holes below what the board's fab builds, and net classes whose clearance is below IPC-2221B Table 6-1
for the voltage haslam.circuit assigns the net. The list and its reasons:
docs/topics/kicad/mcp-tool-surface-spec.md ("Hazards").
"""
from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
import time
from pathlib import Path

from haslam import budget
from haslam import hazards as H
from haslam.drc_items import item_nets, item_ref
from haslam.excite import quantity as QT

# DRC check -> (hazard severity, category, what it means for the board, fix). block: the board
# would not work or cannot be built as drawn. Sources: KiCad 10.0 drc_item.cpp (the keys),
# board_design_settings.cpp (KiCad's own defaults, KICAD_DEFAULTS below), dfm-fab-limits.md.
DRC_CHECKS = {
    # electrical: the circuit is not the one drawn
    "shorting_items": ("block", "electrical", "copper of two different nets touches (a short)",
                       "move or re-route the items so the nets are separated"),
    "tracks_crossing": ("block", "electrical", "tracks of different nets cross on one layer (a short)",
                        "re-route one of the tracks"),
    "unconnected_items": ("block", "electrical", "connections the netlist requires are not routed (open nets)",
                          "route the open connections"),
    "clearance": ("block", "electrical", "copper of different nets is closer than the board's clearance rule",
                  "re-route to the clearance, or confirm the rule and lower it in the net class"),
    "creepage": ("block", "safety", "surface creepage between nets is below the board's creepage rule",
                 "increase the spacing or add a slot"),
    "hole_clearance": ("block", "manufacturing", "a drilled hole is closer to other copper than the rule allows",
                       "move the copper or the hole"),
    "copper_edge_clearance": ("block", "manufacturing",
                              "copper is closer to the board edge than allowed: the fab's router cuts or exposes it",
                              "pull the copper back from the edge (fabs need 0.2-0.4 mm)"),
    "annular_width": ("block", "manufacturing", "a via or pad ring is thinner than the minimum: drill breakout opens it",
                      "use a larger via pad or a smaller drill"),
    "drill_out_of_range": ("block", "manufacturing", "a hole size is outside the board's drill limits",
                           "use a drill size within the limits"),
    "microvia_drill_out_of_range": ("block", "manufacturing", "a microvia drill is outside its limits",
                                    "use a microvia size within the limits"),
    "via_diameter": ("block", "manufacturing", "a via is smaller than the minimum diameter", "use a larger via"),
    "track_width": ("block", "manufacturing", "a track is narrower than the minimum width",
                    "widen the track to the minimum"),
    "invalid_outline": ("block", "manufacturing", "the board outline is not one closed shape: it cannot be cut",
                        "close the Edge.Cuts outline"),
    # warn: buildable, but a risk the caller should see
    "hole_to_hole": ("warn", "manufacturing", "two holes are closer than the minimum (drill breakage, torn walls)",
                     "move the holes apart"),
    "holes_co_located": ("warn", "manufacturing", "two holes are drilled at one place", "remove the duplicate"),
    "connection_width": ("warn", "electrical", "a copper connection narrows below the minimum width",
                         "widen the neck"),
    "zones_intersect": ("warn", "electrical", "zones of different nets overlap with equal priority (fill is undefined)",
                        "give the zones distinct priorities or separate them"),
    "items_not_allowed": ("warn", "electrical", "copper sits inside a rule area (keepout) that forbids it",
                          "move it out of the keepout"),
    "starved_thermal": ("warn", "thermal", "a thermal relief has too few spokes connected",
                        "add room for the spokes or use a solid connection"),
    "solder_mask_bridge": ("warn", "assembly", "a solder mask opening joins pads of different nets (solder bridges)",
                           "separate the pads or restore the mask web"),
    "courtyards_overlap": ("warn", "assembly", "part courtyards overlap (assembly and rework clearance)",
                           "move the parts apart"),
    # info: 90 % of the corpus's projects (6,519 of 7,226) ignore these two, KiCad 6-9's default;
    # a part-to-part conflict also shows as courtyards_overlap
    "pth_inside_courtyard": ("info", "assembly", "a plated hole sits inside another part's courtyard",
                             "move the hole or the part"),
    "npth_inside_courtyard": ("info", "assembly", "a mounting hole sits inside a part's courtyard",
                              "move the hole or the part"),
    "copper_sliver": ("warn", "manufacturing", "a thin copper sliver can lift off during etching",
                      "change the zone or the clearance"),
    "length_out_of_range": ("warn", "electrical", "a net's length is outside its rule", "tune the length"),
    "skew_out_of_range": ("warn", "electrical", "skew between nets is outside its rule", "tune the lengths"),
    "diff_pair_gap_out_of_range": ("warn", "electrical", "a differential pair's gap is outside its rule",
                                   "route the pair at its gap"),
    "diff_pair_uncoupled_length_too_long": ("warn", "electrical", "a differential pair runs uncoupled too long",
                                            "route the pair together"),
    "too_many_vias": ("warn", "electrical", "a net has more vias than its rule allows", "re-route with fewer vias"),
    "assertion_failure": ("warn", "data", "a custom rule's assertion fails", "read the rule and fix the board"),
    "track_on_post_machined_layer": ("warn", "manufacturing", "a track lies on a post-machined (counterbored) layer",
                                     "move the track"),
    "silk_over_copper": ("warn", "manufacturing", "silkscreen lies on exposed copper (the fab clips it)",
                         "move the silkscreen"),
    "silk_edge_clearance": ("warn", "manufacturing", "silkscreen is too close to the board edge", "move the silkscreen"),
    "isolated_copper": ("info", "manufacturing", "an isolated copper island (antenna, wasted copper)",
                        "remove the island or connect it"),
    "via_dangling": ("info", "electrical", "a via connects to nothing", "remove it"),
    "track_dangling": ("info", "electrical", "a track end connects to nothing", "remove the stub"),
    "silk_overlap": ("info", "manufacturing", "silkscreen items overlap", "move the silkscreen"),
    "text_height": ("info", "manufacturing", "text is smaller than the minimum height", "enlarge the text"),
    "text_thickness": ("info", "manufacturing", "text strokes are thinner than the minimum", "thicken the text"),
}
# KiCad 10.0's own default severities for the checks above that are not "error"
# (BOARD_DESIGN_SETTINGS constructor, pcbnew/board_design_settings.cpp @10.0)
KICAD_DEFAULTS = dict(hole_to_hole="warning", holes_co_located="warning", track_dangling="warning",
                      via_dangling="warning", copper_sliver="warning", isolated_copper="warning",
                      connection_width="warning", silk_over_copper="warning", silk_edge_clearance="warning",
                      silk_overlap="warning", text_height="warning", text_thickness="warning",
                      missing_courtyard="ignore")
_RANK = dict(ignore=0, warning=1, error=2)

# Smallest value (mm, 1 oz) each fab builds, by copper layers (dfm-fab-limits.md, fab pages read 2026-10-20): `annular` and
# `hole_to_hole` are a via's, `pad_annular` and `pad_hole_to_hole` a component hole's, which JLCPCB limits more tightly
# (a component hole is drilled larger, for a lead, and its ring carries the solder joint). A value a fab does not publish
# is absent. JLCPCB's via ring is its 0.25 mm via on a 0.15 mm hole.
_JLC = dict(hole=0.15, annular=0.05, edge_clearance=0.2, hole_to_hole=0.2, pad_hole_to_hole=0.45)
_PCBWAY = dict(clearance=0.10, track_width=0.10, hole=0.15, annular=0.15, pad_annular=0.15, edge_clearance=0.2)
_OSH = dict(hole=0.254, edge_clearance=0.381, hole_to_hole=0.127, pad_hole_to_hole=0.127)
FAB_LIMITS = {
    "jlcpcb": dict(name="JLCPCB", two_layer=dict(_JLC, clearance=0.10, track_width=0.10, pad_annular=0.18),
                   multilayer=dict(_JLC, clearance=0.09, track_width=0.09, pad_annular=0.15)),
    "pcbway": dict(name="PCBWay", two_layer=_PCBWAY, multilayer=_PCBWAY),
    "oshpark": dict(name="OSH Park", two_layer=dict(_OSH, clearance=0.152, track_width=0.152, annular=0.127, pad_annular=0.127),
                    multilayer=dict(_OSH, clearance=0.127, track_width=0.127, annular=0.102, pad_annular=0.102)),
}

# IPC-2221B Table 6-1, minimum conductor spacing (mm) by peak voltage between conductors:
# B1 internal, B2 external uncoated (<= 3050 m). Rows: (upper V, B1, B2); above 500 V the last row plus mm per volt above 500.
# (isolation-creepage.md; EMA reproduction of Table 6-1.) Functional spacing only, not safety.
IPC2221B = ((15, 0.05, 0.1), (30, 0.05, 0.1), (50, 0.1, 0.6), (100, 0.1, 0.6), (150, 0.2, 0.6),
            (170, 0.2, 1.25), (250, 0.2, 1.25), (300, 0.2, 1.25), (500, 0.25, 2.5))
IPC2221B_PER_V = (0.0025, 0.005)
HV_VOLTS = 30.0               # register RC10: warn above 30 V, where B2 jumps from 0.1 to 0.6 mm


def ipc2221b_spacing(volts, external=True):
    """IPC-2221B Table 6-1 spacing (mm) for `volts` (peak) between conductors."""
    v = QT.Magnitude.bound(float(volts))          # a peak voltage between conductors: its magnitude
    for top, b1, b2 in IPC2221B:
        if v <= top:
            return b2 if external else b1
    _, b1, b2 = IPC2221B[-1]              # above 500 V: the 301-500 V value plus the rate per volt above 500
    return (b2 if external else b1) + (v - IPC2221B[-1][0]) * IPC2221B_PER_V[1 if external else 0]


def project_severities(board_path):
    """{check: severity} the project beside the board sets (only keys it sets)."""
    try:
        pro = json.loads(Path(board_path).with_suffix(".kicad_pro").read_text(encoding="utf-8"))
        sev = pro["board"]["design_settings"]["rule_severities"]
        return {str(k): str(v) for k, v in sev.items() if v in _RANK}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def required_severity(check):
    """The least severity at which the recheck runs `check`: error for the block class,
    otherwise KiCad's own default (never below warning, so the check runs)."""
    sev = DRC_CHECKS[check][0]
    if sev == "block":
        return "error"
    d = KICAD_DEFAULTS.get(check, "error")
    return "warning" if d == "ignore" else d


def downgraded(severities):
    """{check: (project severity, required)} for the checks the project runs below the recheck."""
    out = {}
    for k in DRC_CHECKS:
        have = severities.get(k, KICAD_DEFAULTS.get(k, "error"))
        need = required_severity(k)
        if _RANK[have] < _RANK[need]:
            out[k] = (have, need)
    return out


# ---- static: the project's own settings ------------------------------------------------

def static_hazards(board_path, brief=None, board=None):
    """Hazards from the project's settings alone (no KiCad needed)."""
    out = []
    sev = project_severities(board_path)
    for k, (have, need) in sorted(downgraded(sev).items()):
        hs, cat, what, _ = DRC_CHECKS[k]
        if hs == "info":
            continue
        out.append(H.make("drc_check_downgraded", "warn" if hs == "block" else "info", "data",
                          f"The project sets DRC check '{k}' to {have}, so KiCad and the benchmark treat "
                          f"'{what}' as acceptable; haslam's recheck runs it at {need}.",
                          objects=[k], evidence=dict(project=have, recheck=need, kicad_default=KICAD_DEFAULTS.get(k, "error"),
                                                     source=".kicad_pro rule_severities"),
                          fix=f"Set '{k}' back to {need} in Board Setup > Violation Severity unless it is deliberate."))
    dru = Path(board_path).with_suffix(".kicad_dru")
    if dru.exists():
        out += _dru_hazards(dru, board_path)
    out += capacitor_voltage_hazards(brief)
    out += value_guess_hazards(brief)
    out += converter_without_cell_hazards(brief)
    rules = getattr(board, "rules", None) if board is not None else None
    if rules is None:
        try:
            from haslam.board.kicad_file import read_rules
            rules = read_rules(board_path)
        except Exception:      # noqa: BLE001 - static hazards must never stop a report
            rules = None
    if rules is not None:
        fab = _board_fab(board_path)
        cu = getattr(getattr(board, "stackup", None), "copper", None) if board is not None else None
        out += _fab_floor_hazards(rules, len(cu) if cu else None, fab)
        if cu:
            out += component_hole_hazards(board, fab)
        out += _voltage_hazards(rules, brief, board)
    return out


def _dru_hazards(dru, board_path):
    out = []
    try:
        from haslam.board.dru_check import rejection
        why = rejection(str(dru), str(board_path))
    except Exception:          # noqa: BLE001
        why = None
    if why:
        out.append(H.make("dru_rejected", "warn", "data",
                          "KiCad drops the board's .kicad_dru custom rules file, so none of its rules "
                          "were applied or checked.", objects=[".kicad_dru"], evidence=dict(reason=str(why)[:200]),
                          fix="Fix the rules file (haslam dru-check names the error) and run again."))
        return out
    try:
        text = dru.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for name, body in _dru_rules(text):
        m = re.search(r"\(severity\s+(\w+)\)", body)
        if m and m.group(1) in ("ignore", "warning", "exclusion"):
            out.append(H.make("dru_rule_downgraded", "warn", "data",
                              f"Custom rule '{name}' sets its own severity to {m.group(1)}, so its violations "
                              "do not count as errors (and are not checked at all when ignored).",
                              objects=[name], evidence=dict(severity=m.group(1), source=".kicad_dru"),
                              fix="Check the rule is meant to be waived; otherwise remove its severity line."))
    return out


def _dru_rules(text):
    """(name, text) of each top-level (rule ...) of a .kicad_dru, comments dropped."""
    text = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    out = []
    for m in re.finditer(r"\(rule\s+(\"[^\"]*\"|\S+)", text):
        depth, i = 0, m.start()
        for j in range(m.start(), len(text)):
            c = text[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    i = j + 1
                    break
        out.append((m.group(1).strip('"'), text[m.start():i]))
    return out


_FLOOR_FIELDS = (("clearance", "clearance", "board minimum clearance"),
                 ("track_min", "track_width", "board minimum track width"),
                 ("via_drill_min", "hole", "board minimum through-hole size"),
                 ("annular_min", "annular", "board minimum annular ring"),
                 ("edge_clearance", "edge_clearance", "board copper-to-edge clearance"),
                 ("hole_to_hole", "hole_to_hole", "board minimum hole-to-hole"))
_DRU_FLOOR = dict(clearance="clearance", track_width="track_width", hole_size="hole", annular_width="annular",
                  edge_clearance="edge_clearance", hole_to_hole="hole_to_hole")


def _board_fab(board_path=None):
    """The board's fab (haslam.route.fab.profile: --set fab, HASLAM_FAB, else the default) where its limits are known here."""
    from haslam.route.fab import profile
    try:
        key = profile(board_path=board_path)["key"]
    except KeyError:
        return None
    return key if key in FAB_LIMITS else None


def _fab_verdict(value, key, layers, fab):
    """What the fabs make of `value` for limit `key`: dict(floor, by, cannot, can, unknown) when the board's `fab` does not
    build it (with no known fab: when none that publishes the limit does), else None. layers None: read as multilayer."""
    side = "two_layer" if layers is not None and layers <= 2 else "multilayer"
    lim = {k: f[side].get(key) for k, f in FAB_LIMITS.items()}
    names = lambda ks: [FAB_LIMITS[k]["name"] for k in ks]  # noqa: E731
    cannot = [k for k, v in lim.items() if v is not None and value < v - 1e-9]
    can = [k for k, v in lim.items() if v is not None and k not in cannot]
    judge = fab if fab and lim.get(fab) is not None else None
    if (judge not in cannot) if judge else (not cannot or can):
        return None
    return dict(floor=lim[judge] if judge else min(lim[k] for k in cannot), by=names([judge])[0] if judge else None,
                cannot=names(cannot), can=names(can), unknown=names([k for k, v in lim.items() if v is None]))


def _fab_words(v):
    """'below the 0.2 mm JLCPCB builds; OSH Park builds it' for a _fab_verdict."""
    s = f"below the {v['floor']:g} mm {v['by'] or 'any of ' + ', '.join(v['cannot'])} builds"
    others = [n for n in v["cannot"] if n != v["by"]] if v["by"] else []
    if others:
        s += f"; {' and '.join(others)} {'does' if len(others) == 1 else 'do'} not build it either"
    if v["can"]:
        s += f"; {' and '.join(v['can'])} {'does' if len(v['can']) == 1 else 'do'}"
    if v["unknown"]:
        s += f" ({' and '.join(v['unknown'])}: no figure on file)"
    return s


def _fab_floor_hazards(rules, layers=None, fab=None):
    """Design minimums below what the board's fab builds (FAB_LIMITS); the message says what the other fabs do."""
    out = []

    def check(obj, what, val, key, src):
        v = _fab_verdict(val, key, layers, fab) if val and val > 0 else None
        if v is None:
            return
        out.append(H.make("below_fab_floor", "warn", "manufacturing",
                          f"{what} is {round(val, 4):g} mm, {_fab_words(v)}.",
                          objects=[obj], evidence=dict(value_mm=round(val, 4), floor_mm=v["floor"], fab=v["by"], cannot_build=v["cannot"],
                                                       can_build=v["can"], source=src, limit_source="dfm-fab-limits.md fab profiles"),
                          fix=f"Raise it to at least {v['floor']:g} mm, or confirm the fab and its capability."))
    for f, key, what in _FLOOR_FIELDS:
        check(f, what, getattr(rules, f, None), key, ".kicad_pro design rules")
    for name, nc in (getattr(rules, "netclasses", None) or {}).items():
        if "," in name:
            continue
        for f, key in (("clearance", "clearance"), ("track_width", "track_width"), ("via_drill", "hole")):
            check(f"netclass {name}", f"net class '{name}' {f.replace('_', ' ')}", getattr(nc, f, None), key, ".kicad_pro net class")
    for r in getattr(rules, "custom", None) or []:
        for c in r.get("constraints") or []:
            key = _DRU_FLOOR.get(c.get("type"))
            if key:
                check(f"rule {r.get('name')}", f"custom rule '{r.get('name')}' {c.get('type')} minimum", c.get("min"), key, ".kicad_dru")
    return out


def _hole_axis(p, x, y, rot):
    """(axis, radius) of a pad's hole at (x, y) turned by `rot` degrees (counter-clockwise, y down): a slot's centre line, a
    round hole's centre."""
    from shapely.geometry import LineString, Point
    w, h = p.slot or (p.drill, p.drill)
    half, a = abs(w - h) / 2, math.radians(rot + (0 if w >= h else 90))
    dx, dy = half * math.cos(a), -half * math.sin(a)
    return (LineString([(x - dx, y - dy), (x + dx, y + dy)]) if half > 1e-9 else Point(x, y)), min(w, h) / 2


def _thermal_via(p, same):
    """Is this hole one of an exposed pad's, inside a surface pad of its number?"""
    from haslam.place.legalize import pad_shape
    axis, _ = _hole_axis(p, p.lx, p.ly, p.lrot)
    return any(q.kind == "smd" and pad_shape(q).covers(axis) for q in same)


def _ring(p, same):
    """Narrowest copper ring (mm) round the plated hole of pad `p`, over its padstack's layers; 0 where the hole reaches the
    copper's edge. `same`: the footprint's pads of its number, whose copper may complete a pad drawn in pieces."""
    from haslam.place.legalize import pad_shape
    axis, rad = _hole_axis(p, p.lx, p.ly, p.lrot)
    out = []
    for layer in {None, *p.layer_shapes}:
        cu = pad_shape(p, layer)
        for q in same:
            if q is not p and set(q.layers) >= {c for c in p.layers if c.endswith(".Cu")}:
                cu = cu.union(pad_shape(q, layer))
        out.append(axis.distance(cu.boundary) - rad)
    return max(0.0, min(out))


def component_hole_hazards(board, fab=None):
    """component_hole_below_fab (warn): plated component holes whose ring, or whose wall to the next one, is below what the
    board's fab drills. Holes are the footprint library's: DRC judges them by the board's rules only, which are set for vias."""
    from shapely.strtree import STRtree
    layers = len(getattr(getattr(board, "stackup", None), "copper", None) or []) or None
    holes, rings = [], {}
    for i, fp in enumerate(board.footprints):
        by_number = {}
        for p in fp.pads:
            by_number.setdefault(p.number, []).append(p)
        for p in fp.pads:
            if p.kind != "thru_hole" or not p.drill:
                continue
            if _thermal_via(p, by_number[p.number]):
                continue                                         # a via drawn as a pad: no lead, the board's via rules hold
            name = f"{fp.ref}.{p.number}"
            if p.fab != "castellated":
                ring = _ring(p, by_number[p.number])
                if ring > 0 or p.net:                            # no copper and no net: a locating hole, drilled bare
                    rings[name] = min(ring, rings.get(name, ring))
            holes.append((name, i, *_hole_axis(p, p.x, p.y, fp.rot + (-p.lrot if fp.side == "B" else p.lrot))))
    out = []

    def report(what, key, found, fix):
        bad = sorted((v, n) for n, v in found.items() if _fab_verdict(v + 1e-3, key, layers, fab))     # 1 um: polygon arcs
        if not bad:
            return
        v = _fab_verdict(bad[0][0] + 1e-3, key, layers, fab)
        out.append(H.make("component_hole_below_fab", "warn", "manufacturing",
                          f"{len(bad)} {what}, the narrowest {bad[0][0]:.3g} mm at {bad[0][1]}, {_fab_words(v)}.",
                          objects=[n for _, n in bad[:12]],
                          evidence=dict(limit=key, n=len(bad), value_mm=round(bad[0][0], 4), floor_mm=v["floor"], fab=v["by"],
                                        cannot_build=v["cannot"], can_build=v["can"], layers=layers,
                                        limit_source="dfm-fab-limits.md fab profiles"), fix=fix))
    report("plated component hole(s) with a thin copper ring", "pad_annular", rings,
           "Use a footprint with a larger pad or a smaller hole, or a fab that builds this ring.")
    gaps = {}
    top = max((f[s].get("pad_hole_to_hole") or 0.0 for f in FAB_LIMITS.values() for s in ("two_layer", "multilayer")), default=0.0)
    if len(holes) > 1:
        rmax = max(h[3] for h in holes)
        tree = STRtree([h[2] for h in holes])
        for i, (n, part, axis, rad) in enumerate(holes):
            for j in tree.query(axis, predicate="dwithin", distance=rad + rmax + top):
                n2, part2, axis2, rad2 = holes[int(j)]
                if j <= i:
                    continue
                d = axis.distance(axis2)
                if d < 1e-6 or (d < rad + rad2 and (n, part) == (n2, part2)):
                    continue                           # on one another (KiCad's holes_co_located), or one slot drawn as several
                gaps[f"{n} - {n2}"] = min(d - rad - rad2, gaps.get(f"{n} - {n2}", math.inf))
    report("pair(s) of plated component holes close together", "pad_hole_to_hole", gaps,
           "Use a footprint with a wider pitch or smaller holes, move the parts apart, or a fab that builds this wall.")
    return out


def converter_without_cell_hazards(brief):
    """converter_without_cell (warn): an IC with a pin on a power inductor's switch node that yields no commutation
    cell (the brief's summary.converters_without_cell): its hot loop is priced by neither the placer nor the
    evaluator. Usually a pin name haslam.circuit's patterns miss (PVOUT, FRICTION #45); with or without an intent
    file."""
    rows = (((brief or {}).get("summary") or {}).get("converters_without_cell")) or []
    out = []
    for r in rows:
        out.append(H.make(
            "converter_without_cell", "warn", "electrical",
            f"{r['ic']} ({r.get('ic_value')}) drives switch node(s) {', '.join(r['sw_nets'])} of inductor(s) "
            f"{', '.join(r['inductors'])} but yields no commutation cell: its hot loop is not priced.",
            objects=[r["ic"], *r["sw_nets"], *r["inductors"]],
            evidence=dict(pins=r.get("pins"), source="haslam.circuit brief"),
            fix="Check the IC's pin names (input/output/ground patterns in haslam.circuit.roles), or state the cell in "
                "the intent file."))
    return out


def value_guess_hazards(brief):
    """value_guessed (warn): a part value the text does not settle, read by a guess (the brief's
    summary.ambiguous_values). Two kinds: a digit group that is a decimal in one notation and thousands in the
    other ('4,700pF': 4.7 nF with a thousands comma, 4.7 pF with a decimal comma), and a bare number read by the
    part's convention ('100' on a capacitor: 100 pF, or 100 uF). The hazard states the reading taken, why, and
    the other reading, so the author can confirm it or write the value out."""
    from haslam.circuit.values import si
    out = []
    for r in (((brief or {}).get("summary") or {}).get("ambiguous_values")) or []:
        u = r["unit"]
        took, other = si(r["taken"], u), si(r["other"], u)
        ratio = max(r["taken"], r["other"]) / min(r["taken"], r["other"])
        if r["what"] == "notation":
            how = (f"'{r['group']}' is ambiguous: {r['why']} gives {took} (taken), {r['other_why']} gives {other}")
            fix = (f"Confirm {took}, or rewrite the value so it reads one way: the SI prefix as the decimal mark "
                   f"('4n7', '4k99', '32k768'), a plain number of the next unit down ('4700pF', '4990'), or a "
                   f"decimal with other than three digits after the separator ('4.7nF', '4,7nF').")
        else:
            how = (f"it has no unit: {r['why']}, so it was read as {took}; it could be {other} ({r['other_why']})")
            fix = f"Confirm {took}, or write the value with its unit ('{took.replace(' ', '')}')."
        out.append(H.make(
            "value_guessed", "warn", "data",
            f"{r['ref']} {r['where']} '{r['value']}': {how}. This is a guess: every model that uses {r['ref']}'s "
            f"{r['quantity'].replace('_', ' ')} is {ratio:.4g} times off if it is wrong.",
            objects=[r["ref"]],
            evidence=dict(text=r["value"], quantity=r["quantity"], what=r["what"], taken=r["taken"], other=r["other"],
                          unit=u, source="haslam.circuit.values.ambiguity"),
            fix=fix))
    return out


def capacitor_voltage_hazards(brief):
    """capacitor_over_voltage: a capacitor whose stated voltage rating is below its rail's voltage
    (the brief's summary.caps_over_rating, haslam.circuit.brief) fails in use. Block when the rail
    voltage is stated by the board (net name, regulator part number, USB VBUS, a connector's
    value); warn when it is only inferred (an assumed cell, conflicting sources, a weakly
    classified rail). components found 64 such MLCCs in the corpus."""
    rows = (((brief or {}).get("summary") or {}).get("caps_over_rating")) or []
    out = []
    for r in rows:
        sure = bool(r.get("confident"))
        out.append(H.make(
            "capacitor_over_voltage", "block" if sure else "warn", "electrical",
            f"Capacitor {r['ref']} ({r.get('value')}) is rated {r['rated_V']:g} V but sits on {r['rail']} at "
            f"{r['rail_V']:g} V; it will fail in use (a ceramic cracks or shorts, an electrolytic vents)"
            + ("." if sure else ", if the inferred rail voltage is right."),
            objects=[r["ref"], r["rail"]],
            evidence=dict(rated_V=r["rated_V"], rated_source=r.get("rated_source"), rail_V=r["rail_V"],
                          rail_V_source=r.get("rail_V_source"), rail_V_interval=r.get("rail_V_interval"),
                          doubts=r.get("doubts") or None, source="haslam.circuit brief"),
            fix=f"Fit a part rated above {r['rail_V']:g} V (with margin: 1.5-2x for class-2 ceramics), or "
                "correct the part's value / Voltage field or the rail's voltage."))
    return out


def _voltage_hazards(rules, brief, board):
    """Nets haslam.circuit puts above HV_VOLTS whose class clearance is below IPC-2221B B2 for the
    voltage to the lowest net on the board (register RC10). A custom rule naming the net or its
    class with a clearance at least that large clears the flag."""
    nets = (brief or {}).get("nets") or {}
    volts = {n: d.get("volts") for n, d in nets.items() if isinstance(d, dict) and d.get("volts") is not None}
    if not volts:
        return []
    low = min(0.0, min(volts.values()))
    classes = getattr(rules, "netclasses", None) or {}
    board_nets = getattr(board, "nets", None) or {}
    custom = getattr(rules, "custom", None) or []
    out = []
    for n, v in sorted(volts.items()):
        dv = max(abs(v), abs(v - low))
        if dv <= HV_VOLTS:
            continue
        need = ipc2221b_spacing(dv, external=True)
        bn = board_nets.get(n)
        cls = getattr(bn, "netclass", None) or "Default"
        nc = classes.get(cls) or classes.get("Default")
        have = max(getattr(nc, "clearance", None) or 0.0, getattr(rules, "clearance", 0.0) or 0.0)
        if have + 1e-9 >= need:
            continue
        if any(c.get("type") == "clearance" and (c.get("min") or 0) + 1e-9 >= need
               and (n in (r.get("condition") or "") or cls in (r.get("condition") or ""))
               for r in custom for c in r.get("constraints") or []):
            continue
        out.append(H.make("hv_clearance_below_ipc", "warn", "safety",
                          f"Net {n} is believed to carry about {dv:g} V, but its net class '{cls}' allows "
                          f"{have:g} mm clearance; IPC-2221B asks {need:g} mm on uncoated outer layers.",
                          objects=[n, f"netclass {cls}"],
                          evidence=dict(volts=round(dv, 2), clearance_mm=have, ipc2221b_b2_mm=round(need, 3),
                                        ipc2221b_b1_mm=round(ipc2221b_spacing(dv, external=False), 3),
                                        volts_source="haslam.circuit brief (inferred)",
                                        limit_source="IPC-2221B Table 6-1 B2 (functional, not safety)"),
                          fix=f"Put {n} in a net class with at least {need:g} mm clearance (mains or user-touchable "
                              "circuits need the safety standard's creepage and clearance instead), or confirm the "
                              "voltage is lower."))
    return out


# ---- the recheck: one DRC with the safety checks forced on ------------------------------

def forced_project(pro):
    """A copy of a .kicad_pro dict with every DRC_CHECKS check at least at required_severity."""
    pro = json.loads(json.dumps(pro or {}))
    ds = pro.setdefault("board", {}).setdefault("design_settings", {})
    sev = ds.setdefault("rule_severities", {})
    for k in DRC_CHECKS:
        need = required_severity(k)
        have = sev.get(k, KICAD_DEFAULTS.get(k, "error"))
        if _RANK.get(have, 2) < _RANK[need]:
            sev[k] = need
    return pro


def _objects(items):
    nets, refs = [], []
    for it in items or []:
        d = it.get("description") or ""
        nets += [n for n in item_nets(d) if n not in nets]
        r = item_ref(d)
        if r and r not in refs:
            refs.append(r)
    return refs + nets


def drc_hazards(report, severities=None, unconnected=None):
    """Hazards from a DRC JSON report (kicad-cli drc.v1), one per check type with its count,
    the objects involved, and a few locations. `severities` (the project's) go into the
    evidence, so the caller sees which findings the project would have hidden."""
    severities = severities or {}
    groups = {}
    for v in report.get("violations") or []:
        t = v.get("type")
        if t not in DRC_CHECKS or v.get("excluded"):
            continue
        groups.setdefault(t, []).append(v)
    unc = report.get("unconnected_items") or []
    if unc:
        groups["unconnected_items"] = unc
    out = []
    for t, vs in groups.items():
        hs, cat, what, fix = DRC_CHECKS[t]
        objs = []
        for v in vs:
            for o in _objects(v.get("items")):
                if o not in objs:
                    objs.append(o)
        n = len(vs)
        if t == "unconnected_items":
            n = report.get("unconnected_count", n) if unconnected is None else unconnected
        proj = severities.get(t, KICAD_DEFAULTS.get(t, "error"))
        hidden = _RANK.get(proj, 2) < _RANK["error"] and hs == "block"
        locs = []
        for v in vs[:3]:
            p = ((v.get("items") or [{}])[0]).get("pos") or {}
            if "x" in p:
                locs.append([round(p["x"], 3), round(p["y"], 3)])
        ev = dict(count=n, project_severity=proj, example=(vs[0].get("description") or "")[:160])
        if locs:
            ev["at_mm"] = locs
        if hidden:
            ev["hidden_by_project"] = True
        out.append(H.make(f"drc_{t}", hs, cat,
                          f"{n} x {what}" + (f" (the project sets this check to {proj}, so KiCad's own DRC would "
                                             "not call it an error)" if hidden else "") + ".",
                          objects=objs, evidence=ev, fix=fix))
    return out


def recheck(output, project_board=None, timeout=None, workdir=None, log=None):
    """(hazards, meta): one kicad-cli DRC of `output` with `project_board`'s project files
    (default: the ones beside `output`), forced to the safety severities. meta records what
    ran: seconds, forced checks, or why it was skipped (no KiCad, a DRC failure: then a
    `recheck_failed` hazard says the board is unverified)."""
    from haslam.route import drc as kdrc
    project_board = project_board or output
    meta = dict(ran=False)
    sev = project_severities(project_board)
    forced = downgraded(sev)
    meta["forced"] = sorted(forced)
    try:
        kdrc.kicad_cli()
    except Exception as e:      # noqa: BLE001
        meta["skipped"] = f"no kicad-cli: {str(e)[:120]}"
        return [H.make("recheck_unavailable", "warn", "data",
                       "KiCad was not available, so the board haslam wrote was not rechecked for shorts, "
                       "clearance and opens.", evidence=dict(reason=meta["skipped"]),
                       fix="Run kicad-cli pcb drc on the output before ordering.")], meta
    own = workdir is None
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-recheck-"))
    t0 = time.monotonic()
    try:
        staged = kdrc.stage_board(output, project_board, wd)
        pro_path = staged.with_suffix(".kicad_pro")
        try:
            pro = json.loads(pro_path.read_text(encoding="utf-8")) if pro_path.exists() else {}
        except ValueError:
            pro = {}
        pro_path.write_text(json.dumps(forced_project(pro), indent=1))
        rep = kdrc.run(staged, wd / "drc.json", timeout=timeout)
    except Exception as e:      # noqa: BLE001 - a recheck that fails must say so, not raise
        meta.update(seconds=round(time.monotonic() - t0, 1), error=f"{type(e).__name__}: {str(e)[:160]}")
        if log:
            log(f"recheck failed: {meta['error']}")
        return [H.make("recheck_failed", "warn", "data",
                       "The independent DRC recheck of the output board failed, so shorts, clearance and "
                       "opens hidden by the project's severities are unverified.", evidence=dict(error=meta["error"]),
                       fix="Run kicad-cli pcb drc on the output with the checks set to error.")], meta
    finally:
        if own:
            shutil.rmtree(wd, ignore_errors=True)
    meta.update(ran=True, seconds=round(time.monotonic() - t0, 1))
    hz = drc_hazards(rep, sev)
    meta["counts"] = {h["code"]: h["evidence"]["count"] for h in hz}
    if log:
        log(f"recheck: {len(hz)} hazard types in {meta['seconds']}s (forced {','.join(meta['forced']) or 'none'})")
    return hz, meta


def board_hazards(output, project_board=None, brief=None, board=None, drc=True, timeout=None, log=None):
    """(hazards, meta) for a board haslam wrote: static_hazards of the project, plus recheck."""
    project_board = project_board or output
    out = []
    try:
        out += static_hazards(project_board, brief=brief, board=board)
    except Exception as e:      # noqa: BLE001
        out.append(H.make("static_hazards_failed", "info", "data", f"Static project checks failed: {e}"))
    meta = dict(ran=False, skipped="off")
    if drc and output and Path(output).exists():
        hz, meta = recheck(output, project_board, timeout=timeout, log=log)
        out += hz
    return out, meta


def edge_hazards(board, brief=None):
    """haslam.circuit.edges.long_net_hazards on a written board: nets whose driver-to-load delay is over t_r/6 (info)
    or t_r/2 (warn). The brief is built from the board when the caller has none (or an older one without edges)."""
    try:
        from haslam.circuit import edges as E
        if not brief or not any(isinstance(d, dict) and 'edge' in d for d in (brief.get("nets") or {}).values()):
            from haslam.circuit.brief import build
            brief = build(board)
        return E.long_net_hazards(brief, board)
    except Exception as e:      # noqa: BLE001 - a report is always written
        return [H.make("edge_check_failed", "info", "data", f"Edge-rate lengths not checked: {e}"[:200])]


def final_summary(report):
    """The last DRC summary a haslam report carries for its output ({unconnected, by_type}), or None:
    the joint loop's final card, the bridge's (repair) final, critical routing's bridge."""
    for path in (("final",), ("repair", "final"), ("bridge", "repair", "final"), ("bridge", "final")):
        d = report
        for k in path:
            d = d.get(k) if isinstance(d, dict) else None
        if isinstance(d, dict) and ("by_type" in d or "errors_by_type" in d) and d.get("unconnected") is not None:
            return dict(unconnected=d.get("unconnected"), by_type=d.get("by_type") or d.get("errors_by_type") or {},
                        path=".".join(path))
    return None


def summary_hazards(report, skip=()):
    """Hazards from the report's own final DRC summary (counts only, the project's severities):
    the fallback when the recheck did not run."""
    fs = final_summary(report)
    if fs is None:
        return []
    by = dict(fs["by_type"])
    if fs["unconnected"] and "unconnected_items" not in skip:
        by["unconnected_items"] = fs["unconnected"]
    out = []
    for t, n in sorted(by.items()):
        if t not in DRC_CHECKS or t in skip or not n:
            continue
        hs, cat, what, fix = DRC_CHECKS[t]
        out.append(H.make(f"drc_{t}", hs, cat, f"{n} x {what}.", evidence=dict(count=n, source=f"report {fs['path']} "
                                                                                "(haslam's own DRC, project severities)"),
                          fix=fix))
    return out


def return_path_hazards(board, brief=None, deadline=None):
    """haslam.physics.return_path on a routed board: voids under a net, layer changes without a return via or
    across reference nets, judged at each net's edge rate. Returns (hazards, summary or None). Skipped (and said
    so) when the board has no zone with a net, or when neither the run's `deadline` nor its wall room
    (haslam.budget.room) leaves the check its own need (return_path_need; the analysis has no deadline inside)."""
    try:
        if not any(getattr(z, "net", "") for z in board.zones):
            return [], dict(skipped="no zone with a net: no reference plane to judge")
        left = None if deadline is None else own_left(deadline, return_path_need(board))
        if left is not None and left < return_path_need(board):
            return ([H.make("return_path_skipped", "info", "data", f"Return paths not checked: {left:.0f} s left")],
                    dict(skipped="time"))
        from haslam.physics import return_path as RP
        if not brief or not any(isinstance(d, dict) and 'edge' in d for d in (brief.get("nets") or {}).values()):
            from haslam.circuit.brief import build
            brief = build(board)
        res = RP.analyze(board, brief=brief)
        return RP.hazards(res), dict(res["summary"], findings=res["findings"][:40])
    except Exception as e:      # noqa: BLE001 - a report is always written
        return ([H.make("return_path_failed", "info", "data", f"Return paths not checked: {e}"[:200])],
                dict(error=f"{type(e).__name__}: {e}"[:200]))


def recheck_need(output):
    """Seconds of budget the recheck needs: one KiCad DRC of `output` (haslam.route.drc.need_s)."""
    from haslam.route import drc as kdrc
    return kdrc.need_s(output)


# The return-path check's need (haslam.budget.NEEDS row form: coef, feature, exponent, q95 of measured / fit): the
# brief, KiCad's refill and the analysis took coef * pads ** exponent seconds, fitted 2026-12-17 on 28 stored outputs
# (34-4,897 pads, a timed haslamq job, measured = the larger of wall and counted seconds; median 5.6 s, max 115 s)
RP_NEED = (0.3763, "pads", 0.545, 2.71)


def return_path_need(board):
    """Seconds of budget the return-path check needs on `board` (a haslam.board Board): its RP_NEED row."""
    coef, _feature, exp_, q = RP_NEED
    pads = sum(len(getattr(f, "pads", None) or ()) for f in getattr(board, "footprints", None) or ())
    return coef * max(1.0, float(pads)) ** exp_ * q


def own_left(deadline, need, wall_need=None):
    """Seconds a closing check may use: what the run's `deadline` (a haslam.budget.now() value) leaves, or its own
    `need` when that is more and the run's wall limits (haslam.budget.room, wall seconds) hold it in wall seconds:
    `wall_need`, else `need` at the wall per counted second this run has measured (haslam.budget.wall_rate). So a run
    whose stages used its time is still checked instead of the check getting only what they left."""
    left = budget.clock().left(deadline)
    if wall_need is None:
        wall_need = float(need) * budget.wall_rate(min_s=need)
    if left < need and budget.room() >= wall_need:
        return float(need)
    return left


# kinds of output: what the recheck leaves out. A placement is not routed: its opens and the
# stubs of moved parts are the router's job, not a hazard of the placement.
SKIP_BY_KIND = dict(place=("unconnected_items", "track_dangling", "via_dangling"))


def add_arguments(ap):
    """--recheck on|off|auto for a CLI that writes a board (auto: when kicad-cli is found)."""
    ap.add_argument("--recheck", default="auto", choices=("auto", "on", "off"),
                    help="independent KiCad DRC of the output with the safety checks forced on; findings go to "
                         "the report's hazards (auto: when kicad-cli is found and time is left)")
    ap.add_argument("--fail-on", default="none", choices=("none", "block", "warn"),
                    help="exit 4 when the command would otherwise exit 0 but the report's hazards hold one at this "
                         "severity or worse (block: the board would not work or not be buildable); default none: "
                         "hazards are reported only")


HAZARD_EXIT = 4


def exit_status(report, a, code):
    """`code`, or HAZARD_EXIT when it is 0 and the report's hazard_summary holds a hazard at or above
    a.fail_on (none|block|warn). Before, hazards changed no exit status: a caller that read only the
    status shipped a board its own report blocked (docs/research/physics-coverage-2612.md)."""
    level = getattr(a, "fail_on", "none")
    s = (report or {}).get("hazard_summary") or {}
    if code != 0 or level == "none":
        return code
    if s.get("block", 0) > 0 or (level == "warn" and s.get("warn", 0) > 0):
        return HAZARD_EXIT
    return code


def finish(report, output=None, project_board=None, kind="route", mode="auto", deadline=None, brief=None,
           board=None, log=None):
    """Close `report` for the LLM: static project hazards, the forced-severity recheck of
    `output` (mode on|auto|off; within `deadline`, a haslam.budget.now() value), then
    haslam.hazards.finalize (nested lists hoisted, flags derived, capped, summary). The
    recheck's meta goes to report["recheck"]. Never raises: a report is always written."""
    extra = []
    project_board = project_board or output
    try:
        if project_board:
            extra += static_hazards(project_board, brief=brief, board=board)
    except Exception as e:      # noqa: BLE001
        extra.append(H.make("static_hazards_failed", "info", "data", f"Static project checks failed: {e}"[:200]))
    meta = dict(ran=False)
    try:
        if mode == "off" or not output:
            meta["skipped"] = "off" if mode == "off" else "no output"
        elif not Path(output).exists():
            meta["skipped"] = "no output board"
        else:
            need = recheck_need(output)
            from haslam.route import drc as kdrc
            left = None if deadline is None else own_left(deadline, need, kdrc.wall_need_s(output))
            if left is not None and left < need and mode != "on":
                meta["skipped"] = f"time ({left:.0f} s left)"
                hidden = {k: v for k, v in downgraded(project_severities(project_board)).items()
                          if DRC_CHECKS[k][0] != "info"}
                extra.append(H.make("recheck_skipped", "warn" if hidden else "info", "data",
                                    "No time was left to recheck the output board with the safety checks forced on"
                                    + ("; the project downgrades " + ", ".join(sorted(hidden)) + ", so violations "
                                       "of those are unverified." if hidden else
                                       "; the project downgrades none of them, so haslam's own DRC counts stand."),
                                    objects=sorted(hidden), evidence=dict(seconds_left=round(left, 1)),
                                    fix="Run again with --recheck on, or run kicad-cli pcb drc with the checks set "
                                        "to error."))
            else:
                timeout = budget.wall_timeout(None if left is None else max(need, left))
                hz, meta = recheck(output, project_board, timeout=timeout, log=log)
                skip = {f"drc_{t}" for t in SKIP_BY_KIND.get(kind, ())}
                extra += [h for h in hz if h["code"] not in skip]
    except Exception as e:      # noqa: BLE001
        meta = dict(ran=False, error=f"{type(e).__name__}: {e}"[:200])
    if not meta.get("ran"):
        extra += summary_hazards(report, skip=SKIP_BY_KIND.get(kind, ()))
    out_board = None
    if output and Path(output).exists():
        try:
            from haslam.board.kicad_file import load as load_board
            out_board = load_board(output)
        except Exception as e:      # noqa: BLE001 - a report is always written
            extra.append(H.make("output_load_failed", "info", "data", f"Output board not read back: {e}"[:200]))
    if kind == "route" and out_board is not None:
        try:
            from haslam.route.pairs import hazards as pair_hazards
            extra += pair_hazards(out_board)
        except Exception as e:      # noqa: BLE001 - a report is always written
            extra.append(H.make("pair_check_failed", "info", "data", f"Pair coupling not checked: {e}"[:200]))
    if out_board is not None:
        extra += edge_hazards(out_board, brief)
    if kind == "route" and out_board is not None:
        hz, rp = return_path_hazards(out_board, brief, deadline)
        extra += hz
        report["return_path"] = rp
    report["recheck"] = meta
    return H.finalize(report, extra=extra)
