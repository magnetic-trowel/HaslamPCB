# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The parts of a board that nobody identified, one row for all parts of one text, and what each of their values does to the heat band.

A part known by value and body alone enters the evaluation as an estimate over comparable records (haslam.excite.generics). Which series it
is, is one unknown for every part with the same value and footprint: `rows` groups them (`same_part`). haslam.intent.unknowns ranks the rows
by what they change and words the question for the commanding LLM.

Passive parts enter the circuit at their typical value, and the heat band sees an inductor's winding at that value only. `heat_moves` gives
the loss and the junction temperatures at both ends of a value without evaluating the board again: the heat network is linear, so a change of
a part's loss moves every junction by the network's response to it. That response takes two solves a heated part, on factors the band already
has: at the typical point and at the corner with the weakest cooling; between them the board's share goes as a power of the cooling
coefficient, and the junction's own resistance R_jp is each corner's."""
from __future__ import annotations

import math

import numpy as np

from haslam.circuit import capacitors, values as V
from haslam.parts import generic as G

from . import generics

MOVED_K, MOVED = 0.05, 1e-3          # below half the last digit printed (0.1 K; 3 figures of a loss) nothing has moved


def same_part(kind, value, footprint):
    """The name of the unknown: parts of one kind, value text and footprint are one purchase."""
    return f"{value} {footprint}".strip()


def _q(v, unit, own=None):
    typ, lo, hi = v
    return dict(typ=typ if own is None else own, lo=lo, hi=hi, unit=unit)


def can_of_either_kind(text, lib_id):
    """Whether only the footprint tells that a capacitor is an electrolytic can: it may as well hold a polymer one (generics.POLYMER_SHARE)."""
    is_a = capacitors.of(text, lib_id)
    return is_a.tech == "aluminium electrolytic" and is_a.level in ("footprint", "hint")


def settled_by(ref, text):
    """The facts that put a part's own values in place of the estimate over all parts its text can mean (generics.facts), the best first: its part
    number, a MOSFET's semiconductor where its text and voltage leave that open, and its rated current where its text states none, because the package
    alone tells little of a small one; the part number alone where only that would give an estimate (generics.lacks_ratings); [] where nothing is estimated."""
    from .beliefs import recorded
    if recorded(text):
        return []
    if not generics.facts(text):
        return [f"facts.parts.{ref}.mpn"] if generics.lacks_ratings(text) else []
    kind, same, known, _ = generics._asked(text, G.library.ROOT)
    return [f"facts.parts.{ref}.mpn"] + [f"facts.parts.{ref}.technology"] * G.worth_asking(kind, known, same) + [f"facts.parts.{ref}.rated_A"] * (not generics.amps(text))


def _capacitor(bd, e, fp, text):
    """(quantities of one capacitor, what generic_joint.draws is asked) from its circuit element."""
    from . import models as M
    p, C, pkg = e.par, e.par["C_nominal"], V.package(fp.lib_id)
    row = generics.record("capacitor", text, "capacitance_uF", C * 1e6, "uF")[0]
    r, own = p["ranges"], dict(ESR=p["ESR"], ESL=p["ESL"], k=p["C"] / C)
    q = {n: _q((own[n], *r[n]), u) for n, u in (("ESR", "ohm"), ("ESL", "H"), ("k", "")) if n in r and r[n][0] < r[n][1]}
    volts = V.rated_voltage(text)
    if row:                                 # what its record leaves out, of parts like the record's
        ask = dict(kind="capacitor", same=row["same"], record=row["mpn"], quantities=dict(ESR=("esr_100kHz_mohm", 1e-3)) if p["polarized"] else
                   dict(ESR=("esr_mohm", 1e-3), ESL=("esl_nH", 1e-9)), facts={k: row.get(k) for k in ("capacitance_uF", "area_mm2", "height_mm", "rated_V", "general")})
        if "k" in q:
            ask["facts"]["bias_V"], ask["quantities"]["k"] = M._bias(bd, e.a, e.b), ("loss_ratio", None)
        return q, dict(ask, quantities={n: v for n, v in ask["quantities"].items() if n in q})          # (what it states is no matter of a draw)
    if p["polarized"]:
        tech, shares, each = capacitors.of(text, fp.lib_id).tech, (), {}
        if can_of_either_kind(text, fp.lib_id):
            tech, shares = ("aluminium electrolytic", "aluminium polymer"), ((1 - generics.POLYMER_SHARE, ""), (generics.POLYMER_SHARE, ""))
            for t in tech:                     # what the circuit takes once the facts say which (parts.<ref>.technology)
                word = t.rpartition(" ")[2]
                m = M.polar_model(pkg, t, f"{text} {word}", C)
                each[word] = m["ranges"].get("ESR", (m["ESR"], m["ESR"]))
            lo, hi = (f([own["ESR"], *(x for v in each.values() for x in v)]) for f in (min, max))
            q["ESR"] = _q((own["ESR"], min(lo, r.get("ESR", (lo,))[0]), max(hi, r.get("ESR", (hi,))[-1])), "ohm")
        d, h = generics.can(pkg.text) or (None, None)
        ask = dict(kind="capacitor", same=tech, shares=shares, technology=each, quantities=dict(ESR=("esr_100kHz_mohm", 1e-3)),
                   facts=dict(capacitance_uF=C * 1e6, area_mm2=d and d * d, height_mm=h, rated_V=volts, general=G.population(text)))
    else:
        code, lw = G.DIELECTRIC.search(text.upper()), M.CHIP_LW.get(pkg.size or "")
        two = code[1][0] == "X" if code else C >= M.CLASS2_FROM_C * (1 - 1e-6)
        a, b = generics.OPEN_UF             # between these an unmarked chip is made in either class
        open_ = not code and a * (1 - 1e-6) < C * 1e6 < b * (1 + 1e-6)
        ask = dict(kind="capacitor", same=("class 2", "class 1") if open_ else "class 2" if two else "class 1", facts=dict(capacitance_uF=C * 1e6, area_mm2=lw and lw[0] * lw[1], rated_V=volts),
                   quantities=dict(ESR=("esr_mohm", 1e-3), ESL=("esl_nH", 1e-9)))
        if "k" in q:
            ask["facts"]["bias_V"] = M._bias(bd, e.a, e.b)
            ask["quantities"]["k"] = ("loss_ratio", None)               # k = 1 / (1 + ratio)
    return q, ask


def rows(bd, board):
    """[{text, kind, refs, quantities {name: {typ, lo, hi, unit}}, of {ref: quantities}, ask, isat (typ, lo, hi) or None}] of the passive parts
    whose values in the circuit `bd` (haslam.excite.models.build) are estimates, in the order of the board. ask["record"]: the part has a record,
    which leaves these quantities out."""
    from . import models as M
    fps = {f.ref: f for f in board.footprints}
    out = {}

    def add(kind, ref, q, ask, isat=None):
        fp = fps[ref]
        name = " ".join(filter(None, (same_part(kind, fp.value, fp.lib_id), ask.get("record"))))
        r = out.setdefault((kind, name), dict(text=name, value=fp.value, footprint=fp.lib_id.rpartition(":")[2], kind=kind, refs=[], quantities=q, of={},
                                              ask=ask, isat=isat))
        r["refs"].append(ref)
        r["of"][ref] = q
    valueless = {*bd.unstated, *bd.L_unstated}          # their value itself is asked for (haslam.excite.models.inductance_questions): one question a part
    for ref, d in bd.inductors.items():
        if d["source"] != "prior" or not d["lo"] < d["hi"] or ref not in fps or ref in valueless or G.path_of("inductor", V.part_text(fps[ref].value, fps[ref].lib_id, fps[ref].fields)):
            continue
        fp = fps[ref]
        text = V.part_text(fp.value, fp.lib_id, fp.fields)
        ask = dict(kind="inductor", same=G.core_of(text), quantities=dict(DCR=("dcr_mohm", 1e-3), Isat=("isat_A", 1.0)),
                   facts=dict(inductance_uH=d["L"] * 1e6, side_mm=((getattr(bd, "_sides", None) or {}).get(ref) or (None,))[0],
                              height_mm=generics.height(fp.lib_id), rated_A=generics.amps(text)))
        if ask["same"] is None:
            ask["facts"]["coil_odds"] = G.coil_odds(text)
        if G.worth_asking("inductor", ask["facts"], ask["same"]):                  # the core is open: what the circuit takes once the facts say it
            at = {k: M.inductor_dcr(d["L"], f"{text} {k}", ask["facts"]["side_mm"], "", ask["facts"]["height_mm"]) for k in G.KINDS["inductor"]}
            ask["technology"] = {k: (v["lo"], v["hi"]) for k, v in at.items()}
        add("inductor", ref, dict(DCR=_q((d["DCR"], d["lo"], d["hi"]), "ohm")), ask, d.get("Isat"))
    for e in bd.circuit.elems:
        if e.kind == "C" and (e.par.get("ranges") or e.par.get("polarized")) and e.name in fps and e.name not in valueless:
            fp = fps[e.name]
            q, ask = _capacitor(bd, e, fp, V.part_text(fp.value, fp.lib_id, fp.fields))
            if q:
                add("capacitor", e.name, q, ask)
    return list(out.values())


def _pinned(keep, bd, dcp, row, name, value):
    """[({part: W at the reference temperature}, {part: [(W, 1/K, reference C)]}) per corner] with a quantity of the row's parts at `value`."""
    from . import heat as H
    from . import models as M
    typ = row["quantities"][name]["typ"]
    was = {r: bd.inductors[r] for r in row["refs"]}
    out = []
    try:
        for c, (lc, ts) in enumerate(zip(keep["lc"], keep["ts"])):
            args = bd, dcp, keep["cvs"][c], keep["hc"][c], keep["injs"][c]
            before, after = {}, {}
            H.part_heat(*args, losses=before)
            for r, d in was.items():
                M.set_inductor_dcr(bd, r, dict(d, DCR=value))
            H.part_heat(*args, losses=after)               # (a stated efficiency leaves the controller the rest)
            for r, d in was.items():
                M.set_inductor_dcr(bd, r, d)
            lc = {r: w + after.get(r, 0.0) - before.get(r, 0.0) for r, w in lc.items()}
            ts = dict(ts)
            for r in row["refs"]:
                if r in lc:
                    lc[r] *= value / typ
                    ts[r] = [(w * value / typ, a, t) for w, a, t in ts.get(r, [])]
            out.append((lc, ts))
    finally:
        for r, d in was.items():
            M.set_inductor_dcr(bd, r, d)
    return out


def heat_moves(keep, bd, dcp, row, name="DCR"):
    """[{id, part, lo [change per corner], hi}] of loss.part, temp.junction and temp.rise with the row's quantity at its low and at its high end.
    keep: what haslam.excite.heat.evaluate kept of its band."""
    refs, k = keep["jrefs"], {r: i for i, r in enumerate(keep["jrefs"])}
    ends = {e: _pinned(keep, bd, dcp, row, name, row["quantities"][name][e]) for e in ("lo", "hi")}
    hot = sorted({r for lcs in ends.values() for (lc, _), old in zip(lcs, keep["lc"]) for r, w in lc.items() if r in k and w != old.get(r, 0.0)})
    if not hot:
        return []
    ncp, col = len(keep["hc"]), [k[r] for r in hot]
    h = [v[("heat", "h_W_m2K")] for v in keep["hc"]]
    own = np.array([[v.get((f"heat:{r}", "R_jp"), 0.0) for r in hot] for v in keep["hc"]])          # (corner, hot part)
    unit = np.eye(len(refs))[:, col]
    board = {}
    for c, th in keep["th"].items():
        board[c] = th.solve_j(np.zeros((*th.shape, len(hot))), unit)[1].copy()                       # (junction, hot part) K/W
        board[c][col, range(len(hot))] -= own[c]
    a, z = 0, max(board, key=lambda c: -h[c])
    slope = np.log(np.maximum(board[z], 1e-12) / np.maximum(board[a], 1e-12)) / math.log(h[z] / h[a]) if h[z] != h[a] else 0.0
    move = {e: np.zeros((ncp, len(refs))) for e in ends}
    watt = {e: np.zeros((ncp, len(hot))) for e in ends}
    for e, lcs in ends.items():
        for c, (lc, ts) in enumerate(lcs):
            theta = board[a] * (h[c] / h[a]) ** slope
            theta[col, range(len(hot))] += own[c]
            T0 = np.array([keep["Tj"][r][c] for r in refs])
            at = lambda lc, ts, T: np.array([lc.get(r, 0.0) + sum(w * al * (T[k[r]] - t) for w, al, t in ts.get(r, [])) for r in hot])  # noqa: E731
            P0, d = at(keep["lc"][c], keep["ts"][c], T0), np.zeros(len(refs))
            for _ in range(50):                             # the loss follows the temperature it makes
                new = theta @ (at(lc, ts, T0 + d) - P0)
                if np.abs(new - d).max() < 1e-6:
                    break
                d = new
            move[e][c], watt[e][c] = new, at(lc, ts, T0 + new) - P0
    out = []
    for i, r in enumerate(hot):
        ref = np.array([keep["loss"][r][c] for c in range(ncp)])
        if any((np.abs(watt[e][:, i]) > MOVED * np.maximum(ref, 1e-12)).any() for e in watt):
            out.append(dict(id="loss.part", part=r, **{e: [float(x) for x in watt[e][:, i]] for e in watt}))
    for i, r in enumerate(refs):
        if max(np.abs(move[e][:, i]).max() for e in move) > MOVED_K:
            out += [dict(id=n, part=r, **{e: [float(x) for x in move[e][:, i]] for e in move}) for n in ("temp.junction", "temp.rise")]
    return out
