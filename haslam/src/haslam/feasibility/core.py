# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The feasibility check (see haslam.feasibility): findings, relaxations, report."""
from __future__ import annotations

import json
import math
import statistics
import time
from pathlib import Path

from shapely import STRtree
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam import hazards as H
from haslam.board import kicad_file as K
from haslam.route.critical_recheck import pad_poly
from haslam.board.geom import arc_points

from . import grids as G
from .rules import BoardRules

SCHEMA = "haslam.feasibility/1"
TOL = 1e-3          # mm: KiCad measures in nm; our arcs are inscribed polygons within 1 um (legalize.ARC_ERR)
MAX_OBJECTS = 12
OVERRIDES = "haslam-overrides.json"    # the record of rule changes beside a board (haslam.feasibility.overrides)


def _um(x):
    return round(math.floor(x * 1000 + 1e-6) / 1000, 3)


# ----------------------------------------------------------------------------- copper
def _pad_layers(pad, copper):
    ls = [l for l in pad.layers if l in copper]
    if pad.kind == "thru_hole" and len(ls) > 2:
        # inner annuli may be removed (KiCad's unused-layer removal): only the outer ones are certain
        ls = [l for l in ls if l in (copper[0], copper[-1])]
    return ls


def _npth_copper(pad):
    """An NPTH pad has copper when its pad is larger than its hole (KiCad's PAD::IsOnCopperLayer: a round or oval
    NPTH pad no larger than its hole, centred on it, has none); that ring belongs to no net."""
    if pad.shape not in ("circle", "oval") or tuple(pad.offset or (0.0, 0.0)) != (0.0, 0.0):
        return True
    hx, hy = pad.slot if pad.slot else (pad.drill, pad.drill)
    return not (pad.size[0] <= hx and (pad.shape == "circle" or pad.size[1] <= hy))


def pad_copper(board, copper, off_board=False):
    """[(geom, layer, net, fi, label, item kind)] of every copper pad (an NPTH pad's ring too, with no net), of the
    footprints on the board; off_board: also those a placement task has staged off it (their own pads keep their
    spacing wherever they are placed)."""
    out = []
    for fi, fp in enumerate(board.footprints):
        if not fp.on_board and not off_board:
            continue
        for k, pad in enumerate(fp.pads):
            if pad.kind == "np_thru_hole" and not _npth_copper(pad):
                continue
            for l in _pad_layers(pad, copper):
                try:
                    g = pad_poly(fp, pad, l)
                except Exception:   # noqa: BLE001 - a malformed pad is not this check's finding
                    continue
                if g is not None and not g.is_empty:
                    out.append((g, l, pad.net, fi, f"{fp.ref}.{pad.number}", "pad", k))
    return out


def track_copper(board, copper, locked_only=False):
    """[(geom, layer, net, None, label, item kind)] of the board's tracks and vias; locked_only: only the locked
    ones, the copper a routing task keeps (haslam.route.bridge exports them as fixed wiring; unlocked tracks and
    vias are wiring the router may rip up and lay again)."""
    out = []
    for ti, t in enumerate(board.tracks):
        if t.layer not in copper or (locked_only and not t.locked):
            continue
        # an arc as its polyline within TOL (inscribed: on the concave side it comes at most TOL closer to copper
        # than the arc, which the gap test allows); its three points as two chords would cut the corner
        pts = arc_points(t.start, t.mid, t.end, tol=TOL) if t.mid is not None else [t.start, t.end]
        g = LineString(pts).buffer(t.width / 2) if pts[0] != pts[-1] else Point(t.start).buffer(t.width / 2)
        out.append((g, t.layer, t.net, None, f"track {t.net}", "track", ti))
    for vi, v in enumerate(board.vias):
        if locked_only and not v.locked:
            continue
        g = Point(v.x, v.y).buffer(v.size / 2)
        for l in v.layers:
            if l in copper:
                out.append((g, l, v.net, None, f"via {v.net}", "via", vi))
    return out


def _item(br, board, rec):
    g, l, net, fi, label, kind, k = rec
    if kind == "pad":
        fp = board.footprints[fi]
        return br.pad_item(fp, fp.pads[k])
    if kind == "via":
        return br.via_item(net)
    return br.track_item(net, l)


def _close_pairs(items, cmax):
    """Pairs (a, b), a < b, of items on one layer within cmax of each other."""
    by = {}
    for n, it in enumerate(items):
        by.setdefault(it[1], []).append(n)
    for l, ns in by.items():
        geoms = [items[n][0] for n in ns]
        tree = STRtree(geoms)
        ia, ib = tree.query(geoms, predicate="dwithin", distance=cmax)
        for a, b in zip(ia.tolist(), ib.tolist()):
            if a < b:
                yield ns[a], ns[b]


def _cmax(br):
    r = br.board.rules
    cs = [r.clearance or 0.0] + [c.clearance or 0.0 for c in (r.netclasses or {}).values()]
    for rule in br.rb.rules:
        for c in rule.constraints:
            if c.type == "clearance" and c.min is not None:
                cs.append(min(c.min, 100.0))
    return max(cs) + TOL


def _kicad_skips(board, A, B):
    """Pairs of pads KiCad's copper clearance test leaves out (PAD::SameLogicalPadAs, net ties, jumpers): pads of
    one footprint with the same number (connected by definition, a no-net mounting hole's ring and its pads too),
    or in one of its net-tie or jumper pad groups."""
    if A[5] != "pad" or B[5] != "pad" or A[3] is None or A[3] != B[3]:
        return False
    fp = board.footprints[A[3]]
    na, nb = fp.pads[A[6]].number, fp.pads[B[6]].number
    if na and na == nb:
        return True
    return any(na in g and nb in g for g in (getattr(fp, "net_ties", None) or []) + (fp.jumpers or []))


def _gaps(br, board, items, keep):
    """[(gap, required, a, b)] of the pairs `keep(a, b)` allows, of different nets, closer than the rules
    require (gap 0: touching). Copper of no net (an NPTH pad's ring, a pad with no net) differs from every other
    item, another of no net too, as in KiCad's DRC."""
    out = []
    cmax = _cmax(br)
    for a, b in _close_pairs(items, cmax):
        A, B = items[a], items[b]
        if (A[2] and A[2] == B[2]) or not keep(A, B) or _kicad_skips(board, A, B):
            continue
        gap = A[0].distance(B[0])
        req = br.clearance(_item(br, board, A), _item(br, board, B), A[1])
        if gap < req - TOL:
            out.append((gap, req, A, B))
    return out


# ----------------------------------------------------------------------------- findings
def finding(code, severity, category, message, objects=(), evidence=None, relaxations=None, proof=True,
            needs_decision=None, assumed=None, fix=None):
    f = dict(code=code, severity=severity, category=category, proof=proof,
             needs_decision=(severity == "block") if needs_decision is None else needs_decision,
             message=message, objects=list(objects)[:MAX_OBJECTS], evidence=evidence or {},
             relaxations=relaxations or [])
    if len(objects) > MAX_OBJECTS:
        f["objects_more"] = len(objects) - MAX_OBJECTS
    if assumed:
        f["assumed"] = assumed
    if fix:
        f["fix"] = fix
    return f


def _relax(br, rule, value, param, **extra):
    r = dict(rule=rule, value=value)
    if value is not None:
        r.update(br.label(param, tuple(value) if isinstance(value, list) else value))
    r.update(extra)
    return r


def _uuid(board, it):
    """The uuid the board file gives a copper item ('' when it has none)."""
    kind, k = it[5], it[6]
    if kind == "pad":
        return board.footprints[it[3]].pads[k].uuid
    return (board.tracks if kind == "track" else board.vias)[k].uuid if k is not None else ""


def _sev(board, gs):
    """The severity of pairs of copper the task fixes relative to each other. Such a violation is in the input by
    construction, so KiCad's DRC of the input lists it, and a scorer that takes the input's violations off an
    output's (haslambench score 16: the same type between the same items by uuid) counts none of them against a
    layout. They are reported (warn), not a stop: no layout removes them, and for a user's board they are a defect
    to fix in the source, not a reason to refuse the run. They block only where that match cannot exist: an item
    without a uuid in the file (KiCad gives it a new one at every load). Where a DRC report stops listing a type at
    its cap, the scorer records what it cannot inherit itself (haslambench score.blocking_errors)."""
    return "block" if any(not _uuid(board, g[2]) or not _uuid(board, g[3]) for g in gs) else "warn"


def spacing_findings(br, board, movable):
    """Check 1 and 4: different-net copper fixed relative to each other, closer than the clearance or touching."""
    copper = br.copper
    items = pad_copper(board, copper, off_board=True) + track_copper(board, copper, locked_only=True)
    off = {fi for fi, fp in enumerate(board.footprints) if not fp.on_board}

    def fixed(A, B):
        # a footprint's own pads are fixed to each other wherever it is (a placement task stages its parts off
        # the board); between parts, only where both are on the board and neither moves
        if A[3] is not None and A[3] == B[3]:
            return True
        return (A[3] is None or (A[3] not in movable and A[3] not in off)) and \
            (B[3] is None or (B[3] not in movable and B[3] not in off))
    gaps = _gaps(br, board, items, fixed)
    out = []
    touch_fp = [g for g in gaps if g[0] <= TOL and g[2][3] is not None and g[2][3] == g[3][3]]
    touch_in = [g for g in gaps if g[0] <= TOL and not (g[2][3] is not None and g[2][3] == g[3][3])]
    close = [g for g in gaps if g[0] > TOL]

    def objs(gs):
        seen = []
        for g in gs:
            for x in (g[2][4], g[3][4]):
                if x not in seen:
                    seen.append(x)
        return seen

    def where(gs):
        return [dict(a=g[2][4], b=g[3][4], net_a=g[2][2], net_b=g[3][2], layer=g[2][1], gap=round(g[0], 4),
                     required=round(g[1], 4), at=[round(v, 3) for v in g[2][0].centroid.coords[0]])
                for g in sorted(gs, key=lambda g: g[0])[:5]]
    if touch_fp:
        refs = sorted({board.footprints[g[2][3]].ref for g in touch_fp})
        out.append(finding(
            "footprint_pads_overlap", _sev(board, touch_fp), "data",
            f"{len(touch_fp)} pair(s) of pads of different nets overlap inside one footprint ({', '.join(refs[:6])}"
            f"{'...' if len(refs) > 6 else ''}): a short in the footprint itself, typically an import defect "
            f"(a converted footprint whose pads were placed on top of each other). No layout can separate them.",
            objs(touch_fp), dict(pairs=len(touch_fp), footprints=refs, where=where(touch_fp)),
            fix="correct the footprint (pad positions or layers) or its pads' nets in the source; then check again"))
    if touch_in:
        out.append(finding(
            "input_short", _sev(board, touch_in), "electrical",
            f"{len(touch_in)} pair(s) of fixed copper items of different nets already touch in the input (parts the "
            f"task does not move, or copper it keeps): a short no routing removes.",
            objs(touch_in), dict(pairs=len(touch_in), where=where(touch_in)),
            fix="move the fixed parts or remove the fixed copper that shorts; then check again"))
    if close:
        counted = br.counted("clearance")
        gs = [g[0] for g in close]
        gmin, gmed = min(gs), statistics.median(gs)
        req = max(g[1] for g in close)
        intra = [g for g in close if g[2][3] is not None and g[2][3] == g[3][3]]
        relax = [_relax(br, "clearance", _um(gmin), "space", scope="board (net classes and board minimum)",
                        kicad="Board Setup > Net Classes: clearance (and Constraints: minimum clearance)")]
        fps = {}
        for g in intra:
            ref = board.footprints[g[2][3]].ref
            fps[ref] = min(fps.get(ref, 9.9), g[0])
        for ref, v in sorted(fps.items(), key=lambda kv: kv[1])[:6]:
            relax.append(_relax(br, "clearance", _um(v), "space", scope=f"inside footprint {ref}",
                                kicad=f"(rule \"{ref} pads\" (condition \"A.Reference == '{ref}' && B.Reference == '{ref}'\") "
                                      f"(constraint clearance (min {_um(v)}mm)))"))
        sev = _sev(board, close) if counted else "info"
        out.append(finding(
            "pad_spacing_below_clearance", sev, "manufacturing",
            f"{len(close)} pair(s) of fixed copper items of different nets are closer than the clearance the rules "
            f"require (up to {req:.3f} mm): gaps from {gmin:.4f} mm, median {gmed:.4f} mm"
            + (f"; {len(intra)} of them inside one footprint" if intra else "")
            + (". Whatever the router does, KiCad's DRC reports them; under these rules the board cannot pass"
               + (" (fixed in the input, so the input's own DRC has them too: a scorer that takes the input's "
                  "violations off counts none against a layout)" if sev == "warn" else "") + "."
               if counted else ". The project does not count clearance as an error, so they do not fail its DRC."),
            objs(close), dict(pairs=len(close), min_gap=round(gmin, 4), median_gap=round(gmed, 4),
                              required=round(req, 4), inside_one_footprint=len(intra), where=where(close),
                              clearance_severity=br.severities.get("clearance", "error")),
            relax, fix="decide whether the fab builds the smaller clearance (relaxations); lower the rule to it, "
                       "or move the fixed parts / change the footprints, then check again"))
    if movable and counted_any(br):
        # parts the task moves, where the input puts them (a human placement as the start): not a proof (the placer
        # may spread them), but the spacing the design was drawn to, and the clearance that would admit it
        moved = [g for g in _gaps(br, board, items, lambda A, B: not fixed(A, B)
                                  and board.footprints[A[3]].on_board and board.footprints[B[3]].on_board)
                 if g[0] > TOL]
        if moved:
            gs = sorted(g[0] for g in moved)
            req = max(g[1] for g in moved)
            out.append(finding(
                "placed_pads_below_clearance", "warn", "manufacturing",
                f"Where the input places the parts the task moves, {len(moved)} pair(s) of pads of different parts "
                f"are closer than the clearance ({req:.3f} mm): gaps from {gs[0]:.4f} mm, median "
                f"{statistics.median(gs):.4f} mm. The design was drawn to a smaller clearance than the board's rules; "
                f"the placer must spread these parts (more board area, longer nets) or the rule is too strict for "
                f"this design.", objs(moved),
                dict(pairs=len(moved), min_gap=round(gs[0], 4), median_gap=round(statistics.median(gs), 4),
                     p10_gap=round(gs[len(gs) // 10], 4), required=round(req, 4), where=where(moved)),
                [_relax(br, "clearance", _um(gs[0]), "space", scope="board",
                        note="admits the input placement's gaps")],
                proof=False, needs_decision=True,
                assumed=dict(what="the input placement shows the spacing the design intends",
                             basis="measured on the input's own part positions; the placer may move them apart"),
                fix="decide whether the fab builds the smaller clearance; if so lower the rule to it, else accept a "
                    "spread placement"))
    return out


def counted_any(br):
    return br.counted("clearance")


def _grid_rules(br, pkg, need):
    """The loosest rule values among the package's leaving nets (a few representatives per net class)."""
    nets = sorted(set(need.values()))
    reps, seen = [], set()
    for n in nets:
        nc = br.netclass(n)
        if nc not in seen or len(reps) < 2:
            seen.add(nc)
            reps.append(n)
        if len(reps) >= 6:
            break
    fp = pkg["fp"]
    ball = {p.net: p for p, _ in pkg["pads"] if p.net}
    l = pkg["layer"]
    c_pt, c_tt, c_pv, c_vv, c_tv, hcl, w = [], [], [], [], [], [], []
    for a in reps:
        pa = br.pad_item(fp, ball[a]) if a in ball else None
        w.append(br.width_min(a, l)[0])
        for b in reps:
            if a == b and len(reps) > 1:
                continue
            ta, tb, va, vb = br.track_item(a, l), br.track_item(b, l), br.via_item(a), br.via_item(b)
            if pa is not None:
                c_pt.append(br.clearance(pa, tb, l))
                c_pv.append(br.clearance(pa, vb, l))
                hcl.append(br.hole_clearance(vb, pa, l))
            c_tt.append(br.clearance(ta, tb, l))
            c_vv.append(br.clearance(va, vb, l))
            c_tv.append(br.clearance(ta, vb, l))
    vias = [br.via_min(n) for n in reps]
    uvias = [br.via_min(n, micro=True) for n in reps]
    r = dict(w=min(w), c_pt=min(c_pt or c_tt), c_tt=min(c_tt), c_pv=min(c_pv or c_vv), c_vv=min(c_vv),
             c_tv=min(c_tv), hole_clr=min(hcl or [0.0]), h2h=br.hole_to_hole())
    return r, min(vias), min(uvias)


def _search(pred, hi, lo):
    """The largest x in [lo, hi] (micrometres) with pred(x) true, pred monotone (true below a threshold);
    None when pred(lo) is false."""
    lo_u, hi_u = math.ceil(lo * 1000 - 1e-6), math.floor(hi * 1000 + 1e-6)
    if lo_u > hi_u or not pred(lo_u / 1000):
        return None
    while lo_u < hi_u:
        mid = (lo_u + hi_u + 1) // 2
        if pred(mid / 1000):
            lo_u = mid
        else:
            hi_u = mid - 1
    return lo_u / 1000


def grid_findings(br, board, outside_nets, zone_nets):
    """Check 2: ball grids (haslam.feasibility.grids)."""
    polys = {}
    for fi, fp in enumerate(board.footprints):
        for k, pad in enumerate(fp.pads):
            if pad.kind == "smd":
                ls = [l for l in pad.layers if l in br.copper]
                if len(ls) == 1:
                    try:
                        polys[(fi, k)] = pad_poly(fp, pad, ls[0])
                    except Exception:   # noqa: BLE001
                        pass
    out, info = [], []
    for pkg in G.packages(board, polys):
        fp = pkg["fp"]
        outside = {n for n in outside_nets.get(pkg["fi"], ())}
        need = G.demand(pkg, outside, zone_nets)
        if not need:
            continue
        geo = G.geometry(pkg)
        r, via, uvia = _grid_rules(br, pkg, need)
        thr = [("through", via[0], via[1], True)]
        ev = G.evaluate(pkg, geo, need, r, thr)
        rec = dict(ref=fp.ref, pitch=round(geo["p"], 4), ball=round(geo["d"], 4), balls=len(pkg["pads"]),
                   leaving=len(need), case=ev.get("case"), tracks_between_balls=ev.get("O_ball"))
        info.append(rec)
        if not ev["blocked"]:
            continue
        D, d = via[0], via[1]
        ann = max(0.0, (D - d) / 2)
        fD, fd = br.floor["via"]

        def ok(**ch):
            rr = dict(r)
            if "c" in ch:
                for k in ("c_pt", "c_tt", "c_pv", "c_vv", "c_tv"):
                    rr[k] = min(rr[k], ch["c"])
            if "w" in ch:
                rr["w"] = min(rr["w"], ch["w"])
            vD = ch.get("D", D)
            vd = ch.get("d", d if "D" not in ch else max(fd, min(d, vD - 2 * ann)))
            return not G.evaluate(pkg, geo, need, rr, [("through", vD, vd, True)])["blocked"]
        relax = []
        cmin = max(br.floor["space"], 0.0)
        c_cur = max(r["c_pt"], r["c_tt"], r["c_pv"], r["c_vv"], r["c_tv"])
        v = _search(lambda x: ok(c=x), c_cur, cmin)
        relax.append(_relax(br, "clearance", v, "space", scope=f"{fp.ref}'s field", clears=v is not None,
                            note=None if v is not None else
                            f"not even at {br.prof['name']}'s finest clearance ({cmin} mm)"))
        v = _search(lambda x: ok(D=x), D, fD)
        if v is not None:
            vd = max(fd, min(d, v - 2 * ann))
            relax.append(_relax(br, "via (diameter/drill)", [v, round(vd, 3)], "via", scope=f"{fp.ref}'s balls",
                                clears=True, via_in_pad=ev.get("case", "").startswith("in-pad")))
        else:
            relax.append(dict(rule="via (diameter/drill)", value=None, clears=False,
                              note=f"no through via down to {br.prof['name']}'s finest ({fD}/{fd} mm) is enough"))
        v = _search(lambda x: ok(w=x), r["w"], br.floor["track"])
        if v is not None and v < r["w"] - 1e-9:
            relax.append(_relax(br, "track width", v, "track", scope=f"{fp.ref}'s field", clears=True))
        from haslam.route import fab as F
        for cls, lim in F.classes(br.prof, br.nlay):
            ch = dict(c=lim["space"], w=lim["track"], D=lim["via"][0], d=lim["via"][1])
            if ok(**ch):
                relax.append(dict(rule=f"all of {br.prof['name']}'s {cls} class (track {lim['track']}, space "
                                       f"{lim['space']}, via {lim['via'][0]}/{lim['via'][1]} mm"
                                       + (", via in pad" if ev.get("case", "").startswith("in-pad") else "") + ")",
                                  value=ch, fab=br.prof["name"], fab_class=cls, fab_cost=lim.get("cost"),
                                  clears=True))
                break
        # microvias: blind, from the ball layer to the next layer, in the pad
        um = G.evaluate(pkg, geo, need, r, [("micro", uvia[0], uvia[1], True)])
        mfit = (um.get("vias") or [{}])[0]
        if mfit.get("pad") or mfit.get("site"):
            cu = br.copper
            nxt = cu[1] if pkg["layer"] == cu[0] else cu[-2]
            relax.append(dict(rule=f"microvia {uvia[0]}/{uvia[1]} mm {'in the pad' if mfit.get('pad') else 'at the site'}"
                                   f" from {pkg['layer']} to {nxt} (an HDI stack-up: laser microvias, then blind or "
                                   f"buried vias)", value=[uvia[0], uvia[1]], clears=None,
                              fab=br.prof["name"], fab_class=br.label("via", (uvia[0], uvia[1]))["fab_class"] or "hdi",
                              fab_cost="HDI: laser microvias, filled and capped in the pad; more cost and lead time",
                              tool_supported=False,
                              note="haslam's routers lay through vias only: a board that needs this is for a "
                                   "router with blind/buried/micro via support (stack-up and rules changed)"))
        thr_ok = [x for x in relax if x.get("clears") and "microvia" not in x.get("rule", "")]
        has_micro = any("microvia" in x.get("rule", "") for x in relax)
        if thr_ok:
            best = min(thr_ok, key=lambda x: ("standard", "advanced", "hdi", None).index(x.get("fab_class")))
            need_tech = (f"through vias under finer rules (cheapest: {best['rule']} {best.get('value') if not isinstance(best.get('value'), dict) else ''}"
                         f"{', ' + best['fab'] + ' ' + str(best.get('fab_class')) if best.get('fab') else ''}; this check then "
                         f"proves nothing, the route stage's LP certificate counts the escapes)"
                         + (" or microvia-in-pad (HDI)" if has_micro else ""))
        else:
            need_tech = "microvia-in-pad (HDI) or blind/buried vias" if has_micro else "a different package or stack-up"
        ev_out = dict(rec, short=ev["short"], must_via_groups=ev.get("must_via"), must_via_balls=ev.get("must_via_balls"),
                      rules=dict({k: round(v_, 4) for k, v_ in r.items()}, via=list(via[:2]), via_source=via[2],
                                 width_source=br.width_min(next(iter(need.values())), pkg["layer"])[1]),
                      site_room=round(geo["r_site"], 4), neighbour_room=round(geo["g_n"], 4),
                      vias=ev.get("vias"), via_technology_needed=need_tech)
        out.append(finding(
            "ball_grid_cannot_escape", "block", "manufacturing",
            f"{fp.ref} ({len(pkg['pads'])} balls, {geo['p']:.3f} mm pitch, {geo['d']:.3f} mm balls): {ev['why']}. "
            f"Needs {need_tech}.", [fp.ref], ev_out, relax,
            fix="choose a relaxation (rules or stack-up) the fab builds, change the board's rules, check again"))
    return out, info


def _escape_need(board, outside, fi, pad):
    """Whether a pad must be reached by copper laid in the task: its net has copper outside its footprint, or another
    pad of the footprint with another number."""
    if not pad.net:
        return False
    if pad.net in outside.get(fi, ()):
        return True
    return any(q.net == pad.net and q.number != pad.number for q in board.footprints[fi].pads)


def _touch_free(P, obstacles, r):
    """Whether some disc of radius r touches the pad P while every obstacle (geometry, clearance) keeps its
    clearance: the region within r of P less the regions within r + clearance of each obstacle is not empty. A
    track of width 2r (or a via of diameter 2r) that reaches P has its end in that region, so where it is empty no
    copper laid under these rules can reach P."""
    region = P.buffer(r)
    if not obstacles:
        return True
    cut = unary_union([g.buffer(r + c - TOL) for g, c in obstacles])
    return not region.difference(cut).is_empty and region.difference(cut).area > TOL * TOL


def escape_findings(br, board, movable, outside, skip_refs=()):
    """Check 5: pins no copper can reach under the board's own rules. A pad of net N that must be reached (its net
    has copper elsewhere) is reached by a track (on one of its layers) or a through via touching it. The narrowest
    track the rules allow (the board minimum or a custom track_width rule) has to touch the pad while keeping, from
    every copper item of another net fixed relative to it (the footprint's own pads; on a part that does not move,
    every fixed item), the clearance the rules require between a track of N and that item (net classes, custom
    rules). Where no point allows that, and no through via of the smallest legal size fits either, the pin cannot be
    connected without a DRC error, whatever the router does. It is the same physics as the ball-grid check (pitch,
    pad size, track width, clearances) for every part: fine-pitch leaded parts, QFNs, connectors. Parts whose grid
    finding already stops the board are left to it; pads whose net has a zone on the layer are left out (the pour
    may reach them)."""
    copper = br.copper
    items = pad_copper(board, copper, off_board=True) + track_copper(board, copper, locked_only=True)
    off = {fi for fi, fp in enumerate(board.footprints) if not fp.on_board}
    by_layer = {}
    for n, it in enumerate(items):
        by_layer.setdefault(it[1], []).append(n)
    trees = {l: STRtree([items[n][0] for n in ns]) for l, ns in by_layer.items()}
    zones = {}
    for z in board.zones:
        if z.net:
            for l in z.layers:
                zones.setdefault(l, set()).add(z.net)
    cmax = _cmax(br)

    def fixed_to(A, B):
        if A[3] is not None and A[3] == B[3]:
            return True
        return (A[3] is None or (A[3] not in movable and A[3] not in off)) and \
            (B[3] is None or (B[3] not in movable and B[3] not in off))

    def obstacles(A, l, reach, item_of):
        """[(geometry, clearance, legal)]: legal False where the item already breaks its own clearance to the pad
        (a violation fixed in the input, which the spacing check reports)."""
        ns = by_layer.get(l, [])
        out = []
        pa = _item(br, board, A)
        for j in trees[l].query(A[0], predicate="dwithin", distance=reach).tolist():
            B = items[ns[j]]
            if B is A or (B[2] and B[2] == A[2]) or not fixed_to(A, B) or _kicad_skips(board, A, B):
                continue
            ib = _item(br, board, B)
            legal = l != A[1] or A[0].distance(B[0]) >= br.clearance(pa, ib, l) - TOL
            out.append((B[0], br.clearance(item_of, ib, l), legal))
        return out

    via_cache = {}
    blocked = {}
    for A in items:
        if A[5] != "pad":
            continue
        fi, k = A[3], A[6]
        fp = board.footprints[fi]
        if fp.ref in skip_refs:
            continue
        pad = fp.pads[k]
        if not _escape_need(board, outside, fi, pad) or A[2] in zones.get(A[1], ()):
            continue
        w, wsrc = br.width_legal(A[2], A[1])
        r = w / 2
        tr = br.track_item(A[2], A[1], w)
        obs3 = obstacles(A, A[1], r + r + cmax, tr)
        obs = [(g, c) for g, c, _ in obs3]
        if not obs or min(A[0].distance(g) - c for g, c in obs) >= r:
            continue            # every point of the pad's edge leaves room for the track
        if _touch_free(A[0], obs, r):
            continue
        # a through via touching the pad (in it or beside it), clear of the copper on every layer
        D = via_cache.get(A[2])
        if D is None:
            D = via_cache[A[2]] = br.via_min(A[2])[0]
        vi = br.via_item(A[2])
        vobs3 = [o for l in copper if l in trees for o in obstacles(A, l, D + cmax, vi)]
        if _touch_free(A[0], [(g, c) for g, c, _ in vobs3], D / 2):
            continue
        # where only copper that already breaks its clearance to this pad (fixed in the input: an import defect, a
        # footprint drawn too tight) keeps the track and the via out, the pin follows from the input's own violation
        inherited = _touch_free(A[0], [(g, c) for g, c, ok_ in obs3 if ok_], r) or \
            _touch_free(A[0], [(g, c) for g, c, ok_ in vobs3 if ok_], D / 2)
        blocked.setdefault((fi, inherited), []).append(dict(A=A, w=w, wsrc=wsrc, obs=obs,
                                                            gap=min(A[0].distance(g) for g, _ in obs),
                                                            need=max(c for _, c in obs)))
    out = []
    for (fi, inherited), pins in sorted(blocked.items()):
        fp = board.footprints[fi]

        def ok(wx=None, cx=None):
            for p in pins:
                ob = p["obs"] if cx is None else [(g, min(c, cx)) for g, c in p["obs"]]
                if not _touch_free(p["A"][0], ob, (p["w"] if wx is None else min(wx, p["w"])) / 2):
                    return False
            return True
        w_cur = max(p["w"] for p in pins)
        c_cur = max(p["need"] for p in pins)
        relax = []
        v = _search(lambda x: ok(wx=x), w_cur, br.floor["track"])
        relax.append(_relax(br, "track width", v, "track", scope=f"tracks in {fp.ref}'s courtyard", clears=v is not None,
                            kicad=(f"(rule \"{fp.ref} pin tracks\" (condition \"A.insideCourtyard('{fp.ref}')\") "
                                   f"(constraint track_width (min {v}mm)))") if v is not None else None,
                            note=None if v is not None else f"not even at {br.prof['name']}'s finest track ({br.floor['track']} mm)"))
        v = _search(lambda x: ok(cx=x), c_cur, max(br.floor["space"], 0.0))
        relax.append(_relax(br, "clearance", v, "space", scope=f"copper in {fp.ref}'s courtyard", clears=v is not None,
                            kicad=(f"(rule \"{fp.ref} pin clearance\" (condition \"A.insideCourtyard('{fp.ref}') || "
                                   f"B.insideCourtyard('{fp.ref}')\") (constraint clearance (min {v}mm)))") if v is not None else None,
                            note=None if v is not None else f"not even at {br.prof['name']}'s finest clearance ({br.floor['space']} mm)"))
        from haslam.route import fab as F
        for cls, lim in F.classes(br.prof, br.nlay):
            if ok(wx=lim["track"], cx=lim["space"]):
                relax.append(dict(rule=f"{br.prof['name']}'s {cls} class in {fp.ref}'s courtyard (track {lim['track']}, "
                                       f"space {lim['space']} mm)", value=dict(w=lim["track"], c=lim["space"]),
                                  fab=br.prof["name"], fab_class=cls, fab_cost=lim.get("cost"), clears=True))
                break
        worst = min(pins, key=lambda p: p["gap"])
        names = [p["A"][4] for p in pins]
        out.append(finding(
            "pins_cannot_escape", "warn" if inherited else "block", "manufacturing",
            f"{len(pins)} pin(s) of {fp.ref} cannot be reached under the board's rules: the narrowest legal track "
            f"({worst['w']:.3f} mm, {worst['wsrc']}) cannot touch the pad and keep the required clearance (up to "
            f"{c_cur:.3f} mm) from the neighbouring pads ({worst['gap']:.4f} mm away), and no through via of the "
            f"smallest legal size fits beside or in it. No router can connect them without a DRC error."
            + (" It follows from fixed copper that already breaks its clearance to these pads in the input (reported "
               "by the spacing check): a defect of the input, reported, not a stop; no layout of it can be clean."
               if inherited else ""),
            names, dict(ref=fp.ref, pins=len(pins), names=names[:20], width=round(w_cur, 4),
                        width_source=worst["wsrc"], clearance=round(c_cur, 4), nearest_gap=round(worst["gap"], 4),
                        from_input_violation=inherited),
            relax, fix="relax the track width or clearance near the part (relaxations), or change the footprint, "
                       "then check again"))
    return out


def reference_findings(br, ref_board):
    """Check 3: where the human layout is closer than the task's clearance, and the gap it uses."""
    copper = br.copper
    items = pad_copper(ref_board, copper) + track_copper(ref_board, copper)
    gaps = _gaps(br, ref_board, items, lambda A, B: True)
    close = [g for g in gaps if g[0] > TOL]
    if not close:
        return [], dict(violations=0)
    gs = sorted(g[0] for g in close)
    kinds = {}
    for g in close:
        k = "-".join(sorted((g[2][5], g[3][5])))
        kinds[k] = kinds.get(k, 0) + 1
    ev = dict(violations=len(close), min_gap=round(gs[0], 4), median_gap=round(statistics.median(gs), 4),
              p10_gap=round(gs[len(gs) // 10], 4), required=round(max(g[1] for g in close), 4), by_kind=kinds)
    f = finding(
        "reference_below_clearance", "warn", "manufacturing",
        f"The human layout is closer than the task's clearance at {len(close)} place(s) ({kinds}): gaps from "
        f"{gs[0]:.4f} mm, median {ev['median_gap']:.4f} mm, against {ev['required']:.3f} mm. The design was drawn to "
        f"tighter rules than the task's; routing under the task's rules needs room the human did not leave.",
        [], ev, [_relax(br, "clearance", _um(gs[0]), "space", scope="board", note="the gap the human layout uses")],
        proof=False, needs_decision=True,
        assumed=dict(what="the human layout's gaps reflect the design's intended rules",
                     basis="measured on the reference layout; the source file's own rules decide if readable"))
    return [f], ev


def density_findings(br, board, movable):
    """Check 4 (placement): courtyard area of the parts on each side against the board's area."""
    if not movable or not br.counted("courtyards_overlap"):
        return []
    area = unary_union([p for p in board.outline if p is not None and not p.is_empty]).area if board.outline else 0
    if area <= 0:
        return []
    out = []
    for side in ("F", "B"):
        cy = [sum(g.area for g in fp.courtyard) for fp in board.footprints if fp.side == side and fp.on_board is not None]
        tot = sum(cy)
        if tot > area:
            out.append(finding(
                "courtyards_exceed_board", "warn", "assembly",
                f"The courtyards of the parts on side {side} cover {tot:.0f} mm2, more than the board's "
                f"{area:.0f} mm2: they cannot all lie on the board without overlapping (parts overhanging the edge "
                f"excepted).", [], dict(side=side, courtyard_mm2=round(tot, 1), board_mm2=round(area, 1)),
                proof=False, needs_decision=True,
                assumed=dict(what="every courtyard lies on the board", basis="parts may overhang the edge")))
    return out


def _draws_outline(path):
    """Whether the board file has any graphic on Edge.Cuts."""
    return any(type(g) is list and g and g[0] in K.GR_SHAPES and K.value(g, "layer") == "Edge.Cuts"
               for g in K.parse_board(Path(path).read_text(encoding="utf-8")))


def outline_findings(br, board):
    """A board whose file draws no outline: KiCad reports invalid_outline on every layout of it, and neither the
    board's area nor the copper-to-edge rule exists. A warning, not a stop: parts can still be placed and joined,
    but a benchmark task without an outline is defective input, not a method's failure."""
    if board.outline or any(fp.edge_cuts for fp in board.footprints) or _draws_outline(board.path):
        return []   # an outline with a gap is another defect, which KiCad may bridge
    return [finding("no_board_outline", "warn" if br.counted("invalid_outline") else "info", "data",
                    "Nothing is drawn on Edge.Cuts: the board's size is not stated, and KiCad's DRC reports "
                    "that on every layout.", needs_decision=True,
                    fix="state the outline (Edge.Cuts) from the design's mechanical data; do not derive it from the "
                        "copper")]


def _via_class_owner(board, cname):
    """The net class whose via sizes a (possibly composite, 'HS,Default') class takes: the first that sets them."""
    for p in cname.split(","):
        c = (board.rules.netclasses or {}).get(p)
        if c is not None and c.via_diameter is not None:
            return p
    return cname.split(",")[0]


def via_findings(br, board):
    """Check 2b (rules): each net class's via against the board's own via rules (hole size, annular ring, via
    diameter, as KiCad resolves them for a via of that class). A class via the rules refuse is an inconsistency in
    the task's rules, not an infeasibility: a legal via exists, the smallest one (from the same rules) is the
    proposed class via. A warning (needs a decision): a router that lays the class via as set makes every via of
    its nets a DRC error."""
    if br.nlay < 2:
        return []
    pads = {}
    for fp in board.footprints:
        for pad in fp.pads:
            if pad.net:
                pads[pad.net] = pads.get(pad.net, 0) + 1
    groups = {}     # one rule query per distinct via item (per net only where custom rules may name nets)
    for net, n in sorted(pads.items()):
        if n >= 2:
            it = br.via_item(net)
            groups.setdefault((br.netclass(net), br._key(it)), []).append(net)
    checks = dict(hole_size="drill_out_of_range", annular_width="annular_width", via_diameter="via_diameter")
    out, seen = [], set()
    for (cname, _), nets in sorted(groups.items(), key=lambda kv: kv[0][0]):
        nc = (board.rules.netclasses or {}).get(cname)
        D, d = (nc.via_diameter, nc.via_drill) if nc is not None else (None, None)
        if not D or not d:
            continue
        it = br.via_item(nets[0])
        dmin = min(c.min or 0.0 for c in br._eval("hole_size", it))
        Dmin = min(c.min or 0.0 for c in br._eval("via_diameter", it))
        amin = min(c.min or 0.0 for c in br._eval("annular_width", it, None, br.copper[0]))
        bad = []
        if d < dmin - TOL:
            bad.append(("hole_size", f"drill {d:.3f} mm < the minimum hole {dmin:.3f} mm"))
        if d >= D - TOL:
            bad.append(("annular_width", f"drill {d:.3f} mm is not smaller than the pad {D:.3f} mm"))
        elif (D - d) / 2 < amin - TOL:
            bad.append(("annular_width", f"annular ring {(D - d) / 2:.3f} mm < the minimum {amin:.3f} mm"))
        if D < Dmin - TOL:
            bad.append(("via_diameter", f"diameter {D:.3f} mm < the minimum {Dmin:.3f} mm"))
        if not bad or (cname, D, d, tuple(b[1] for b in bad)) in seen:
            continue
        seen.add((cname, D, d, tuple(b[1] for b in bad)))
        counted = [k for k, _ in bad if br.counted(checks[k])]
        LD, Ld, src = br.via_min(nets[0])
        owner = _via_class_owner(board, cname)
        relax = [_relax(br, "netclass_via", [LD, Ld], "via", scope=f"netclass:{owner}", clears=True,
                        note=f"the smallest via the board's rules allow ({src}); the board's minimums stay",
                        kicad=f"Board Setup > Net Classes > {owner}: via size {LD} / via hole {Ld}")]
        if d < D - TOL:
            relax.append(_relax(br, "via", [D, d], "via", scope=f"netclass:{owner}",
                                clears=not any(not r.implicit for r in br.rb.rules) or None,
                                note="keep the class via; lower the board's minimum via diameter, hole and annular "
                                     "ring to it (the fab label says whether it is built)",
                                kicad="Board Setup > Constraints: minimum via diameter, through hole, annular width"))
        # not a stop: a legal via exists (the board is buildable), and a router that sizes its vias by the
        # board's minimums lays it (haslam's default flow does: on the corpus scan's clean controls it lays the
        # smallest legal via, 0 DRC errors); a router that lays the class via as set makes every via an error
        sev = "warn" if counted else "info"
        out.append(finding(
            "netclass_via_illegal", sev, "manufacturing",
            f"Net class {cname}'s via ({D:.3f} / {d:.3f} mm), set for {len(nets)} net(s), breaks the board's own "
            f"rules: {'; '.join(b[1] for b in bad)}. A router that lays the class via as set makes every via of "
            f"these nets a DRC error"
            + ("" if counted else " the project does not count (its severity is below error)")
            + f"; one that sizes vias by the board's minimums lays the smallest legal via, {LD:.3f} / {Ld:.3f} mm.",
            [f"netclass:{cname}"] + nets[:MAX_OBJECTS - 1],
            dict(netclass=cname, via=[D, d], min_hole=round(dmin, 4), min_annular=round(amin, 4),
                 min_via_diameter=round(Dmin, 4), smallest_legal_via=[LD, Ld], smallest_legal_source=src,
                 nets=len(nets), violates=[k for k, _ in bad],
                 severities={checks[k]: br.severities.get(checks[k], "error") for k, _ in bad}),
            relax, needs_decision=True,
            fix="set the class via to the smallest legal via (or a larger one), or lower the board's via "
                "minimums to the class via if the fab builds it; then check again"))
    for D, d in getattr(board.rules, "via_sizes", None) or []:
        # Board Setup's predefined via sizes: offered to whoever edits the board, not laid by haslam's routers
        it = br.via_item("")
        dmin = min(c.min or 0.0 for c in br._eval("hole_size", it))
        amin = min(c.min or 0.0 for c in br._eval("annular_width", it, None, br.copper[0]))
        Dmin = min(c.min or 0.0 for c in br._eval("via_diameter", it))
        if d < dmin - TOL or d >= D - TOL or (D - d) / 2 < amin - TOL or D < Dmin - TOL:
            out.append(finding(
                "predefined_via_illegal", "info", "manufacturing",
                f"Board Setup's predefined via {D:.3f} / {d:.3f} mm breaks the board's via rules (minimum hole "
                f"{dmin:.3f}, annular ring {amin:.3f}, diameter {Dmin:.3f} mm); haslam's routers do not lay it.",
                [], dict(via=[D, d], min_hole=round(dmin, 4), min_annular=round(amin, 4),
                         min_via_diameter=round(Dmin, 4)), needs_decision=False))
    return out


def _net_scope(board):
    """({footprint index: nets with copper outside it}, nets with a zone)."""
    where = {}
    for fi, fp in enumerate(board.footprints):
        for pad in fp.pads:
            if pad.net:
                where.setdefault(pad.net, set()).add(fi)
    zone_nets = {z.net for z in board.zones if z.net}
    outside = {}
    for n, fis in where.items():
        for fi in fis:
            if len(fis) > 1:
                outside.setdefault(fi, set()).add(n)
    return outside, zone_nets


def changes_of(board_path):
    """The rule changes recorded beside the board (haslam.feasibility.overrides), or []."""
    p = Path(board_path).with_name(OVERRIDES)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text()).get("changes") or []
    except (OSError, ValueError):
        return []


def check(board_path, reference=None, fab=None, movable="unlocked", board=None, log=None):
    """The feasibility report of the board at `board_path` (its project files beside it).

    reference: a human layout of the same board (path) for check 3, or None.
    movable: "unlocked" (a placement task: the unlocked footprints move), "none" (a routing task: nothing moves),
    or a set of references.
    """
    t0 = time.perf_counter()
    rep = dict(schema=SCHEMA, board=str(board_path), findings=[], blocked=False)
    board = board or K.load(board_path)
    br = BoardRules(board, board_path, fab=fab)
    rep["fab"] = br.prof["name"]
    if movable == "unlocked":
        mov = {fi for fi, fp in enumerate(board.footprints) if not fp.locked}
    elif movable in (None, "none"):
        mov = set()
    else:
        mov = {fi for fi, fp in enumerate(board.footprints) if fp.ref in set(movable)}
    rep["movable"] = len(mov)
    times = {}

    def timed(name, fn, *a):
        t = time.perf_counter()
        try:
            return fn(*a)
        except Exception as e:    # noqa: BLE001 - a failing check is reported, never a stop
            rep["findings"].append(finding(f"{name}_check_failed", "info", "data",
                                           f"the {name} check failed: {type(e).__name__}: {e}"[:300], proof=False,
                                           needs_decision=False))
            return None
        finally:
            times[name] = round(time.perf_counter() - t, 3)
    f = timed("spacing", spacing_findings, br, board, mov)
    rep["findings"] += f or []
    outside, zone_nets = _net_scope(board)
    g = timed("grids", grid_findings, br, board, outside, zone_nets)
    if g:
        rep["findings"] += g[0]
        rep["grids"] = g[1]
    stopped = {f["evidence"].get("ref") for f in (g[0] if g else []) if f["severity"] == "block"}
    rep["findings"] += timed("escape", escape_findings, br, board, mov, outside, stopped) or []
    rep["findings"] += timed("vias", via_findings, br, board) or []
    rep["findings"] += timed("outline", outline_findings, br, board) or []
    rep["findings"] += timed("density", density_findings, br, board, mov) or []
    if reference:
        rb = K.load(reference)
        r = timed("reference", reference_findings, br, rb)
        if r:
            rep["findings"] += r[0]
            rep["reference"] = dict(r[1], path=str(reference))
    rep["blocked"] = any(f["severity"] == "block" for f in rep["findings"])
    rep["needs_decision"] = any(f.get("needs_decision") for f in rep["findings"])
    rep["constraints_changed"] = changes_of(board_path)
    rep["seconds"] = round(time.perf_counter() - t0, 3)
    rep["check_seconds"] = times
    rep["hazards"] = hazards_of(rep)
    if log:
        log(summary(rep))
    return rep


def hazards_of(rep):
    """The findings as haslam.hazards entries (the channel every report hands the commanding LLM)."""
    out = []
    for f in rep["findings"]:
        fix = f.get("fix")
        ok = [r for r in f.get("relaxations") or [] if r.get("clears") is not False and r.get("value") is not None]
        if ok:
            fix = (fix + ". " if fix else "") + "Relaxations: " + "; ".join(
                f"{r['rule']} {r['value']}" + (f" ({r.get('fab')} {r.get('fab_class')})" if r.get("fab_class") else
                                                (" (no fab class)" if "fab_class" in r else "")) for r in ok[:4])
        ev = dict(f.get("evidence") or {})
        ev.update(proof=f["proof"], needs_decision=f["needs_decision"], source="haslam.feasibility")
        if f.get("assumed"):
            ev["assumed"] = f["assumed"]
        out.append(H.make("feasibility_" + f["code"], f["severity"], f["category"], f["message"],
                          f.get("objects") or (), ev, fix))
    return out


def summary(rep):
    bl = [f for f in rep["findings"] if f["severity"] == "block"]
    head = f"feasibility: {'BLOCKED' if rep['blocked'] else 'ok'} in {rep['seconds']} s"
    return head + "".join(f"\n  {f['code']}: {f['message'][:300]}" for f in bl)


GATE_FILE = "feasibility.json"     # written beside the output when a run stops (haslambench reads it)


def gate(input_path, output_path, movable, log=None):
    """The check before a run (haslam.joint.cli run, haslam.route.cli route): None when nothing blocks (the
    report is then in the returned tuple's second place for the run's report), else the run's report: status
    "infeasible", the findings and hazards, written also to feasibility.json beside `output_path` so a harness
    that sees no output can tell an infeasible board from a failed run. -> (stop report or None, check report)."""
    try:
        rep = check(input_path, movable=movable, log=log)
    except Exception as e:   # noqa: BLE001 - the check must never cost a run
        if log:
            log(f"feasibility: check failed: {type(e).__name__}: {e}")
        return None, dict(schema=SCHEMA, error=f"{type(e).__name__}: {e}")
    if not rep["blocked"]:
        brief = {k: rep[k] for k in ("seconds", "blocked", "needs_decision", "constraints_changed")}
        brief["findings"] = [f for f in rep["findings"] if f["severity"] != "info" or f.get("needs_decision")]
        brief["hazards"] = [h for h in rep["hazards"] if h["severity"] != "info"]
        return None, brief
    stop = dict(status="infeasible", output_exists=False, feasibility=rep,
                hazards=list(rep["hazards"]),
                error="the board cannot be built under its own rules (feasibility findings); not placed or routed")
    try:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).with_name(GATE_FILE).write_text(json.dumps(rep, default=str) + "\n")
    except OSError:
        pass
    return stop, rep
