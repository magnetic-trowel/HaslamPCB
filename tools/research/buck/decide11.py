# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve Pareto ambiguity using observed discretization changes."""
import numpy as np
from robust11 import select


def project(rows,axes):
    return select({k:r['metrics'] for k,r in rows.items()},axes,
                  failures={k:r['reasons'] for k,r in rows.items()})


def calibration(adaptive,controls):
    """Maximum observed envelope discrepancy, valid only as an empirical indicator."""
    if not controls or not controls.keys()<=adaptive.keys():
        raise ValueError('paired calibration evidence required')
    errors = {}
    for k,r in controls.items():
        for axis,x in r['metrics'].items():
            y = adaptive[k]['metrics'].get(axis)
            if x is not None and y is not None:
                if not np.isfinite([x,y]).all():
                    raise ValueError('nonfinite calibration data')
                errors[axis] = max(errors.get(axis,0.),abs(x-y))
    return errors


def ambiguous(coarse,adaptive,axes,errors=None):
    """Return board names for comparison on the uniform fine grid.

    Changes are error indicators, not certified bounds. Feasibility changes
    always trigger a fresh check. Sibling compensation choices share the
    same power solve, so their common power axes move together.
    """
    if coarse.keys()!=adaptive.keys():
        raise ValueError('incomplete mesh pairing')
    a,b = (project(rows,axes)['vectors'] for rows in (coarse,adaptive))
    def board(key):
        return key.split('/')[0]
    pending = {board(k) for k in a.keys()^b.keys()}
    # A modeled protection or stability boundary can move even if the
    # metric is absent from this user's objective set.
    for k,r in adaptive.items():
        if coarse[k]['reasons']!=r['reasons']:
            pending.add(board(k))
        for axis in ('headroom_A','phase_deg','gain_dB'):
            before,after = coarse[k]['metrics'].get(axis),r['metrics'].get(axis)
            if (before is None)!=(after is None) or (before is not None and
                    abs(after)<=abs(after-before)):
                pending.add(board(k))
    keys = sorted(a.keys() & b.keys())
    if not keys:
        return pending
    v = np.array([b[k] for k in keys])
    err = abs(v-np.array([a[k] for k in keys]))
    if errors is not None:
        for j,axis in enumerate(axes):
            if axis in errors:
                if not np.isfinite(errors[axis]) or errors[axis]<0:
                    raise ValueError('invalid numerical radius')
                err[:,j] = errors[axis]
    names = np.array([board(k) for k in keys])
    shared = np.array([x not in ('phase_deg','gain_dB','fc_Hz') for x in axes])
    for i in range(len(v)):
        diff = v-v[i]
        radius = err+err[i]
        common = (names==names[i])[:,None] & shared
        radius[common & (diff==0)] = 0
        sure = diff+radius
        if np.any(np.all(sure<=0,axis=1)&np.any(sure<0,axis=1)):
            continue
        possible = diff-radius
        ix = np.all(possible<=0,axis=1)&np.any(possible<0,axis=1)
        ix[i] = False
        if ix.any():
            pending.update(names[ix].tolist())
            pending.add(names[i])
    return pending


def resolve(coarse,adaptive,views,verify,*,pilots=()):
    """Call the fine solver only on boards whose dominance is uncertain."""
    if not views:
        raise ValueError('empty view selection')
    rows = dict(adaptive)
    def check(name):
        checked = verify(name)
        if not checked or checked.keys()!={key for key in rows if key.split('/')[0]==name}:
            raise ValueError('incomplete reference result')
        rows.update(checked)
        return checked
    pilots = set(pilots)
    controls = {k:r for name in sorted(pilots) for k,r in check(name).items()}
    errors = calibration(adaptive,controls) if controls else None
    todo = {k:ambiguous(coarse,rows,axes,errors)|pilots for k,axes in views.items()}
    for name in sorted(set.union(*todo.values())-pilots):
        check(name)
    return rows,{k:sorted(v) for k,v in todo.items()}
