# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Footprints that are only a drawing (a logo, a label, a fab note, the outline of a lid): they take the room the
circuit leaves.

A footprint with no pad, no courtyard, no copper or mask graphic, no hole and no rule area of its own can break no
copper, courtyard or hole rule and joins no net. Its body used to be occupancy like a part's: a back-side logo filled
30 % of one board and 54 % of another, and a fab drawing larger than its board overlapped every part, so the legal
floorplan of the circuit was torn up around it. `aside` takes such drawings out of the problem's movable parts before
anything is sized or placed; `restore` puts each on the free room that is left, largest first, once the circuit stands.
A drawing no free room holds goes where it covers least, and is reported."""
from __future__ import annotations

import numpy as np

from .problem import POINT, rot_rect, to_grid


def is_drawing(p):
    """Movable part p only draws: nothing of it but its body or silkscreen could meet another part."""
    return (p.movable and not p.fp.pads and not p.has_courtyard and not p.fp.edge_cuts
            and all(tuple(r) == POINT for r in p._lib["own_pads_pieces"]) and not any(r.opp for r in p.rots))


def aside(P, keep=()):
    """Take the drawings out of P.mov (`keep`: uuids an intent places itself). Returns their part indices; nothing
    when the board has no other movable part."""
    draw = [i for i in P.mov if is_drawing(P.parts[i]) and P.parts[i].uuid not in keep and i not in P.kin]
    if len(draw) == len(P.mov):
        draw = []
    P.aside = set(draw)
    P.mov = [i for i in P.mov if i not in P.aside]
    return draw


def _least_covered(P, S, pad, i):
    """(cells covered, X, Y, k) of the pose inside the outline where drawing i covers the least of what is placed,
    nearest to the middle of the board among equals; None when it fits the outline nowhere."""
    from .legalize import _part_origins
    p = P.parts[i]
    side = 0 if p.s > 0 else 1
    nx, ny = P.ncx, P.ncy
    best = None
    for k, r in enumerate(p.rots):
        ok = _part_origins(P, i, k, 0, nx - 1, 0, ny - 1)
        if not ok.any():
            continue
        a, b, c, d = r.g_own
        T = S[side]
        cov = (T[b + pad:b + pad + nx, d + pad:d + pad + ny] - T[a + pad:a + pad + nx, d + pad:d + pad + ny]
               - T[b + pad:b + pad + nx, c + pad:c + pad + ny] + T[a + pad:a + pad + nx, c + pad:c + pad + ny])
        dist = np.abs(np.arange(nx)[:, None] + (a + b) / 2 - nx / 2) + np.abs(np.arange(ny)[None, :] + (c + d) / 2 - ny / 2)
        key = np.where(ok, cov * float(2 * (nx + ny)) + dist, np.inf)
        X, Y = np.unravel_index(int(np.argmin(key)), key.shape)
        if best is None or key[X, Y] < best[0]:
            best = (key[X, Y], int(cov[X, Y]), int(X), int(Y), k)
    return None if best is None else best[1:]


def restore(P, st, log=None):
    """Place the drawings `aside` took out and make them parts of the problem again. Returns
    {placed: [ref], covered: {ref: mm^2 of it over other parts, None: larger than the board}}."""
    from .exact import _tables
    rep = dict(placed=[], covered={})
    circuit = list(P.mov)
    for i in sorted(P.aside, key=lambda i: (-P.parts[i].area, i)):
        p = P.parts[i]
        P.mov = sorted(circuit + [i])
        S, pad = _tables(P, st, {i})
        spot = _least_covered(P, S, pad, i)
        if spot is None:
            a, b, c, d = p.rots[0].g_own
            spot = (None, (P.ncx - a - b) // 2, (P.ncy - c - d) // 2, 0)
        cov, st.X[i], st.Y[i], st.K[i] = spot
        if cov == 0:
            rep["placed"].append(p.ref)
        else:
            rep["covered"][p.ref] = None if cov is None else round(cov * P.g * P.g, 2)
            _no_room(P, p)
        circuit = P.mov
    P.mov = circuit
    P.aside = set()
    if log and (rep["placed"] or rep["covered"]):
        log(f"drawings: {len(rep['placed'])} in free room, {len(rep['covered'])} over or under parts "
            f"{sorted(rep['covered'])[:8]}")
    return rep


def _no_room(P, p):
    """Drawing p stops being an obstacle (its body keeps nothing off the board)."""
    p.drawing_covered = True
    for r in p.rots:
        r.own, r.own_rects = rot_rect(POINT, r.rot, p.s), (rot_rect(POINT, r.rot, p.s),)
        r.g_own = r.g_own_exact = to_grid(r.own, P.g)
        r.g_own_rects = r.g_own_rects_exact = (r.g_own,)
        r.board, r.boards = r.own, ()
        r.g_board = r.g_board_exact = r.g_own
        r.g_boards = r.g_boards_exact = ()


def hazards(P, rep):
    """One info hazard for the drawings that share their place with parts."""
    if not rep.get("covered"):
        return []
    refs = sorted(rep["covered"])
    return [dict(code="drawing_covered", severity="info", category="assembly",
                 message=(f"{', '.join(refs[:8])}: no pads, no courtyard, so placed as a drawing, and no free room was left "
                          "for it: it shares its place with other parts."),
                 objects=refs, evidence=dict(overlap_mm2=rep["covered"]),
                 fix="None needed for a logo, a label or a fab note. If it is a body on the board, give its footprint a "
                     "courtyard and place again.")]
