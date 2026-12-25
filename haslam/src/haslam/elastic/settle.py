# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The staged flow's legality check and legaliser on an elastic design.

    found = findings(design)                          # haslam.place.exact.ExactModel at the bodies' poses
    rep = settle(design, seconds, report=drc_json)    # moves bodies until it finds nothing; poses written back

The relaxation lowers an energy; a body wedged between others can end overlapping, and `relax.legal` only says so.
The placer already owns the discrete repair (exact.repair: every part a finding names goes to the nearest clean spot,
evicting smaller ones; legalize: CP-SAT windows) and a check that follows KiCad's rules more closely than the
relaxation's outlines (courtyards as KiCad deflates them, mask bridges, rule areas, custom rules, the project's
severities). Here the bodies' poses become a placement problem of the source board: a body of one part may move, with
its present angle and that angle's quarter turns; a fixed body and every member of a module stay where they are.

`report` (KiCad's DRC of the board written from these poses) adds what KiCad saw and the model did not, as
constraints that stay on the design for later calls (exact.kicad_feedback)."""
from __future__ import annotations

import dataclasses

from haslam.board import transform
from haslam.board.kicad_file import load as load_board
from haslam.place import exact
from haslam.place.legalize import legalize
from haslam.place.problem import Problem, geom_to_lib
from haslam.place.state import State


class _State(State):
    """A part keeps its own pose, off the placer's grid, until something moves it."""

    def __init__(self, P, X=None, Y=None, K=None, home=None):
        super().__init__(P, X, Y, K)
        if home is None:
            for i in P.mov:
                p = P.parts[i]
                self.X[i], self.Y[i] = P.grid_of(p.x0, p.y0)       # K = 0: the pose's own angle comes first
            home = (self.X.copy(), self.Y.copy())
        self.home = home

    def copy(self):
        return _State(self.P, self.X, self.Y, self.K, self.home)

    def moved(self, i):
        return bool(self.K[i] or self.X[i] != self.home[0][i] or self.Y[i] != self.home[1][i])

    def xy(self, i):
        p = self.P.parts[i]
        return super().xy(i) if p.movable and self.moved(i) else (p.x0, p.y0)


def _movable(design):
    """{footprint uuid: body} of the bodies the placer may move."""
    return {design.uuids[b.refs[0]]: b for b in design.bodies
            if not b.fixed and len(b.refs) == 1 and b.refs[0] in design.uuids}


def _board(design, movable):
    """The source board at the bodies' poses, everything outside `movable` locked; owned rule areas moved along."""
    board = getattr(design, "source_board", None)
    if board is None:
        board = design.source_board = load_board(design.source, rules=True)
    pose = {design.uuids[r]: b.part_pose(r) for b in design.bodies for r in b.refs if r in design.uuids}
    fps, was = [], {}
    for fp in board.footprints:
        was[fp.uuid] = fp
        x, y, rot, side = pose.get(fp.uuid, (fp.x, fp.y, fp.rot, fp.side))
        fps.append(dataclasses.replace(fp, x=x, y=y, rot=rot, side=side, locked=fp.uuid not in movable))
    kos = [k if k.footprint not in pose or k.footprint not in was else dataclasses.replace(
        k, outline=transform.place_geom(geom_to_lib(k.outline, *_pose(was[k.footprint])), *pose[k.footprint]))
        for k in board.keepouts]
    return dataclasses.replace(board, footprints=fps, keepouts=kos)


def _pose(fp):
    return fp.x, fp.y, fp.rot, fp.side


def _problem(design):
    movable = _movable(design)
    turns = {}
    for u, b in movable.items():
        t = [(b.theta + q) % 360.0 for q in (0.0, 90.0, 180.0, 270.0)]
        if b.angles:                                  # an intent's or a grid's angles: only those
            t = t[:1] + [a for a in t[1:] if any(abs((a - x + 180.0) % 360.0 - 180.0) < 1e-6 for x in b.angles)]
        turns[u] = t
    P = Problem.build(_board(design, movable), part_rotations=turns)
    P.set_margin(0.0)
    kept = getattr(design, "drc_feedback", None)
    if kept:
        P.feedback = kept
    return P, _State(P), movable


def findings(design):
    """What the placer's exact check finds wrong with the movable bodies at their poses: [{type, parts, refs, ...}]."""
    P, st, _ = _problem(design)
    return exact.ExactModel(P, st).check(max_items=100000)


def settle(design, seconds, report=None, seed=0, log=None):
    """Move bodies until the exact check finds nothing (module docstring); poses change only when it finds less than
    before. `seconds`: haslam.budget's clock. Returns {before, after, moved: [refs], kicad?, stuck: [refs]}."""
    P, st, movable = _problem(design)
    rep = {}
    if report is not None:
        rep["kicad"] = exact.kicad_feedback(P, st, report)
        design.drc_feedback = P.feedback
    start = st.copy()
    r = exact.repair(P, st, time_s=seconds, log=log)
    rep.update(before=r["start"], after=r["end"], stuck=r["stuck"])
    if r["end"]:
        # one part at a time did not do it: windows of parts re-placed together, then the exact repair again
        other = start.copy()
        legalize(P, other, time_s=seconds, seed=seed, log=log)
        r2 = exact.repair(P, other, time_s=seconds, log=log)
        if r2["end"] < r["end"]:
            st = other
            rep.update(after=r2["end"], stuck=r2["stuck"], windows=True)
    rep["moved"] = []
    if rep["after"] < rep["before"]:
        for i in P.mov:
            if st.moved(i):
                b = movable[P.parts[i].uuid]
                b.x, b.y, b.theta, _side = st.pose(i)
                rep["moved"].append(P.parts[i].ref)
    else:
        rep["after"] = rep["before"]
    if log:
        log(f"settle: {rep['before']} -> {rep['after']} findings, moved {len(rep['moved'])}"
            + (f", stuck {rep['stuck'][:8]}" if rep["after"] else ""))
    return rep
