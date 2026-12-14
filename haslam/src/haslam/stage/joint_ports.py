# SPDX-License-Identifier: GPL-3.0-or-later
"""Simultaneous mobile electrodes and signed via transfers on fixed copper."""
from dataclasses import dataclass

import numpy as np

from .port_moves import SiteBank, _check, solve


@dataclass(frozen=True)
class Projection:
    matrix: np.ndarray
    spans: tuple
    transfer: np.ndarray


class JointBank:
    """First fixed tags stay bonded. Remaining disjoint films are alternatives.

    drives columns after fixed are ordered physical terminals, one per active
    site. Use separate bank instances for separate connected conductors.
    Dormant sites have no shunt. No lead, package tie or new metal is implied.
    """

    def __init__(self, model, fixed, drives, *, specific, max_nodes=2048, masks=None):
        d = np.asarray(drives)
        if (not isinstance(fixed, int) or d.ndim != 2 or np.iscomplexobj(d)
                or not fixed < d.shape[1] <= len(model.tags)):
            raise ValueError("invalid mobile basis")
        self.mobile = d[:, fixed:].astype(float)
        aggregate = np.column_stack((d[:, :fixed], self.mobile.sum(1)))
        bank = SiteBank(model, fixed, aggregate, specific=specific)
        self.conflicts = set()
        if masks is not None:
            # Replace every mobile film. Original alternative tags disappear.
            # Overlap between mutually exclusive poses is allowed.
            bank.sites.clear()
            for tag, polygon in masks.items():
                if tag in model.tags[:fixed]:
                    raise ValueError("fixed site")
                for other in bank.sites:
                    if polygon.intersection(masks[other]).area > 1e-12:
                        self.conflicts.add(frozenset((tag, other)))
                bank.add_mask(tag, polygon)
            if len(bank.sites) < self.mobile.shape[1]:
                raise ValueError("missing masks")
        nodes = np.unique(np.concatenate([a[0] for a in bank.sites.values()]))
        n = len(nodes)
        if n > max_nodes:
            raise ValueError("split candidate family or rebuild directly")
        self.sites = {key: (np.searchsorted(nodes, ix), w, g, s)
                      for key, (ix, w, g, s) in bank.sites.items()}
        self.fixed = bank.base_r
        self.v = bank.base[nodes]
        self.green = np.empty((n, n))
        self.spans = tuple((b.key, b.start, b.end) for b in getattr(model, "barrels", ()))

        def monitor(v):
            if not self.spans:
                return np.empty((0, v.shape[1]))
            i, j = model.ends.T
            return (v[i]-v[j])/model.resistance[:, None]

        self.base_amps = monitor(bank.base)
        self.amps = np.empty((len(self.spans), n))
        for start in range(0, n, 16):
            block = slice(start, start+16)
            sel = nodes[block]
            rhs = np.zeros((len(bank.base), len(sel)))
            rhs[sel, np.arange(len(sel))] = 1.
            columns = bank.factor.solve(rhs)
            self.green[:, block] = columns[nodes]
            self.amps[:, block] = monitor(columns)

    def project(self, sites):
        """Exact simultaneous Schur update, including shared mesh vertices."""
        sites = tuple(sites)
        if len(sites) != len(self.mobile.T) or len(set(sites)) != len(sites):
            raise ValueError("missing or repeated site")
        if any(pair.issubset(sites) for pair in self.conflicts):
            raise ValueError("simultaneous film overlap")
        films = [self.sites[key] for key in sites]
        ix = np.unique(np.concatenate([film[0] for film in films]))
        shunt = np.zeros((len(ix), len(ix)))
        q = np.zeros((len(ix), len(self.fixed)))
        r = self.fixed.copy()
        for (nodes, w, g, s), drive in zip(films, self.mobile.T):
            ids = np.searchsorted(ix, nodes)
            shunt[np.ix_(ids, ids)] += s
            q[ids] += np.outer(w, drive)
            r += np.outer(drive, drive)/g
        green = self.green[np.ix_(ix, ix)]
        v = self.v[ix] + green @ q
        r += self.v[ix].T @ q + q.T @ v
        diverted = np.linalg.solve(np.eye(len(ix)) + shunt @ green, shunt @ v)
        current = q - diverted
        if not np.allclose(current.sum(0), self.mobile.sum(1), atol=1e-9, rtol=1e-9):
            raise ArithmeticError("film imbalance")
        amps = self.base_amps + self.amps[:, ix] @ current
        return Projection(_check(r - v.T @ diverted), self.spans, amps.T)


def prioritize(banks, poses, incumbent, cases, limits):
    """Order eligible proposals for reroute only. Limits use (bank ID, span).

    Each pose maps bank ID to ordered site tags. Cases share a drive basis.
    Require explicit positive RMS ceilings on every modeled span. Keep all
    rows, including the fallback and overloads, for downstream validation.
    """
    cases = tuple(cases)
    spans = {(k, s) for k, b in banks.items() for s in b.spans}
    if (not banks or len(set(map(id, banks.values()))) != len(banks)
            or not cases or incumbent not in poses or set(limits) != spans
            or any(not 0 < x < np.inf for x in limits.values())
            or len({b.fixed.shape for b in banks.values()}) != 1):
        raise ValueError("incomplete basis, demand or span ceilings")
    rows = {}
    for key, pose in poses.items():
        if pose.keys() != banks.keys():
            raise ValueError("incomplete pose")
        parts = {k: b.project(pose[k]) for k, b in banks.items()}
        matrix = sum(p.matrix for p in parts.values())
        losses, peaks = [], {}
        for case in cases:
            response = solve(matrix, *case)
            losses.append(response.loss_W)
            for k, p in parts.items():
                for s, a in zip(p.spans, response.rms(p.transfer)):
                    peaks[k, s] = max(peaks.get((k, s), 0.), float(a))
        overload = tuple(s for s, a in peaks.items() if a > limits[s])
        rows[key] = dict(loss_W=tuple(losses), peak_rms_A=peaks,
                         overloaded=overload, verified=False)
    base = rows[incumbent]['loss_W']
    for row in rows.values():
        row['change_W'] = tuple(a-b for a, b in zip(row['loss_W'], base))
    return dict(sorted(rows.items(), key=lambda item: (
        bool(item[1]['overloaded']), max(item[1]['loss_W']))))


def ranked_options(options_for, prepare, record):
    """Wrap Stage 01 Experiments.options. Recompute the basis at each replan.

    prepare(pair, proposals) returns banks, poses, cases, limits. Use None
    as incumbent and proposal slot indices for explicitly matched geometry.
    Omit unmatched slots. Keep all other options and downstream gates intact.
    """
    def options(pair):
        items = list(options_for(pair))
        proposals = {i: q["proposal"] for i, (kind, _, _, q) in enumerate(items)
                     if kind == "pose" and q and "proposal" in q}
        if len(proposals) >= 2:
            try:
                banks, poses, cases, limits = prepare(pair, proposals)
                if not (poses.keys() - {None}) <= proposals.keys():
                    raise ValueError("unmatched proposal index")
                rows = prioritize(banks, poses, None, cases, limits)
                order = [k for k in rows if k is not None]
                # An all-overloaded family gives no eligible electrical winner.
                # Preserve geometric order in this case.
                if any(not rows[k]["overloaded"] for k in order):
                    ranked = [items[k] for k in order]
                    for i, move in zip(sorted(order), ranked):
                        items[i] = move
            except (ValueError, ArithmeticError, KeyError, RuntimeError, np.linalg.LinAlgError) as exc:
                record(dict(skipped=str(exc)))
            else:
                record(dict(rows=rows))
        return iter(items)

    return options


def periodic(rail, ground, case, *, buck, pulse_only, omitted_cell_caps):
    """Stage 12 periodic comparison for two matched finite-contact projections.

    Supply projections in the same [winding, remote, local...] order, with
    physical return polarity. In pulse-only mode both omit the winding.
    Each sheet includes its film exactly once. No redistribution of heat
    to the board or package is inferred from the terminal power.
    """
    from .cycle_energy import partition

    if (rail is ground or rail.matrix.shape != ground.matrix.shape
            or type(pulse_only) is not bool or omitted_cell_caps is None):
        raise ValueError("unmatched periodic basis")
    sheets = {}
    for name, p in [('rail', rail), ('ground', ground)]:
        r = _check(p.matrix)
        sheets[name] = np.pad(r, ((1, 0), (1, 0))) if pulse_only else r
    model = dict(rail='rail', ground='ground', sheets=sheets, buck=buck,
                 patterns=range(len(sheets['rail'])), omitted_cell_caps=omitted_cell_caps)
    result = partition(model, **case)
    states = np.asarray(result['states_A'])[:, int(pulse_only):]
    rms = {}
    for name, p in [('rail', rail), ('ground', ground)]:
        if (p.transfer.shape != (len(p.matrix), len(p.spans))
                or len(set(p.spans)) != len(p.spans) or not np.isfinite(p.transfer).all()):
            raise ValueError("missing signed transfers")
        if not np.isclose(np.sum((states @ p.matrix)*states), result['sheet_W'][name],
                          atol=1e-10, rtol=1e-8):
            raise ArithmeticError("periodic port energy mismatch")
        rms[name] = dict(zip(p.spans, np.linalg.norm(states @ p.transfer, axis=0)))
    return dict(partition=result, barrel_rms_A=rms, pulse_only=pulse_only, verified=False)
