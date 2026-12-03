# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Balance the reflow heating of the two lands of small two-terminal SMD parts by necking the heavy land's track.

A routed track into one land of an 0201-1206 part, much wider than the track into the other, holds that land back
towards the board's slower heating; the other land reaches liquidus first and its fillet can stand the part up
(tombstoning). haslam.route.tombstone's physics judge (balance, judge_physics) puts a number on it: the lands'
temperature difference at liquidus against what the part's size tolerates. This pass finds the parts the judge fails
on a routed board and narrows the first L mm of the heavy land's track to width w, the shortest neck that brings the
difference under 0.9 x the allowance and that the physics width verdict passes at the land's current
(tombstone.plan_neck). When none does (current too high, track too short, the heavy land in a pour, or a land the
net passes through) the part is reported as a hazard instead (`land_unbalanced`).

What it changes: only track widths near lands (a narrowed piece is a subset of the old copper; a split segment keeps
its end exactly), so clearances cannot get worse and nothing disconnects. With `gate` (the CLI's default) KiCad's
DRC on the re-opened board must not be worse, else every neck is dropped; with gate=False (haslam.route.finish's
`balance` part) the changes come back as journal entries for finish's own gate.

Scope of a land's copper (tombstone.copper_g): its tracks as fin chains, followed outward along same-net same-layer
segments to a branch, via, pad or arc, at most 3 decay lengths (about 16 mm); a pour over a land counts as solid
(the zone's connect setting) and such a part is judged but never necked (pours are power_copper's: --neck).

Currents (the neck's electrical check): `injections` ({net: {"REF.PAD": A}}, power_width_bench's injections.json),
else a part with a ground-named pad or with a pad on a net no wider than the Default class carries 0 A (a decap, a
pull-up, a divider: no DC through the land) and any other part the heavy track's IPC ampacity (in series with a rail:
the neck must carry what the track could).

    python -m haslam.route.pad_balance IN.kicad_pcb OUT.kicad_pcb [--report R.json] [--injections I.json]
        [--ramp 2] [--no-gate] [--len-max 3]
    python -m haslam.route.pad_balance check BOARD.kicad_pcb [--ramp 2]     # judge only
"""
from __future__ import annotations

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
GROUND_RE = re.compile(r"(^|[^A-Z])(A|D|P|S)?GND|^VSS|^0V$", re.I)
TOL = 1e-3
DEFAULTS = dict(ramp=TS.RAMP_K_S, len_max=3.0, margin=0.9, step=0.25, rise=TS.RISE_K, sizes=SIZES)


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
                        self.pads.append((p.net, pad_poly(f, p)))
                    except Exception:       # noqa: BLE001
                        pass

    def at(self, net, layer, q, skip):
        """Tracks of (net, layer) with an end at point q, other than `skip` (uuids)."""
        return [t for t in self.tracks.get((net, layer), ()) if t.uuid not in skip
                and (math.dist(t.start, q) < TOL or math.dist(t.end, q) < TOL)]

    def stop_at(self, net, q):
        """A via or another pad of the net at q: the chain ends there."""
        pq = Point(q)
        return (any(n == net and math.dist(c, q) <= s / 2 + TOL for n, c, s in self.vias)
                or any(n == net and g.distance(pq) < TOL for n, g in self.pads))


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
    Lengths are outside the land's copper; it follows a lone continuation (no branch, via, pad or arc) to `reach` mm."""
    pts = [t.start, t.end] if inner == "start" else [t.end, t.start]
    seg = LineString(pts)
    first = seg.difference(land).length
    path, segs, total = [(t.width, first)], [(t, inner)], first
    cur, q = t, pts[1]
    while total < reach and t.mid is None:
        if cu.stop_at(net, q):
            break
        nxt = cu.at(net, layer, q, {s.uuid for s, _ in segs})
        if len(nxt) != 1 or nxt[0].mid is not None:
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


def _board_env(board, ramp):
    try:
        st = board.stackup
        cu = st.cu_thickness[0]
        th = sum(st.cu_thickness) + sum(st.gaps)
    except Exception:       # noqa: BLE001 - a board without a stackup: 1 oz on 1.6 mm
        cu, th = 0.035, 1.6
    return TS.Env(cu_mm=cu or 0.035, board_mm=th or 1.6, ramp=ramp)


def plan(board_path, opts=None, injections=None):
    """Judge every small two-terminal part and plan the balancing necks. Returns (necks, rows): necks
    [dict(ref, segs, w, len, ...)], rows: one per part judged (ref, size, kind, dt, allow, ratio warning, physics
    warning, action)."""
    from haslam.board.kicad_file import load
    o = {**DEFAULTS, **(opts or {})}
    b = load(board_path, rules=True)
    env = _board_env(b, o["ramp"])
    try:
        w_min = float(b.rules.min_track_width)
    except (AttributeError, TypeError, ValueError):
        w_min = 0.127
    cu = Copper(b)
    wide = _wide_nets(b)
    reach = 3 * env.lam * 1e3
    necks, rows = [], []
    for fp, lands, size, kind, pw, pl in _parts(b, o["sizes"]):
        part = dict(size=size, kind=kind, pad_w=round(pw, 4), pad_l=round(pl, 4))
        (a, ca), (bb, cb) = attachments(b, cu, lands, reach)
        r = TS.balance(a, bb, part, env)
        row = dict(ref=fp.ref, size=size, kind=kind, nets=[lands[0][0].net, lands[1][0].net],
                   tracks=[a["track_w_mm"], bb["track_w_mm"]], zones=[a["zone"], bb["zone"]],
                   dt=round(r["dt"], 3), allow=round(r["allow"], 3),
                   ratio=TS.judge(a, bb, round(pw, 4)), physics=None if r["ok"] else TS.judge_physics(a, bb, part, env))
        rows.append(row)
        if r["ok"]:
            row["action"] = "balanced"
            continue
        hi = 0 if r["dt"] > 0 else 1
        heavy, light = ((a, ca), (bb, cb))[hi], ((a, ca), (bb, cb))[1 - hi]
        h_att, h_chains = heavy
        if h_att["zone"] == "solid":
            row["action"] = "hazard"
            row["hazard"] = "the late land is solid in a pour: a track neck cannot balance it (power_copper --neck)"
            continue
        if len(h_chains) != 1:
            row["action"] = "hazard"
            row["hazard"] = (f"the late land has {len(h_chains)} tracks: the net passes through it, so a neck would "
                             "carry the net's current" if h_chains else "the late land has no track to neck")
            continue
        path, segs = h_chains[0]
        if any(s.mid is not None for s, _e in segs[:1]):
            row["action"] = "hazard"
            row["hazard"] = "the late land's track starts with an arc"
            continue
        amps, src = _amps(fp, lands, hi, injections, wide, path[0][0], env.cu * 1e3)
        light_att = light[0]
        heavy_att = dict(h_att)
        np_ = TS.plan_neck(heavy_att, light_att, part, path, amps=amps, w_min=w_min, len_max=o["len_max"], env=env,
                           step=o["step"], margin=o["margin"], rise=o["rise"])
        row.update(amps=round(amps, 3), amps_from=src)
        if "hazard" in np_:
            row["action"] = "hazard"
            row["hazard"] = np_["hazard"]
            continue
        if np_.get("ok"):
            row["action"] = "balanced"
            continue
        # sign: plan_neck's dt is heavy minus light
        row.update(action="neck", neck_w=np_["w"], neck_len=np_["len"], dt_after=round(abs(np_["dt"]), 3),
                   neck_rise=np_["rise"])
        necks.append(dict(ref=fp.ref, w=np_["w"], len=np_["len"], land=lands[hi][1], segs=segs, path=path))
    return necks, rows


def _cut_point(t, inner, land, ln):
    """The point ln mm outside the land along track t from its pad-side end, or None when the track is shorter."""
    a, b = (t.start, t.end) if inner == "start" else (t.end, t.start)
    seg = LineString([a, b])
    inside = seg.length - seg.difference(land).length
    d = inside + ln
    if d >= seg.length - 1e-4:
        return None
    q = seg.interpolate(d)
    return (round(q.x, 6), round(q.y, 6))


def write(text, necks, skip=frozenset()):
    """The board text with `necks` applied (refs in `skip` left out): whole segments within the neck get width w; the
    segment where it ends is split, its pad-side piece narrow, the rest at its width (a new segment, uuid derived)."""
    from .pad_trim import _segments
    by_uuid = {s["uuid"]: s for s in _segments(text)}
    edits, extra = [], []
    for nk in necks:
        if nk["ref"] in skip:
            continue
        left = nk["len"]
        for k, (t, inner) in enumerate(nk["segs"]):
            s = by_uuid.get(t.uuid)
            if s is None:
                break
            a0, b0 = s["span"]
            blk = text[a0:b0]
            land = nk["land"] if k == 0 else None
            if land is not None:
                cut = _cut_point(t, inner, land, left)
            else:
                ln = math.dist(t.start, t.end)
                cut = None if ln <= left + 1e-4 else _along(t, inner, left)
            m = re.search(r"\(width " + r"(-?[0-9.]+(?:e-?\d+)?)" + r"\)", blk)
            if cut is None:
                edits.append((a0 + m.start(), a0 + m.end(), f"(width {W.fmt(nk['w'])})"))
                seg_out = (LineString([t.start, t.end]).difference(land).length if land is not None
                           else math.dist(t.start, t.end))
                left -= seg_out
                if left <= 1e-6:
                    break
                continue
            # split: this block keeps the outer piece (pad-side end moved to the cut), a new narrow piece to the pad
            sp = s["sa"] if inner == "start" else s["se"]
            key = "start" if inner == "start" else "end"
            edits.append((a0 + sp[0], a0 + sp[1], f"({key} {W.fmt(cut[0])} {W.fmt(cut[1])})"))
            pad_end = t.start if inner == "start" else t.end
            uid = _split_uuid(t.uuid)
            extra.append(W.track_sexpr(s["net"], s["layer"], nk["w"], pad_end, cut, uid=uid,
                                       locked="(locked yes)" in blk))
            break
    out, pos = [], 0
    for a, b, rep in sorted(edits):
        out.append(text[pos:a])
        out.append(rep)
        pos = b
    out.append(text[pos:])
    text = "".join(out)
    return W._insert(text, extra) if extra else text


def _split_uuid(u):
    """The uuid of the narrow piece split off segment u (derived: the same on every run)."""
    import uuid as _uuid
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, f"haslam-pad-balance:{u}"))


def _along(t, inner, d):
    a, b = (t.start, t.end) if inner == "start" else (t.end, t.start)
    q = LineString([a, b]).interpolate(d)
    return (round(q.x, 6), round(q.y, 6))


def summary(rows):
    return dict(parts=len(rows), ratio_warnings=sum(1 for r in rows if r["ratio"]),
                physics_warnings=sum(1 for r in rows if r["physics"]),
                necks=sum(1 for r in rows if r.get("action") == "neck"),
                hazards=sum(1 for r in rows if r.get("action") == "hazard"))


def hazards(rows):
    """haslam.hazards entries (land_unbalanced) for the parts no neck balanced."""
    from haslam import hazards as H
    return [H.make("land_unbalanced", "warn", "assembly",
                   f"tombstone risk: {r['ref']} ({r['size']}) lands {abs(r['dt']):.2f} K apart at liquidus, "
                   f"{r['allow']:.2f} K tolerated; {r['hazard']}",
                   objects=[r["ref"], *r["nets"]],
                   evidence=dict(dt_k=r["dt"], allow_k=r["allow"], tracks_mm=r["tracks"],
                                 source="docs/research/routing/tombstone-land-balance.md"),
                   fix="give both lands similar copper within ~5 mm (a thinner track into the late land over a few "
                       "mm, or more copper into the early one), or ask for a slower ramp through liquidus")
            for r in rows if r.get("action") == "hazard"]


def load_injections(path):
    return json.loads(Path(path).read_text()) if path else None


def run(input_path, output_path, opts=None, workdir=None, injections=None, gate=True, timeout=900, log=print):
    """Plan, write and (gate) check against KiCad's DRC; a worse board drops every neck. Returns the report:
    summary before, necks, rows, hazards, DRC in and out, kept."""
    from . import drc
    inp = Path(input_path).resolve()
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-balance-"))
    wd.mkdir(parents=True, exist_ok=True)
    staged = W.stage(inp, wd / "in", "board")
    necks, rows = plan(staged, opts, injections)
    text = staged.read_text(encoding="utf-8")
    new = write(text, necks)
    rep = dict(board=str(inp), before=summary(rows), rows=rows, hazards=hazards(rows), planned=len(necks),
               neck_mm=round(sum(n["len"] for n in necks), 3))
    log(f"[pad-balance] {rep['before']}")
    if not gate:
        from . import journal as J
        J.write(new, output_path, inp)
        keys = {}
        for n in necks:
            for t, _e in n["segs"]:
                keys[t.uuid] = n["ref"]
                keys[_split_uuid(t.uuid)] = n["ref"]
        rep.update(kept=len(necks), gate=False, _entries=J.diff_entries("balance", text, new, keys))
        return rep
    out = Path(output_path)
    if not necks:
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
        log(f"[pad-balance] {len(necks)} necks; DRC {s0['errors']}/{s0['unconnected']} -> "
            f"{s1['errors']}/{s1['unconnected']}: {'dropped' if worse else 'kept'}")
        shutil.copy2(staged if worse else cand, out)
        rep["kept"] = 0 if worse else len(necks)
    for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        s_ = inp.with_suffix(ext)
        if s_.exists() and s_.resolve() != out.with_suffix(ext).resolve():
            shutil.copy2(s_, out.with_suffix(ext))
    if rep["kept"]:
        _n, after = plan(out, opts, injections)
        rep["after"] = summary(after)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.route.pad_balance", description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--report")
    ap.add_argument("--injections")
    ap.add_argument("--ramp", type=float, default=DEFAULTS["ramp"])
    ap.add_argument("--len-max", type=float, default=DEFAULTS["len_max"])
    ap.add_argument("--no-gate", action="store_true")
    a = ap.parse_args(argv)
    opts = dict(ramp=a.ramp, len_max=a.len_max)
    inj = load_injections(a.injections)
    if a.input == "check":
        _n, rows = plan(a.output, opts, inj)
        for r in rows:
            if r["physics"] or r["ratio"]:
                print(f"{r['ref']:6} {r['size']} {r['kind']} dT {r['dt']:+.2f} K (allow {r['allow']:.2f}) "
                      f"ratio: {'WARN' if r['ratio'] else 'ok'} physics: {'WARN' if r['physics'] else 'ok'} "
                      f"-> {r.get('action')} {r.get('hazard') or ''}")
        print(summary(rows))
        return 0
    rep = run(a.input, a.output, opts, injections=inj, gate=not a.no_gate)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({k: rep.get(k) for k in ("before", "after", "planned", "kept", "neck_mm")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
