# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power-width arms built from haslam's own routing tools around the Freerouting bridge.

    python haslam_arms.py rails_first INPUT OUTPUT [--seed N] [--time S] [--neckdown] [--report FILE]

rails_first: on the unrouted board, the critical grid router (haslam.route.critical_grid via a
critical.Session with no modules) routes every power net (class >= 1.2 x Default, >= 2 pads, no zone of its
own) as a Prim tree from pad to the copper laid so far, at the class width; the router necks only the final
piece into a land the class cannot enter (rule D, pad_entry.neck_width). The copper is locked and the
bridge (`haslam.route.cli route`, the baseline's command) routes the rest around it.

Runs in the haslam venv (PYTHONPATH=<repo>/haslam/src). Prints a JSON line per stage to stderr.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from haslam.route.drc import kicad_cli  # KiCad's CLI, also through HASLAM_KICAD_WRAP (a container KiCad)

WIDE = 1.2


def log(msg):
    print(f"[haslam_arms {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def power_nets(board):
    """{net: class width} for nets whose class is >= WIDE x Default and that have >= 2 pads."""
    from haslam.route.width_human import class_width
    w0 = board.rules.netclasses["Default"].track_width
    pads = Counter(p.net for f in board.footprints for p in f.pads if p.net)
    out = {}
    for net, n in pads.items():
        w = class_width(board, net) or w0
        if n >= 2 and w >= WIDE * w0 - 1e-9:
            out[net] = w
    return out


def session(path, extra=None):
    from haslam.route import critical
    opts = dict(rails="none", kinds=(), guards=(), complete_mm=0.0, island_mm=0.0, thermal_spokes=False,
                place_allocs=False, intent_source="none")
    opts.update(extra or {})
    return critical.Session(path, opts=opts, log=lambda m: log("crit: " + m))


def terminals(s, net):
    """The net's pads as critical_space Terminals, one per (footprint, pad number)."""
    sp = s.space
    seen, out = set(), []
    for it in sp.pads:
        if it.net != net or it.kind != "pad" or it.fp is None:
            continue
        key = (it.fp, str(it.owner[1]))
        if key in seen:
            continue
        seen.add(key)
        t = sp.terminal(it.fp, [it.owner[1]])
        if t is not None:
            out.append(t)
    return out


def has_zone(s, net):
    return any(z[0] == net for z in s.space.zones)


def route_tree(s, net, w, m, tag="rf", max_len_f=2.5):
    """Prim tree of `net` at width w: each step joins the unconnected pad nearest to the copper of the
    biggest connected component. Returns (joined, failed pads)."""
    from shapely.ops import unary_union
    from haslam.route.critical_modules import anchor, route_hop
    from haslam.route.critical_rails import _comp_anchors
    sp = s.space
    ctx = s.ctx
    ts = terminals(s, net)
    if len(ts) < 2:
        return 0, []
    layers = [l for l in (sp.cu[0], sp.cu[-1]) if l in sp.cu]
    layers = list(dict.fromkeys(layers))
    # start at the pad with most copper (the source/bulk side)
    start = max(ts, key=lambda t: t.geom.area)
    seed = [(start.geom, tuple(start.layers))]
    failed, joined = [], 0
    for k in range(len(ts)):
        comp = sp.component(net, seed)
        ids = {id(x) for x in comp}
        rest = [t for t in ts if t not in failed and not any(id(x) in ids for x in t.items)]
        if not rest:
            break
        geo = unary_union([x.geom.buffer(x.r) if x.r > 0 else x.geom for x in comp])
        t = min(rest, key=lambda t: geo.distance(t.geom))
        d = geo.distance(t.geom)
        lay = s.ctx.side_layer(t.fp)
        lf = {l: (1.0 if l == lay else 1.5) for l in layers}
        rt = route_hop(ctx, m, f"{tag}:{net}:{t.fp}:{t.pad}", net, [anchor(t)], _comp_anchors(ctx, comp), [w],
                       layers, via=len(layers) > 1, via_cost=5.0, layer_factor=lf,
                       max_len=max_len_f * d + 5.0, optional=True)
        if rt is None:
            failed.append(t)
        else:
            joined += 1
    return joined, failed


def write_locked(s, src, dst):
    """src + the session's committed copper (locked), project files beside dst."""
    from haslam.route import critical_write as W
    tracks, vias = s.copper()
    W.append_items(str(src), str(dst),
                   tracks=[(t.net, t.layer, t.width, t.start, t.end, t.uuid, True, t.mid) for t in tracks],
                   vias=[(v.net, v.x, v.y, v.size, v.drill, v.uuid, True) for v in vias], zones=[])
    copy_project(src, dst)
    return len(tracks), len(vias)


def copy_project(src, dst):
    src, dst = Path(src), Path(dst)
    for ext in (".kicad_pro", ".kicad_dru"):
        a, b = src.with_suffix(ext), dst.with_suffix(ext)
        if a.exists() and a.resolve() != b.resolve():
            shutil.copy2(a, b)


def bridge(inp, out, seed, time_s, neckdown=False, report=None, extra=()):
    cmd = [sys.executable, "-m", "haslam.route.cli", "route", str(inp), str(out), "--seed", str(seed),
           "--time", str(int(time_s))]
    if neckdown:
        cmd.append("--neckdown")
    if report:
        cmd += ["--report", str(report)]
    cmd += list(extra)
    log("$ " + " ".join(cmd))
    return subprocess.run(cmd).returncode


def rails_first(a):
    from haslam.board.kicad_file import load
    from haslam.route.critical_modules import Module
    t0 = time.monotonic()
    inp, out = Path(a.input).resolve(), Path(a.output).resolve()
    b = load(inp, rules=True)
    nets = power_nets(b)
    s = session(inp)
    m = Module(id="rails_first", kind="rail", spec={}, parts=[])
    rep = {}
    # widest class first, then the net with the fewest pads (shorter trees wall in less)
    order = sorted(nets, key=lambda n: (-nets[n], len(terminals(s, n)), n))
    for net in order:
        if has_zone(s, net) and not a.zone_nets:
            rep[net] = dict(skipped="zone")
            continue
        j, f = route_tree(s, net, nets[net], m)
        rep[net] = dict(w=nets[net], joined=j, failed=[f"{t.fp[:8]}:{t.pad}" for t in f])
        log(f"{net}: w {nets[net]} joined {j} failed {len(f)}")
        if f and a.whole:
            # a partial tree only walls the bridge in: the net is left to the bridge (and the post-passes)
            mine = [it for it in m.copper if it.net == net]
            s.space.remove(mine)
            m.copper = [it for it in m.copper if it.net != net]
            rep[net]["dropped"] = len(mine)
            log(f"{net}: partial tree dropped ({len(mine)} items)")
    pre = out.with_name(out.stem + ".pre.kicad_pcb")
    nt, nv = write_locked(s, inp, pre)
    log(f"pre-routed: {nt} tracks, {nv} vias in {time.monotonic() - t0:.1f} s")
    left = a.time - (time.monotonic() - t0)
    rc = bridge(pre, out, a.seed, max(30.0, left), neckdown=a.neckdown, report=a.report)
    rescue = None
    if out.exists() and not a.no_rescue:
        copy_project(inp, out)
        d0 = kicad_drc(out, out.with_suffix(".drc0.json"))
        if d0[1]:
            # locked pre-routes walled a pin in: once more with them unlocked (Freerouting may shove or rip
            # them), the better board kept (fewer unconnected, then no more errors)
            soft = out.with_name(out.stem + ".pre-soft.kicad_pcb")
            from haslam.route import critical_write as W
            W.edit(str(pre), str(soft), unlock="all")
            copy_project(inp, soft)
            o2 = out.with_name(out.stem + ".soft.kicad_pcb")
            bridge(soft, o2, a.seed, a.time, neckdown=a.neckdown)
            d1 = None
            if o2.exists():
                copy_project(inp, o2)
                d1 = kicad_drc(o2, o2.with_suffix(".drc.json"))
                if d1[1] < d0[1] or (d1[1] == d0[1] and sum(d1[0].values()) < sum(d0[0].values())):
                    shutil.copy2(o2, out)
            rescue = dict(locked=d0, unlocked=d1, kept="unlocked" if d1 and (d1[1] < d0[1]) else "locked")
            best = d1 if rescue["kept"] == "unlocked" else d0
            if best[1]:
                # still open: the plain bridge on the input (the baseline), kept when it closes more
                o3 = out.with_name(out.stem + ".plain.kicad_pcb")
                bridge(inp, o3, a.seed, a.time, neckdown=a.neckdown)
                if o3.exists():
                    copy_project(inp, o3)
                    d2 = kicad_drc(o3, o3.with_suffix(".drc.json"))
                    rescue["plain"] = d2
                    if d2[1] < best[1]:
                        shutil.copy2(o3, out)
                        rescue["kept"] = "plain"
            log(f"rescue: {rescue}")
    prep = None
    if out.exists() and a.post:
        prep = post(a, inp, out, out, out.parent / "post")
    if a.report:
        _merge_report(a.report, dict(rails_first=rep, pre_tracks=nt, pre_vias=nv, rescue=rescue, post=prep))
    return rc


# ----------------------------------------------------------------------------- rewiden
def kicad_drc(pcb, out_json):
    """(errors by type, unconnected) of KiCad's DRC on pcb (zones refilled in memory, board unchanged)."""
    r = subprocess.run([*kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones",
                        "-o", str(out_json), str(pcb)], capture_output=True, text=True)
    d = json.loads(Path(out_json).read_text())
    err = Counter(v["type"] for v in d.get("violations", []) if v.get("severity") == "error")
    return dict(err), len(d.get("unconnected_items", []))


def drc_worse(new, old):
    """Whether DRC result `new` is worse than `old`: more unconnected, or more errors of any type."""
    (e1, u1), (e0, u0) = new, old
    return u1 > u0 or any(v > e0.get(k, 0) for k, v in e1.items())


def _pad_geoms(s, net):
    from shapely.ops import unary_union
    g = [it.geom for it in s.space.pads if it.net == net and it.kind == "pad"]
    return unary_union(g) if g else None


def neck_chains(s, net, w, reach=1.0, tol=0.05, min_beyond=0.5):
    """The net's necked connections: runs of existing tracks narrower than (1 - tol) w, split at pads, at
    junctions (three or more track ends) and where they meet copper of the net that is not narrow; a via whose
    tracks are all narrow is inside a run. Kept when the run's length beyond `reach` of the net's pads is at
    least `min_beyond`: [(beyond mm, [Item])], longest first."""
    from shapely.geometry import Point
    sp = s.space
    pads = _pad_geoms(s, net)
    narrow = [it for it in sp.existing if it.net == net and it.kind == "track" and it.width < (1 - tol) * w]
    if not narrow:
        return []
    tracks = [it for it in sp.existing if it.net == net and it.kind == "track"]
    vias = [it for it in sp.existing if it.net == net and it.kind == "via"]

    def key(p, layer):
        return (layer, round(p[0], 3), round(p[1], 3))
    # nodes: (layer, x, y); a via node is shared by its layers
    alias = {}
    for v in vias:
        for l in v.layers:
            alias[key((v.geom.x, v.geom.y), l)] = ("via", id(v))

    def node(p, layer):
        k = key(p, layer)
        return alias.get(k, k)
    adj = defaultdict(list)
    wide_nodes = set()
    for t in tracks:
        l = next(iter(t.layers))
        c = t.geom.coords
        a, b = node(c[0], l), node(c[-1], l)
        if t.width < (1 - tol) * w:
            adj[a].append((t, b))
            adj[b].append((t, a))
        else:
            wide_nodes |= {a, b}
    via_by = {("via", id(v)): v for v in vias}
    for k, v in via_by.items():
        if k not in adj:
            continue
    padsl = {}
    for it in sp.pads:
        if it.net == net and it.kind == "pad":
            for l in it.layers:
                padsl.setdefault(l, []).append(it.geom)

    def terminal(n):
        if n in wide_nodes or len(adj[n]) != 2:
            return True
        if n[0] == "via":
            return False
        l, x, y = n
        return any(g.distance(Point(x, y)) < 1e-3 for g in padsl.get(l, ()))
    seen, out = set(), []
    for t0 in narrow:
        if id(t0) in seen:
            continue
        # walk both ways from t0 until terminals
        seen.add(id(t0))
        items = [t0]
        l = next(iter(t0.layers))
        c = t0.geom.coords
        for start in (node(c[0], l), node(c[-1], l)):
            n, prev = start, t0
            while not terminal(n):
                nxt = [(t, m) for t, m in adj[n] if t is not prev and id(t) not in seen]
                if not nxt:
                    break
                if n[0] == "via":
                    items.append(via_by[n])
                t, m = nxt[0]
                seen.add(id(t))
                items.append(t)
                n, prev = m, t
        beyond = 0.0
        for it in items:
            if it.kind != "track":
                continue
            g = it.geom if pads is None else it.geom.difference(pads.buffer(reach))
            beyond += g.length
        if beyond >= min_beyond:
            out.append((beyond, items))
    return sorted(out, key=lambda x: -x[0])


def islands(s, net):
    """Connected parts of the net's pads and copper (zones not counted): [[Item]]."""
    sp = s.space
    items = [it for it in sp.pads if it.net == net and it.kind == "pad"]
    items += [it for it in sp.routed + sp.existing if it.net == net]
    seen, out = set(), []
    for it in items:
        if id(it) in seen:
            continue
        comp = sp.component(net, [(it.geom.buffer(it.r) if it.r > 0 else it.geom, tuple(it.layers))])
        comp = comp or [it]
        seen |= {id(x) for x in comp}
        out.append(comp)
    return out


def _restore(sp, items):
    for it in items:
        (sp.existing if it.owner == "existing" else sp.routed).append(it)
        for l in it.layers:
            if l in sp.items:
                sp.items[l].append(it)
    sp.invalidate()


def rejoin(s, net, widths, m, tag, max_len_f=2.5):
    """Join the net's islands, smallest first, to the rest at the first of `widths` that routes. Returns the new
    items, or None (nothing committed) when some island found no route."""
    from shapely.ops import unary_union
    from haslam.route.critical_modules import route_hop
    from haslam.route.critical_rails import _comp_anchors
    sp, ctx = s.space, s.ctx
    layers = list(dict.fromkeys(l for l in (sp.cu[0], sp.cu[-1]) if l in sp.cu))
    n0 = len(m.copper)
    for k in range(32):
        isl = islands(s, net)
        if len(isl) < 2:
            return m.copper[n0:]
        isl.sort(key=lambda c: sum(x.geom.length if x.kind == "track" else 0.1 for x in c))
        small, rest = isl[0], [x for c in isl[1:] for x in c]
        ga = unary_union([x.geom.buffer(x.r) if x.r > 0 else x.geom for x in small])
        gb = unary_union([x.geom.buffer(x.r) if x.r > 0 else x.geom for x in rest])
        d = ga.distance(gb)
        rt = route_hop(ctx, m, f"{tag}:{k}", net, _comp_anchors(ctx, small), _comp_anchors(ctx, rest), widths,
                       layers, via=len(layers) > 1, via_cost=5.0, max_len=max_len_f * d + 5.0, optional=True)
        if rt is None:
            new = m.copper[n0:]
            sp.remove(new)
            del m.copper[n0:]
            return None
    return None


def rejoin_rip(s, net, widths, m, tag, chain, power, margin=1.5):
    """rejoin with the unlocked tracks and vias of signal nets (not in `power`) near the chain taken out first;
    those the new copper does not conflict with come back. (new items, ripped foreign items) or None."""
    from shapely.geometry import box
    from haslam.route.lastmile import _conflicts
    sp = s.space
    x0 = min(it.geom.bounds[0] for it in chain) - margin
    y0 = min(it.geom.bounds[1] for it in chain) - margin
    x1 = max(it.geom.bounds[2] for it in chain) + margin
    y1 = max(it.geom.bounds[3] for it in chain) + margin
    win = box(x0, y0, x1, y1)
    cand = {id(it): it for l in sp.cu for it in sp.query(l, win.bounds)
            if it.kind in ("track", "via") and it.owner == "existing" and not it.locked and it.net
            and it.net not in power and it.geom.intersects(win)}
    cand = list(cand.values())
    if not cand:
        return None
    sp.remove(cand)
    new = rejoin(s, net, widths, m, tag)
    if new is None:
        _restore(sp, cand)
        return None
    newset = set(new)
    keep = [it for it in cand if not _conflicts(sp, it, newset)]
    _restore(sp, keep)
    return new, [it for it in cand if it not in keep]


def rewiden_pass(src, dst, widths_f=(1.0,), log_=log, rip=False, rip_margin=1.5):
    """One round on routed board src: every neck chain of every power net (no zone of its own), largest first,
    ripped and its net's islands re-joined at the class width (widths_f x class, first that routes); kept in the
    space when every island joins, put back otherwise. Writes dst (src - ripped + new, unlocked). Returns
    (chains tried, chains rewidened, per-net log)."""
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    from haslam.route.critical_modules import Module
    b = load(src, rules=True)
    nets = power_nets(b)
    # on a routed board every other pin already has its copper: no escape space to keep (route_hop's boxes_in)
    s = session(src, dict(keep_escapes=False))
    sp = s.space
    m = Module(id="rewiden", kind="rail", spec={}, parts=[])
    ripped, tried, done, rep = [], 0, 0, {}
    ripped_foreign = []
    for net in sorted(nets, key=lambda n: (-nets[n], n)):
        if has_zone(s, net):
            continue
        w = nets[net]
        widths = [round(w * f, 3) for f in widths_f]
        chains = neck_chains(s, net, w)
        for c, (beyond, items) in enumerate(chains):
            if any(it not in sp.existing for it in items):
                continue
            tried += 1
            sp.remove(items)
            new = rejoin(s, net, widths, m, f"rw:{net}:{c}")
            if new is None and rip:
                got = rejoin_rip(s, net, widths, m, f"rwr:{net}:{c}", items, set(nets), rip_margin)
                if got is not None:
                    new, gone = got
                    ripped_foreign += [it.uuid for it in gone]
                    rep.setdefault(net, []).append(f"ripped {len(gone)} items of {sorted({it.net for it in gone})}")
            if new is None:
                _restore(sp, items)
                rep.setdefault(net, []).append(f"chain {beyond:.1f} mm: no route")
            else:
                ripped += [it.uuid for it in items]
                done += 1
                rep.setdefault(net, []).append(f"chain {beyond:.1f} mm: rewidened ({len(new)} items)")
    tracks = [(it.net, next(iter(it.layers)), it.width, tuple(it.geom.coords[0]), tuple(it.geom.coords[-1]),
               W.new_uuid(), False) for it in sp.routed if it.kind == "track"]
    vias = [(it.net, it.geom.x, it.geom.y, it.width, it.drill, W.new_uuid(), False)
            for it in sp.routed if it.kind == "via"]
    W.edit(str(src), str(dst), remove=ripped + ripped_foreign)
    if tracks or vias:
        W.append_items(str(dst), str(dst), tracks=tracks, vias=vias)
    copy_project(src, dst)
    log_(f"rewiden: {done}/{tried} chains rewidened, {len(tracks)} tracks {len(vias)} vias added, "
         f"{len(ripped_foreign)} foreign items ripped")
    return tried, done, rep, len(ripped_foreign)


def rewiden_rounds(inp, r0, wd, rounds=3, widths=(1.0,), rip=False, seed=1):
    """Up to `rounds` rewiden passes on routed board r0 (project files beside it), each kept only when KiCad's DRC
    is no worse than the board before it. Returns (best board, per-round log)."""
    best = r0
    base = kicad_drc(best, wd / "drc0.json")
    log(f"routed: DRC {base}")
    out = []
    for k in range(1, rounds + 1):
        cand = wd / f"round{k}.kicad_pcb"
        tried, done, rep, nrip = rewiden_pass(best, cand, widths_f=widths, rip=rip)
        if not done:
            out.append(dict(round=k, tried=tried, done=0))
            break
        if nrip:
            # the ripped signal nets re-joined by the bridge's last mile (grid router, own rip-up, DRC-judged)
            lm = wd / f"round{k}.lm.kicad_pcb"
            subprocess.run([sys.executable, "-m", "haslam.route.cli", "lastmile", str(inp), str(cand), str(lm),
                            "--seed", str(seed), "--time", "60"])
            if lm.exists():
                copy_project(inp, lm)
                cand = lm
        d = kicad_drc(cand, wd / f"drc{k}.json")
        keep = not drc_worse(d, base)
        out.append(dict(round=k, tried=tried, done=done, drc=d, kept=keep, nets=rep, rip=bool(nrip)))
        log(f"round {k}: {done}/{tried} chains, DRC {d} -> {'kept' if keep else 'dropped'}")
        if not keep and nrip:
            # the rip-up round is worse (a ripped net the last mile could not re-join): the round without rip-up
            cand = wd / f"round{k}.norip.kicad_pcb"
            tried, done, rep, _ = rewiden_pass(best, cand, widths_f=widths, rip=False)
            if done:
                d = kicad_drc(cand, wd / f"drc{k}.norip.json")
                keep = not drc_worse(d, base)
                out.append(dict(round=k, tried=tried, done=done, drc=d, kept=keep, nets=rep, rip=False))
                log(f"round {k} without rip-up: {done}/{tried} chains, DRC {d} -> {'kept' if keep else 'dropped'}")
            rip = False      # later rounds without rip-up too
        if not keep:
            break
        best, base = cand, d
    return best, out


def zones_post(inp, board, wd, neck="all"):
    """power_copper's zones_neck post-pass (vector zones, necks at small lands: power_copper --neck `neck`) on
    `board`, kept when KiCad's DRC is no worse. Returns (board kept, log); the log has the routed board's sha1 (arms
    that differ only in the post-pass should match) and power_copper's planned and kept copper."""
    z = wd / "zones.kicad_pcb"
    zr = wd / "zones.report.json"
    sha = hashlib.sha1(Path(board).read_bytes()).hexdigest()[:12]
    r = subprocess.run([sys.executable, "-m", "haslam.route.power_copper", str(board), str(z), "--mode", "vector",
                        "--vector-out", "zones", "--neck", neck, "--report", str(zr)], capture_output=True, text=True)
    if not z.exists():
        return board, dict(error=f"rc {r.returncode}: {r.stderr[-300:]}", routed_sha1=sha)
    pc = {}
    try:
        pr = json.loads(zr.read_text())
        sel = dict(pr["planned"].get("neck_selective") or {})
        sel.pop("why", None)
        pc = dict(neck=neck, vector_mm2=pr["planned"].get("vector_mm2"), zones_kept=pr["kept"].get("vector_zones"),
                  reverted=pr.get("reverted"), neck_selective=sel or None)
    except (OSError, ValueError, KeyError):
        pass
    copy_project(inp, z)
    d0 = kicad_drc(board, wd / "zones.drc0.json")
    d1 = kicad_drc(z, wd / "zones.drc1.json")
    keep = not drc_worse(d1, d0)
    log(f"zones_neck: DRC {d0} -> {d1}: {'kept' if keep else 'dropped'}")
    return (z if keep else board), dict(drc0=d0, drc1=d1, kept=keep, routed_sha1=sha, power_copper=pc)


def balance_post(inp, board, wd):
    """haslam.route.pad_balance (necks that balance the reflow heating of small two-terminal parts' lands, its own
    DRC gate; currents by its fallback rule, no injections: what the router knows) on `board`, then this harness's
    DRC gate as for zones. Returns (board kept, report)."""
    z = wd / "balance.kicad_pcb"
    zr = wd / "balance.report.json"
    copy_project(inp, board)
    r = subprocess.run([sys.executable, "-m", "haslam.route.pad_balance", str(board), str(z), "--report", str(zr)],
                       capture_output=True, text=True)
    log(f"pad_balance rc {r.returncode}: {r.stdout[-400:]}{r.stderr[-1500:]}")
    if r.returncode or not z.exists():
        return board, dict(error=r.stderr[-500:])
    copy_project(inp, z)
    pr = json.loads(zr.read_text())
    keep_keys = ("before", "after", "planned", "kept", "removed_mm2", "added_mm2", "drc_in", "drc_out")
    rep = {k: pr.get(k) for k in keep_keys}
    rep["remedies"] = [{k: x.get(k) for k in ("ref", "size", "action", "dt", "dt_after", "neck", "widen", "patch",
                                              "cost_mm2", "amps", "ramp", "ramp_from")}
                       for x in pr["rows"] if x.get("action") in ("neck", "widen", "patch", "combo")]
    rep["hazards"] = [x["message"] for x in pr.get("hazards") or []]
    if not pr.get("kept"):
        return board, rep
    d0 = kicad_drc(board, wd / "balance.drc0.json")
    d1 = kicad_drc(z, wd / "balance.drc1.json")
    keep = not drc_worse(d1, d0)
    rep.update(gate0=d0, gate1=d1, gate_kept=keep)
    log(f"balance: DRC {d0} -> {d1}: {'kept' if keep else 'dropped'}")
    return (z if keep else board), rep


def post(a, inp, routed, out, wd):
    """The post-passes `a.post` names (rewiden, zones, balance) on routed board `routed`, in that order; out = the
    result."""
    steps = [x for x in (getattr(a, "post", "") or "").split(",") if x]
    wd.mkdir(exist_ok=True)
    copy_project(inp, routed)
    best, rep = Path(routed), {}
    if "rewiden" in steps:
        best, rep["rewiden"] = rewiden_rounds(inp, best, wd, a.rounds, a.widths, a.rip, a.seed)
    if "zones" in steps:
        best, rep["zones"] = zones_post(inp, best, wd, getattr(a, "neck", "all") or "all")
    if "balance" in steps:
        best, rep["balance"] = balance_post(inp, best, wd)
    if best.resolve() != Path(out).resolve():
        shutil.copy2(best, out)
    copy_project(inp, out)
    return rep


def rewiden(a):
    t0 = time.monotonic()
    inp, out = Path(a.input).resolve(), Path(a.output).resolve()
    wd = out.parent / "rewiden"
    wd.mkdir(exist_ok=True)
    r0 = wd / "routed0.kicad_pcb"
    rc = bridge(inp, r0, a.seed, a.time, neckdown=a.neckdown, report=a.report)
    if not r0.exists():
        return rc
    a.post = ",".join(["rewiden"] + [x for x in (a.post or "").split(",") if x and x != "rewiden"])
    rep = post(a, inp, r0, out, wd)
    if a.report:
        _merge_report(a.report, dict(post=rep, seconds=round(time.monotonic() - t0, 1)))
    return 0


def plain(a):
    """The baseline bridge, then the post-passes `--post` names."""
    t0 = time.monotonic()
    inp, out = Path(a.input).resolve(), Path(a.output).resolve()
    wd = out.parent / "plain"
    wd.mkdir(exist_ok=True)
    r0 = wd / "routed0.kicad_pcb"
    rc = bridge(inp, r0, a.seed, a.time, neckdown=a.neckdown, report=a.report)
    if not r0.exists():
        return rc
    rep = post(a, inp, r0, out, wd)
    if a.report:
        _merge_report(a.report, dict(post=rep, seconds=round(time.monotonic() - t0, 1)))
    return 0


# ----------------------------------------------------------------------------- corridor
CORR = "haslam-crit:corr:"


def corridor(a):
    """Reserved corridors: the power trees of rails_first (critical grid router, class width), less their necked
    pieces and less `trim` mm around the net's pads the class cannot enter, written as `haslam-crit:` zones of the
    net (hard obstacles for other nets, a pin of the net for Freerouting) plus the trees' vias, locked. The bridge
    routes everything, joining the corridor pieces; then the corridors become tracks along the tree at class width
    (`--keep zones`: they stay as zones, renamed without the haslam-crit: prefix)."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    from haslam.route.critical_modules import Module
    t0 = time.monotonic()
    inp, out = Path(a.input).resolve(), Path(a.output).resolve()
    wd = out.parent / "corridor"
    wd.mkdir(exist_ok=True)
    b = load(inp, rules=True)
    nets = power_nets(b)
    s = session(inp)
    sp = s.space
    m = Module(id="corridor", kind="rail", spec={}, parts=[])
    order = sorted(nets, key=lambda n: (-nets[n], len(terminals(s, n)), n))
    rep = {}
    for net in order:
        if has_zone(s, net):
            rep[net] = dict(skipped="zone")
            continue
        j, f = route_tree(s, net, nets[net], m)
        rep[net] = dict(w=nets[net], joined=j, failed=len(f))
    zones, spine, vias = [], [], []
    for net in order:
        if net not in rep or "w" not in rep[net]:
            continue
        w = nets[net]
        small = [it.geom for it in sp.pads if it.net == net and it.kind == "pad"
                 and min(_dims(it.geom)) < w - 1e-6]
        cut = unary_union([g.buffer(a.trim) for g in small]) if small else None
        for l in sp.cu:
            segs = [it for it in sp.routed if it.net == net and it.kind == "track" and l in it.layers
                    and it.width >= w - 1e-6]
            if not segs:
                continue
            # 10 um beyond the track: the fill (simplified) never ends inside the spine track drawn later
            g = unary_union([it.geom.buffer(w / 2 + 0.01, quad_segs=8) for it in segs])
            if cut is not None:
                g = g.difference(cut)
            parts = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", []))
            for k, pg in enumerate(parts):
                if pg.area < (w * w):
                    continue
                pg = pg.simplify(0.005)
                zones.append((net, l, [list(pg.exterior.coords)], f"{CORR}{net}:{l}:{k}", 50, 0.1,
                              dict(clearance=0.0)))
            for it in segs:
                ln = it.geom if cut is None else it.geom.difference(cut)
                for piece in ([ln] if ln.geom_type == "LineString" else list(getattr(ln, "geoms", []))):
                    if piece.length > 1e-3:
                        c = list(piece.coords)
                        spine.append((net, l, w, c[0], c[-1]))
        for it in sp.routed:
            if it.net == net and it.kind == "via":
                vias.append((net, it.geom.x, it.geom.y, it.width, it.drill, W.new_uuid(), True))
    pre = wd / "pre.kicad_pcb"
    W.append_items(str(inp), str(pre), vias=vias, zones=zones)
    copy_project(inp, pre)
    log(f"corridors: {len(zones)} zones, {len(spine)} spine pieces, {len(vias)} vias in {time.monotonic() - t0:.1f} s")
    r0 = wd / "routed.kicad_pcb"
    left = a.time - (time.monotonic() - t0)
    rc = bridge(pre, r0, a.seed, max(30.0, left), neckdown=a.neckdown, report=a.report)
    if not r0.exists():
        return rc
    if a.keep == "zones":
        txt = r0.read_text()
        out.write_text(txt.replace(f'(name "{CORR}', '(name "power-corridor:'))
    else:
        W.edit(str(r0), str(out), drop_guards=True)
        rb = load(out)
        tracks = [(n, l, w, p0, p1, W.new_uuid(), False) for n, l, w, p0, p1 in spine]
        # joins Freerouting ended inside a corridor: carried on to the spine (KiCad joins track ends only
        # inside the other copper)
        lines = defaultdict(list)
        for n, l, w, p0, p1 in spine:
            lines[(n, l)].append(LineString([p0, p1]))
        for t in rb.tracks:
            for e in (t.start, t.end):
                for ln in lines.get((t.net, t.layer), ()):
                    d = ln.distance(Point(e))
                    w = nets.get(t.net, 0)
                    if 1e-4 < d <= w / 2 + 0.05:
                        q = ln.interpolate(ln.project(Point(e)))
                        tracks.append((t.net, t.layer, t.width, tuple(e), (q.x, q.y), W.new_uuid(), False))
                        break
        W.append_items(str(out), str(out), tracks=tracks)
        copy_project(inp, out)
        # the spine is the tree as routed before the bridge; what the bridge put near a trimmed or simplified
        # corridor edge can conflict with it: spine pieces a DRC error names are dropped (twice at most)
        added = {t[5] for t in tracks}
        for k in range(2):
            j = wd / f"spine{k}.drc.json"
            kicad_drc(out, j)
            d = json.loads(j.read_text())
            bad = {i.get("uuid") for v in d.get("violations", []) if v.get("severity") == "error"
                   for i in v.get("items", [])} & added
            if not bad:
                break
            log(f"spine: {len(bad)} pieces named by DRC errors dropped")
            W.edit(str(out), str(out), remove=sorted(bad))
            added -= bad
    copy_project(inp, out)
    prep = post(a, inp, out, out, out.parent / "post") if a.post else None
    if a.report:
        _merge_report(a.report, dict(post=prep, corridor=rep, zones=len(zones), spine=len(spine), vias=len(vias),
                                     keep=a.keep, seconds=round(time.monotonic() - t0, 1)))
    return 0


def _dims(g):
    r = g.minimum_rotated_rectangle
    c = list(r.exterior.coords)
    return (math.dist(c[0], c[1]), math.dist(c[1], c[2]))


def _merge_report(path, extra):
    p = Path(path)
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        d = {}
    d["arm"] = extra
    p.write_text(json.dumps(d, indent=1) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rails_first")
    w = sub.add_parser("rewiden")
    pl = sub.add_parser("plain")
    c = sub.add_parser("corridor")
    c.add_argument("--trim", type=float, default=0.5, help="corridor kept this far from pads the class cannot enter")
    c.add_argument("--keep", choices=("tracks", "zones"), default="tracks")
    for p in (r, w, c, pl):
        p.add_argument("input")
        p.add_argument("output")
        p.add_argument("--seed", type=int, default=1)
        p.add_argument("--time", type=float, default=120.0)
        p.add_argument("--neckdown", action="store_true")
        p.add_argument("--report")
        p.add_argument("--post", default="", help="post-passes on the routed board: rewiden,zones,balance")
        p.add_argument("--neck", choices=("all", "none", "selective"), default="all",
                       help="zones post-pass: power_copper --neck (necks at small two-terminal lands)")
        p.add_argument("--rounds", type=int, default=3, help="rewiden rounds at most")
        p.add_argument("--rip", action="store_true", help="rewiden: rip unlocked signal copper near a chain "
                                                          "that finds no route, re-joined by the last mile")
        p.add_argument("--widths", type=lambda v: tuple(float(x) for x in v.split(",")), default=(1.0,),
                       help="rewiden: widths to try per chain, as fractions of the class width (default 1.0)")
    r.add_argument("--zone-nets", action="store_true", help="also pre-route nets that have a zone of their own")
    r.add_argument("--whole", action="store_true", help="keep a net's pre-route only when its whole tree routes")
    r.add_argument("--no-rescue", action="store_true", help="no unlocked re-route when the locked one leaves opens")
    a = ap.parse_args(argv)
    return {"rails_first": rails_first, "rewiden": rewiden, "corridor": corridor, "plain": plain}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
