# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Balance the reflow heating of the two lands of small two-terminal SMD parts: neck the heavy land's track, widen
the light land's, or both.

A routed track into one land of an 0201-1206 part, much wider than the track into the other, holds that land back
towards the board's slower heating; the other land reaches liquidus first and its fillet can stand the part up
(tombstoning). haslam.route.tombstone's physics judge (balance, judge_physics) puts a number on it: the lands'
temperature difference at liquidus, at the board's declared reflow ramp (declared_process; 3 K/s when undeclared),
against what the part's size tolerates. For each part it fails, tombstone.plan_remedy picks the least copper changed
(removed plus added) of:
- neck: the heavy land's lone track narrowed over its first L mm (the physics width verdict at the land's current must
  pass: tombstone.neck_ok); not when the heavy land is solid in a pour or the net passes through it (2+ tracks);
- widen: the light land's track widened over its first L mm, no wider than the land for the first
  tombstone.ENTRY_OFFSET_MM (pad_entry's land rule: no land enlarged by its track), copper only added, each new piece
  checked exactly for clearance (critical_space.Space.track_violations);
- patch: same-net copper beside the light land (out of its toe or a side where no track leaves), joined through an
  entry no wider than the land, clearance-checked; for a light land with a short run or no track at all;
- combo: a neck with a widening or a patch.
The remedy is sized to margin x allowed (tombstone.MARGIN, 0.75) in every model variant (body conductivity at its low
end; opt-in `thick_variant`: a 1.5x thicker board), so it holds under the model's uncertainty. The board's thickness
is its stackup's, else the board setup's, else KiCad's default 1.6 mm. No remedy:
hazard `land_unbalanced`.

What it changes: track widths near lands, segments split where a width changes (ends kept exactly). With `gate` (the
CLI's default) KiCad's DRC on the re-opened board must not be worse, else every remedy is dropped; with gate=False
(haslam.route.finish's `balance` part) the changes come back as journal entries for finish's own gate.

A land's copper (tombstone.copper_g): its tracks as fin chains, followed outward along same-net same-layer segments to
a branch, via, pad or arc, at most 3 decay lengths (about 16 mm); a zone of the land's net covering it counts as solid
or a relief by its connect setting.

Currents (the neck's electrical check): `injections` ({net: {"REF.PAD": A}}, power_width_bench's injections.json),
else a part with a ground-named pad or with a pad on a net no wider than the Default class carries 0 A (a decap, a
pull-up, a divider: no DC through the land) and any other part the heavy track's IPC ampacity (in series with a rail:
the neck must carry what the track could).

    python -m haslam.route.pad_balance IN.kicad_pcb OUT.kicad_pcb [--report R.json] [--injections I.json]
        [--ramp K/s] [--margin 0.6] [--no-gate] [--len-max 3]
    python -m haslam.route.pad_balance check BOARD.kicad_pcb [--ramp K/s]     # judge only
"""
from __future__ import annotations
from haslam import settings as _settings

import argparse
import json
import math
import re
import shutil
import tempfile
from pathlib import Path

from shapely.geometry import LineString, Point

from . import critical_write as W
from . import tombstone as TS

SIZE_RE = re.compile(r"(?:^|[_:])(0201|0402|0603|0805|1206)(?:_|$)")
SIZES = ("0201", "0402", "0603", "0805", "1206")
GROUND_RE = re.compile(r"(^|[^A-Z])(A|D|P|S)?GND|^VSS|^0V$", re.IGNORECASE)
TOL = 1e-3
# ramp None: the board's declared ramp (declared_process), else tombstone.RAMP_K_S (3 K/s); margin: the remedy's
# target as a share of the allowed dT, held in every model variant (tombstone.MARGIN, variants)
DEFAULTS = dict(ramp=None, len_max=3.0, margin=TS.MARGIN, step=0.25, rise=TS.RISE_K, sizes=SIZES,
                thick_variant=False, low_k_variant=True, patch=True)


def _short_long(g):
    r = list(g.minimum_rotated_rectangle.exterior.coords)
    s = sorted(LineString(r[i:i + 2]).length for i in range(4))
    return s[0], s[-1]


def _parts(board, sizes=SIZES):
    """[(fp, [(pad, poly, layer)] x 2, size, kind, pad_w, pad_l)] for two-pad SMD parts of `sizes`."""
    from .critical_recheck import pad_poly
    out = []
    for f in board.footprints:
        pads = [p for p in f.pads if p.number]
        if len(pads) != 2 or len(f.pads) != 2 or any(p.kind != "smd" for p in pads):
            continue
        lands = []
        for p in pads:
            layer = next((ly for ly in p.layers if ly.endswith(".Cu")), None)
            try:
                g = pad_poly(f, p)
            except Exception:       # noqa: BLE001 - a pad shape the helper does not draw: not judged
                g = None
            if g is None or g.is_empty or layer is None:
                break
            lands.append((p, g, layer))
        if len(lands) != 2:
            continue
        m = SIZE_RE.search(f.lib_id or "")
        w, ln = _short_long(lands[0][1])
        size = m.group(1) if m else (TS.size_of(w) if w <= 1.75 else None)
        if size not in sizes:
            continue
        out.append((f, lands, size, TS.body_kind(f.ref), w, ln))
    return out


class Copper:
    """The board's tracks and vias per (net, layer), for walking a land's tracks outward."""

    def __init__(self, board):
        self.tracks = {}
        for t in board.tracks:
            self.tracks.setdefault((t.net, t.layer), []).append(t)
        self.vias = [(v.net, (v.x, v.y), v.size) for v in board.vias]
        self.pads = []
        from .critical_recheck import pad_poly
        for f in board.footprints:
            for p in f.pads:
                if p.net:
                    try:
                        g = pad_poly(f, p)
                        self.pads.append((p.net, g, _short_long(g)[0]))
                    except Exception:       # noqa: BLE001
                        pass

    def at(self, net, layer, q, skip):
        """Tracks of (net, layer) with an end at point q, other than `skip` (uuids)."""
        return [t for t in self.tracks.get((net, layer), ()) if t.uuid not in skip
                and (math.dist(t.start, q) < TOL or math.dist(t.end, q) < TOL)]

    def stop_at(self, net, q):
        """The width (mm) of a via (its diameter) or another pad (its short side) of the net at q, where a chain ends
        and its copper runs on as that width, or None."""
        pq = Point(q)
        for n, c, s_ in self.vias:
            if n == net and math.dist(c, q) < TOL:
                return s_
        for n, g, w in self.pads:
            if n == net and g.distance(pq) < TOL:
                return w
        return None


def land_tracks(cu, net, layer, land):
    """Tracks of the land's net ending in the land (an end inside its copper, the other outside)."""
    out = []
    for t in cu.tracks.get((net, layer), ()):
        ins = [land.buffer(TOL).contains(Point(q)) for q in (t.start, t.end)]
        if ins[0] != ins[1]:
            out.append((t, "start" if ins[0] else "end"))
    return out


def chain(cu, t, inner, land, net, layer, reach):
    """The path [(w, len)] of track t outward from the land and the segments it follows: [(track, pad-side end)].
    Lengths are outside the land's copper; it follows a lone continuation to `reach` mm. Where it stops first, a
    terminal piece (w, 0.0) stands for the copper beyond (a semi-infinite fin of that width, which no remedy changes):
    a via's diameter or a pad's short side at the node, the continuations' widths summed at a branch, an arc's width,
    0 at a dead end. Reaching `reach`, the last piece runs on."""
    pts = [t.start, t.end] if inner == "start" else [t.end, t.start]
    seg = LineString(pts)
    first = seg.difference(land).length
    path, segs, total = [(t.width, first)], [(t, inner)], first
    cur, q = t, pts[1]
    if t.mid is not None:
        return path, segs
    while total < reach:
        w_end = cu.stop_at(net, q)
        if w_end is not None:
            path.append((w_end, 0.0))
            break
        nxt = cu.at(net, layer, q, {s.uuid for s, _ in segs})
        if len(nxt) != 1 or nxt[0].mid is not None:
            path.append((sum(x.width for x in nxt), 0.0))
            break
        cur = nxt[0]
        e = "start" if math.dist(cur.start, q) < TOL else "end"
        q = cur.end if e == "start" else cur.start
        ln = math.dist(cur.start, cur.end)
        path.append((cur.width, ln))
        segs.append((cur, e))
        total += ln
    return path, segs


def _zone_kind(board, net, layer, land):
    """'solid' | 'thermal' | None: a zone of the land's net on its layer whose outline covers the land's centre."""
    c = land.representative_point()
    best = None
    for z in board.zones:
        if z.net != net or layer not in (z.layers or ()) or z.outline is None or not z.outline.contains(c):
            continue
        k = "solid" if z.connect == "solid" else "thermal" if z.connect in ("thermal", "thru_hole_only") else None
        if k == "solid" or best is None:
            best = k
    return best


def attachments(board, cu, lands, reach):
    """Per land: (attachment record with 'paths', [(track, segs)]) (tombstone's record, plus the chains)."""
    out = []
    for p, g, layer in lands:
        ts = land_tracks(cu, p.net, layer, g) if p.net else []
        chains = [chain(cu, t, e, g, p.net, layer, reach) for t, e in ts]
        z = _zone_kind(board, p.net, layer, g) if p.net else None
        a = TS.attachment(zone=z, tracks=len(ts), track_w_mm=round(sum(t.width for t, _ in ts), 4),
                          spokes_w_mm=TS_SPOKES if z == "thermal" else 0.0)
        a["paths"] = [c[0] for c in chains]
        out.append((a, chains))
    return out


TS_SPOKES = 1.0      # mm: a board zone's relief, 2 spokes of KiCad's 0.5 mm (power_copper.BOARD_SPOKES_MM)


def _amps(fp, lands, heavy_i, injections, wide_nets, track_w, cu_mm):
    """A (the heavy land's current; see the module docstring) and where it came from."""
    p = lands[heavy_i][0]
    if injections is not None:
        v = (injections.get(p.net) or {}).get(f"{fp.ref}.{p.number}")
        return abs(float(v or 0.0)), "injections"
    nets = [q.net for q, _g, _l in lands]
    if any(n and GROUND_RE.search(n) for n in nets) or not all(n in wide_nets for n in nets):
        return 0.0, "signal or to ground"
    return TS.ipc_amps(track_w, cu_mm), "series: track ampacity"


def _wide_nets(board):
    from haslam.route.width_human import class_width
    try:
        w0 = board.rules.netclasses["Default"].track_width
    except (AttributeError, KeyError):
        return set()
    nets = {p.net for f in board.footprints for p in f.pads if p.net}
    return {n for n in nets if (class_width(board, n) or w0) > 1.2 * w0 - 1e-9}


def _board_env(board, ramp, pasty=None, board_path=None):
    """(Env, thickness source): the board's thickness from its stackup when the file has one, else the board setup's
    (general (thickness ...)), else KiCad's default 1.6 mm; copper from the stackup, else 1 oz."""
    cu, th, src = 0.035, None, "KiCad default 1.6 mm"
    try:
        st = board.stackup
        cu = st.cu_thickness[0] or 0.035
        if st.source == "file":
            th, src = sum(st.cu_thickness) + sum(st.gaps), "stackup"
    except Exception:       # noqa: BLE001 - no stackup: the setup's thickness or the default
        pass
    if th is None and board_path:
        try:
            text = Path(board_path).read_text(errors="replace")[:20000]
            m = re.search(r"\(general\s*\(thickness\s+([0-9.]+)\)", text)
            if m:
                th, src = float(m.group(1)), "board setup"
        except OSError:
            pass
    return TS.Env(cu_mm=cu, board_mm=th or 1.6, ramp=ramp, pasty=pasty or TS.PASTY_K), src


def declared_process(board_path, operating=None):
    """(ramp K/s, pasty range K, where from) of the board's reflow: the operating facts' requirements.assembly
    (reflow_ramp_k_s, pasty_k), else the project text variables HASLAM_REFLOW_RAMP / HASLAM_REFLOW_PASTY_K (haslamsynth
    writes them from the board spec or the fab profile's assembly section), else J-STD-020's 3 K/s maximum ramp-up and
    SAC305's 2 K (tombstone.RAMP_K_S, PASTY_K)."""
    asm = ((operating or {}).get("requirements") or {}).get("assembly") or {}
    ramp, pasty, src = asm.get("reflow_ramp_k_s"), asm.get("pasty_k"), "operating facts"
    if ramp is None:
        try:
            tv = json.loads(Path(board_path).with_suffix(".kicad_pro").read_text()).get("text_variables") or {}
        except (OSError, ValueError):
            tv = {}
        ramp, src = tv.get("HASLAM_REFLOW_RAMP"), "project HASLAM_REFLOW_RAMP"
        pasty = pasty if pasty is not None else tv.get("HASLAM_REFLOW_PASTY_K")
    try:
        ramp = float(ramp) if ramp not in (None, "") else None
        pasty = float(pasty) if pasty not in (None, "") else None
    except (TypeError, ValueError):
        ramp = pasty = None
    if not ramp or ramp <= 0:
        ramp, src = TS.RAMP_K_S, "undeclared: J-STD-020 maximum ramp-up"
    return ramp, pasty or TS.PASTY_K, src


def _legal_fn(board_path):
    """A lazy exact clearance check (critical_space.Space.track_violations) on the board, or None without one."""
    cache = {}

    def legal(net, layer, w, a, b):
        if "f" not in cache:
            try:
                from .pad_trim import _info, _legal
                cache["f"] = _legal(Path(board_path), _info(Path(board_path)))
            except Exception as e:      # noqa: BLE001 - no exact check: the DRC gate is the judge
                cache["f"] = None
                cache["why"] = repr(e)
        f = cache["f"]
        return True if f is None else f(net, layer, w, a, b)
    return legal


def _chain_coords(segs, land):
    """[(track, pad-side end point, far end point, u0, u1)] with u the chain coordinate from the land-side end and
    the offset s_in (chain coordinate of the land's edge on the first segment)."""
    out, u = [], 0.0
    s_in = 0.0
    for k, (t, e) in enumerate(segs):
        a, b = (t.start, t.end) if e == "start" else (t.end, t.start)
        ln = math.dist(a, b)
        if k == 0:
            s_in = ln - LineString([a, b]).difference(land).length
        out.append((t, a, b, u, u + ln))
        u += ln
    return out, s_in


def pieces(segs, land, width_at):
    """The chain's segments cut where width_at(d) (d: distance from the land's edge) changes: per segment
    [(a, b, width)], or None where the segment keeps its width. width_at(d, w_old) -> new width."""
    co, s_in = _chain_coords(segs, land)
    out = []
    for t, a, b, u0, u1 in co:
        ln = max(u1 - u0, 1e-12)
        cuts = sorted({u0, u1, *[c + s_in for c in width_at.bounds if u0 < c + s_in < u1]})
        ps = []
        for x0, x1 in zip(cuts, cuts[1:]):
            w = width_at((x0 + x1) / 2 - s_in, t.width)
            p0 = a if x0 == u0 else (round(a[0] + (b[0] - a[0]) * (x0 - u0) / ln, 6),
                                      round(a[1] + (b[1] - a[1]) * (x0 - u0) / ln, 6))
            p1 = b if x1 == u1 else (round(a[0] + (b[0] - a[0]) * (x1 - u0) / ln, 6),
                                      round(a[1] + (b[1] - a[1]) * (x1 - u0) / ln, 6))
            ps.append((p0, p1, w))
        out.append((t, None if all(abs(w - t.width) < 1e-9 for _p, _q, w in ps) else ps))
    return out


class Widths:
    """width_at for a remedy: a neck (w, L) narrows to w up to L; a widening (w, L, entry_w) widens to
    min(w, entry_w) up to ENTRY_OFFSET_MM and to w up to L (never narrows)."""

    def __init__(self, neck=None, widen=None, entry_w=None):
        self.neck, self.widen, self.entry_w = neck, widen, entry_w
        b = []
        if neck:
            b.append(neck[1])
        if widen:
            b += [TS.ENTRY_OFFSET_MM, widen[1]]
        self.bounds = b

    def __call__(self, d, w):
        if self.neck and d < self.neck[1]:
            return min(w, self.neck[0])
        if self.widen:
            if d < TS.ENTRY_OFFSET_MM:
                return max(w, min(self.widen[0], self.entry_w))
            if d < self.widen[1]:
                return max(w, self.widen[0])
        return w


def plan(board_path, opts=None, injections=None, operating=None):
    """Judge every small two-terminal part and plan the remedies. Returns (edits, rows): edits [dict(ref, kind,
    land, segs, widths)] (one per chain changed), rows: one per part judged (ref, size, kind, dt, allow, ratio
    warning, physics warning, action, remedy)."""
    from haslam.board.kicad_file import load
    o = _settings.merge("pad_balance", DEFAULTS, opts)
    b = load(board_path, rules=True)
    ramp, pasty, ramp_src = declared_process(board_path, operating)
    if o.get("ramp"):
        ramp, ramp_src = float(o["ramp"]), "option"
    env, th_src = _board_env(b, ramp, pasty, board_path)
    try:
        w_min = float(b.rules.min_track_width)
    except (AttributeError, TypeError, ValueError):
        w_min = 0.127
    cu = Copper(b)
    wide = _wide_nets(b)
    reach = 3 * env.lam * 1e3
    legal_board = _legal_fn(board_path) if o.get("legal", True) else None
    edits, rows = [], []
    for fp, lands, size, kind, pw, pl in _parts(b, o["sizes"]):
        part = dict(size=size, kind=kind, pad_w=round(pw, 4), pad_l=round(pl, 4))
        (a, ca), (bb, cb) = attachments(b, cu, lands, reach)
        r = TS.balance(a, bb, part, env)
        row = dict(ref=fp.ref, size=size, kind=kind, nets=[lands[0][0].net, lands[1][0].net],
                   tracks=[a["track_w_mm"], bb["track_w_mm"]], zones=[a["zone"], bb["zone"]],
                   dt=round(r["dt"], 3), allow=round(r["allow"], 3), ramp=ramp, ramp_from=ramp_src,
                   ratio=TS.judge(a, bb, round(pw, 4)), physics=None if r["ok"] else TS.judge_physics(a, bb, part, env))
        rows.append(row)
        if r["ok"]:
            row["action"] = "balanced"
            continue
        hi = 0 if r["dt"] > 0 else 1
        (h_att, h_chains), (l_att, l_chains) = ((a, ca), (bb, cb))[hi], ((a, ca), (bb, cb))[1 - hi]
        h_land, l_land = lands[hi], lands[1 - hi]
        # neck: a lone segment-led track on a land outside a pour (more tracks: the net passes through the land)
        h_ch = h_chains[0] if (len(h_chains) == 1 and h_att["zone"] != "solid"
                               and h_chains[0][1][0][0].mid is None) else None
        # widen: the light land's segment-led track with the longest run
        l_ok = [c for c in l_chains if c[1][0][0].mid is None]
        l_ch = max(l_ok, key=lambda c: sum(pl_ for _w, pl_ in c[0])) if l_ok else None
        amps, src = _amps(fp, lands, hi, injections, wide, h_ch[0][0][0] if h_ch else 0.0, env.cu * 1e3)
        heavy = dict(h_att, paths=[h_ch[0]] + [c[0] for c in h_chains if c is not h_ch]) if h_ch else h_att
        light = dict(l_att, paths=[l_ch[0]] + [c[0] for c in l_chains if c is not l_ch]) if l_ch else l_att

        def legal(w, ln, l_ch=l_ch, l_land=l_land):
            if legal_board is None:
                return True
            p, g, layer = l_land
            ws = Widths(widen=(w, ln), entry_w=part["pad_w"])
            for _t, ps in pieces(l_ch[1], g, ws):
                for p0, p1, wid in ps or ():
                    if not legal_board(p.net, layer, wid, p0, p1):
                        return False
            return True
        pats = patch_candidates(lands[1 - hi], lands[hi], part, l_chains) if o["patch"] else {}

        def legal_patch(key, pats=pats, l_land=l_land):
            if legal_board is None:
                return True
            p, _g, layer = l_land
            return all(legal_board(p.net, layer, w_, a_, b_) for a_, b_, w_ in pats[key][0])
        rem = TS.plan_remedy(heavy, light, part, env, heavy_path=h_ch[0] if h_ch else None,
                             light_path=l_ch[0] if l_ch else None, amps=amps, w_min=w_min, len_max=o["len_max"],
                             step=o["step"], margin=o["margin"], rise=o["rise"], legal=legal,
                             board_known=not o["thick_variant"], low_k=o["low_k_variant"],
                             patches=[(k, v[1], v[2]) for k, v in pats.items()], legal_patch=legal_patch)
        row.update(amps=round(amps, 3), amps_from=src)
        if "hazard" in rem:
            row["action"] = "hazard"
            row["hazard"] = rem["hazard"] if (h_ch or l_ch) else (
                "the late land is solid in a pour or the net passes through it, and the early land has no track to "
                "widen")
            continue
        if rem.get("ok"):
            row["action"] = "balanced"
            continue
        row.update(action=rem["kind"], neck=rem["neck"], widen=rem["widen"], patch=rem.get("patch"),
                   dt_after=round(rem["dt"], 3),
                   target=round(rem["target"], 3), cost_mm2=rem["cost_mm2"], neck_rise=rem["rise"])
        if rem["neck"]:
            edits.append(dict(ref=fp.ref, kind="neck", land=h_land[1], segs=h_ch[1],
                              widths=Widths(neck=rem["neck"])))
        if rem["widen"]:
            edits.append(dict(ref=fp.ref, kind="widen", land=l_land[1], segs=l_ch[1],
                              widths=Widths(widen=rem["widen"], entry_w=part["pad_w"])))
        if rem.get("patch"):
            pc = lands[1 - hi][0]
            edits.append(dict(ref=fp.ref, kind="patch", land=l_land[1], net=pc.net, layer=l_land[2],
                              new=pats[rem["patch"]][0], key=rem["patch"]))
    return edits, rows


def patch_candidates(light_land, heavy_land, part, l_chains, off=TS.ENTRY_OFFSET_MM):
    """{(direction, w, len): ([(a, b, width)] the two new segments, fin path, mm^2)} for a same-net patch beside the
    light land: out of its toe (away from the part), 45 degrees either way of it or either side, not where one of
    its tracks already leaves (within 45 degrees). Each: an entry from the land's centre no wider than the land (min(w, land short side)) to
    off + w/2 beyond the land's edge, then a w-wide segment `len` long (its round end starts off beyond the edge:
    nothing wider than the land touches it)."""
    p, g, _layer = light_land
    c = (p.x, p.y)
    o = (heavy_land[0].x, heavy_land[0].y)
    d = math.dist(c, o) or 1.0
    u = ((c[0] - o[0]) / d, (c[1] - o[1]) / d)
    r2 = math.sqrt(0.5)
    dirs = {"toe": u, "side+": (-u[1], u[0]), "side-": (u[1], -u[0]),
            "toe+": (r2 * (u[0] - u[1]), r2 * (u[1] + u[0])), "toe-": (r2 * (u[0] + u[1]), r2 * (u[1] - u[0]))}
    used = []
    for _path, segs in l_chains:
        t, e = segs[0]
        a, b = (t.start, t.end) if e == "start" else (t.end, t.start)
        ln = math.dist(a, b) or 1.0
        used.append(((b[0] - a[0]) / ln, (b[1] - a[1]) / ln))
    entry_w = part["pad_w"]
    out = {}
    for name, v in dirs.items():
        if any(v[0] * x + v[1] * y > math.cos(math.radians(45)) for x, y in used):
            continue
        far = (c[0] + v[0] * 10, c[1] + v[1] * 10)
        hit = LineString([c, far]).intersection(g.boundary)
        pts = [h.representative_point() for h in getattr(hit, "geoms", [hit]) if not h.is_empty]
        edge = min((Point(c).distance(q) for q in pts), default=None)
        if edge is None:
            continue
        for w in TS.PATCH_W:
            for ln in TS.PATCH_L:
                s0 = edge + off + w / 2
                p0 = (round(c[0] + v[0] * s0, 6), round(c[1] + v[1] * s0, 6))
                p1 = (round(p0[0] + v[0] * ln, 6), round(p0[1] + v[1] * ln, 6))
                ew = min(w, entry_w)
                segs_ = [(c, p0, ew), (p0, p1, w)]
                area = ew * (off + w / 2) + w * ln + math.pi * w * w / 8
                out[(name, w, ln)] = (segs_, TS.patch_path(entry_w, w, ln, off), round(area, 4))
    return out


def _piece_uuid(u, i):
    """The uuid of piece i of segment u after a remedy (derived: the same on every run)."""
    import uuid as _uuid
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, f"haslam-pad-balance:{u}:{i}"))


def write(text, edits, skip=frozenset()):
    """The board text with the remedies applied (refs in `skip` left out): each changed segment is replaced by its
    pieces (pad_balance.pieces; ends kept exactly, uuids derived)."""
    from .pad_trim import _segments
    by_uuid = {s["uuid"]: s for s in _segments(text)}
    rep = {}
    extra = []
    for ed in edits:
        if ed["ref"] in skip:
            continue
        if ed["kind"] == "patch":
            for i, (a, b, w) in enumerate(ed["new"]):
                extra.append(W.track_sexpr(ed["net"], ed["layer"], w, a, b, uid=_patch_uuid(ed, i), locked=False))
            continue
        for t, ps in pieces(ed["segs"], ed["land"], ed["widths"]):
            s = by_uuid.get(t.uuid)
            if s is None or ps is None:
                continue
            blk = text[s["span"][0]:s["span"][1]]
            new = "".join(W.track_sexpr(s["net"], s["layer"], w, p0, p1, uid=_piece_uuid(t.uuid, i),
                                        locked="(locked yes)" in blk) for i, (p0, p1, w) in enumerate(ps))
            rep[s["span"]] = new.strip()
    out, pos = [], 0
    for (a, b), r in sorted(rep.items()):
        out.append(text[pos:a])
        out.append(r)
        pos = b
    out.append(text[pos:])
    text = "".join(out)
    return W._insert(text, extra) if extra else text


def _patch_uuid(ed, i):
    import uuid as _uuid
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, f"haslam-pad-balance-patch:{ed['ref']}:{ed['key']}:{i}"))


def copper_delta(edits):
    """(mm^2 removed, mm^2 added) by the remedies (outside the lands; widths x lengths of the changed pieces)."""
    rem = add = 0.0
    for ed in edits:
        if ed["kind"] == "patch":
            add += sum(LineString([a, b]).buffer(w / 2).difference(ed["land"]).area for a, b, w in ed["new"])
            continue
        for t, ps in pieces(ed["segs"], ed["land"], ed["widths"]):
            for p0, p1, w in ps or ():
                seg = LineString([p0, p1]).difference(ed["land"]).length
                if w < t.width:
                    rem += (t.width - w) * seg
                else:
                    add += (w - t.width) * seg
    return round(rem, 3), round(add, 3)


def summary(rows):
    acts = [r.get("action") for r in rows]
    return dict(parts=len(rows), ratio_warnings=sum(1 for r in rows if r["ratio"]),
                physics_warnings=sum(1 for r in rows if r["physics"]),
                **{k: acts.count(k) for k in ("neck", "widen", "patch", "combo", "hazard")})


def hazards(rows):
    """haslam.hazards entries (land_unbalanced) for the parts no remedy balanced."""
    from haslam import hazards as H
    return [H.make("land_unbalanced", "warn", "assembly",
                   f"tombstone risk: {r['ref']} ({r['size']}) lands {abs(r['dt']):.2f} K apart at liquidus "
                   f"(ramp {r['ramp']:g} K/s), {r['allow']:.2f} K tolerated; {r['hazard']}",
                   objects=[r["ref"], *r["nets"]],
                   evidence=dict(dt_k=r["dt"], allow_k=r["allow"], tracks_mm=r["tracks"], ramp_k_s=r["ramp"],
                                 ramp_from=r["ramp_from"], source="docs/research/routing/tombstone-land-balance.md"),
                   fix="give both lands similar copper within ~5 mm (a thinner track into the late land, a wider one "
                       "or a same-net fill at the early one), or declare a slower ramp through liquidus "
                       "(requirements.assembly.reflow_ramp_k_s / HASLAM_REFLOW_RAMP)")
            for r in rows if r.get("action") == "hazard"]


def load_injections(path):
    return json.loads(Path(path).read_text()) if path else None


def run(input_path, output_path, opts=None, workdir=None, injections=None, gate=True, timeout=900, log=print,
        operating=None):
    """Plan, write and (gate) check against KiCad's DRC; a worse board drops every remedy. Returns the report:
    summary before (and after), rows, hazards, copper removed / added, DRC in and out, kept."""
    from . import drc
    inp = Path(input_path).resolve()
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-balance-"))
    wd.mkdir(parents=True, exist_ok=True)
    staged = W.stage(inp, wd / "in", "board")
    if operating is None:
        from .power_copper import _operating
        operating = _operating(staged)
    edits, rows = plan(staged, opts, injections, operating)
    text = staged.read_text(encoding="utf-8")
    new = write(text, edits)
    removed, added = copper_delta(edits)
    parts = sorted({e["ref"] for e in edits})
    rep = dict(board=str(inp), before=summary(rows), rows=rows, hazards=hazards(rows), planned=len(parts),
               removed_mm2=removed, added_mm2=added)
    log(f"[pad-balance] {rep['before']}")
    if not gate:
        from . import journal as J
        J.write(new, output_path, inp)
        keys = {}
        for e in edits:
            if e["kind"] == "patch":
                keys.update({_patch_uuid(e, i): e["ref"] for i in range(len(e["new"]))})
                continue
            for t, ps in pieces(e["segs"], e["land"], e["widths"]):
                if ps:
                    keys[t.uuid] = e["ref"]
                    keys.update({_piece_uuid(t.uuid, i): e["ref"] for i in range(len(ps))})
        rep.update(kept=len(parts), gate=False, _entries=J.diff_entries("balance", text, new, keys))
        return rep
    out = Path(output_path)
    if not edits:
        shutil.copy2(staged, out)
        rep["kept"] = 0
    else:
        cand = wd / "out" / "board.kicad_pcb"
        cand.parent.mkdir(parents=True, exist_ok=True)
        for ext in (".kicad_pro", ".kicad_dru"):
            if staged.with_suffix(ext).exists():
                shutil.copy2(staged.with_suffix(ext), cand.with_suffix(ext))
        cand.write_text(new, encoding="utf-8")
        s0 = drc.summary(drc.run(staged, wd / "in.drc.json", timeout=timeout))
        s1 = drc.summary(drc.run(cand, wd / "out.drc.json", timeout=timeout))
        worse = s1["unconnected"] > s0["unconnected"] or any(v > s0["by_type"].get(k, 0)
                                                             for k, v in s1["by_type"].items())
        rep.update(drc_in=s0, drc_out=s1)
        log(f"[pad-balance] {len(parts)} parts remedied; DRC {s0['errors']}/{s0['unconnected']} -> "
            f"{s1['errors']}/{s1['unconnected']}: {'dropped' if worse else 'kept'}")
        shutil.copy2(staged if worse else cand, out)
        rep["kept"] = 0 if worse else len(parts)
    for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        s_ = inp.with_suffix(ext)
        if s_.exists() and s_.resolve() != out.with_suffix(ext).resolve():
            shutil.copy2(s_, out.with_suffix(ext))
    if rep["kept"]:
        _n, after = plan(out, dict(opts or {}, legal=False), injections, operating)
        rep["after"] = {k: v for k, v in summary(after).items() if k in ("parts", "ratio_warnings", "physics_warnings")}
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.route.pad_balance", description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--report")
    ap.add_argument("--injections")
    ap.add_argument("--ramp", type=float, default=None, help="K/s through liquidus (default: the board's declared "
                    "ramp, else 3)")
    ap.add_argument("--margin", type=float, default=DEFAULTS["margin"], help="remedy target, x allowed dT")
    ap.add_argument("--len-max", type=float, default=DEFAULTS["len_max"])
    ap.add_argument("--no-gate", action="store_true")
    a = ap.parse_args(argv)
    opts = dict(ramp=a.ramp, len_max=a.len_max, margin=a.margin)
    inj = load_injections(a.injections)
    if a.input == "check":
        _n, rows = plan(a.output, dict(opts, legal=False), inj)
        for r in rows:
            if r["physics"] or r["ratio"]:
                print(f"{r['ref']:6} {r['size']} {r['kind']} dT {r['dt']:+.2f} K (allow {r['allow']:.2f}, ramp "
                      f"{r['ramp']:g}) ratio: {'WARN' if r['ratio'] else 'ok'} physics: "
                      f"{'WARN' if r['physics'] else 'ok'} -> {r.get('action')} {r.get('hazard') or ''}")
        print(summary(rows))
        return 0
    rep = run(a.input, a.output, opts, injections=inj, gate=not a.no_gate)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({k: rep.get(k) for k in ("before", "after", "planned", "kept", "removed_mm2", "added_mm2")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
