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
2. search cells in order, splitting the trial budget among surviving layouts of the earlier cells. A bounded set
   survives on feasibility, copper-aware loop loss and escape demand. A later cell can place its own members;
3. verify grouped interfaces on the surviving layouts. A single core can offer multiple layouts with different
   approaches. Export the closed alternatives for elastic to evaluate on the board.

Escape lanes (haslam.stage.escape.channels, reserved during synthesis): every trial gets the knobs `_escapes` =
search.internal_nets(FULL board, cell, members="all", cells=<the converter's other cells>, driven=True, facts) and
`_driven` = True. FULL is the input board, not the stage alone, so a pin with pads off the stage counts as external.
The core reserves signal lanes before it pours, with approach directions from a coarse board placement if supplied.
Interface closure checks all shared nets, including rail and return
nets, against the actual grouped copper. It can reserve channels through refillable copper, reconnect displaced
paths and try restoring rail and return conductance. A candidate needs clean KiCad DRC and a physical path from every
required pad to its exported boundary port. The exported module keeps the checked tracks, vias and zone outlines.
`--resume-stage` starts at interface closure on an existing isolated core.

No full evaluator run (minutes and GBs per candidate): the score is the cell quote, reported per cell.
Hardware-specific output: the module files stay local (never committed).
"""
from haslam.stage import stage_anchor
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
    """Cells sharing a member part (controller, inductor, switch, loop capacitor) become one converter, in brief order."""
    def parts(c):
        sw = c.get("switches") or {}
        return {u for u in [c.get("controller"), c.get("inductor"), *(c.get("caps") or [])] + list(sw.values() if isinstance(sw, dict) else [])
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


def alone_union(src, dst, cells, margin_max, *, board=None):
    """haslam.stage.alone.alone for several cells at once: the union of their members on one blank outline whose
    half side is the sum of the cells' reaches."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_write import _blocks, _eat_newline, _uuid_of
    from haslam.stage import alone as AL
    from haslam.stage.copper import stage_info
    b = board if board is not None else load(str(src))
    keep, r = set(), 0.0
    for c in cells:
        info = stage_info(b, c)
        keep |= {fp.uuid for fp in info["fps"]}
        r += AL.reach(b, c, info, margin_max)
    by = {fp.uuid: fp for fp in b.footprints}
    c0 = cells[0]
    anchor = by.get(stage_anchor(c0))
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
    anchor = by[stage_anchor(c0)]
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
    hold, posed = set(), set()
    for c in cells:
        info = stage_info(b, c)
        anchor = stage_anchor(c)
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
            (hold if roles.get(fp.ref) in (None, "kept") else posed).add(fp.uuid)
    # Only a cell with its anchor in the loop can pose a shared member.
    hold -= posed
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


def _record_trial(args, r):
    try:
        Path(args[3]).mkdir(parents=True, exist_ok=True)
        (Path(args[3]) / "rec.json").write_text(json.dumps(r, default=str))
    except OSError:  # the record file is a convenience
        pass
    return r


def _trial(job):
    """search.trial_stage, its record also kept as rec.json in the trial's work dir (the synthesis record with the
    lanes: check.py of the stage session reads it)."""
    import search as SR
    args, placement = job
    return _record_trial(args, SR.trial_stage(args, placement=placement))


def _trial_jobs(board, info, args_list, fills):
    """Group pose-equivalent trials of one cell, board and operating context."""
    import search as SR
    from haslam.stage.cells import KNOBS

    jobs, aliases, first = {}, {}, {}
    for i, args in enumerate(args_list):
        knobs = args[2]
        try:
            placement = SR.trial_placement(board, args[1], info, knobs, fills, args[7])
        except Exception:
            # Let the normal worker report the error in its trial record.
            placement = None
        if placement and not placement[1]["unplaced"]:
            # Only the placement phase reads C.KNOBS in this grouped (fixed outline) search.
            # Keep every downstream setting, including copper rules, even if it seems inactive.
            key = json.dumps((placement[0], {k: v for k, v in knobs.items() if k not in KNOBS}),
                             sort_keys=True)
            if key in first:
                aliases[i] = first[key]
                continue
            first[key] = i
        jobs[i] = args, placement
    return jobs, aliases


def _counted_trial(job):
    """(seconds the trial charged on its worker's clock, _trial's record): a pool worker's counted work (haslam.budget)
    is charged to the synthesis' own clock by the parent, so its deadline counts the trials' work too."""
    from haslam import budget
    s0 = budget.clock().spent
    record = _trial(job)
    return budget.clock().spent - s0, record


def _run_trial_jobs(jobs, n_workers):
    if n_workers > 1 and len(jobs) > 1:
        from concurrent.futures import ProcessPoolExecutor
        from concurrent.futures.process import BrokenProcessPool
        from haslam import budget
        results = {}
        try:
            with ProcessPoolExecutor(max_workers=n_workers) as pool:
                for i, (charged, result) in zip(jobs, pool.map(_counted_trial, jobs.values())):
                    budget.charge("child_s", charged)
                    results[i] = result
        except BrokenProcessPool:
            results.update((i, _trial(job)) for i, job in jobs.items() if i not in results)
        return results
    return {i: _trial(job) for i, job in jobs.items()}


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


def quote(r, cell, facts, *, board=None, fills=None, refine=False):
    """search.trial_stage's cell quote of a trial board (its quote_W: 0.5 L I^2 f + I^2 R / 4)."""
    from haslam.board.kicad_file import load
    from haslam.excite.cellquote import quote_cells
    from haslam.stage import cells as C
    from haslam.stage import terms as T
    rows = quote_cells(r["board"], intent=facts, drc=r["drc_path"], log=lambda *a: None, only=[cell["id"]], module_inputs=True, fills=fills)
    q = next((x for x in rows if T._is_cell(x.get("source"), cell["id"])), None) or {}
    r["quote"] = {k: q.get(k) for k in ("state", "L_nH", "R_mohm")}
    if refine and q.get("state") != "ok":
        # A raster can cut a narrow, DRC-connected path. Re-solve on the evaluator mesh.
        rows = quote_cells(r["board"], intent=facts, drc=r["drc_path"], log=lambda *a: None,
                           only=[cell["id"]], module_inputs=True, fills=fills, pitch=.0625)
        q = next((x for x in rows if T._is_cell(x.get("source"), cell["id"])), None) or {}
        r["quote"] = {k: q.get(k) for k in ("state", "L_nH", "R_mohm", "why")}
        r["quote"]["requested_pitch_mm"] = .0625
    if q.get("scope"):
        r["quote"]["scope"] = q["scope"]
    ex = cell.get("excite") or {}
    I, f = ex.get("I") or 1.0, ex.get("f_sw_Hz") or 1e6
    if facts:
        op = C._operating_point(load(r["board"]) if board is None else board, cell, facts)
        I, f = op["I_switch"] if op["I_switch"] is not None else op["I"], op["f"]
        r["quote"]["operating_point"] = op
    r["quote_W"] = C.loop_quote(q, I, f)


def run_cell(src, cell, work, n, seed, jobs, facts, restore=(), escapes=None, vip_mode="forbid"):
    """Trials of one cell on the board `src` (a stage alone): [record], best first (DRC-clean by quote_W).
    `restore`: zone blocks of earlier cells put back on every trial's board before its DRC is read again (empty
    since haslam.stage.copper.cut_plan keeps an earlier cell's zones). `escapes`: search.internal_nets of the cell on
    the full board; every knob set then carries `_escapes` and `_driven` (module docstring)."""
    import search as SR
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route import drc
    from haslam.stage import alone as AL
    from haslam.stage.copper import stage_info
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
    ks = [dict(k, _via_in_pad=vip_mode) for k in knob_sets(n, seed)]
    if escapes is not None:
        ks = [dict(k, _escapes=escapes, _driven=True, _max_repairs=1) for k in ks]
        (work / "escapes.json").write_text(json.dumps(escapes, indent=1))
    jl = [(str(src), c2, k, str(work / f"t{i}"), ref, None, str(work / "ref.drc.json"), f2, False)
          for i, k in enumerate(ks)]
    b = load(str(src))    # DRC may have rewritten the copper in canonical order.
    unique, aliases = _trial_jobs(b, stage_info(b, c2), jl, SR._fills(str(src)))
    records = _run_trial_jobs(unique, jobs)
    failed_aliases = {i: (jl[i], None) for i, first in aliases.items()
                      if records[first].get("error") or not records[first].get("board")}
    records.update(_run_trial_jobs(failed_aliases, jobs))
    for i, first in aliases.items():
        if i not in records:
            records[i] = _record_trial(jl[i], dict(records[first], knobs=jl[i][2], stage_s=0.0,
                                                  duplicate_of=first))
    recs = [records[i] for i in range(len(jl))]
    for i, r in enumerate(recs):
        r["trial"] = i
        if restore and "duplicate_of" not in r and r.get("board") and not r.get("error"):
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
    unique_recs = [r for r in recs if "duplicate_of" not in r]
    ok = [r for r in unique_recs if r.get("drc_excess") == 0 and r.get("quote_W") is not None and not r.get("error")]
    if escapes is not None:
        # A partially assembled converter can still have opens at the next
        # cell's terminals. Keep a bounded set for strict grouped closure.
        ok.extend(r for r in unique_recs if r not in ok and r.get("board") and not r.get("error")
                  and r.get("drc") and not r["drc"].get("new_errors"))
    ok.sort(key=lambda r: (r["drc_excess"], sum(len(e.get("walled") or ()) for e in r.get("escapes") or ()),
                           r["quote_W"] if r.get("quote_W") is not None else math.inf,
                           (r.get("resources") or {}).get("area_taken_mm2") or 0.0))
    return c2, ok, recs


# ---------------------------------------------------------------------------------------------- module export
def _ring(loc, coords):
    return [[round(v, 4) for v in loc(x, y)] for x, y in coords]


def boundary_currents(full, refs, nets, facts, *, include_internal=False):
    """{net: A} each of `nets` carries across the module's boundary (the parts `refs` of the full board `full`): the sum
    of the DC plan's pad currents (haslam.physics.feeds.pad_currents under `facts`) on the members' pads of the net
    (what flows into them flows in from outside). {} without a DC plan."""
    try:
        from haslam.physics.feeds import pad_currents
        inj = pad_currents(full, facts)
    except Exception:  # noqa: BLE001 - no DC plan: no currents
        return {}
    out, counted, outgoing = {}, set(), {}
    for fp in full.footprints:
        if fp.ref not in refs:
            continue
        for p in fp.pads:
            key = f"{fp.ref}.{p.number}"
            value = inj.get(key)
            if p.net and (p.net in nets or include_internal) and value is not None and key not in counted:
                counted.add(key)
                out[p.net] = out.get(p.net, 0.0) + float(value)
                outgoing[p.net] = outgoing.get(p.net, 0.0) + max(0., float(value))
    # Internal trees have zero signed boundary flux. The larger of total local
    # sourcing and sinking bounds the DC demand of a single branch.
    return {n: round(abs(v) if n in nets else max(outgoing[n], outgoing[n] - v), 6) for n, v in out.items()}


def export(board_path, cells, quotes, margin, outside_of=None, synth=None, facts=None, interface=None, *, fills=None):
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
    if outside_of is not None:
        from haslam.stage import assembly
        if errors := assembly.check_board(b,assembly.permissions(outside_of)):
            raise ValueError(f"unauthorized or missing pad vias: {errors}")
    by = {fp.uuid: fp for fp in b.footprints}
    c0 = cells[0]
    anchor = by[stage_anchor(c0)]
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
    if interface is not None and {fp.uuid for fp in members} != set(by):
        raise ValueError("export would omit isolated stage members")
    from haslam.stage.interface import check_references
    check_references((outside_of or b).footprints, [fp.ref for fp in members])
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
    if fills is None:
        fills = fills_of(str(board_path))
    zone_names = {}
    for z in b.zones:
        if (z.name or "").startswith(STAGE_ZONE_PREFIX):
            zone_names.setdefault(z.net, []).append((z.name, z.priority or 0))
    copper = []
    for net, per in fills.items():
        if interface is None and net not in nets:
            continue
        for layer, polys in per.items():
            for g in polys:
                if g.is_empty or g.area < 1e-4:
                    continue
                for pg in getattr(g, "geoms", [g]):
                    copper.append(dict(net=net, layers=[lay(layer)], outline=_ring(loc, list(pg.exterior.coords)[:-1]),
                                       holes=[_ring(loc, list(h.coords)[:-1]) for h in pg.interiors],
                                       kind="fill", priority=max([p for _n, p in zone_names.get(net, [])] or [0])))
    for t in (() if interface is not None else b.tracks):
        if t.net in nets and t.layer in copper_names:
            g = LineString([t.start, t.end]).buffer(t.width / 2, quad_segs=4)
            copper.append(dict(net=t.net, layers=[lay(t.layer)], outline=_ring(loc, list(g.exterior.coords)[:-1]),
                               holes=[], kind="track", width=t.width))
    vias = []
    region = unary_union([region_of(b, info, margin) for info in infos])
    for v in b.vias:
        if interface is not None or v.net in nets:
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
    if interface is not None:
        if any(v.type != "through" for v in b.vias):
            raise ValueError("verified stage export currently requires through vias")
        from haslam.board.geom import arc_points
        ports, lanes, escapes = [], dict(tracks=[], vias=[]), interface["nets"]
        for e in escapes:
            if "port" in e:
                p = e["port"]
                x, y = loc(p["x"], p["y"])
                ports.append(dict(p, kind="lane", net=e["net"], x=round(x, 4), y=round(y, 4),
                                  layer=lay(p["layer"]), pads=e["pads"]))
        for t in b.tracks:
            pts = arc_points(t.start, t.mid, t.end) if t.mid else [t.start, t.end]
            lanes["tracks"].extend(dict(net=t.net, layer=lay(t.layer), width=t.width,
                                        a=[round(v, 4) for v in loc(*a)], b=[round(v, 4) for v in loc(*z)])
                                   for a, z in zip(pts, pts[1:]))
    elif synth is not None:
        ports, lanes, escapes = _synth_ports(b, cells, infos, members, anchor, synth, outside, lay, centre,
                                             outside_of, facts)
    out = dict(schema=SCHEMA, ext=EXT, name=f"stage:{anchor.ref}", anchor=dict(ref=anchor.ref, lib_id=anchor.lib_id),
               cells=[c["id"] for c in cells], parts=parts, copper=copper, vias=vias, keep=keep, ports=ports,
               internal_nets=sorted(n for n in nets if outside.get(n, 0) == 0),
               roles={n: r for n, r in roles.items()}, angles=None, quotes=quotes,
               frame=f"anchor {anchor.ref} library frame, mm (front side up)")
    from haslam.stage.heatsinks import tagged_ids
    out["thermal_pad_ids"] = tagged_ids(b)
    out["verification"] = "isolated_refill" if interface is not None else "provisional"
    out["unknown_current_nets"] = sorted({p["net"] for p in ports if p.get("current_A") is None})
    if lanes is not None:
        out["lanes"] = lanes
        out["escapes"] = escapes
    if interface is not None:
        out["interface_complete"] = True
        out["zone_objects"] = [
            dict(net=z.net, layer=lay(layer), outline=_ring(loc, list(z.outline.exterior.coords)[:-1]),
                 holes=[_ring(loc, list(h.coords)[:-1]) for h in z.outline.interiors],
                 priority=z.priority, min_thickness=z.min_thickness,
                 clearance=z.clearance, connect=z.connect)
            for z in b.zones if z.net and z.outline is not None and not z.footprint
            for layer in z.layers if layer in copper_names
        ]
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


def measured_quotes(path, ids, facts, report, baseline=(), *, fills=None):
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route.critical_recheck import fills_of
    from haslam.stage.alone import port_facts

    board = load(str(path))
    found = {s["id"]: s for s in build(board, facts=False)["structures"]}
    # Each cell has its own port facts, but the KiCad copper is common to all cells.
    if fills is None and len(ids) > 1:
        fills = fills_of(path)
    out = {}
    for cid in ids:
        cell = found[cid]
        scoped, _ = port_facts(board, cell, facts)
        rec = dict(board=str(path), drc_path=str(report))
        quote(rec, cell, scoped, board=board, fills=fills, refine=True)
        if rec.get("quote_W") is None:
            raise ValueError(f"no switching-loop quote for {cid} after reserving stage escapes: {rec.get('quote')}")
        old = baseline.get(cid, {}) if baseline else {}
        out[cid] = dict(old, **rec["quote"], quote_W=rec["quote_W"])
    return out


def approaches(full, core, cells, poses=None):
    """Outside-net directions in the core's coordinates, estimated from a rough board placement."""
    from haslam.board import transform

    first = cells[0]
    anchor_id = stage_anchor(first)
    anchor = next(f for f in core.footprints if f.uuid == anchor_id)
    original = next(f for f in full.footprints if f.ref == anchor.ref)
    poses = poses or {}
    base = poses.get(anchor.ref, (original.x, original.y, original.rot, original.side))
    refs = {f.ref for f in core.footprints}
    nets = {p.net for f in core.footprints for p in f.pads if p.net}
    points = {}
    for fp in full.footprints:
        if fp.ref in refs:
            continue
        pose = poses.get(fp.ref, (fp.x, fp.y, fp.rot, fp.side))
        for p in fp.pads:
            if p.net in nets:
                xy = transform.pad_xy(fp, p, *pose)
                points.setdefault(p.net, []).append(transform.to_local(*xy, *base))
    out = {}
    for net, terms in sorted(points.items()):
        x, y = (sum(v) / len(terms) for v in zip(*terms))
        dx, dy = transform.to_board(x, y, 0, 0, anchor.rot, anchor.side)
        d = math.hypot(dx, dy)
        if d > 1e-6:
            out[net] = (dx / d, dy / d)
    return out


def stage_heat(terms, board_poses, candidate, anchor_ref):
    """Price the candidate's member poses in the rough board's heat field."""
    from haslam.board import transform

    if terms is None or terms.thermal is None:
        return 0.0
    anchor = next(f for f in candidate.footprints if f.ref == anchor_ref)
    scene = dict(board_poses)
    base = scene[anchor.uuid]
    refs = {f.ref for f in candidate.footprints}
    for f in candidate.footprints:
        local = transform.to_local(f.x, f.y, anchor.x, anchor.y, anchor.rot, anchor.side)
        x, y = transform.to_board(*local, *base)
        angle = f.rot - anchor.rot
        if base[3] != anchor.side:
            angle = -angle
        side = base[3] if f.side == anchor.side else ("F" if base[3] == "B" else "B")
        scene[f.uuid] = (x, y, (base[2] + angle) % 360, side)
    return max((r["util"] for r in terms.breakdown(scene)
                if r["kind"] == "thermal" and refs.intersection(r["members"])), default=0.0)


def complete_export(core, cells, quotes, full, facts, work, synth=None, victims=(), approaches=(), policy_hint=None,
                    copper_alternatives=None, *, checks=None):
    """Keep the lowest observed worst-cell loss increase among physically closed interface trials."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_write import seeded_uuids, uuid_seed
    from haslam.stage.interface import CoreFailure, InterfaceChecks, recover_copper, reserve

    checks = checks if checks is not None else InterfaceChecks()

    ids = [c["id"] for c in cells]
    members = {f.ref for f in load(str(core)).footprints}
    external = {p.net for fp in full.footprints if fp.ref not in members for p in fp.pads if p.net}
    currents = boundary_currents(full, members, external, facts)
    policies = (
        dict(grid=0.1),
        dict(grid=0.075, yield_fill=True, reroute=True),
        dict(grid=0.075, yield_fill=True, reroute=True, protect=None, price_copper=True),
        dict(grid=0.075, yield_fill=True, reroute=True, protect=None),
        dict(grid=0.075, yield_fill=True, reroute=True, protect=None, shared_perimeter=True),
    )
    if approaches:
        policies = ((dict(policy_hint, approach=approaches),) if policy_hint else
                    tuple(dict(p, approach=approaches) for p in policies[:4]))
    picked, attempts, checked = None, [], []
    core_hex = core.read_bytes().hex()
    for i, policy in enumerate(policies):
        path = work / f"interface-{i}.kicad_pcb"
        attempt = dict(policy=policy)
        attempts.append(attempt)
        seed = uuid_seed(ids, policy, core_hex)
        try:
            with seeded_uuids(seed):
                lanes = reserve(core, path, cells, full, currents=currents, victims=victims,
                                planned=(synth or {}).get("channels"), checks=checks, **policy)
        except CoreFailure:
            if picked is not None:
                break
            raise
        except ValueError as exc:
            attempt["error"] = str(exc)
            continue
        for recover in (False, True):
            candidate = path.with_name(f"{path.stem}-recovered.kicad_pcb") if recover else path
            report = candidate.with_suffix(".interface-drc.json")
            row = attempt.setdefault("copper", {}).setdefault("recovered" if recover else "reserved", {})
            try:
                if recover:
                    with seeded_uuids(uuid_seed(seed, "recovery")):
                        # A refill may relocate a port. Preserve the prior candidate's coordinates.
                        from copy import deepcopy
                        lanes = deepcopy(lanes)
                        recover_copper(core, path, candidate, cells, lanes, currents, checks=checks,
                                       full=full, approach=policy.get("approach"))
                q = measured_quotes(candidate, ids, facts, report, baseline=quotes, fills=checks.fills(candidate))
                ratio = max(q[c]["quote_W"] / max(quotes[c].get("quote_W") or q[c]["quote_W"], 1e-9) for c in ids)
                row["worst_loss_ratio"] = ratio
                score = (ratio, sum(v["quote_W"] for v in q.values()))
                checked.append((score, candidate, lanes, q, policy))
                if picked is None or score < picked[0]:
                    picked = checked[-1]
                if ratio <= 1.02:
                    break
            except ValueError as exc:
                row["error"] = str(exc)
        if picked is not None and picked[0][0] <= 1.02:
            break
    if picked is None:
        raise ValueError(f"no complete stage interface: {attempts}")
    def emit(candidate):
        _, path, lanes, q, policy = candidate
        module = export(path, cells, q, 1.0, outside_of=full, interface=lanes, fills=checks.fills(path))
        module.update(interface_trials=attempts, interface_policy=policy, core_quotes=quotes)
        return module, path

    if copper_alternatives is not None:
        copper_alternatives.extend(emit(r) for r in sorted(checked, key=lambda r: r[0]) if r is not picked)
    return emit(picked)


def finish_candidates(core, cells, quotes, full, facts, work, limit, poses, synth=None, victims=(), *, checks=None):
    """Evaluate a neutral interface and independent approach hypotheses on the same core."""
    from haslam.board.kicad_file import load
    from haslam.stage.interface import CoreFailure, InterfaceChecks

    checks = checks if checks is not None else InterfaceChecks()
    aim = approaches(full, load(str(core)), cells, poses)
    completed, failures, seen, fallback = [], [], set(), []
    policy, aims = None, [()]
    if aim and limit > 1:
        aims.extend((aim, {net: (-y, x) for net, (x, y) in aim.items()}))
    for index, hints in enumerate(aims):
        candidate_work = work / f"ports-{index}"
        candidate_work.mkdir(parents=True)
        try:
            spec, path = complete_export(core, cells, quotes, full, facts, candidate_work,
                                         synth=synth, victims=victims, approaches=hints, policy_hint=policy,
                                         copper_alternatives=fallback if index == 0 and limit > 1 else None,
                                         checks=checks)
        except CoreFailure as exc:
            failures.append(str(exc))
            break
        except ValueError as exc:
            failures.append(str(exc))
            continue
        if index == 0:
            policy = spec["interface_policy"]
            anchor = spec["parts"][spec["anchor"]["ref"]]
            # Change one contested exit at a time so implicit changes to power
            # copper and to the remaining exits stay small.
            ports = [p for p in spec["ports"] if p["net"] in aim]
            roles = spec.get("roles") or {}
            core_board = load(str(core))
            ref = spec["anchor"]["ref"]
            fp = next(f for f in core_board.footprints if f.ref == ref)
            from haslam.board import transform

            def regret(port):
                x, y = transform.to_board(port["x"] - anchor[0], port["y"] - anchor[1], 0, 0, fp.rot, fp.side)
                dx, dy = aim[port["net"]]
                return (port["net"] in roles, (x * dx + y * dy) / max(math.hypot(x, y), 1e-6))

            aims.extend({p["net"]: aim[p["net"]]} for p in sorted(ports, key=regret)[:1])
        signature = tuple(sorted((p["net"], p["layer"], p["x"], p["y"]) for p in spec["ports"]))
        if signature not in seen:
            seen.add(signature)
            spec["approach_trial"] = index
            completed.append((spec, path))
            if len(completed) == limit:
                break
    completed.extend(fallback[:max(0, limit - len(completed))])
    return completed, failures


VARIANT_KEYS = ("feedback", "path_screen", "phase_stress", "output_stress", "thermal_pad_ids", "thermal", "dc_screen", "capacity_verified", "parts", "copper", "vias", "keep", "ports", "quotes", "lanes", "escapes", "zone_objects",
                "interface_complete", "verification", "unknown_current_nets", "core_quotes", "interface_trials", "interface_policy", "approach_trial")


def screen_candidates(completed, full, facts, checks, notes):
    """A low switching quote cannot excuse a detected nominal DC overload."""
    from haslam.board.kicad_file import load
    from haslam.physics.feeds import pad_currents
    from haslam.stage.dc_screen import qualify, screen
    if all("dc_screen" in m and not m["dc_screen"].get("over_limit") for m, _ in completed):
        return completed
    try:
        plan = pad_currents(full, facts)
    except Exception as exc:  # Preserve an unknown plan without inventing currents.
        notes.append(f"DC plan unavailable: {type(exc).__name__}: {exc}")
        plan = {}
    accepted = []
    for module, path in completed:
        module["capacity_verified"] = False
        try:
            result = module.get("dc_screen") or qualify(screen(load(str(path)), checks.fills(path), module["escapes"], plan))
        except Exception as exc:
            module["dc_screen"] = dict(state="unresolved", reason=str(exc))
            notes.append(f"DC screen unavailable: {type(exc).__name__}: {exc}")
        else:
            module["dc_screen"] = result
            if result.get("over_limit"):
                notes.append(f"nominal copper rise or via rating exceeded: {result['over_limit']}")
                continue
        accepted.append((module, path))
    return accepted


def variant_record(module, path):
    """An alternative layout of a stage: its VARIANT_KEYS and the stage board it was measured on (haslam.stage.build's
    writers read the geometry from that board)."""
    out = {k: module[k] for k in VARIANT_KEYS if k in module}
    out["source"] = dict(module.get("source") or {}, stage_board=str(path))
    return out


def with_alternatives(completed, limit):
    def key(pair):
        module = pair[0]
        t = module.get("thermal", {})
        # Compare estimated temperatures only among comparable source sets.
        return (t.get("state")=="runaway", (module.get("path_screen") or {}).get("state")=="unresolved",
                t.get("state","estimated")!="estimated",
                len(t.get("unresolved_packages",[])), len(t.get("unresolved_rails",[])),
                len(t.get("high_parts", [])), t.get("excess_K",0)>0,
                sum(q["quote_W"] for q in module["quotes"].values()),
                t.get("total_W", math.inf), t.get("excess_K", math.inf))
    completed.sort(key=key)
    distinct = {}
    for candidate, path in completed:
        signature = json.dumps([candidate[k] for k in ("parts", "ports", "lanes", "vias", "zone_objects")], sort_keys=True)
        distinct.setdefault(signature, (candidate, path))
    (module, path), *others = distinct.values()
    module["alternatives"] = [variant_record(alt, p) for alt, p in others[:limit - 1]]
    return module, path


def core_front(children, width):
    """Keep candidates with different tradeoffs between measured loss and the reserved lanes."""
    if not children:
        return []
    ref_loss = max(1e-6, min((score[2] for _, _, _, score in children if score[2] > 0), default=1.0))
    ref_escape = max(1.0, min(score[3] for _, _, _, score in children))

    def rank(candidate):
        _, _, _, (excess, missing, loss, escape_mm, thermal) = candidate
        return excess, missing, loss / (loss + ref_loss) + escape_mm / (escape_mm + ref_escape) + thermal

    ordered = sorted(children, key=rank)
    if width == 1:
        return ordered[:1]
    # Keep a low-loss option and a low-escape-cost option on the best
    # feasibility tier before filling the remaining slots.
    tier = [c for c in ordered if c[3][:2] == ordered[0][3][:2]]
    best = dict.fromkeys(c[0] for c in (ordered[0], min(tier, key=lambda c: c[3][2]),
                                       min(tier, key=lambda c: c[3][3]), *ordered))
    by_path = {c[0]: c for c in ordered}
    return [by_path[path] for path in list(best)[:width]]


def wire_option(src, dst, cells, full, facts, checks, *, grid=.1, approach=None, corridor=False):
    """Try an expanded fine-grid placement separately, with a common access perimeter."""
    if corridor:
        from haslam.stage import wire
        expanded = dst.with_suffix(".corridor.kicad_pcb")
        try:
            wire.spread_pose(src, expanded, cells, original=full, silk=True, corridor=True)
            src = expanded
        except ValueError as exc:
            if "no distinct expanded" not in str(exc):
                raise
        grid /= 2
    return _wire_tree(src, dst, cells, full, facts, checks, grid=grid, approach=approach, corridor=corridor)


def _wire_tree(src, dst, cells, full, facts, checks, *, grid, approach, corridor):
    """Recompute loop estimates on the refill that actually carries the exits."""
    from haslam.stage import wire
    contract = checks.contract(full, cells)
    currents = boundary_currents(full, {r for _, r in contract.parts}, contract.external, facts, include_internal=True)
    new_src = src
    policy = dict(method="wire", grid=grid, perimeter=corridor, corridor=corridor)
    try:
        lanes = wire.route(src, dst, cells, full, currents, checks, grid=grid, approach=approach, perimeter=corridor)
    except ValueError as exc:
        if corridor:
            raise
        reason = str(exc)
        perimeter = reason.startswith("stage ports walled")
        silk = "silk_" in reason
        if not perimeter and not silk and not reason.startswith("wire-first blocked"):
            raise
        policy.update(reopened=reason, perimeter=perimeter, expanded=not perimeter)
        new_src = src
        trial = dst.with_suffix(".retry.kicad_pcb")
        if not perimeter:
            new_src = dst.with_suffix(".expanded.kicad_pcb")
            wire.spread_pose(src, new_src, cells, original=full, silk=silk)
        lanes = wire.route(new_src, trial, cells, full, currents, checks, grid=grid,
                           approach=approach, perimeter=perimeter)
        dst = trial
    dst.with_suffix(".connectivity.json").write_text(json.dumps(dict(
        verification="isolated_refill", ports=len(lanes["nets"]), capacity_verified=False)))
    from haslam.board.kicad_file import load
    from haslam.physics.feeds import pad_currents
    from haslam.stage.dc_screen import qualify, screen, width_feedback
    fills = checks.fills(dst)
    routed = load(str(dst))
    try:
        plan = pad_currents(full, facts)
        dc = qualify(screen(routed, fills, lanes["nets"], plan))
    except Exception as exc:
        dc = dict(state="unresolved", reason=str(exc))
    from haslam.route.critical_modules import DT_MAX_K
    base, floors, planar, seen = dst, {}, set(), {}
    previous_planar = set()
    while dc.get("over_limit"):
        # Re-solve while the worst normalized overload decreases. Require a
        # measurable improvement, beyond the two-mesh temperature difference.
        rows = {r["net"]: r for r in dc["results"] if r["state"] == "nominal"}
        if not seen.keys() <= rows.keys():
            raise ValueError("DC coverage lost after widening")
        limits = {net: max(r["rise_K"]/DT_MAX_K, r.get("max_via_util", 0.)) for net, r in rows.items()}
        # Removing a layer transition changes the topology. Give the longer
        # planar trace its own width solve before comparing successive peaks.
        if (seen and planar == previous_planar
                and max(limits.values()) >= max(seen.values()) - max(
                    rows[n]["rise_delta_K"]/DT_MAX_K for n in dc["over_limit"])):
            break
        seen = limits
        floors.update(width_feedback(dc["results"], routed.tracks))
        previous_planar = planar.copy()
        planar.update(n for n, r in rows.items() if r.get("max_via_util", 0.) > 1.)
        history = policy.setdefault("thermal_trials", [])
        history.append(dict(widths_mm=dict(floors), planar=sorted(planar), overloads=dc["over_limit"]))
        dst = base.with_suffix(f".thermal-{len(history)}.kicad_pcb")
        try:
            lanes = wire.route(new_src, dst, cells, full, currents, checks, grid=grid, approach=approach,
                               perimeter=policy.get("perimeter", False), min_widths=floors, planar=planar)
        except ValueError as error:
            if not planar or policy.get("expanded") or not str(error).startswith("wire-first blocked"):
                raise
            expanded = base.with_suffix(".thermal-space.kicad_pcb")
            wire.spread_pose(new_src, expanded, cells, original=full)
            new_src = expanded
            policy["expanded"] = True
            lanes = wire.route(new_src, dst, cells, full, currents, checks, grid=grid, approach=approach,
                               perimeter=policy.get("perimeter", False), min_widths=floors, planar=planar)
        fills = checks.fills(dst)
        routed = load(str(dst))
        dc = qualify(screen(routed, fills, lanes["nets"], plan))
        if not seen.keys() <= {r["net"] for r in dc["results"] if r["state"] == "nominal"}:
            raise ValueError("DC coverage lost after widening")
    if dc.get("over_limit"):
        raise ValueError(f"nominal copper rise or via rating exceeded: {dc['over_limit']}")
    quotes = measured_quotes(dst, [c["id"] for c in cells], facts, dst.with_suffix(".interface-drc.json"),
                             fills=fills)
    module = export(dst, cells, quotes, 1.0, outside_of=full, interface=lanes, fills=fills)
    module.update(interface_policy=policy, dc_screen=dc, capacity_verified=False)
    return module, dst


def source_circuit(board, converted):
    """Keep original recognition order. The modern copy is a serialization aid."""
    from collections import Counter
    from haslam.board.kicad_file import load

    original = load(str(board))
    def terminals(b):
        return Counter((f.ref, p.number, p.net) for f in b.footprints for p in f.pads)
    if terminals(original) != terminals(converted):
        raise ValueError("KiCad conversion changed the source pad netlist")
    with Path(board).open("rb") as stream:
        legacy = original.version < 20200000 or stream.read(1).isspace()
    if legacy:
        return converted
    # Use original recognition with the converted cutter input. A resave can reorder ambiguous circuit motifs.
    return original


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
    ap.add_argument("--method", choices=("auto", "wire", "pour", "both"), default="auto")
    ap.add_argument("--no-lanes", action="store_true", help="no escape lanes reserved during synthesis (as before)")
    ap.add_argument("--pose-feedback", choices=("directed", "blind", "stationary", "joint", "joint-blind", "joint-stationary", "paired", "paired-blind", "paired-stationary"),
                    help="experimental local pose trials within the feedback budget")
    ap.add_argument("--thermal-opportunities", action="store_true",
                    help="survey connected thermal patches and off-pad stitches during feedback")
    ap.add_argument("--exploration", type=Path, help="opt-in JSON search config (default greedy)")
    ap.add_argument("--feedback-steps", type=int, default=6,
                    help="refill and resimulate up to this many edits per complete interface (0 for baseline)")
    ap.add_argument("--legacy-stages", dest="stage_portfolio", action="store_false",
                    help="comparison only: disable supplemental host candidates")
    ap.add_argument("--host-pilots", action="store_true",
                    help="record pre-feedback port candidates separately for host experiments")
    ap.add_argument("--improve-outputs", action="store_true",
                    help="compatibility flag for output growth, now included in feedback")
    ap.add_argument("--resume-stage", help="complete the interface of an existing isolated converter stage")
    ap.add_argument("--placement-context", type=Path, help="JSON file of rough footprint poses by reference")
    ap.add_argument("--deadline-s", type=float, default=None,
                    help="budget of the whole synthesis in seconds of haslam.budget's clock (counted work under "
                         "HASLAM_BUDGET=work, else wall): no converter or cell starts after it; the cells already done "
                         "stand (partial), the rest are reported failed")
    a = ap.parse_args(argv)
    if a.resume_stage or a.no_lanes:
        a.stage_portfolio = False
    config = None
    if a.exploration:
        from haslam.stage.exploration import Config
        config = Config(**json.loads(a.exploration.read_text()))
    if a.feedback_steps < 0:
        ap.error("feedback steps must be nonnegative")
    if a.improve_outputs:
        a.feedback_steps = max(1, a.feedback_steps)
    if a.method == "auto" and (a.no_lanes or a.resume_stage):
        a.method = "pour"
    if a.method != "pour" and (a.no_lanes or a.resume_stage):
        ap.error("wire synthesis requires a fresh stage with lanes")
    a.placement_context = json.loads(a.placement_context.read_text()) if a.placement_context else {}
    if min(a.jobs, a.trials, a.variants) < 1:
        ap.error("jobs, trials and variants must be positive")
    sys.path.insert(0, str(_power_dir()))
    import p2_stage
    import search as SR
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    t0 = time.time()
    # the deadline is counted work on haslam.budget's clock (HASLAM_BUDGET=work: the work the synthesis charges, its
    # pool workers' included; time mode: wall seconds), as every other stage's budget
    from haslam import budget as clock
    s0 = clock.clock().spent
    board = Path(a.board).absolute()
    work = Path(a.work or Path(a.out).with_suffix(".work"))
    if a.host_pilots and (a.resume_stage or a.work):
        ap.error("host pilots require fresh synthesis with default work directory")
    if a.resume_stage and Path(a.resume_stage).resolve().is_relative_to(work.resolve()):
        ap.error("the supplied stage must be outside the work directory")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    # the board's own project rules for every board written here (search.py's set_project, for a board off the corpus)
    p2_stage.PROJECT_SRC[:] = [str(p) for p in (board.with_suffix(".kicad_pro"), board.with_suffix(".kicad_dru"))
                               if p.exists()]
    src = work / "board.kicad_pcb"
    pcbnew_io.resave(str(board), str(src))
    p2_stage.with_project(src)
    converted = load(str(src))
    b = source_circuit(board, converted)
    # Temporary boards lose the original intent sidecar. Resolve it before dispatch.
    from haslam.stage.options import via_in_pad
    vip_mode = via_in_pad(board)
    b.path = str(board)
    from haslam.stage.options import operating_facts
    from haslam.stage.demand import define
    brief = build(b, facts=False)
    facts, load_record = define(b, operating_facts(str(board)), brief=brief)
    (work / "operating.json").write_text(json.dumps({"schema": "haslam.intent/1", "facts": facts}, indent=2))
    by = {fp.uuid: fp for fp in b.footprints}
    cells = [s for s in brief.get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.cells:
        cells = [c for c in cells if c["id"] in set(a.cells.split(","))]
    out = dict(board=str(board), load_definition=load_record, modules=[], failed=[], seconds=None, trials=a.trials)
    if a.stage_portfolio:
        out["portfolio_trials"] = []
    from haslam.stage.thermal import Screen
    heat_screen = Screen(b, facts, opportunities=a.thermal_opportunities)
    from stage_capacity import qualify as qualify_paths
    from haslam.stage.assembly import questions
    out["assembly_review"] = questions(b,dict(structures=cells))
    out["unsupported_switches"] = brief["summary"].get("unsupported_switches", [])
    # each group of cells gets its own share of the deadline (its cells' share of the board's), plus what earlier
    # groups left unused: a group that runs over cannot take a later group's share
    allowance = dict(end=None)

    def spent():
        return a.deadline_s is not None and allowance["end"] is not None and clock.now() > allowance["end"]

    def refine_candidates(completed, members, checks, directory, notes):
        from stage_feedback import refine
        refined = []
        for i, pair in enumerate(completed):
            m, path = pair
            active = [c for c in members if c["id"] in m["cells"]]
            if a.host_pilots and m.get("interface_complete") and m.get("verification") == "isolated_refill":
                # Do not add unqualified intermediate geometry to the normal export.
                pilot_dir = directory / str(i)
                pilot_dir.mkdir(parents=True, exist_ok=True)
                (pilot_dir / "host-pilot.json").write_text(json.dumps(
                    dict(board=str(board), module=m, geometry=str(path.resolve())), allow_nan=False
                ))
            if not a.feedback_steps or spent() or len(active) != len(m["cells"]):
                refined.append(pair)
                continue
            try:
                aim = approaches(b, load(str(path)), active, a.placement_context) if a.placement_context else None
                better = refine(pair, b, facts, active, checks, heat_screen, directory / str(i),
                                a.feedback_steps, aim=aim, expired=spent,
                                pose_mode=a.pose_feedback, pose_seed=a.seed, exploration_config=config)
                refined.append(better)
                # Partial repairs are diagnostic. Give the established capacity
                # repair the original geometry too, so its fallback is preserved.
                if better[1] != path and better[0]["path_screen"]["state"] == "overload":
                    refined.append(pair)
            except (ValueError, ArithmeticError, RuntimeError, OSError, KeyError) as exc:
                notes.append(f"feedback unavailable: {exc}")
                refined.append(pair)
        return refined

    def optimize(completed, members, checks, directory, notes):
        from haslam.stage.feedback import refine_repairs
        seeds = refine_candidates(completed, members, checks, directory / "feedback", notes)
        passed = qualify_paths(seeds, b, members, facts, checks, directory / "capacity", notes, a.placement_context)
        if not a.feedback_steps or spent():
            return passed

        def revisit(pair, i):
            return refine_candidates([pair], members, checks, directory / "repaired" / str(i), notes)[0]

        def recheck(pair, i):
            return qualify_paths([pair], b, members, facts, checks, directory / "recheck" / str(i),
                                 notes, a.placement_context)

        return refine_repairs(seeds, passed, revisit, recheck)

    def select(completed):
        heat_screen([(m,p) for m,p in completed if "thermal" not in m])
        return with_alternatives(completed, a.variants)

    if a.resume_stage:
        from haslam.route import drc
        from haslam.route.critical_write import stage
        original = Path(a.resume_stage).resolve()
        core = stage(original, work, "core")
        structures = build(load(str(core)), facts=False)["structures"]
        chosen = [s for s in structures if s.get("kind") == "commutation_cell"
                  and (not a.cells or s["id"] in a.cells.split(","))]
        if not chosen:
            ap.error("no matching commutation cells on the supplied stage")
        report = work / "core.drc.json"
        drc.run(core, report)
        quotes = measured_quotes(core, [c["id"] for c in chosen], facts, report)
        completed, failures = finish_candidates(core, chosen, quotes, b, facts, work, a.variants,
                                                a.placement_context)
        if not completed:
            raise ValueError("; ".join(failures))
        from haslam.stage.interface import InterfaceChecks
        completed = screen_candidates(completed, b, facts, InterfaceChecks(), failures)
        if not completed:
            raise ValueError("; ".join(failures))
        completed = optimize(completed, cells, InterfaceChecks(), work, failures)
        if not completed:
            raise ValueError("; ".join(failures))
        module, path = select(completed)
        module["source"] = dict(board=str(board), stage_board=str(path), resumed_core=str(original))
        out["modules"].append(module)
        out["seconds"] = round(time.time() - t0, 1)
        out["charged_s"] = round(clock.clock().spent - s0, 3)
        Path(a.out).write_text(json.dumps(out, indent=1))
        return 0
    thermal_terms = None
    if cells and not a.no_lanes:
        from haslam.physics.build import with_planned_heat
        from haslam.physics.place_terms import Terms

        brief = build(b, facts=facts)
        try:
            brief = with_planned_heat(b, brief, facts)
        except ValueError as exc:
            out["thermal_context_error"] = str(exc)
        thermal_terms = Terms(b, brief)
    board_poses = {f.uuid: a.placement_context.get(f.ref, (f.x, f.y, f.rot, f.side)) for f in b.footprints}

    from haslam.stage.interface import InterfaceChecks
    checks = InterfaceChecks()
    n_cells = len(cells)
    for gi, g in enumerate(groups_of(cells, by)):
        ids = [c["id"] for c in g["cells"]]
        tg = time.time()
        trials = {}
        if a.deadline_s is not None:
            now = clock.now()
            carry = max(0.0, allowance["end"] - now) if allowance["end"] is not None else 0.0
            allowance["end"] = now + a.deadline_s * len(ids) / max(1, n_cells) + carry
        try:
            gw = work / f"g{gi}"
            gw.mkdir()
            cur = gw / "alone.kicad_pcb"
            rec = alone_union(src, gw / "blank.kicad_pcb", g["cells"], SR.COPPER_KNOBS["margin"][1], board=b)
            p2_stage.with_project(gw / "blank.kicad_pcb")
            bl = load(str(gw / "blank.kicad_pcb"))
            checks.contract(b, g["cells"]).check(bl)
            identified = {s["id"]: s for s in build(bl, facts=False)["structures"]}
            if missing := sorted(set(ids) - identified.keys()):
                raise ValueError(f"cell recognition lost on isolated board: {missing}")
            # Isolation can remove a gate resistor or the evidence that identifies
            # a return. Keep the full board's membership and anchor after validation.
            gcells = g["cells"]
            rec["prepose"] = prepose(gw / "blank.kicad_pcb", cur, gcells)
            p2_stage.with_project(cur)
            rec["held"] = [] if a.method == "wire" else hold_unposed(cur, gcells)
            from haslam.stage.copper import stage_info

            width = min(a.variants, a.trials)
            first = gcells[0]
            anchor_ref = by[stage_anchor(first)].ref
            beam = [(cur, {}, None, (0, 0, 0.0, 0.0, 0.0))]
            done = []
            completed, notes = [], []
            if a.method in ("wire", "both"):
                try:
                    aim = approaches(b, load(str(cur)), gcells, a.placement_context) if a.placement_context else None
                    completed.append(wire_option(cur, gw / "wire.kicad_pcb", gcells, b, facts, checks, approach=aim))
                except Exception as exc:
                    notes.append(f"wire: {type(exc).__name__}: {exc}")
            if a.method != "wire":
                try:
                    for ci, cell in enumerate(g["cells"]):
                        if done and spent():
                            out.setdefault("partial", []).append(dict(cells=ids, dropped=cell["id"],
                                                                      why=f"synthesis deadline ({a.deadline_s:.0f} s) spent"))
                            for path, *_ in beam:
                                Path(path).write_text(unlock_text(Path(path).read_text(encoding="utf-8")), encoding="utf-8")
                            break
                        children = []
                        trials[cell["id"]] = []
                        count, remainder = divmod(a.trials, len(beam))
                        for parent, (src_core, prior, _, prior_score) in enumerate(beam):
                            cw = gw / f"cell-{ci}-parent-{parent}"
                            esc = None
                            if not a.no_lanes:
                                esc = SR.internal_nets(b, cell, members="all",
                                                       cells=[c for c in g["cells"] if c["id"] != cell["id"]],
                                                       driven=True, facts=facts)
                                core = load(str(src_core))
                                esc["approach"] = approaches(b, core, [gcells[0]], a.placement_context)
                            c2, feasible, records = run_cell(src_core, cell, cw, count + (parent < remainder),
                                                             a.seed + ci + parent, a.jobs, facts, (), esc, vip_mode)
                            observed = {r["trial"]: dict(parent=parent, trial=r["trial"], drc_excess=r.get("drc_excess"),
                                                        quote=r.get("quote"), quote_W=r.get("quote_W"),
                                                        error=r.get("error"), unplaced=r.get("unplaced"),
                                                        **({"duplicate_of": r["duplicate_of"]} if "duplicate_of" in r else {}),
                                                        escapes=[(e.get("net"), e.get("status")) for e in r.get("escapes") or []])
                                        for r in records}
                            trials[cell["id"]].extend(observed.values())
                            for r in feasible:
                                q = dict(prior)
                                q[cell["id"]] = dict(r.get("quote") or {}, quote_W=r.get("quote_W"), knobs=r["knobs"],
                                                     trial=r["trial"])
                                lanes = r.get("escapes") or ()
                                escape_mm = sum(e.get("length_mm", 0) + e.get("vias", 0) * e.get("w_mm", 0)
                                                for e in lanes)
                                candidate_board = load(r["board"])
                                hot = stage_heat(thermal_terms, board_poses, candidate_board, anchor_ref)
                                observed[r["trial"]].update(thermal_util=hot, escape_mm=escape_mm)
                                score = (r["drc_excess"], sum(v["quote_W"] is None for v in q.values()),
                                         sum(v["quote_W"] or 0.0 for v in q.values()), prior_score[3] + escape_mm, hot)
                                path = cw / f'candidate-{r["trial"]}.kicad_pcb'
                                original = Path(r["board"]).read_text(encoding="utf-8")
                                path.write_text(unlock_text(original), encoding="utf-8")
                                p2_stage.with_project(path)
                                if ci + 1 < len(g["cells"]):
                                    placed = {f.uuid for c in gcells[:ci + 1] for f in stage_info(candidate_board, c)["fps"]}
                                    lock_parts(path, placed)
                                children.append((path, q, r.get("synth") if esc else None, score))
                        if not children:
                            why = f'{cell["id"]}: no promotable core in {len(trials[cell["id"]])} trials'
                            if not done:
                                raise ValueError(why)
                            # the earlier cells stand: the module holds them; this cell's own parts are left to the board
                            # (elastic.stages.whole_cells reads `partial`)
                            out.setdefault("partial", []).append(dict(cells=ids, dropped=cell["id"], why=why[:500]))
                            for path, *_ in beam:
                                Path(path).write_text(unlock_text(Path(path).read_text(encoding="utf-8")), encoding="utf-8")
                            break
                        beam = core_front(children, width)
                        done.append(cell["id"])


                    for i, (path, q, planned, _) in enumerate(beam):
                        if any(m["cells"] == ids for m, _ in completed) and done != ids:
                            continue
                        cc = [c for c in gcells if c["id"] in done]
                        if a.no_lanes:
                            completed.append((export(path, cc, q, 1.0, outside_of=b, facts=facts), path))
                            continue
                        options, failures = finish_candidates(path, cc, q, b, facts, gw / f"candidate-{i}",
                                                              a.variants if len(beam) == 1 else 1,
                                                              a.placement_context, planned,
                                                              victims=(esc or {}).get("victims") or (), checks=checks)
                        completed.extend(options)
                        notes.extend(failures)
                except Exception as exc:
                    if not completed and a.method == "pour":
                        raise
                    notes.append(f"pour: {type(exc).__name__}: {exc}")
            if not a.no_lanes:
                completed = screen_candidates(completed, b, facts, checks, notes)
            if a.method in ("both", "auto") and not spent():
                # Reopen before committing an incomplete group. Route the alternate
                # arrangement from the original trial, without any cell's copper.
                primary = gw / "cell-0-parent-0/t0/poses.kicad_pcb"
                choices = [(primary, False)]
                if a.method == "auto":
                    choices += [(cur, False), (cur, True), (primary, True)]
                for j, (source, corridor) in enumerate(choices):
                    if not source.exists() or spent():
                        continue
                    if a.method == "auto" and any(m["cells"] == ids for m, _ in completed):
                        break
                    try:
                        aim = approaches(b, load(str(source)), gcells, a.placement_context) if j or a.placement_context else None
                        alternate = wire_option(source, gw / f"reopen-{j}.kicad_pcb", gcells, b, facts,
                                                checks, approach=aim, corridor=corridor)
                        if not screen_candidates([alternate], b, facts, checks, notes):
                            continue
                        completed = [(m, p) for m, p in completed if m["cells"] == ids]
                        completed.append(alternate)
                    except Exception as exc:
                        notes.append(f"reopen-{j}: {type(exc).__name__}: {exc}")
                if (a.method == "auto" and not any(m["cells"] == ids for m, _ in completed)
                        and any("blocked" in note or "nominal copper" in note for note in notes)):
                    from stage_flex import flexible
                    for j, pose in enumerate((primary, cur, primary, cur)):
                        if not pose.exists() or spent():
                            continue
                        try:
                            aim = approaches(b, load(str(pose)), gcells, a.placement_context)
                            alternate = flexible(pose, gw/f"branch-{j}.kicad_pcb", gcells, b, facts, checks,
                                                 approach=aim, compact=j>=2,
                                                 planar_strategy="internal" if j>=2 else None)
                            completed = [alternate]
                            break
                        except Exception as exc:
                            notes.append(f"branch-{j}: {type(exc).__name__}: {exc}")
            if completed and not a.no_lanes and not spent():
                # Improve a tree only after establishing the usable fallback.
                from stage_polish import prefer, polish
                best, path = min(completed, key=lambda pair:sum(q["quote_W"] for q in pair[0]["quotes"].values()))
                if best["cells"] == ids and (best.get("interface_policy") or {}).get("method") == "wire":
                    enriched = gw / "grown.kicad_pcb"
                    try:
                        aim = approaches(b, load(str(path)), gcells, a.placement_context) if a.placement_context else None
                        grown = polish(best, path, enriched, gcells, b, facts, checks, approach=aim)
                        if prefer(best, grown):
                            completed.append((grown, enriched))
                    except Exception as exc:
                        notes.append(f"copper growth rejected: {type(exc).__name__}: {exc}")
            if completed and not a.no_lanes:
                if a.stage_portfolio:
                    from copy import deepcopy
                    roots = deepcopy(completed)
                completed = optimize(completed, gcells, checks, gw, notes)
            if completed and completed[0][0]["cells"] == ids and "partial" in out:
                out["partial"] = [p for p in out["partial"] if p["cells"] != ids]
            if not completed:
                raise ValueError("; ".join(notes))
            if a.no_lanes:
                m, stage_path = completed[0]
                m["alternatives"] = [variant_record(alt, p) for alt, p in completed[1:]]
            else:
                m, stage_path = select(completed)
                if a.stage_portfolio:
                    try:
                        from stage_portfolio import augment
                        augment(m, roots, b, facts, gcells, checks, gw / "portfolio", a.feedback_steps,
                                a.seed, a.placement_context, spent, out["portfolio_trials"])
                    except Exception as exc:
                        out["portfolio_trials"].append(dict(stage=m["name"], error=f"{type(exc).__name__}: {exc}"))
            m["source"] = dict(board=str(board), stage_board=str(stage_path), members=rec["members"], held=rec["held"],
                               lanes=not a.no_lanes)
            m["trials"] = trials
            m["core_front"] = [] if a.method == "wire" else [dict(drc_excess=s[0], unresolved_quotes=s[1], loop_loss_W=s[2],
                                    escape_mm=s[3], thermal_util=s[4]) for _, _, _, s in beam]
            if notes:
                m["notes"] = notes
            m["seconds"] = round(time.time() - tg, 1)
            out["modules"].append(m)
        except Exception as e:  # noqa: BLE001 - one converter failing leaves the others
            row = dict(cells=ids, error=f"{type(e).__name__}: {e}"[:500], tb=traceback.format_exc()[-1500:],
                       trials=trials, seconds=round(time.time() - tg, 1))
            try:
                from haslam.stage.exposed import stage_evidence
                land_refs = {r for c in g["cells"] for r in (c.get("members_ref") or {}).values()}
                row["source_lands"] = list(stage_evidence(b, g["cells"], refs=land_refs))
            except Exception as exc:  # noqa: BLE001 - the evidence is a report: its failure fails only this row's lands
                row["source_lands_error"] = f"{type(exc).__name__}: {exc}"[:500]
            out["failed"].append(row)
    out["seconds"] = round(time.time() - t0, 1)
    out["charged_s"] = round(clock.clock().spent - s0, 3)
    Path(a.out).write_text(json.dumps(out, indent=1))
    if a.host_pilots:
        from haslam.stage.host_feeds import fingerprints
        (work / "host-inputs.json").write_text(json.dumps(fingerprints(board, Path(a.out), work)))
    print(json.dumps(dict(modules=[(m["name"], m["cells"], m["quotes"]) for m in out["modules"]],
                          failed=[(f["cells"], f["error"]) for f in out["failed"]], seconds=out["seconds"]), indent=1,
                     default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
