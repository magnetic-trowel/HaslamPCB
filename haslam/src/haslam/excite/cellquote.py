# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A fast quote of each switching cell's hot loop: the evaluator's cell window (haslam.excite.hotloop) solved alone,
without the board solve, so without its truncation correction.

    python -m haslam.excite.cellquote BOARD.kicad_pcb [--intent OPERATING.json] [--pitch 0.125] [--drc drc.json] [-o OUT]

It is for ranking two layouts of one placement, not for absolute values: the window is set by the parts that carry
the cell's current in the copper-free circuit (hotloop.window_pads), so two layouts of one placement get the same
window, raster and pads, and differ only in their copper. What the window leaves out (the truncation the evaluator
adds back from the board solve) is the same copper outside the window for both when the layouts differ only near
the cell. On the hotloop-ab cells the raw window ordered pairs of haslam layouts as the full evaluator did in 36 of 43
L_loop pairs and 33 of 37 R_loop pairs at 0.0625 mm (33 of 43 and 30 of 37 at the board's 0.25 mm), 50 of 56 when
the quotes differ by more than 10 %. A cell is "open" when its loop does not close in the window (grown up to
hotloop.MAX_GROW times) or when the DRC report lists a loop member as unconnected (as the evaluator does).

Rows: {source, state ok|open|invalid|not_computed, L_nH, R_mohm (at f_sw, skin-corrected unless --no-skin), window,
pitch, seconds, engine}. `score(rows)` turns them into one number per board for a portfolio's tie-break.

Engines (`engine=`, HASLAM_CELL_QUOTE, --engine; default raster until the A/B decides): raster, the window solve above;
strips, the strip-and-tile PEEC of haslam.em.strips on the same window (the cell's nets' tracks, vias, pads and KiCad
fills, plane tiles at STRIP_PITCH), the same L_loop and R_loop definitions, grown the same way, open by connectivity
before any solve; its rows add unknowns (MNA size) and work_s (the quote's charged nominal seconds)."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

from . import hotloop as HL

PITCH = 0.125                # mm: the quote's raster (4x fewer cells than the evaluator's 0.0625, 16x faster)
MAX_CELLS = 6e5              # raster budget of one quote window (cells x copper layers): the pitch doubles past it
STRIP_PITCH = 0.5            # mm: the strips engine's plane tiles (design doc section 4: within +4.5 % L, -6 % R of the
                             # 0.0625 mm window on the fixture; the pitch doubles past haslam.em.strips.MAX_UNKNOWNS)
ENGINES = ("raster", "strips")


def _LR(info, f_fund, f_edge):
    """The window's (L_loop, R_loop) as the evaluator takes them (haslam.excite.hotloop): the copper's stored-energy
    inductance at the edge band with the capacitors at their edge model (ESR + ESL), and its dissipation at f_sw."""
    return info["lcu"][f_edge], info["rcu"][f_fund]


# The least copper a closed loop has between its distinct pads, from the most compact geometry a board can have:
# - L: a loop over its return plane stores at least mu0 h l / w (parallel plates). With the thinnest default prepreg
#   (JLC 3313, h = 0.0994 mm), an 0201 pair's pad span (l = 0.5 mm) and a 1 mm wide path, that is 63 pH.
# - R: the current between two distinct terminals crosses copper at least one terminal size long: in a sheet, the
#   spreading resistance between two pads one pad apart, R_sq / pi x ln(2) = 0.11 mOhm in 35 um copper (R_sq =
#   0.49 mOhm), 0.054 mOhm in 70 um.
# L_MIN_H and R_MIN_OHM sit about 60x and 50x below those. A window whose copper reads below them carries no loop
# current: its pieces are open in the window (the solve skips open pieces, so the pattern closes only through the parts'
# models and the copper's capacitance) or the loop closes outside it. obd-solar's U201 buck read 1.9e-14 H and 1.3e-9
# ohm there, its observer's z a 150 pF capacitance: 3 to 5 orders below the floors, while the closed loops quoted here
# read 3-28 nH and 16-141 mOhm. Any floor in that gap sorts the same windows, so its exact value changes no result.
L_MIN_H = 1e-12
R_MIN_OHM = 1e-6


def _physical(L, R):
    """A window value a loop can have: L_MIN_H < L < 1 uH and R_MIN_OHM < R < 100 ohm."""
    return L_MIN_H < L < 1e-6 and R_MIN_OHM < R < 100


def _input_loop(bd, st, brief):
    """Packaged converter, accessible capacitor loop only. Never invent an SW terminal."""
    from .sources import need
    if not st.get("integrated_inductor") or st.get("sw") or not st.get("caps"):
        return None
    ref = brief["parts"].get(st.get("controller"), {}).get("ref")
    rail, gnd = st.get("rail"), st.get("gnd")
    if not ref or not rail or not gnd or rail == gnd:
        return None
    def contact(net):
        pins = {p for p in bd.pads_of.get(net, ()) if p.rsplit(".",1)[0] == ref}
        return next(iter(pins)) if len(pins) == 1 else None
    a, b = contact(rail), contact(gnd)
    if not a or not b:
        return None
    sid, ex = st["id"], st["excite"]
    I, V = need(ex, "I", sid), need(ex, "V", sid)
    t = need(ex, "t_sw_ns", sid)*1e-9
    return bd.circuit.src(f"cell:{sid}", rail, gnd, pa=a, pb=b, kind="cell", cell=sid,
                          I=I, V=V, t_sw=t, didt=I/t, f_e=1/(math.pi*t),
                          f_sw=need(ex, "f_sw_Hz", sid), cls=st["class"], sw=None, bus=rail, gnd=gnd,
                          scope="external_input_loop")


def quote_cells(path, intent=None, pitch=PITCH, nsub=2, skin=True, drc=None, max_cells=MAX_CELLS, log=print, only=None,
                engine=None, strip_pitch=STRIP_PITCH, warm=None, fills=None, module_inputs=False):
    """One row per switching cell of the board at `path` (see the module doc); `only`: the cell ids (brief
    structure ids) to quote, the others left out (haslam.route.hotloop.clear quotes one cell at a time). engine: raster
    or strips (default HASLAM_CELL_QUOTE, else raster). warm (raster): a dict kept by the caller across quotes of one
    placement, {(source, window, pitch): {f: solution state}}: each window solve starts from the last solve of that
    window (a changed board's copper mapped by position, haslam.em.solve.System.warm) and leaves its own there; the values
    then differ from a cold start only within the COCG tolerance (haslam.em.solve.TOL). fills: optional
    KiCad fill polygons from fills_of(path), reusable between quotes of the same board."""
    engine = engine or os.environ.get("HASLAM_CELL_QUOTE") or "raster"
    if engine not in ENGINES:
        raise ValueError(f"cell quote engine {engine!r}: one of {', '.join(ENGINES)}")
    if engine == "strips":
        return _quote_strips(path, intent, drc, log, only, strip_pitch, fills)
    from haslam.board import pinfacts as PF
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    from haslam.em.kicad import BoardMesh, canonical_order
    from haslam.route.critical_recheck import fills_of
    from . import models as M
    from . import observe as O
    from . import sources as S
    from .evaluate import assume_stackup, board_window, coarsen_pitch, drc_open_cells, ledger_for, load_drc
    t0 = time.time()
    b = load(path)
    canonical_order(b)
    PF.apply(b, (intent or {}).get("pins"))
    b.stackup, _, _ = assume_stackup(b)
    brief = B.build(b)
    bd = M.build(b, brief)
    srcs = S.add_all(bd, brief, intent=intent)
    if module_inputs:
        present = {s.meta.get("cell") for s in srcs}
        for st in brief["structures"]:
            if st["kind"] == "commutation_cell" and st["id"] not in present:
                source = _input_loop(bd, st, brief)
                if source:
                    srcs.append(source)
    cells = [s for s in srcs if s.kind == "cell" and (only is None or s.meta.get("cell") in set(only))]
    if not cells:
        return []
    obs = O.observers(bd, brief, srcs)
    P, _ = ledger_for(bd, brief, srcs, intent)
    O.rate_overshoot(obs, P)
    if fills is None:
        fills = fills_of(path)
    bw = board_window(b)
    n_cu = len(b.stackup.gaps) + 1 if getattr(b, "stackup", None) is not None else 2
    bm0 = BoardMesh(path, bw, 1.0, nsub=1, b=b, fills=fills)        # pad shapes only
    drc_rep, _ = load_drc(path, drc)
    open_cells = drc_open_cells(drc_rep, brief, srcs) if drc_rep else {}
    gaps = list(getattr(b.stackup, "gaps", None) or [1.5])
    margin0 = max(HL.MARGIN_MM, HL.MARGIN_H * max(gaps[0], gaps[-1]))
    log(f"quote: setup {time.time() - t0:.1f}s, {len(cells)} cells")
    rows = []
    for s in cells:
        t1 = time.time()
        row = dict(source=s.name, cell=s.meta.get("cell"))
        if s.meta.get("scope"):
            row["scope"] = s.meta["scope"]
        if s.name in open_cells:
            rows.append(dict(row, state="open", why=open_cells[s.name]))
            continue
        o = next((x for x in obs if x.kind == "overshoot" and x.meta.get("source") == s.name), None)
        if o is None:
            rows.append(dict(row, state="not_computed", why="no overshoot observer"))
            continue
        f_fund = P[s.name]["f_sw"].typ
        f_edge = O.gentle_f(s)
        f_edge = max(f_edge, 2 * f_fund) if f_fund >= f_edge else f_edge
        box = HL._pad_box(bm0, HL.window_pads(bd, s, o, [f_fund, f_edge], edge=f_edge))
        if box is None:
            rows.append(dict(row, state="not_computed", why="no pad of the cell in the copper model"))
            continue
        margin, z, grown, info = margin0, None, 0, None
        while True:
            win = (max(bw[0], box[0] - margin), max(bw[1], box[1] - margin),
                   min(bw[2], box[2] + margin), min(bw[3], box[3] + margin))
            pc, _ = coarsen_pitch(win, pitch, n_cu, max_cells)
            wk = (s.name, tuple(round(x, 6) for x in win), pc)
            z, info, _ = HL._solve_window(path, b, bd, s, o, win, pc, nsub, fills, [f_fund, f_edge], skin, lambda *a: None,
                                          edge=f_edge, warm=None if warm is None else warm.get(wk, {}))
            if warm is not None and info and info.get("states"):
                warm[wk] = info.pop("states")
            # a window that leaves the loop open, or reads a non-physical share (the return it cut off carried
            # part of the pattern: esp32's U6 read R = -61 mOhm in a 29 x 20 mm window), grows like the evaluator's
            if (z is not None and _physical(*_LR(info, f_fund, f_edge))) or win == tuple(bw) or grown >= HL.MAX_GROW:
                break
            margin, grown = margin * 2, grown + 1
        if z is None:
            why = (info or {}).get("why")
            rows.append(dict(row, state="not_computed" if why else "open",
                             why=why or f"the loop does not close in its window grown {grown} times"))
            continue
        # the evaluator's L_loop and R_loop (haslam.excite.hotloop): stored energy at the caps' edge model, dissipation
        L, R = _LR(info, f_fund, f_edge)
        Pc = P[s.name]
        bad = unphysical(L, R, Pc["V"].typ if "V" in Pc else 0.0, Pc["I"].typ if "I" in Pc else 0.0, f_edge)
        if bad:
            rows.append(dict(row, state="invalid", why=bad, L_raw_nH=round(L * 1e9, 4),
                             R_raw_mohm=round(R * 1e3, 4), window=[round(x, 3) for x in win], pitch=pc))
            continue
        rows.append(dict(row, state="ok", L_nH=round(L * 1e9, 4), R_mohm=round(R * 1e3, 4),
                         window=[round(x, 3) for x in win], pitch=pc, grown=grown, seconds=round(time.time() - t1, 1),
                         engine="raster"))
        log(f"quote {s.name}: L {L * 1e9:.3f} nH, R {R * 1e3:.3f} mOhm at {pc:g} mm ({time.time() - t1:.1f}s)")
    return rows


def _quote_strips(path, intent, drc, log, only, pitch, fills=None):
    """quote_cells with the strips engine (haslam.em.strips.from_board per cell and window)."""
    from haslam.em import strips as ST
    from haslam.route.critical_recheck import fills_of
    from .evaluate import drc_open_cells, load_drc
    t0 = time.time()
    ctx = ST.prepare(path, intent, fills=fills_of(path) if fills is None else fills)
    cells = [s for s in ctx.srcs if s.kind == "cell" and (only is None or s.meta.get("cell") in set(only))]
    if not cells:
        return []
    drc_rep, _ = load_drc(path, drc)
    open_cells = drc_open_cells(drc_rep, ctx.brief, ctx.srcs) if drc_rep else {}
    log(f"quote (strips): setup {time.time() - t0:.1f}s, {len(cells)} cells")
    bw = tuple(ctx.bw)
    rows = []
    for s in cells:
        t1 = time.time()
        row = dict(source=s.name, cell=s.meta.get("cell"), engine="strips")
        if s.name in open_cells:
            rows.append(dict(row, state="open", why=open_cells[s.name]))
            continue
        win, box = ST.cell_window(ctx, s)
        if win is None:
            rows.append(dict(row, state="not_computed", why="no overshoot observer or no pad of the cell on the copper"))
            continue
        margin, grown, work, q = ctx.margin0, 0, 0.0, None
        while True:
            win = (max(bw[0], box[0] - margin), max(bw[1], box[1] - margin),
                   min(bw[2], box[2] + margin), min(bw[3], box[3] + margin))
            q = ST.from_board(path, s.name, window=win, pitch=pitch, ctx=ctx)
            work += q.work_s
            if (q.state == "ok" and _physical(q.L_loop, q.R_loop)) or win == bw or grown >= HL.MAX_GROW:
                break
            margin, grown = margin * 2, grown + 1
        info = dict(window=[round(x, 3) for x in win], pitch=q.pitch, grown=grown, unknowns=q.unknowns,
                    work_s=round(work, 3))
        if q.state != "ok":
            rows.append(dict(row, state="open", why=f"{q.why} (window grown {grown} times)", **info,
                             seconds=round(time.time() - t1, 1)))
            continue
        L, R = q.L_loop, q.R_loop
        Pc = ctx.P[s.name]
        bad = unphysical(L, R, Pc["V"].typ if "V" in Pc else 0.0, Pc["I"].typ if "I" in Pc else 0.0, ST.cell_bands(ctx, s)[1])
        if bad:
            rows.append(dict(row, state="invalid", why=bad, L_raw_nH=round(L * 1e9, 4), R_raw_mohm=round(R * 1e3, 4),
                             **info))
            continue
        rows.append(dict(row, state="ok", L_nH=round(L * 1e9, 4), R_mohm=round(R * 1e3, 4), **info,
                         seconds=round(time.time() - t1, 1)))
        log(f"quote {s.name} (strips): L {L * 1e9:.3f} nH, R {R * 1e3:.3f} mOhm at {q.pitch:g} mm, {q.unknowns} "
            f"unknowns ({time.time() - t1:.1f}s, {work:.2f} s charged)")
    return rows


def unphysical(L, R, V, I, f_edge):
    """Why a quote's window values are no working loop's, or None: L_loop not positive (the window misses where the
    loop closes), or its resistance at f_sw or reactance at the edge band above the cell's load V / I (it closes
    through a part: the evaluator's open-cell bound, haslam.excite.evaluate.OPEN_R_FRAC)."""
    from .evaluate import OPEN_R_FRAC
    V = abs(V)          # the load's V / I is a magnitude: a -12 V cell's loop is judged as a +12 V one's (signed, never)
    if L <= 0:
        return f"L_loop {L * 1e9:.3g} nH is not positive: the window misses where the loop closes"
    if L < L_MIN_H or R < R_MIN_OHM:
        return (f"L_loop {L * 1e9:.3g} nH, R {R * 1e3:.3g} mOhm: the copper carries no loop current (the loop is "
                f"open in the window or closes outside its copper)")
    if V > 0 and I > 0 and (R > OPEN_R_FRAC * V / I or L * 2 * math.pi * f_edge > V / I):
        return f"R {R:.3g} ohm or X {L * 2 * math.pi * f_edge:.3g} ohm above the load's V / I = {V / I:.3g} ohm"
    return None


def compare(a, b, tol=0.1):
    """Which of two quotes (rows of one placement) is better, per cell: -1 (a), 1 (b) or 0 (within `tol` on both
    L and R, or not comparable). A cell open in one only is decided for the other. Returns ({source: verdict}, sum)."""
    rb = {r["source"]: r for r in b}
    out = {}
    for x in a:
        y = rb.get(x["source"])
        if y is None or {"not_computed", "invalid"} & {x["state"], y["state"]}:
            continue
        if x["state"] == "open" or y["state"] == "open":
            out[x["source"]] = 0 if x["state"] == y["state"] else (1 if x["state"] == "open" else -1)
            continue
        v = 0.0
        for k in ("L_nH", "R_mohm"):
            p, q = max(x[k], 1e-6), max(y[k], 1e-6)
            r = math.log(q / p)
            if abs(r) > math.log(1 + tol):
                v += r
        out[x["source"]] = 0 if v == 0 else (-1 if v > 0 else 1)     # b larger: a is the better
    return out, sum(out.values())


OPEN_PENALTY = 5.0            # an open cell's score: e^5 ~ 150 x a closed one's L and R


def score(rows):
    """One number per board, lower better, for a portfolio's tie-break between layouts of one placement: the sum
    over its cells of ln L_nH + ln R_mohm, OPEN_PENALTY per open cell (cells not computed count 0); None when a
    cell's quote is not physical (state "invalid"). Two boards'
    difference is the sum of their cells' log ratios: 0.1 is about a 10 % change of one cell's L or R."""
    t = 0.0
    if any(r["state"] == "invalid" for r in rows):
        return None                      # no ranking from a board one of whose cells could not be quoted
    for r in rows:
        if r["state"] == "open":
            t += 2 * OPEN_PENALTY
        elif r["state"] == "ok":
            t += math.log(max(r["L_nH"], 1e-3)) + math.log(max(r["R_mohm"], 1e-3))
    return round(t, 4)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.excite.cellquote", description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--intent", help="operating facts JSON (its pin facts and the cells' f_sw)")
    ap.add_argument("--pitch", type=float, default=PITCH)
    ap.add_argument("--no-skin", action="store_true")
    ap.add_argument("--engine", choices=ENGINES, help="raster (the window solve) or strips (haslam.em.strips); default "
                                                     "HASLAM_CELL_QUOTE, else raster")
    ap.add_argument("--drc", help="KiCad DRC report of this board (a loop member unconnected: the cell is open; "
                                  "default: drc.json beside the board, if any)")
    ap.add_argument("-o", "--out")
    ap.add_argument("--score-out", help="also write {score, rows} here (score(): a portfolio's tie-break)")
    a = ap.parse_args(argv)
    intent = json.load(open(a.intent)) if a.intent else None
    rows = quote_cells(a.board, intent, pitch=a.pitch, skin=not a.no_skin, drc=a.drc or None,
                       log=lambda *x: print(*x, file=sys.stderr), engine=a.engine)
    txt = json.dumps(rows, indent=1)
    if a.out:
        open(a.out, "w").write(txt)
    if a.score_out:
        open(a.score_out, "w").write(json.dumps(dict(score=score(rows), rows=rows)))
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
