# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Couple flyback pulse moments to extracted five-port fields and thermal FEM."""
from itertools import product
import numpy as np
from catalog13 import require
from flyback18 import point

AXES = ('cycle_loss_W','loss_W','max_C','ripple_bound_V','cm_rms_A','switch_bound_V',
        'commutation_J','area_mm2')
# Symmetric entries for the three pulses and the two DC feeds.
I,J = np.triu_indices(5)


def moments(row):
    p,c,s,a,b,d,out,cross = row['moment']
    q = np.array([a,b,d,a,out])
    M = np.outer(q,q)
    M[:3,:3] = [[p,0,0],[0,c,cross],[0,cross,s]]
    M[0,2] = M[2,0] = row.get('turn_cross',0.)
    return M


class Project:
    """Precompute the linear FEM temperature response once per geometry."""
    def __init__(self,f,direct):
        self.f = f
        self.direct = direct
        t = f['thermal']
        local = f['heat'][:,I,J]*np.where(I==J,1.,2.)
        if not direct:
            n = len(f['contacts'])
            N = t.transfer.shape[0]
            rhs = np.zeros((N+n,len(I)+n))
            rhs[:N,:len(I)] = t.transfer@local
            rhs[N:,len(I):] = np.eye(n)
            self.basis = t.factor.solve(rhs)
            require(np.isfinite(self.basis).all(),'thermal basis failed')

    def solve(self,M,watts):
        if 'weights' in self.f:
            watts = dict(watts)
            w = self.f['weights']**2
            heat_bank = watts.pop('C2')
            for i,fraction in enumerate(w/w.sum(),2):
                watts[f'C{i}'] = heat_bank*fraction
        heat = [watts[k] for k in self.f['contacts']]
        if self.direct:
            t = self.f['thermal']
            local = np.einsum('kij,ij->k',self.f['heat'],M)
            require(local.min()>-1e-12,'negative local heat')
            grid,parts = t.solve_j((t.transfer@local).reshape(t.shape),heat)
            return max(grid.max(),parts.max())
        return (self.basis @ np.r_[M[I,J],heat]).max()


def evaluate(job,design,projection,area,*,steps=10):
    m,r = job['model'],job['request']
    f = projection.f
    R,L = f['R'],f['L']
    transfer = np.array([1,-1,0,0,0])
    lk = float(transfer@L@transfer)
    lines = sorted({*r['vin_V'],sum(r['vin_V'])/2})
    powers = sorted({r['rated_W'],*(x['power_W'] for x in r['profile'])})
    states = {}
    for v,p in product(lines,powers):
        row = point(m,design,v,r['vout_V'],p,R=R,steps=steps)
        M = moments(row)
        require(np.linalg.eigvalsh(M)[0]>-1e-9,'nonphysical current moment')
        copper = float((R*M).sum())
        w = design['winding']
        diode = m['diode']
        on,off,secondary = M.diagonal()[:3]
        loss = (copper+on*m['controller']['ron_ohm']+w['rp']*(on+off)+w['rs']*secondary
                +row['parts_W']['D1']+row['parts_W']['D2']+row['parts_W']['U2'])
        require(abs(row['primary_input_W']-p-loss)<max(1e-8,p*1e-6),'routed loss mismatch')
        # Reserve the fast current-transfer overshoot. Commutation energy
        # and CM current remain proxies, outside the DC Joule loss ledger.
        edge = m['controller']['edge_ns']*1e-9
        bound = row['switch_V']+lk*row['peak_A']/edge
        require(bound<=m['controller']['blocking_V'],'routed switch stress')
        require(row['reverse_V']+L[2,2]*row['secondary_peak_A']/edge<=diode['blocking_V'],
                'routed diode stress')
        row.update(copper_W=copper,loss_W=copper+sum(row['parts_W'].values()),
            max_C=float(r['ambient_C']+projection.solve(M,row['parts_W'])),
            switch_bound_V=bound,commutation_J=.5*lk*row['peak_A']**2)
        states[v,p] = row
    metrics = {k:max(x[k] for x in states.values()) for k in AXES if k not in ('area_mm2','cycle_loss_W')}
    mean = sum(x['fraction']*x['power_W'] for x in r['profile'])
    weighted = {v:sum(x['fraction']*states[v,x['power_W']]['loss_W'] for x in r['profile']) for v in lines}
    worst = max(weighted,key=weighted.get)
    metrics.update(area_mm2=area,cycle_loss_W=weighted[worst],cycle_efficiency=mean/(mean+weighted[worst]),
                   worst_line_V=worst,copper_W=max(x['copper_W'] for x in states.values()))
    if 'control' in design:
        metrics.update(excursion_V=design['control']['excursion_V'],bank_units=design['units'])
    return metrics,list(states.values())
