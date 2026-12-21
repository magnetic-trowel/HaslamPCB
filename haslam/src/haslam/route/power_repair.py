# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local move-and-repair for power width on a routed board: move one part, re-route what it touches, keep the board
only when it is better as a whole.

    python -m haslam.route.power_repair ROUTED.kicad_pcb OUT.kicad_pcb [--placed PLACED.kicad_pcb] [--tries 4]
        [--seed 0] [--report R.json] [--workdir DIR]

A power net (class width >= 1.2 x Default, >= 2 pads; haslam.place.power_room.context) is necked where its tracks
are narrower than 0.95 x the class beyond 1 mm of every same-net pad and outside its own zones (the width measure's
`share_neck` numerator, haslam.route.width_human). For each necked net, worst first, candidate moves:

1. face: the partner of each of the net's small power pins (power_room.face_partners restricted to the net: the
   largest-pad part on the net turned and moved, <= 15 mm, so its pad lies ahead of the pin; taken at >= 20 % and
   1 mm lower approach cost; parts its courtyard lands on pushed by the minimal legal move);
2. push: the movable part with the most other-net pad length beside the neck (blockers: other-net pads within
   w/2 + c of the necked stretch), moved by the smallest legal step out of the stretch's corridor (power_room.Mover).

Each try (at most `tries` per board): the moved poses are written (power_room.write), the routing of every net with a
pad on a moved part is ripped (a net with a zone of its own only within RIP_NEAR mm of the moved parts, old and new
place; any other item that the moved parts' new pads or courtyards now touch with its net), the ripped power nets are
re-joined at class width by the critical grid router (route_tree: Prim from the largest pad, rule-D pad entries) and
everything still open by haslam.route.incremental.route_open (Freerouting on the open connections only, the rest
locked), then the bridge's last mile (bridge.last_mile_only: grid joins with their own rip-up) for what that left. The candidate is scored by KiCad's DRC (unconnected items, errors by type), the neck measure and, with `--judge`,
a width verdict's failing nets (a command writing JSON with a `fail` list, e.g. width_check.py's physics verdict at
the nets' i_max), and kept only when the board improves as a whole: no more unconnected items, no error type up, no
more failing nets, every hot loop (power_room.hot_loops, commutation cells and decap loops) within `loop_cap` x its
length on the `--placed` board (the placement before routing; default: the input), and neck mm down by >= `min_gain`
or fewer failing nets. Else the try is undone. Freerouting's session rounds the fixed wiring it hands back, so only
the items it added are taken (`new_items`). power_copper zones (haslam-pc:) are drawn for the routing under them: the
tries run without them and power_copper draws them again on a kept result, which must pass the same gate against
the input. Nothing changes the score; the report lists every try.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

REACH, TOL, WIDE = 1.0, 0.05, 1.2
RIP_NEAR = 1.5          # mm: on a net with its own zone, only routing this close to a moved part is ripped
DEFAULTS = dict(tries=4, min_gain=0.5, loop_cap=1.10, route_time=60.0)


def _log(msg):
    print(f"[haslam.route.power_repair {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


# ------------------------------------------------------------------------------------------------- measures
def power_ref(board):
    """width_human reference for the board's power nets (class width as the reference width)."""
    from collections import Counter
    from haslam.route.width_human import class_width
    w0 = board.rules.netclasses["Default"].track_width
    pads = Counter(p.net for f in board.footprints for p in f.pads if p.net)
    out = {}
    for net, n in pads.items():
        w = class_width(board, net) or w0
        if n >= 2 and w >= WIDE * w0 - 1e-9:
            out[net] = dict(w_h=w, w_class=w, human_mm=None, role=None, by_role=False, by_width=True, basis="class")
    return out


def neck_by_net(board):
    """{power net: neck mm} (track narrower than 0.95 x class beyond 1 mm of same-net pads, outside its zones)."""
    from haslam.route import width_human as WH
    ref = power_ref(board)
    rows = WH.measure_layout(board, ref, tol=TOL, reach=REACH, branch=False, pour=True)
    return {n: round(rows[n]["num"]["share_neck"], 2) if n in rows else 0.0 for n in ref}


def loops(board, decaps=True):
    from haslam.place import power_room as PR
    ctx = PR.context(board, loops=False)
    lp = PR.hot_loops(board, decaps=decaps)
    return ctx.loop_lengths(ctx.poses0, lp)


def judge_fails(cmd, pcb, workdir):
    """The width verdict's failing nets: `cmd` is a shell template with {pcb} and {out} (filled in quoted) that
    writes JSON with a `fail` list (e.g. width_check.py's physics verdict at the nets' i_max); None without a
    judge. A missing verdict must never look like zero failures."""
    import shlex
    import subprocess
    if not cmd:
        return None
    out = Path(workdir) / "judge.json"
    out.unlink(missing_ok=True)  # Work directories can be used for multiple runs.
    result = subprocess.run(cmd.format(pcb=shlex.quote(str(pcb)), out=shlex.quote(str(out))), shell=True,
                            capture_output=True, text=True)
    try:
        verdict = json.loads(out.read_text())
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Width judge produced no valid verdict (exit {result.returncode})") from exc
    failed = verdict.get("fail") if isinstance(verdict, dict) else None
    # width_check exits 1 with a valid non-empty failure list.
    if (not isinstance(failed, list) or not all(isinstance(n, str) for n in failed)
            or result.returncode not in (0, 1) or (result.returncode == 1 and not failed)):
        raise RuntimeError(f"Invalid width judge result (exit {result.returncode})")
    return sorted(failed)


def score(pcb, project, workdir, judge=None):
    """KiCad DRC (zones refilled), the neck measure and the judge's failing nets of `pcb` with `project`'s rules."""
    from haslam.board.kicad_file import load
    from haslam.route import drc as kdrc
    staged = kdrc.stage_board(str(pcb), str(project), str(workdir))
    s = kdrc.summary(kdrc.run(staged, Path(workdir) / "drc.json", cache=False))
    b = load(pcb, rules=True)
    nk = neck_by_net(b)
    return dict(unconnected=s["unconnected"], errors=s["by_type"], n_errors=s["errors"], neck=nk,
                neck_mm=round(sum(nk.values()), 2), loops=loops(b), fails=judge_fails(judge, staged, workdir))


def _nfail(f):
    return len(f) if isinstance(f, list) else (f or 0)


def better(new, old, ref_loops, min_gain, loop_cap):
    """(kept, why) for candidate score `new` against the current board's `old`: no more unconnected items, no
    error type up, hot loops within loop_cap x ref_loops, no more failing nets (judge), and neck mm down by
    >= min_gain or fewer failing nets."""
    if new["unconnected"] > old["unconnected"]:
        return False, f"unconnected {old['unconnected']} -> {new['unconnected']}"
    up = {k: v for k, v in new["errors"].items() if v > old["errors"].get(k, 0)}
    if up:
        return False, f"DRC errors up {up}"
    over = {k: round(v / ref_loops[k], 3) for k, v in new["loops"].items()
            if ref_loops.get(k) and v > loop_cap * ref_loops[k] + 1e-9}
    if over:
        return False, f"hot loops over {loop_cap} x {over}"
    f0, f1 = _nfail(old.get("fails")), _nfail(new.get("fails"))
    if isinstance(old.get("fails"), list) and (
            not isinstance(new.get("fails"), list) or set(new["fails"]) - set(old["fails"])):
        return False, f"new or unresolved width failures {old['fails']} -> {new.get('fails')}"
    if f1 > f0:
        return False, f"width verdict fails {old.get('fails')} -> {new.get('fails')}"
    if new["neck_mm"] > old["neck_mm"] - min_gain and f1 >= f0:
        return False, f"neck {old['neck_mm']} -> {new['neck_mm']} mm (gain < {min_gain}), fails {f0} -> {f1}"
    return True, f"neck {old['neck_mm']} -> {new['neck_mm']} mm, fails {f0} -> {f1}"


# ------------------------------------------------------------------------------------------------- candidates
def necks(board):
    """[(net, neck mm, stretches [(LineString, layer)], {ref: blocked mm})] of the power nets, worst first: the
    necked stretches (as neck_by_net) and the other-net pads within w/2 + c of them, by part."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.place import power_room as PR
    ctx = PR.context(board, loops=False)
    pads = {ref: ctx.pads(ref, ctx.poses0[ref]) for ref in ctx.fps}
    same = defaultdict(list)
    for pp in pads.values():
        for p, g in pp:
            if p.net:
                same[p.net].append(g)
    zones = defaultdict(list)
    for z in board.zones:
        if z.net:
            zones[z.net].append(z.outline)
    out = []
    for net, (w, c) in sorted(ctx.power.items()):
        g = w / 2 + c
        reach = unary_union(same[net]).buffer(REACH) if same[net] else None
        zone = unary_union(zones[net]) if zones.get(net) else None
        stretch = []
        for t in board.tracks:
            if t.net != net or t.width >= (1 - TOL) * w:
                continue
            seg = LineString([t.start, t.end])
            if reach is not None:
                seg = seg.difference(reach)
            if zone is not None and not zone.is_empty:
                seg = seg.difference(zone)
            if seg.is_empty or seg.length < 0.05:
                continue
            stretch.append((seg, t.layer))
        if not stretch:
            continue
        blk = defaultdict(float)
        for seg, _layer in stretch:
            area = seg.buffer(g, cap_style="flat")
            for ref, pp in pads.items():
                if any(pg.intersects(area) for p, pg in pp if p.net != net):
                    blk[ref] += seg.length
        out.append((net, round(sum(s.length for s, _ in stretch), 2), stretch, dict(blk)))
    return sorted(out, key=lambda r: -r[1])


def candidates(board, rows):
    """[(kind, net, detail)] in the order to try: for each necked net, its partner move, then its blockers."""
    from haslam.place import power_room as PR
    ctx = PR.context(board, loops=False)
    small_nets = {net for _r, _p, net, *_ in PR.small_power_pins(ctx, ctx.poses0) if net not in ctx.zoned}
    out = []
    for net, mm, _st, blk in rows:
        if net in small_nets:
            out.append(("face", net, None))
        for ref, b in sorted(blk.items(), key=lambda kv: -kv[1]):
            if ref not in ctx.fixed:
                out.append(("push", net, ref))
    return out


def move(board, cand, rows, loop_cap):
    """New poses {ref: pose} for one candidate move, and its report; None when no legal move."""
    from shapely.ops import unary_union
    from haslam.place import power_room as PR
    kind, net, ref = cand
    ctx = PR.context(board)
    poses = dict(ctx.poses0)
    mover = PR.Mover(ctx, poses, [], loop_cap=loop_cap)
    rep = {}
    if kind == "face":
        PR.face_partners(ctx, mover, report=rep, nets={net})
        took = [r for r in rep.get("partners") or [] if "cost_after" in r]
        if not took:
            return None, dict(rep, why="no partner pose >= 20 % better that is legal")
    else:
        w, c = ctx.power[net]
        row = next(r for r in rows if r[0] == net)
        corr = unary_union([s.buffer(w / 2 + c, cap_style="flat") for s, _ in row[2]])
        mover.reserves = [PR.Reserve("push", net, "", corr, pin=f"neck {row[1]} mm", courtyards=False)]
        got = mover.relocate(ref)
        if got is None:
            return None, dict(why=f"{ref}: no legal pose off the corridor")
        mover.set(ref, got[0], f"push off {net} neck")
    moved = {r: p for r, p in mover.poses.items() if p != ctx.poses0[r]}
    if not moved:
        return None, dict(rep, why="nothing moved")
    rep.update(PR.cost(ctx, mover.poses))
    return mover.poses, rep


# ------------------------------------------------------------------------------------------------- rip and route
def rip_items(board, moved, new_poses, rip_near=RIP_NEAR, local=False):
    """uuids of the routing to rip for parts `moved` (refs) going to `new_poses`, and the nets touched. `local`: the
    moved parts' own nets are ripped only near the parts (as zoned nets always are), not whole: a small move off a
    ground or rail track (haslam.route.rail_clear) must not re-route the whole ground net."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from haslam.place import power_room as PR
    ctx = PR.context(board, loops=False)
    zoned = {z.net for z in board.zones if z.net}
    nets = {p.net for r in moved for p in ctx.fps[r].pads if p.net}
    old = [g for r in moved for _p, g in ctx.pads(r, ctx.poses0[r])] + [ctx.courtyard(r, ctx.poses0[r]) for r in moved]
    new_pads = [(p.net, set(p.layers), g) for r in moved for p, g in ctx.pads(r, new_poses[r])]
    near = unary_union(old + [g for _n, _l, g in new_pads]
                       + [ctx.courtyard(r, new_poses[r]) for r in moved]).buffer(rip_near)
    clr = float(board.rules.clearance or 0.0)
    rip, touched = set(), set()
    for it in list(board.tracks) + list(board.vias):
        if it.locked:
            continue
        is_track = hasattr(it, "start")
        geom = LineString([it.start, it.end]).buffer(it.width / 2) if is_track else Point(it.x, it.y).buffer(it.size / 2)
        if it.net in nets:
            if (it.net not in zoned and not local) or geom.intersects(near):
                rip.add(it.uuid)
                touched.add(it.net)
            continue
        # other nets' copper that a moved part's new pads now come within clearance of, on a shared layer
        for n, lays, g in new_pads:
            if n == it.net:
                continue
            if is_track and it.layer not in lays and "*.Cu" not in lays:
                continue
            if geom.distance(g) < clr - 1e-6:
                rip.add(it.uuid)
                touched.add(it.net)
                break
    return rip, touched


def rails(pcb, out, nets, log=_log):
    """Re-join the ripped power nets `nets` at class width with the critical grid router (Prim from the largest pad,
    each pad to the copper so far; rule-D pad entries); what joins is written to `out` (unlocked). Returns
    {net: (joined, failed)}."""
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.route import critical, critical_write as W
    from haslam.route.critical_modules import Module, anchor, route_hop
    from haslam.route.critical_rails import _comp_anchors
    b = load(pcb, rules=True)
    ref = power_ref(b)
    s = critical.Session(str(pcb), opts=dict(rails="none", kinds=(), guards=(), complete_mm=0.0, island_mm=0.0,
                                             thermal_spokes=False, place_allocs=False, intent_source="none",
                                             keep_escapes=False), log=lambda m: None)
    sp, ctx = s.space, s.ctx
    m = Module(id="power_repair", kind="rail", spec={}, parts=[])
    layers = list(dict.fromkeys(l for l in (sp.cu[0], sp.cu[-1]) if l in sp.cu))
    rep = {}
    for net in sorted(nets, key=lambda n: -ref.get(n, {}).get("w_class", 0.0)):
        if net not in ref or any(z[0] == net for z in sp.zones):
            continue
        w = ref[net]["w_class"]
        seen, ts = set(), []
        for it in sp.pads:
            if it.net != net or it.kind != "pad" or it.fp is None or (it.fp, str(it.owner[1])) in seen:
                continue
            seen.add((it.fp, str(it.owner[1])))
            t = sp.terminal(it.fp, [it.owner[1]])
            if t is not None:
                ts.append(t)
        if len(ts) < 2:
            continue
        start = max(ts, key=lambda t: t.geom.area)
        seed = [(start.geom, tuple(start.layers))]
        failed, joined = [], 0
        for _k in range(len(ts)):
            comp = sp.component(net, seed)
            ids = {id(x) for x in comp}
            rest = [t for t in ts if t not in failed and not any(id(x) in ids for x in t.items)]
            if not rest:
                break
            geo = unary_union([x.geom.buffer(x.r) if x.r > 0 else x.geom for x in comp])
            t = min(rest, key=lambda t: geo.distance(t.geom))
            d = geo.distance(t.geom)
            lay = ctx.side_layer(t.fp)
            lf = {l: (1.0 if l == lay else 1.5) for l in layers}
            rt = route_hop(ctx, m, f"pr:{net}:{t.fp}:{t.pad}", net, [anchor(t)], _comp_anchors(ctx, comp), [w],
                           layers, via=len(layers) > 1, via_cost=5.0, layer_factor=lf, max_len=2.5 * d + 5.0,
                           optional=True)
            if rt is None:
                failed.append(t)
            else:
                joined += 1
        rep[net] = (joined, len(failed))
    tracks = [(it.net, next(iter(it.layers)), it.width, tuple(it.geom.coords[0]), tuple(it.geom.coords[-1]),
               W.new_uuid(), False) for it in sp.routed if it.kind == "track"]
    vias = [(it.net, it.geom.x, it.geom.y, it.width, it.drill, W.new_uuid(), False)
            for it in sp.routed if it.kind == "via"]
    if tracks or vias:
        W.append_items(str(pcb), str(out), tracks=tracks, vias=vias)
    else:
        shutil.copy(pcb, out)
    log(f"rails: {rep} ({len(tracks)} tracks, {len(vias)} vias)")
    return rep


def new_items(base, routed, out, tol=0.01):
    """out = base + the tracks and vias of `routed` that base does not have (within `tol` mm): Freerouting's
    session rounds the fixed wiring it hands back (0.001 mm moves put tracks that sat at the clearance limit over
    it), so only what it added is taken. Returns (tracks, vias) added."""
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    a, b = load(base), load(routed)

    def near(p, q):
        return abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol

    have = defaultdict(list)
    for t in a.tracks:
        have[(t.net, t.layer)].append(t)
    tracks = []
    for t in b.tracks:
        if any(abs(o.width - t.width) <= 1e-4 and ((near(o.start, t.start) and near(o.end, t.end))
                                                     or (near(o.start, t.end) and near(o.end, t.start)))
               for o in have[(t.net, t.layer)]):
            continue
        tracks.append((t.net, t.layer, t.width, tuple(t.start), tuple(t.end), W.new_uuid(), False, t.mid))
    vias = [(v.net, v.x, v.y, v.size, v.drill, W.new_uuid(), False) for v in b.vias
            if not any(o.net == v.net and near((o.x, o.y), (v.x, v.y)) for o in a.vias)]
    if tracks or vias:
        W.append_items(str(base), str(out), tracks=tracks, vias=vias)
    else:
        shutil.copy(base, out)
    return len(tracks), len(vias)


def _project(src, dst):
    for ext in (".kicad_pro", ".kicad_dru"):
        a, b = Path(src).with_suffix(ext), Path(dst).with_suffix(ext)
        if a.exists() and a.resolve() != b.resolve():
            shutil.copy2(a, b)


def attempt(cur, project, poses, wd, seed, route_time, log=_log, local=False):
    """The board `cur` with `poses`, its touched routing ripped and re-routed: returns the candidate path and info.
    `local`: rip_items's (the moved parts' nets ripped near them only)."""
    from haslam.board.kicad_file import load
    from haslam.place import power_room as PR
    from haslam.route import critical_write as W
    from haslam.route.incremental import route_open
    wd.mkdir(parents=True, exist_ok=True)
    b = load(cur, rules=True)
    moved = {fp.ref for fp in b.footprints if poses[fp.ref] != (fp.x, fp.y, fp.rot, fp.side)}
    rip, touched = rip_items(b, moved, poses, local=local)
    placed = wd / "moved.kicad_pcb"
    PR.write(cur, placed, b, poses)
    ripped = wd / "ripped.kicad_pcb"
    W.edit(str(placed), str(ripped), remove=rip)
    _project(project, ripped)
    power = set(power_ref(b))
    railed = wd / "railed.kicad_pcb"
    rrep = rails(ripped, railed, touched & power, log=log)
    _project(project, railed)
    opened = wd / "open.kicad_pcb"
    orep = route_open(str(railed), str(opened), seed=seed, time_s=route_time, workdir=str(wd / "open"),
                      log=lambda m: None)
    out = wd / "routed.kicad_pcb"
    added = new_items(railed, opened, out) if opened.exists() else None
    if added is None:
        shutil.copy(railed, out)
    _project(project, out)
    # what Freerouting could not reach with every other item locked: the bridge's last mile (grid joins with
    # their own rip-up, each round judged by KiCad's DRC), with the ripped board as the reference
    from haslam.route import bridge
    lm = wd / "lastmile.kicad_pcb"
    lrep = bridge.last_mile_only(str(ripped), str(out), str(lm), time_s=route_time, seed=seed,
                                 workdir=str(wd / "lastmile"), log=lambda m: None)
    if lm.exists():
        _project(project, lm)
        out = lm
    return out, dict(moved=sorted(moved), ripped=len(rip), nets=sorted(touched), rails=rrep,
                     route_open={k: orep.get(k) for k in ("status", "incomplete", "seconds")} if isinstance(orep, dict)
                     else None, last_mile={k: (lrep or {}).get(k) for k in ("status", "unconnected", "final")})


PC_PREFIX = "haslam-pc:"     # power_copper's zones (haslam.route.power_copper): drawn for the routing they cover


def strip_zones(src, dst, prefix=PC_PREFIX):
    """dst = src without the zones whose name starts with `prefix`; returns how many."""
    from haslam.route import critical_write as W
    text = Path(src).read_text(encoding="utf-8")
    out, pos, n = [], 0, 0
    for _h, a, b in W._blocks(text, ("zone",)):
        if f'(name "{prefix}' in text[a:b] or f"(name {prefix}" in text[a:b]:
            out.append(text[pos:a])
            pos = W._eat_newline(text, b)
            n += 1
    out.append(text[pos:])
    Path(dst).write_text("".join(out), encoding="utf-8")
    return n


def repour(src, dst, wd, neck="all"):
    """power_copper's vector zones (as the router's zones post-pass) on `src`; returns dst or None."""
    import subprocess
    r = subprocess.run([sys.executable, "-m", "haslam.route.power_copper", str(src), str(dst), "--mode", "vector",
                        "--vector-out", "zones", "--neck", neck, "--report", str(Path(wd) / "power_copper.json")],
                       capture_output=True, text=True)
    return dst if r.returncode == 0 and Path(dst).exists() else None


def repair(routed, out, placed=None, seed=0, tries=DEFAULTS["tries"], workdir=None, min_gain=DEFAULTS["min_gain"],
           loop_cap=DEFAULTS["loop_cap"], route_time=DEFAULTS["route_time"], zones_neck="all", judge=None, log=_log):
    """Up to `tries` gated move-and-repair tries on `routed`; writes the best board to `out`. Returns the report.

    A board with power_copper zones (named haslam-pc:): they are drawn for the routing they cover, so the tries run
    on the board without them and, when one is kept, power_copper draws them again on the result (--neck
    `zones_neck`), which is then kept only if it passes the same gate against the input."""
    from haslam.board.kicad_file import load
    routed, out = Path(routed).resolve(), Path(out).resolve()
    wd = Path(workdir or out.parent / "power_repair").resolve()
    wd.mkdir(parents=True, exist_ok=True)
    project = routed
    ref_loops = loops(load(placed or routed, rules=True))
    s_in = score(routed, project, wd / "score_in", judge)
    cur = wd / "cur0.kicad_pcb"
    npc = strip_zones(routed, cur)
    _project(project, cur)
    s0 = score(cur, project, wd / "score0", judge) if npc else s_in
    rep = dict(input=s_in, start=s0, power_copper_zones=npc, ref_loops=ref_loops, tries=[], kept=0)
    log(f"start: neck {s0['neck_mm']} mm ({s_in['neck_mm']} with its {npc} power_copper zones), "
        f"unconnected {s0['unconnected']}, errors {s0['errors']}")
    tried, done = 0, set()
    while tried < tries:
        b = load(cur, rules=True)
        rows = [r for r in necks(b) if r[1] >= min_gain]
        cands = [c for c in candidates(b, rows) if c not in done]
        if not cands:
            break
        cand = cands[0]
        done.add(cand)
        poses, mrep = move(b, cand, rows, loop_cap)
        row = dict(cand=list(cand), move={k: mrep.get(k) for k in ("why", "displaced", "displacement_mm",
                                                                    "loop_ratio", "partners") if k in mrep})
        if poses is None:
            rep["tries"].append(row)        # no legal move: not a try (nothing routed)
            continue
        tried += 1
        twd = wd / f"try{tried}"
        try:
            cand_pcb, info = attempt(cur, project, poses, twd, seed, route_time, log=log)
            s1 = score(cand_pcb, project, twd / "score", judge)
        except Exception as e:      # noqa: BLE001 - a failed try is undone, never the board lost
            row.update(error=f"{type(e).__name__}: {e}")
            rep["tries"].append(row)
            continue
        keep, why = better(s1, s0, ref_loops, min_gain, loop_cap)
        row.update(info, score={k: s1[k] for k in ("unconnected", "errors", "neck_mm", "neck", "loops", "fails")}, kept=keep,
                   why=why)
        rep["tries"].append(row)
        log(f"try {tried} {cand}: {why} -> {'kept' if keep else 'undone'}")
        if keep:
            nxt = wd / f"cur{tried}.kicad_pcb"
            shutil.copy(cand_pcb, nxt)
            _project(project, nxt)
            cur, s0 = nxt, s1
            rep["kept"] += 1
            done = {c for c in done if c[0] == "face"}     # a new board: its blockers may be new
    final, s_end = routed, s_in
    if rep["kept"]:
        final, s_end = cur, s0
        if npc:
            z = repour(cur, wd / "repoured.kicad_pcb", wd, zones_neck)
            if z is not None:
                _project(project, z)
                sz = score(z, project, wd / "score_repoured", judge)
                ok, why = better(sz, s_in, ref_loops, min_gain, loop_cap)
                rep["repour"] = dict(score={k: sz[k] for k in ("unconnected", "errors", "neck_mm", "neck")}, kept=ok,
                                     why=why)
                final, s_end = (z, sz) if ok else (routed, s_in)
            else:
                rep["repour"] = dict(error="power_copper failed")
                final, s_end = routed, s_in
    shutil.copy(final, out)
    _project(project, out)
    rep["end"] = s_end
    rep["changed"] = final != routed
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--placed", help="the board before routing: hot loops are judged against it (default: input)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tries", type=int, default=DEFAULTS["tries"])
    ap.add_argument("--min-gain", type=float, default=DEFAULTS["min_gain"])
    ap.add_argument("--loop-cap", type=float, default=DEFAULTS["loop_cap"])
    ap.add_argument("--route-time", type=float, default=DEFAULTS["route_time"])
    ap.add_argument("--zones-neck", default="all", help="power_copper --neck when its zones are drawn again")
    ap.add_argument("--judge", help="shell template with {pcb} and {out} writing JSON with a 'fail' list: a width "
                                    "verdict whose failing nets may not grow (and whose drop counts as a gain)")
    ap.add_argument("--workdir")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = repair(a.input, a.output, placed=a.placed, seed=a.seed, tries=a.tries, workdir=a.workdir,
                 min_gain=a.min_gain, loop_cap=a.loop_cap, route_time=a.route_time, zones_neck=a.zones_neck,
                 judge=a.judge)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1, default=str) + "\n")
    print(json.dumps(dict(input=rep["input"]["neck_mm"], start=rep["start"]["neck_mm"], end=rep["end"]["neck_mm"],
                          kept=rep["kept"], changed=rep["changed"],
                          tries=len([t for t in rep["tries"] if "kept" in t]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
