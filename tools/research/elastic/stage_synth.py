# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthesize every converter power stage of an unplaced board with haslam.stage and write them as elastic modules.

    PYTHONPATH=$STAGE_SRC/haslam/src python stage_synth.py BOARD OUT.json [--work DIR] [--trials 8] [--cells ID,..]
        [--variants 3] [--jobs 2]

Runs in the interpreter of the haslam checkout that holds haslam.stage (STAGE_SRC, e.g. a checkout of the power-stage
branch); haslam.elastic.stages starts it as a subprocess and reads OUT.json. Nothing of haslam.elastic is imported
here, so the two packages never have to be importable together: the boundary is the module file.

What it does per converter (one controller or high-side switch: the commutation cells of the circuit brief that share
it, e.g. the buck and boost cells of a buck-boost IC, are one module because they share the IC and the inductor):
1. the stage alone: only the members of its cells on a blank outline, the board's stackup and rules
   (haslam.stage.alone, as tools/research/power/search.py --context free);
2. for each cell in turn (buck before boost: the input loop is drawn first), the eight starts search.py enqueues
   (one per inductor direction, copper defaults) plus `--trials - 8` seeded random knob sets, each through
   search.trial_stage (member poses from the knobs, stage copper, KiCad DRC, the copper-aware cell quote); the pick
   is the DRC-clean trial of least quoted hot-loop power (0.5 L I^2 f + I^2 R/4, search.py's quote_W), and a later
   cell starts from the earlier cell's pick with the earlier members locked;
3. the picked board as a module in the anchor's library frame (haslam.module/1 fields plus what haslam.elastic needs:
   `parts`, `copper` with fills, `vias`, `keep`, `ports`, `lanes`), and the next `--variants - 1` DRC-clean trials of
   the last cell as alternatives (`alternatives`: the same keys).

Escape lanes (haslam.stage.escape.channels, reserved during synthesis): every trial gets the knobs `_escapes` =
search.internal_nets(FULL board, cell, members="all", cells=<the converter's other cells>, driven=True, facts) and
`_driven` = True. FULL is the input board, not the stage alone, so a pin with pads off the stage counts as external.
The synthesis then keeps a lane (width: the net's class width or what its DC-plan current needs; sensitive nets away
from the switch node and the inductor) from each external signal pin to the stage's edge before it pours, judges the
layout with the lanes in place, and the module carries them (haslam.stage.macro.module_ports): `ports` of kind "lane"
(net, layer, x, y, w_mm, current_A, pads) and "edge" (per external stage net, the segments of the module's outer
boundary its copper forms; exposed False when other copper encloses it), and `lanes` (tracks and vias, drawable as
they are). The members cells.poses gives a role with driven=True, bootstrap=True (the switches the controller drives,
the bootstrap capacitor) are posed by every trial, not held at their prepose.

No full evaluator run (minutes and GBs per candidate): the score is the cell quote, reported per cell.
Hardware-specific output: the module files stay local (never committed).
"""
import argparse
import json
import math
import os
import random
import re
import shutil
import sys
import time
import traceback
import uuid
from pathlib import Path

SCHEMA = "haslam.module/1"
EXT = "haslam.elastic.stage/1"          # the elastic fields (parts, keep, ports, alternatives) on top of SCHEMA
KEEP_GROW = 0.3                          # mm around the hot loop's hull kept for the return path on the other layers


def _power_dir():
    """tools/research/power of the stage checkout (search.py, p2_stage.py), from haslam.stage's own location."""
    import haslam.stage as S
    root = Path(S.__file__).resolve().parents[4]
    d = root / "tools" / "research" / "power"
    if not d.is_dir():
        raise FileNotFoundError(f"{d}: the stage checkout has no tools/research/power")
    return d


def groups_of(cells, by):
    """Cells sharing a member part (controller, inductor, switch) become one converter, in brief order."""
    def parts(c):
        sw = c.get("switches") or {}
        return {u for u in [c.get("controller"), c.get("inductor")] + list(sw.values() if isinstance(sw, dict) else [])
                if u}
    out = []
    for c in cells:
        p = parts(c)
        hit = [g for g in out if g["parts"] & p]
        if hit:
            g = hit[0]
            for h in hit[1:]:
                g["cells"] += h["cells"]
                g["parts"] |= h["parts"]
                out.remove(h)
            g["cells"].append(c)
            g["parts"] |= p
        else:
            out.append(dict(cells=[c], parts=p))
    for g in out:   # buck (input loop) first: its caps sit at the IC's input pins, a boost's caps at its output
        g["cells"].sort(key=lambda c: (0 if ":buck:" in c.get("id", "") else 1, c.get("id", "")))
    return out


def alone_union(src, dst, cells, margin_max):
    """haslam.stage.alone.alone for several cells at once: the union of their members on one blank outline whose
    half side is the sum of the cells' reaches."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_write import _blocks, _eat_newline, _uuid_of
    from haslam.stage import alone as AL
    from haslam.stage.copper import stage_info
    b = load(str(src))
    keep, r = set(), 0.0
    for c in cells:
        info = stage_info(b, c)
        keep |= {fp.uuid for fp in info["fps"]}
        r += AL.reach(b, c, info, margin_max)
    by = {fp.uuid: fp for fp in b.footprints}
    c0 = cells[0]
    anchor = by.get(c0.get("controller") or (c0.get("switches") or {}).get("high"))
    text = Path(src).read_text(encoding="utf-8")
    out, pos = [], 0
    for head, a, e in _blocks(text, ("footprint",) + AL.LAYOUT_HEADS):
        if head == "footprint" and _uuid_of(text[a:e]) in keep:
            continue
        out.append(text[pos:a])
        pos = _eat_newline(text, e)
    out.append(text[pos:])
    text = "".join(out)
    x0, y0, x1, y1 = anchor.x - r, anchor.y - r, anchor.x + r, anchor.y + r
    rect = (f'\t(gr_rect\n\t\t(start {x0:.4f} {y0:.4f})\n\t\t(end {x1:.4f} {y1:.4f})\n'
            f'\t\t(stroke\n\t\t\t(width 0.05)\n\t\t\t(type default)\n\t\t)\n\t\t(fill no)\n'
            f'\t\t(layer "Edge.Cuts")\n\t\t(uuid "{uuid.uuid5(uuid.NAMESPACE_URL, f"stage_synth.alone_union:{x0:.4f},{y0:.4f},{x1:.4f},{y1:.4f}")}")\n\t)\n')
    m = re.search(r"\n\)\s*$", text)
    text = text[:m.start() + 1] + rect + text[m.start() + 1:]
    Path(dst).write_text(text, encoding="utf-8")
    return dict(members=sorted(by[u].ref for u in keep if u in by), reach_mm=round(r, 3))


def prepose(path, dst, cells):
    """A compact first arrangement of every member of the stage on the stage-alone board `path` (written to `dst`).

    haslam.stage.cells.poses places a member relative to the anchor's own pins (VIN, PGND, SW) and leaves the rest
    where the input board had them: a converter whose switch is a separate part (a controller driving an external FET:
    the anchor has no SW pin) or a part shared by two cells (a buck-boost's inductor) would stay where an unplaced
    board put it, tens of mm away. Here every member but the anchor goes, in loop order (each cell's loop terminals,
    switches, inductor, input then output capacitors), to the legal pose nearest the pads it shares a net with that
    are already placed (the anchor's first), by the stage's own legalizer (haslam.stage.poses.Scene.place over the
    stage's own clearance rules). Members the knobs place are posed again by every trial; the others keep this pose."""
    from haslam.board import pcbnew_io, transform
    from haslam.board.kicad_file import load
    from haslam.stage.cells import _place_plan
    from haslam.stage.copper import stage_info
    from haslam.stage.poses import Scene
    b = load(str(path))
    by = {fp.uuid: fp for fp in b.footprints}
    c0 = cells[0]
    anchor = by[c0.get("controller") or (c0.get("switches") or {}).get("high")]
    order = []
    for c in cells:
        sw = c.get("switches") or {}
        seq = [u for u, _p in c.get("loop") or []] + [sw.get(k) for k in ("high", "low", "rectifier")]
        seq += [c.get("inductor")] + list(c.get("caps") or []) + list(c.get("input_caps") or [])
        seq += list(c.get("output_caps") or []) + [fp.uuid for fp in stage_info(b, c)["fps"]]
        for u in seq:
            if u and u in by and u != anchor.uuid and by[u] not in order and not by[u].locked:
                order.append(by[u])
    # a member of several cells (a buck-boost's inductor) first: no cell's knobs pose it again, so it must not be
    # left the room the others' first poses did not take
    count = {}
    for c in cells:
        for fp in stage_info(b, c)["fps"]:
            count[fp.uuid] = count.get(fp.uuid, 0) + 1
    order.sort(key=lambda fp: -min(count.get(fp.uuid, 1), 2))
    if not order:
        shutil.copy2(path, dst)
        return {}
    info = stage_info(b, c0)
    sc = Scene(b, c0, info, order)
    # the hot loops' own terminals: a member's pad goes next to a loop terminal of its net where one is placed (the
    # input cap's VIN pad at the switch's VIN pin, not at a controller pin that carries no switched current)
    terms = {(u, str(n)) for c in cells for u, pins in c.get("loop") or []
             for n in ([pins] if isinstance(pins, str) else pins)}
    anchor_terms = [(p.net, (p.x, p.y)) for p in anchor.pads if p.net and (anchor.uuid, str(p.number)) in terms]

    def fn_of(fp):
        def fn(st):
            hot, anyp = {}, {}
            for p in anchor.pads:
                if p.net:
                    anyp.setdefault(p.net, []).append((p.x, p.y))
            for n, xy in anchor_terms:
                hot.setdefault(n, []).append(xy)
            for u, (x, y, r, side) in st["out"].items():
                if u in st["kept"]:
                    continue
                f = by[u]
                for p in f.pads:
                    if p.net:
                        xy = transform.pad_xy(f, p, x, y, r, side)
                        anyp.setdefault(p.net, []).append(xy)
                        if (u, str(p.number)) in terms:
                            hot.setdefault(p.net, []).append(xy)
            own_hot = {str(p.number) for p in fp.pads if (fp.uuid, str(p.number)) in terms}
            tg = {}
            for p in fp.pads:
                cands = (hot.get(p.net) if str(p.number) in own_hot else None) or anyp.get(p.net)
                if p.net and cands:
                    tg[p.number] = min(cands, key=lambda q: math.dist(q, (anchor.x, anchor.y)))
            if not tg:
                tg = {p.number: (anchor.x, anchor.y) for p in fp.pads[:1]}
            return "prepose", tg, None
        return fn
    best, _order = _place_plan(sc, [(fp, fn_of(fp)) for fp in order], order, "nearest")
    poses = {u: v for u, v in best["out"].items()}
    pcbnew_io.write_poses(str(path), str(dst), poses)
    return {by[u].ref: [round(x, 3) for x in v[:3]] for u, v in poses.items()}


def hold_unposed(path, cells):
    """Lock the members haslam.stage.cells.poses gives no role (it keeps them where they are, and its scene, which
    excludes members from the obstacles, would let a posed member land on them): they keep their prepose pose and
    become obstacles. Returns their references. driven=True, bootstrap=True (cells.poses) and driven=True (movable):
    the switches a controller drives and the bootstrap capacitor are posed by role, not held (a controller outside its
    loop, e.g. driving external FETs, still holds every member at its prepose, as before)."""
    from haslam.board.kicad_file import load
    from haslam.stage import cells as C
    from haslam.stage.copper import stage_info
    from haslam.stage.poses import movable
    b = load(str(path))
    hold = set()
    for c in cells:
        info = stage_info(b, c)
        anchor = c.get("controller") or (c.get("switches") or {}).get("high")
        if anchor not in {u for u, _p in c.get("loop") or []}:
            # the knobs place the input caps at the anchor's VIN / PGND pins and the inductor at its SW pin; an anchor
            # outside the hot loop (a controller driving an external switch) has no such pins for this loop: every
            # member keeps the loop-ordered prepose
            hold |= {fp.uuid for fp in movable(b, c, info, driven=True)}
            continue
        try:
            _poses, notes = C.poses(b, c, info, dict(C.DEFAULT), driven=True, bootstrap=True)
            roles = notes.get("roles") or {}
        except Exception:  # noqa: BLE001 - no roles known: hold nothing
            continue
        for fp in movable(b, c, info, driven=True):
            if roles.get(fp.ref) in (None, "kept"):
                hold.add(fp.uuid)
    # a member some cell poses is not held, even if another cell (sharing it) does not pose it
    for c in cells:
        info = stage_info(b, c)
        try:
            _poses, notes = C.poses(b, c, info, dict(C.DEFAULT), driven=True, bootstrap=True)
        except Exception:  # noqa: BLE001
            continue
        if (c.get("controller") or (c.get("switches") or {}).get("high")) in {u for u, _p in c.get("loop") or []}:
            hold -= {fp.uuid for fp in movable(b, c, info, driven=True)
                     if (notes.get("roles") or {}).get(fp.ref) not in (None, "kept")}
    if hold:
        lock_parts(path, hold)
    return sorted(fp.ref for fp in b.footprints if fp.uuid in hold)


def lock_parts(path, uuids):
    """Mark footprints locked in the file (KiCad 9+ `(locked yes)`): haslam.stage.poses.movable then keeps them."""
    from haslam.route.critical_write import _blocks, _uuid_of
    text = Path(path).read_text(encoding="utf-8")
    out, pos = [], 0
    for head, a, e in _blocks(text, ("footprint",)):
        blk = text[a:e]
        if _uuid_of(blk) in uuids and "(locked yes)" not in blk:
            nl = blk.index("\n")
            blk = blk[:nl + 1] + "\t\t(locked yes)\n" + blk[nl + 1:]
        out.append(text[pos:a])
        out.append(blk)
        pos = e
    out.append(text[pos:])
    Path(path).write_text("".join(out), encoding="utf-8")


def unlock_text(text):
    return text.replace("\t\t(locked yes)\n", "")


def knob_sets(n, seed):
    """search.py's eight starts (one per inductor direction), then seeded random draws over the same space."""
    import search as SR
    from haslam.stage import cells as C
    out = []
    for d in range(min(8, n)):
        out.append(dict(C.DEFAULT, ind_dir=d, rect_dir=d, out_dir=d, margin=1.0, sw_scale=1.0, n_vias=12, bias=0.0,
                        rule_no_gnd_under_ind=d % 2, rule_sw_band_mm=0.0 if d < 4 else 1.0))
    rnd = random.Random(seed)
    space = dict({**C.KNOBS, **SR.COPPER_KNOBS})
    while len(out) < n:
        k = {}
        for name, (lo, hi) in space.items():
            k[name] = rnd.randint(lo, hi) if isinstance(lo, int) and isinstance(hi, int) else rnd.uniform(lo, hi)
        out.append(k)
    return out


def _trial(args):
    """search.trial_stage, its record also kept as rec.json in the trial's work dir (the synthesis record with the
    lanes: check.py of the stage session reads it)."""
    import search as SR
    r = SR.trial_stage(args)
    try:
        Path(args[3]).mkdir(parents=True, exist_ok=True)
        (Path(args[3]) / "rec.json").write_text(json.dumps(r, default=str))
    except Exception:  # noqa: BLE001 - the record file is a convenience
        pass
    return r


def zone_blocks(path, prefixes):
    """Text of the zones on `path` whose name starts with one of `prefixes`, their priority set to 0."""
    from haslam.route.critical_write import _blocks
    text = Path(path).read_text(encoding="utf-8")
    out = []
    for _h, a, e in _blocks(text, ("zone",)):
        blk = text[a:e]
        m = re.search(r'\(name "([^"]*)"\)', blk)
        if m and m.group(1).startswith(tuple(prefixes)):
            out.append((m.group(1), re.sub(r"\(priority \d+\)", "(priority 0)", blk)))
    return out


def restore_zones(path, blocks):
    """Put back the earlier cells' zones the later cell's synthesis removed (haslam.stage.copper.cut_plan drops every
    stage-net zone mostly inside the region, the earlier cell's too). At priority 0 they fill around the later cell's
    copper of other nets and merge with its copper of their own net. Returns how many were put back."""
    text = Path(path).read_text(encoding="utf-8")
    have = set(re.findall(r'\(name "([^"]*)"\)', text))
    add = [b for name, b in blocks if name not in have]
    if add:
        m = re.search(r"\n\)\s*$", text)
        text = text[:m.start() + 1] + "\t" + "\n\t".join(add) + "\n" + text[m.start() + 1:]
        Path(path).write_text(text, encoding="utf-8")
    return len(add)


def quote(r, cell, facts):
    """search.trial_stage's cell quote of a trial board (its quote_W: 0.5 L I^2 f + I^2 R / 4)."""
    from haslam.board.kicad_file import load
    from haslam.excite.cellquote import quote_cells
    from haslam.stage import cells as C
    from haslam.stage import terms as T
    rows = quote_cells(r["board"], intent=facts, drc=r["drc_path"], log=lambda *a: None, only=[cell["id"]])
    q = next((x for x in rows if T._is_cell(x.get("source"), cell["id"])), None) or {}
    r["quote"] = {k: q.get(k) for k in ("state", "L_nH", "R_mohm")}
    ex = cell.get("excite") or {}
    I, f = ex.get("I") or 1.0, ex.get("f_sw_Hz") or 1e6
    if facts:
        op = C._operating_point(load(r["board"]), cell, facts)
        I, f = op["I"], op["f"]
    if q.get("state") == "ok" and q.get("L_nH") is not None:
        r["quote_W"] = 0.5 * q["L_nH"] * 1e-9 * I * I * f + I * I * 0.25 * (q.get("R_mohm") or 0) * 1e-3


def run_cell(src, cell, work, n, seed, jobs, facts, restore=(), escapes=None):
    """Trials of one cell on the board `src` (a stage alone): [record], best first (DRC-clean by quote_W).
    `restore`: zone blocks of earlier cells put back on every trial's board before its DRC is read again (empty
    since haslam.stage.copper.cut_plan keeps an earlier cell's zones). `escapes`: search.internal_nets of the cell on
    the full board; every knob set then carries `_escapes` and `_driven` (module docstring)."""
    import search as SR
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route import drc
    from haslam.stage import alone as AL
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    b = load(str(src))
    c2 = next((s for s in build(b, facts=False).get("structures") or [] if s.get("id") == cell["id"]), None)
    if c2 is None:
        raise ValueError(f"{cell['id']} not recognised on the stage-alone board")
    rep = SR.stage_reference_drc(drc.run(str(src), str(work / "blank.drc.json")), c2)
    (work / "ref.drc.json").write_text(json.dumps(rep))
    ref = dict(unconnected=len(rep["unconnected_items"]), errors={})
    f2, _ports = AL.port_facts(b, c2, facts)
    # free=False: the stage-alone outline stays as drawn (alone.reach of every cell of the converter). search.py's free
    # context fits the outline around this cell's members only (alone.fit_bounds), which would put the other cell's
    # members of a buck-boost outside the board
    ks = knob_sets(n, seed)
    if escapes is not None:
        ks = [dict(k, _escapes=escapes, _driven=True) for k in ks]
        (work / "escapes.json").write_text(json.dumps(escapes, indent=1))
    jl = [(str(src), c2, k, str(work / f"t{i}"), ref, None, str(work / "ref.drc.json"), f2, False)
          for i, k in enumerate(ks)]
    if jobs > 1:
        from concurrent.futures import ProcessPoolExecutor
        from concurrent.futures.process import BrokenProcessPool
        try:
            with ProcessPoolExecutor(max_workers=jobs) as pool:
                recs = list(pool.map(_trial, jl))
        except BrokenProcessPool:       # a worker died (a KiCad subprocess crash took it down): again, one at a time
            recs = [_trial(a) for a in jl]
    else:
        recs = [_trial(a) for a in jl]
    for i, r in enumerate(recs):
        r["trial"] = i
        if restore and r.get("board") and not r.get("error"):
            from p2_stage import drc_counts
            r["restored_zones"] = restore_zones(r["board"], restore)
            if r["restored_zones"]:
                d = drc_counts(r["board"], str(Path(r["board"]).with_suffix(".drc2.json")))
                new_err = {t: v for t, v in d["errors"].items() if v > 0}
                r["drc"] = dict(unconnected=d["unconnected"], new_errors=new_err, before_restore=r.get("drc"))
                r["drc_excess"] = max(0, d["unconnected"] - ref["unconnected"]) + sum(new_err.values())
                r["drc_path"] = str(Path(r["board"]).with_suffix(".drc2.json"))
                if r["drc_excess"] == 0 and r.get("quote_W") is None:
                    quote(r, c2, f2)
    ok = [r for r in recs if r.get("drc_excess") == 0 and r.get("quote_W") is not None and not r.get("error")]
    ok.sort(key=lambda r: (r["quote_W"], (r.get("resources") or {}).get("area_taken_mm2") or 0.0))
    return c2, ok, recs


# ---------------------------------------------------------------------------------------------- module export
def _ring(loc, coords):
    return [[round(v, 4) for v in loc(x, y)] for x, y in coords]


def boundary_currents(full, refs, nets, facts):
    """{net: A} each of `nets` carries across the module's boundary (the parts `refs` of the full board `full`): the sum
    of the DC plan's pad currents (haslam.physics.feeds.pad_currents under `facts`) on the members' pads of the net
    (what flows into them flows in from outside). {} without a DC plan."""
    try:
        from haslam.physics.feeds import pad_currents
        inj = pad_currents(full, facts)
    except Exception:  # noqa: BLE001 - no DC plan: no currents
        return {}
    out = {}
    for fp in full.footprints:
        if fp.ref not in refs:
            continue
        for p in fp.pads:
            if p.net in nets:
                out[p.net] = out.get(p.net, 0.0) + float(inj.get(f"{fp.ref}.{p.number}") or 0.0)
    return {n: round(abs(v), 6) for n, v in out.items()}


def export(board_path, cells, quotes, margin, outside_of=None, synth=None, facts=None):
    """The module of the stage on `board_path` (several cells, one anchor) in the anchor's library frame. `synth`:
    the synthesis record of the last cell's picked trial (its escapes and channels): the ports are then
    haslam.stage.macro.module_ports' ("edge" and "lane") and the lanes are the module's (module docstring)."""
    from shapely.geometry import LineString, MultiPoint, Point, Polygon
    from shapely.ops import unary_union
    from haslam.board import transform
    from haslam.board.kicad_file import load
    from haslam.route.critical_recheck import fills_of
    from haslam.stage.copper import STAGE_ZONE_PREFIX, region_of, stage_info
    b = load(str(board_path))
    by = {fp.uuid: fp for fp in b.footprints}
    c0 = cells[0]
    anchor = by[c0.get("controller") or (c0.get("switches") or {}).get("high")]
    n_cu = len(b.stackup.copper) if b.stackup and b.stackup.copper else 2
    copper_names = list(b.stackup.copper) if b.stackup and b.stackup.copper else ["F.Cu", "B.Cu"]

    def loc(x, y):
        return transform.to_local(x, y, anchor.x, anchor.y, anchor.rot, anchor.side)

    def lay(name):        # a board layer seen with the anchor on the front
        return transform.flip_layer(name, n_cu) if anchor.side == "B" else name

    infos = [stage_info(b, c) for c in cells]
    members = []
    for info in infos:
        members += [fp for fp in info["fps"] if fp not in members]
    parts = {}
    for fp in members:
        lx, ly = loc(fp.x, fp.y)
        rot = (fp.rot - anchor.rot) % 360.0 if anchor.side == "F" else (anchor.rot - fp.rot) % 360.0
        parts[fp.ref] = [round(lx, 4), round(ly, 4), round(rot, 4), "F" if fp.side == anchor.side else "B"]
    nets = set()
    roles = {}
    for c, info in zip(cells, infos):
        for k in ("vin", "sw", "gnd", "vout"):
            if info.get(k):
                nets.add(info[k])
                roles.setdefault(info[k], k if len(cells) == 1 else f"{k}:{c['id']}")
    # copper: KiCad's fill of the stage's zones (what the quote judged; a zone outline is larger than its copper),
    # and the stage nets' tracks; written back as zones of the same outline
    fills = fills_of(str(board_path))
    zone_names = {}
    for z in b.zones:
        if (z.name or "").startswith(STAGE_ZONE_PREFIX):
            zone_names.setdefault(z.net, []).append((z.name, z.priority or 0))
    copper = []
    for net, per in fills.items():
        if net not in nets:
            continue
        for layer, polys in per.items():
            for g in polys:
                if g.is_empty or g.area < 1e-4:
                    continue
                for pg in getattr(g, "geoms", [g]):
                    copper.append(dict(net=net, layers=[lay(layer)], outline=_ring(loc, list(pg.exterior.coords)[:-1]),
                                       holes=[_ring(loc, list(h.coords)[:-1]) for h in pg.interiors],
                                       kind="fill", priority=max([p for _n, p in zone_names.get(net, [])] or [0])))
    for t in b.tracks:
        if t.net in nets and t.layer in copper_names:
            g = LineString([t.start, t.end]).buffer(t.width / 2, quad_segs=4)
            copper.append(dict(net=t.net, layers=[lay(t.layer)], outline=_ring(loc, list(g.exterior.coords)[:-1]),
                               holes=[], kind="track", width=t.width))
    vias = []
    region = unary_union([region_of(b, info, margin) for info in infos])
    for v in b.vias:
        if v.net in nets:
            x, y = loc(v.x, v.y)
            vias.append(dict(net=v.net, x=round(x, 4), y=round(y, 4), size=v.size, drill=v.drill))
    # the return keep: the hull of each cell's hot-loop terminals, on every layer the anchor is not on
    keep = []
    own = copper_names[0]
    for c, info in zip(cells, infos):
        pts = [loc(p.x, p.y) for _fp, p in info["terms"]]
        if len(pts) >= 3:
            hull = MultiPoint(pts).convex_hull.buffer(KEEP_GROW, join_style=2)
            if hull.area > 1e-6:
                keep.append(dict(cell=c["id"], layers=[L for L in copper_names if L != own],
                                 outline=[[round(x, 4), round(y, 4)] for x, y in list(hull.exterior.coords)[:-1]],
                                 nets=[info["gnd"]], why="return path under the hot loop: only the loop's ground"))
    # ports: where each external stage net leaves (vin at its input caps, vout at its output caps or the inductor's
    # output pad), on that net's own copper, at the point farthest from the anchor along the anchor -> pads ray
    # pads of each net on parts outside the module, on the input board (the stage-alone board has none)
    member_refs = {fp.ref for fp in members}
    outside = {}
    for fp in (outside_of.footprints if outside_of is not None else b.footprints):
        if fp.ref in member_refs:
            continue
        for p in fp.pads:
            if p.net:
                outside[p.net] = outside.get(p.net, 0) + 1
    cu_by_net = {}
    for cc in copper:
        if cc["layers"][0] == own:
            g = Polygon(cc["outline"], cc["holes"])
            cu_by_net.setdefault(cc["net"], []).append(g if g.is_valid else g.buffer(0))
    # everything the module puts on its own layer (pads and copper): a port must lie on its outer edge, or a band
    # could only reach it through the module
    from haslam.route.critical_recheck import pad_poly
    shapes = [Polygon(cc["outline"]) for cc in copper if cc["layers"][0] == own]
    for fp in members:
        for p in fp.pads:
            g = pad_poly(fp, p, copper_names[0] if anchor.side == "F" else copper_names[-1])
            if g is not None and not g.is_empty:
                shapes.append(Polygon([loc(x, y) for x, y in g.exterior.coords]))
    body_all = unary_union([g if g.is_valid else g.buffer(0) for g in shapes])
    centre = (body_all.centroid.x, body_all.centroid.y) if not body_all.is_empty else (0.0, 0.0)
    ports = []
    for c, info in zip(cells, infos):
        for role, refs in (("vin", list(c.get("caps") or []) + list(c.get("input_caps") or [])),
                           ("vout", list(c.get("output_caps") or [])), ("gnd", list(c.get("caps") or []) +
                                                                          list(c.get("input_caps") or []))):
            net = info.get(role)
            if not net or any(p["net"] == net for p in ports) or not outside.get(net):
                continue            # internal to the stage: no port
            pts = [loc(p.x, p.y) for u in refs if u in by for p in by[u].pads if p.net == net]
            if not pts and role == "vout" and c.get("inductor") in by:
                pts = [loc(p.x, p.y) for p in by[c["inductor"]].pads if p.net == net]
            if not pts:
                continue
            cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
            cu = unary_union(cu_by_net.get(net) or [])
            port = dict(net=net, role=role, cell=c["id"], layer=own, outside_pads=outside.get(net, 0))
            q = _exposed_point(cu, body_all, (cx, cy)) if not cu.is_empty else None
            (px, py), exposed = q if q is not None else ((cx, cy), False)
            # outward: from the module's centre through the port (the side a band arrives from)
            ox, oy = px - centre[0], py - centre[1]
            d = math.hypot(ox, oy) or 1.0
            port.update(x=round(px, 4), y=round(py, 4), dir=[round(ox / d, 4), round(oy / d, 4)],
                        exposed=exposed)
            ports.append(port)
    ex = {c["id"]: c.get("excite") for c in cells}
    for p in ports:
        I = float((ex.get(p["cell"]) or {}).get("I") or 0.0)
        p["current_A"] = I
    lanes, escapes = None, None
    if synth is not None:
        ports, lanes, escapes = _synth_ports(b, cells, infos, members, anchor, synth, outside, lay, centre,
                                             outside_of, facts)
    out = dict(schema=SCHEMA, ext=EXT, name=f"stage:{anchor.ref}", anchor=dict(ref=anchor.ref, lib_id=anchor.lib_id),
               cells=[c["id"] for c in cells], parts=parts, copper=copper, vias=vias, keep=keep, ports=ports,
               internal_nets=sorted(n for n in nets if outside.get(n, 0) == 0),
               roles={n: r for n, r in roles.items()}, angles=None, quotes=quotes,
               frame=f"anchor {anchor.ref} library frame, mm (front side up)")
    if lanes is not None:
        out["lanes"] = lanes
        out["escapes"] = escapes
    return out


def _synth_ports(b, cells, infos, members, anchor, synth, outside, lay, centre, full, facts):
    """(ports, lanes, escapes) of a stage synthesized with lanes (haslam.stage.macro.module_ports per cell, the lanes
    of `synth`, the last cell's picked trial, which holds every member's signal pins), layers seen with the anchor on
    the front. Edge ports carry the stage role of their net and `dir` (outward from the module's centre); lane ports
    role "lane". escapes: [{net, status, pads, port?, walled}] of the synthesis, for the report."""
    from haslam.stage.macro import module_ports
    refs = {fp.ref for fp in members}
    nets = set()
    for info in infos:
        nets |= {info.get(k) for k in ("vin", "vout", "gnd") if info.get(k)}
    cur = boundary_currents(full, refs, nets, facts) if full is not None else {}
    ports, lanes = [], None
    for c, info in zip(cells, infos):
        info = dict(info, fps=list(members))
        role_of = {info["vin"]: "vin", info["sw"]: "sw", info["gnd"]: "gnd", info["vout"]: "vout"}
        currents = {role_of[n]: cur[n] for n in cur if n in role_of}
        ps, ln = module_ports(b, c, info, anchor, synth, currents, outside=outside)
        lanes = lanes or ln
        for p in ps:
            if any(q["net"] == p["net"] and q["kind"] == p["kind"] and q["kind"] == "edge" for q in ports):
                continue
            if p["kind"] == "lane" and any(q["kind"] == "lane" and q["net"] == p["net"] and q["x"] == p["x"]
                                           and q["y"] == p["y"] for q in ports):
                continue
            q = dict(p, layer=lay(p["layer"]), cell=c["id"])
            q["role"] = role_of.get(p["net"], "port") if p["kind"] == "edge" else "lane"
            ox, oy = q["x"] - centre[0], q["y"] - centre[1]
            d = math.hypot(ox, oy) or 1.0
            q["dir"] = [round(ox / d, 4), round(oy / d, 4)]
            if p["kind"] == "lane":
                q["exposed"] = True
            ports.append(q)
    lanes = lanes or dict(tracks=[], vias=[])
    lanes = dict(tracks=[dict(t, layer=lay(t["layer"])) for t in lanes["tracks"]], vias=list(lanes["vias"]))
    escapes = [dict(net=e.get("net"), status=e.get("status"), pads=e.get("pads"), exit=e.get("exit"),
                    port=bool(e.get("port")), w_mm=e.get("w_mm"), current_A=e.get("current_A"),
                    victim=e.get("victim"), walled=e.get("walled"))
               for e in (synth or {}).get("escapes") or []]
    return ports, lanes, escapes


def _exposed_point(cu, body_all, near, step=0.1):
    """((x, y), True): the point of `cu`'s outline on the outer edge of `body_all` (all of the module's copper and pads
    on its layer, holes filled) nearest `near`; ((x, y), False) when none is: the point of its outline nearest that
    edge (a band reaches it between the module's other copper); None without copper."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    outer = unary_union([Polygon(g.exterior) for g in getattr(body_all, "geoms", [body_all])])
    edge = outer.exterior if hasattr(outer, "exterior") else outer.boundary
    best, least = None, None
    for g in getattr(cu, "geoms", [cu]):
        ring = g.exterior
        n = max(8, int(ring.length / step))
        for k in range(n):
            q = ring.interpolate(k / n, normalized=True)
            e = edge.distance(q)
            if least is None or e < least[0]:
                least = (e, (q.x, q.y))
            if e > 0.02:
                continue
            dd = q.distance(Point(near))
            if best is None or dd < best[0]:
                best = (dd, (q.x, q.y))
    return (best[1], True) if best else ((least[1], False) if least else None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--work", default=None)
    ap.add_argument("--trials", type=int, default=8)
    ap.add_argument("--variants", type=int, default=3)
    ap.add_argument("--cells", default="")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-lanes", action="store_true", help="no escape lanes reserved during synthesis (as before)")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(_power_dir()))
    import p2_stage
    import search as SR
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    t0 = time.time()
    board = Path(a.board).resolve()
    work = Path(a.work or Path(a.out).with_suffix(".work"))
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    # the board's own project rules for every board written here (search.py's set_project, for a board off the corpus)
    p2_stage.PROJECT_SRC[:] = [str(p) for p in (board.with_suffix(".kicad_pro"), board.with_suffix(".kicad_dru"))
                               if p.exists()]
    src = work / "board.kicad_pcb"
    pcbnew_io.resave(str(board), str(src))
    p2_stage.with_project(src)
    b = load(str(src))
    facts = None
    try:
        from haslam.intent.facts import facts_of, for_board
        doc, _p = for_board(str(board))
        facts = facts_of(doc) if doc else None
    except Exception:  # noqa: BLE001 - no intent: the brief's estimates
        facts = None
    by = {fp.uuid: fp for fp in b.footprints}
    cells = [s for s in build(b, facts=False).get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.cells:
        cells = [c for c in cells if c["id"] in set(a.cells.split(","))]
    out = dict(board=str(board), modules=[], failed=[], seconds=None, trials=a.trials)
    for gi, g in enumerate(groups_of(cells, by)):
        ids = [c["id"] for c in g["cells"]]
        tg = time.time()
        try:
            gw = work / f"g{gi}"
            gw.mkdir()
            cur = gw / "alone.kicad_pcb"
            rec = alone_union(src, gw / "blank.kicad_pcb", g["cells"], SR.COPPER_KNOBS["margin"][1])
            p2_stage.with_project(gw / "blank.kicad_pcb")
            bl = load(str(gw / "blank.kicad_pcb"))
            gcells = [next(s for s in build(bl, facts=False).get("structures") or [] if s.get("id") == c["id"])
                      for c in g["cells"]]
            rec["prepose"] = prepose(gw / "blank.kicad_pcb", cur, gcells)
            p2_stage.with_project(cur)
            rec["held"] = hold_unposed(cur, gcells)
            quotes, done, alts, trials, synth = {}, [], [], {}, None
            for ci, cell in enumerate(g["cells"]):
                # the lanes (module docstring): on the full board, the module holding every member of the converter
                esc = None
                if not a.no_lanes:
                    esc = SR.internal_nets(b, cell, members="all", cells=[c for c in g["cells"] if c["id"] != cell["id"]],
                                           driven=True, facts=facts)
                # no zone restore: haslam.stage.copper.cut_plan keeps an earlier cell's zones
                c2, ok, recs = run_cell(cur, cell, gw / f"c{ci}", a.trials, a.seed + ci, a.jobs, facts, (), esc)
                trials[cell["id"]] = [dict(trial=r["trial"], drc_excess=r.get("drc_excess"), quote=r.get("quote"),
                                           quote_W=r.get("quote_W"), error=r.get("error"), knobs=r.get("knobs"),
                                           unplaced=r.get("unplaced"), s=r.get("stage_s"),
                                           walled=[(w.get("net"), len(w.get("missing") or ())) for w in
                                                   r.get("walled") or []] or None,
                                           escapes=[(e.get("net"), e.get("status")) for e in r.get("escapes") or []]
                                           or None) for r in recs]
                if not ok:
                    why = (f"{cell['id']}: no DRC-clean trial of {len(recs)} "
                           f"({[r.get('error') or r.get('drc') for r in recs][:3]})")
                    if not done:
                        raise RuntimeError(why)
                    # the earlier cells stand: the module holds them; this cell's own parts are left to the board
                    out.setdefault("partial", []).append(dict(cells=ids, dropped=cell["id"], why=why[:500]))
                    break
                done.append(c2)
                best = ok[0]
                synth = best.get("synth") if esc is not None else None
                quotes[cell["id"]] = dict(best.get("quote") or {}, quote_W=best["quote_W"], knobs=best["knobs"],
                                          area_mm2=(best.get("resources") or {}).get("area_taken_mm2"),
                                          trial=best["trial"])
                if ci == len(g["cells"]) - 1:
                    alts = ok[1:a.variants]
                nxt = gw / f"after{ci}.kicad_pcb"
                shutil.copy2(best["board"], nxt)
                p2_stage.with_project(nxt)
                b2 = load(str(nxt))
                lock_parts(nxt, {fp.uuid for fp in b2.footprints})
                cur = nxt
            final = gw / "stage.kicad_pcb"
            final.write_text(unlock_text(cur.read_text(encoding="utf-8")), encoding="utf-8")
            p2_stage.with_project(final)
            bf = load(str(final))
            cells_f = [next(s for s in build(bf, facts=False).get("structures") or [] if s.get("id") == c["id"])
                       for c in done]
            m = export(final, cells_f, quotes, 1.0, outside_of=b, synth=synth, facts=facts)
            m["source"] = dict(board=str(board), stage_board=str(final), members=rec["members"], held=rec["held"],
                               lanes=synth is not None)
            m["trials"] = trials
            m["alternatives"] = []
            for r in alts:
                try:
                    ab = Path(r["board"])
                    abf = ab.with_name("alt.kicad_pcb")
                    abf.write_text(unlock_text(ab.read_text(encoding="utf-8")), encoding="utf-8")
                    p2_stage.with_project(abf)
                    bb = load(str(abf))
                    cc = [next(s for s in build(bb, facts=False).get("structures") or [] if s.get("id") == c["id"])
                          for c in done]
                    q = dict(quotes)
                    q[done[-1]["id"]] = dict(r.get("quote") or {}, quote_W=r["quote_W"], knobs=r["knobs"],
                                             trial=r["trial"])
                    alt = export(abf, cc, q, 1.0, outside_of=b, synth=r.get("synth") if synth is not None else None,
                                 facts=facts)
                    m["alternatives"].append({k: alt[k] for k in ("parts", "copper", "vias", "keep", "ports", "quotes",
                                                                  "lanes", "escapes") if k in alt})
                except Exception as e:  # noqa: BLE001 - an alternative is optional
                    m.setdefault("notes", []).append(f"alternative {r.get('trial')}: {type(e).__name__}: {e}")
            m["seconds"] = round(time.time() - tg, 1)
            out["modules"].append(m)
        except Exception as e:  # noqa: BLE001 - one converter failing leaves the others
            out["failed"].append(dict(cells=ids, error=f"{type(e).__name__}: {e}"[:500], tb=traceback.format_exc()[-1500:],
                                      seconds=round(time.time() - tg, 1)))
    out["seconds"] = round(time.time() - t0, 1)
    Path(a.out).write_text(json.dumps(out, indent=1))
    print(json.dumps(dict(modules=[(m["name"], m["cells"], m["quotes"]) for m in out["modules"]],
                          failed=[(f["cells"], f["error"]) for f in out["failed"]], seconds=out["seconds"]), indent=1,
                     default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
