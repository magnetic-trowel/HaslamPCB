# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Placement probes for rail delivery, shared returns and winding ripple.

For balanced point currents use -sum(i<j) I_i I_j |x_i-x_j|. On a straight
uniform track this equals the integral of squared branch current over length:
each cut separates two groups carrying equal and opposite current. In two
dimensions it averages the same integral over projections, scaled so a
two-terminal path has its true Euclidean length. Keep the signed cross terms.
This is a proposal metric in A² mm, never a watt estimate or a clearance test.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import dist, fsum, isfinite

import numpy as np

from haslam.board.transform import pad_xy, rotate, to_board
from haslam.excite import dc
from haslam.excite import ripple as RP


def _pairs(row):
    """Polynomial coefficients on contact distances. Require an actual closed path."""
    scale = sum(map(abs, row.values()))
    if not scale or abs(fsum(row.values())) > dc.EPS * scale:
        raise ValueError("unbalanced or absent terminal current")
    return [(a, b, -i*j) for (a, i), (b, j) in combinations(sorted(row.items()), 2) if i and j]


def ripple_drive(board, cell, facts=None):
    """Unit Norton fundamental phasors as in excite.evaluate, once per menu.

    A unit triangular-current excitation across the winding is distinct
    from the switched input-current pulse. Its return depends on the
    network, not the shortest path or the longest on/off loop.
    """
    from copy import deepcopy
    from haslam.board import pinfacts
    from haslam.circuit import brief as B
    from haslam.circuit.roles import cells_inverting
    board = deepcopy(board)
    if (facts or {}).get("schema") == "haslam.intent/1":
        facts = facts.get("facts") or {}
    pinfacts.apply(board, (facts or {}).get("pins"))
    brief = B.build(board, facts=facts or None, inverting=cells_inverting(True))
    bd, _, cv = dc._nominal_plan(board, facts, brief)
    matches = [s for s in bd.circuit.sources if s.kind == "cell" and s.meta.get("cell") == cell["cell"]]
    if len(matches) != 1:
        raise ValueError("no unique cell excitation")
    src, = matches
    elem, ref = RP.inductor_elem(bd, brief, src)
    if elem is None or [ref] != list(cell["roles"]["inductor"]):
        raise ValueError("unresolved winding")
    freq = cv[src.name].get("f_sw")
    if not freq or not isfinite(freq) or freq <= 0:
        raise ValueError("missing switching frequency")
    probe = bd.circuit.src("ripple:" + cell["cell"], bd.net_of[elem.pa], bd.net_of[elem.pb],
                           pa=elem.pa, pb=elem.pb, kind="ripple")
    bd.circuit.sources.remove(probe)
    return freq, bd.circuit.solve(freq, [probe])[probe.name]["J"]


def _local_ripple(drive, moving, ambiguous, xy, names, evidence):
    """Restrict to the rigid module only when external current is negligible.

    Use the same leak allowance as the field evaluator, accounting for
    every omitted phasor by magnitude. Project each retained net onto
    exact balance in proportion to pin magnitude (no new contacts).
    """
    freq, currents = drive
    if not isfinite(freq) or freq <= 0:
        raise ValueError("invalid switching frequency")
    evidence["ripple_Hz"] = float(freq)
    omitted = 0.
    rows = {}
    for t, i in currents.items():
        if not i:
            continue
        if not isfinite(abs(i)) or t in ambiguous or t not in names:
            raise ValueError("unmapped or ambiguous ripple terminal")
        if t not in moving:
            omitted += abs(i)
        else:
            rows.setdefault(names[t], {})[t] = complex(i)
    residual = sum(abs(sum(row.values())) for row in rows.values())
    evidence.update(ripple_external_per_A=float(omitted), ripple_residual_per_A=float(residual))
    if max(omitted, residual) > RP.LEAK:
        raise ValueError("ripple extends beyond stage or is unbalanced")
    scores = {}
    for net, row in rows.items():
        err, scale = sum(row.values()), sum(map(abs, row.values()))
        balanced = {t: j - err*abs(j)/scale for t, j in row.items()}
        scores[net] = max(0., fsum(-(i*j.conjugate()).real * dist(xy[a], xy[b])
                                   for (a, i), (b, j) in combinations(balanced.items(), 2)))
    total = fsum(scores.values())
    if not total:
        raise ValueError("no closed winding probe")
    evidence["ripple_by_net_mm"] = scores
    return total


@dataclass
class Screen:
    """Pose uses absolute anchor x, y and rotation as in integrate.StagePose."""
    anchor: tuple
    terms: dict
    evidence: dict
    ripple: float | None
    dc_pattern: tuple
    ripple_pattern: tuple

    def _nets(self, points, angle):
        for net, (constant, pairs) in self.terms.items():
            score = np.full(len(points), constant, dtype=float)
            for (x, y), (u, v), coefficient in pairs:
                dx, dy = rotate(x, y, angle - self.anchor[2])
                score += coefficient * np.hypot(points[:, 0] + dx - u, points[:, 1] + dy - v)
            yield net, np.maximum(0., score)

    def costs(self, points, angle):
        """Vectorized DC proposal cost, or None if no complete external path."""
        if not self.terms:
            return None
        return sum(values for _, values in self._nets(np.asarray(points), angle))

    def at(self, pose=None):
        """Comparable probes and explicit assumptions, including missing coverage."""
        x, y, angle = self.anchor if pose is None else pose
        nets = {n: float(v[0]) for n, v in self._nets(np.array([[x, y]]), angle)}
        axes = {}
        if nets:
            axes["path_dc_A2mm"] = fsum(nets.values())
        if self.ripple:
            axes["ripple_mm"] = self.ripple
        return dict(axes=axes, by_net_A2mm=nets, **self.evidence)


def prepare(board, cell, feeds=None, immutable=(), sp=None, *, external="fixed", facts=None, drive=None,
            plan_boundaries=()):
    """Build once per rigid module. A placed snapshot is for diagnostics only.

    With no feeds, compute a fresh per-net plan including its boundaries.
    Supplied feeds are signed per-pad currents and may include priors. Do
    not invent a connector or pin to close an incomplete current map.
    """
    if external not in ("fixed", "placed"):
        raise ValueError("expected fixed or placed external terminals")
    if cell.get("reason"):
        raise ValueError(cell["reason"])
    sources, boundaries = {}, set(plan_boundaries)
    evidence = dict(boundary=external, current_source="supplied, provenance unknown",
                    ripple_assumption="unit winding fundamental, nominal circuit including priors")
    if feeds is None:
        from copy import deepcopy
        try:
            feeds = dc.planned_injections(deepcopy(board), facts, per_net=True,
                                          sources=sources, boundaries=boundaries)
        except ValueError as e:
            evidence["dc_unavailable"] = str(e)
            feeds = {}
        evidence["current_source"] = {k: sorted(v) for k, v in sorted(sources.items())}
    if sp is None:
        ref, = cell["roles"]["controller"]
        anchor = next(f for f in board.footprints if f.ref == ref)
        base = (anchor.x, anchor.y, anchor.rot)
        members = {r for group in cell["roles"].values() for r in group}
        moves = {f.uuid: (f.x, f.y, f.rot, f.side) for f in board.footprints if f.ref in members}
    else:
        from haslam.module import plan
        if sp.board is not board or sp.why:
            raise ValueError("invalid stage pose binding")
        immutable = set(immutable) | sp.immovable
        base = sp.placed
        moves = plan(board, sp.module, sp.anchor)["moves"]
    xy, moving, fixed, ambiguous, names = {}, set(), set(), set(), {}
    for f in board.footprints:
        for p in f.pads:
            if not p.net or not p.number:
                continue
            t = f"{f.ref}.{p.number}"
            if f.uuid in moves:
                pos = to_board(p.lx, p.ly, *moves[f.uuid])
                moving.add(t)
            else:
                pos = pad_xy(f, p)
                if external == "placed" or f.locked or f.uuid in immutable:
                    fixed.add(t)
            if t in xy and (xy[t] != pos or names[t] != p.net):
                ambiguous.add(t)
            names[t], xy[t] = p.net, pos
    ripple = None
    try:
        if isinstance(drive, str):
            raise ValueError(drive)
        if drive is None:
            drive = ripple_drive(board, cell, facts)
        ripple = _local_ripple(drive, moving, ambiguous, xy, names, evidence)
    except (ValueError, np.linalg.LinAlgError) as e:
        evidence["ripple_unavailable"] = str(e)

    nets = cell["nets"]
    terms = {}
    stage_nets = set(nets.values()) | set(cell.get("links", {}).values())
    try:
        if boundaries & moving:
            raise ValueError("input current enters at stage instead of a host supply")
        if any(i and t not in xy for t, i in feeds.items()):
            raise ValueError("unmapped DC terminal")
        by_net = {}
        for t, i in feeds.items():
            if not i or names[t] not in stage_nets:
                continue
            if not isfinite(i) or t in ambiguous:
                raise ValueError("ambiguous DC contact")
            if t not in moving and t not in fixed:
                raise ValueError("external current contact can move")
            by_net.setdefault(names[t], {})[t] = float(i)
        for role in ("vin", "vout", "gnd", "output_return"):
            if role not in nets:
                continue
            row = by_net.get(nets[role], {})
            if not (moving.intersection(row) and fixed.intersection(row)):
                raise ValueError("missing external " + role + " path")
        evidence["external_contacts"] = sorted(t for row in by_net.values() for t in row if t in fixed)
        for net, row in sorted(by_net.items()):
            constant, pairs = [], []
            for a, b, coefficient in _pairs(row):
                if (a in moving) == (b in moving):
                    constant.append(coefficient * dist(xy[a], xy[b]))
                else:
                    if b in moving:
                        a, b = b, a
                    pairs.append(((xy[a][0]-base[0], xy[a][1]-base[1]), xy[b], coefficient))
            terms[net] = fsum(constant), pairs
    except ValueError as e:
        terms.clear()
        evidence.setdefault("dc_unavailable", str(e))
    dc_pattern = (tuple(evidence["external_contacts"]),
                  tuple(sorted((t, i) for row in by_net.values() for t, i in row.items()))) if terms else ()
    ripple_pattern = (drive[0], tuple(sorted((t, complex(i)) for t, i in drive[1].items()
                                            if i and t in moving))) if ripple else ()
    return Screen(base, terms, evidence, ripple, dc_pattern, ripple_pattern)


class Context:
    """Board-local plan, shared with all variants. No geometry or facts persisted."""
    def __init__(self, board, feeds, facts=None):
        from copy import deepcopy
        self.board = board
        self.drives = {}
        self.facts = facts
        self.boundaries = set()
        sources = {}
        self.reason = None
        try:
            self.feeds = dc.planned_injections(deepcopy(board), facts, per_net=True,
                                               sources=sources, boundaries=self.boundaries)
        except ValueError as e:
            self.feeds = {}
            self.reason = str(e)
        self.sources = {k: sorted(v) for k, v in sorted(sources.items())}
        if feeds is not None and feeds != self.feeds:
            self.feeds = {}
            self.reason = "supplied feed currents differ from board operating plan"

    def screen(self, sp, cell):
        key = cell["cell"], tuple(cell["roles"]["inductor"])
        if key not in self.drives:
            try:
                self.drives[key] = ripple_drive(self.board, cell, self.facts)
            except (ValueError, np.linalg.LinAlgError) as e:
                self.drives[key] = str(e)
        score = prepare(self.board, cell, self.feeds, sp=sp, drive=self.drives[key],
                        plan_boundaries=self.boundaries)
        score.evidence["current_source"] = self.sources
        if self.reason:
            score.evidence["dc_unavailable"] = self.reason
        return score


def annotate(candidates, screens):
    """Append only comparable axes across one menu, retaining every candidate.

    screens maps StagePose to Screen. Use one DC plan and ripple drive per
    cell for all variants. A snapshot with movable external contacts is
    diagnostic only. Don't let missing evidence become a zero loss.
    """
    axes = {"path_dc_A2mm", "ripple_mm"}
    rows, dc_patterns, ripple_patterns = [], set(), set()
    for candidate in candidates:
        for key in axes:
            candidate["obj"].pop(key, None)
    for candidate in candidates:
        screen = screens.get(candidate["_sp"])
        if screen is None or screen.evidence["boundary"] != "fixed":
            axes.clear()
            break
        row = screen.at(candidate["pose"])
        axes.intersection_update(row["axes"])
        dc_patterns.add(screen.dc_pattern)
        ripple_patterns.add(screen.ripple_pattern)
        rows.append(row)
    if len(dc_patterns) != 1:
        axes.discard("path_dc_A2mm")
    if len(ripple_patterns) != 1:
        axes.discard("ripple_mm")
    for candidate, row in zip(candidates, rows):
        for key in sorted(axes):
            candidate["obj"][key] = row["axes"][key]
    return sorted(axes)
