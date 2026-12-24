# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""External MOSFETs from the parts library as converter switches.

Turns one partlib MOSFET record per switch position into what the stage model needs:
which terminal faces which node, the gate voltage that turns it on, its on-resistance
at that voltage and its charges. Records hold magnitudes; `polarity` decides the signs:

- N: drain on the higher node. On at VG = VS + drive. As a high-side switch its gate must
  rise above its rail, so it needs a bootstrap or charge-pump supply.
- P: source on the higher node. On at VG = VS - drive, off at VG = VS. As a high-side
  switch it is driven between its rail and rail - drive, never beyond the rail itself.

In both cases the body diode conducts from the lower node to the higher one and blocks
the rail. A P-channel low-side switch would need a gate voltage below ground and is refused.
Nothing is assumed when a record lacks a number: it is raised, or listed in `unpriced`.
"""
import re
import numpy as np
from .library import interpolate,check


def require(ok,why):
    if not ok:
        raise ValueError(why)

# Order of card['ron_typ_ohm'] for each stage kind.
POSITIONS = dict(diode=('low',),sync=('low','high'),four=('in_high','in_low','out_low','out_high'))
HIGH = ('high','in_high','out_high')


def condition(param,name):
    """A voltage or current named in a parameter's condition text, as a magnitude."""
    m = re.search(name+r'\s*=?\s*(?:0 to |0[-–])?[-–−]?\s*(\d+(?:\.\d+)?)\s*(m?)[VA]\b',param.get('cond',''))
    return float(m[1])*(1e-3 if m[2] else 1) if m else None


def table(record,names,quantity='VGS'):
    """{condition value: typ (else max)} of the listed parameters."""
    out = {}
    for n in names:
        p = record['params'].get(n)
        v = condition(p,quantity) if p else None
        if v is not None and ('typ' in p or 'max' in p):
            out[v] = p.get('typ',p.get('max'))
    return out


def on_resistance(record,vgs):
    """Typical 25 C on-resistance in ohm at a gate drive of |VGS| = vgs, and where it came from."""
    rows = table(record,[k for k in record['params'] if re.fullmatch(r'rds_on(_\w+V\w?)?_mohm',k)])
    require(rows and vgs>=min(rows),f"{record['mpn']}: no rated on-resistance at or below VGS {vgs:g} V")
    if vgs in rows:
        return rows[vgs]*1e-3,'table'
    for name in ('rds_on_vs_vgs_25C','rds_on_vs_vgs','rds_on_vs_vgs_model_25C'):
        c = record['curves'].get(name)
        if c and c['x']=='vgs_V' and c['y']=='rds_on_mohm' and c['points'][0][0]<=vgs<=c['points'][-1][0]:
            return interpolate(record,name,vgs)*1e-3,name
    # On-resistance falls with gate drive, so the next lower rated voltage is an upper bound.
    lower = max(v for v in rows if v<vgs)
    return rows[lower]*1e-3,f'table at {lower:g} V'


def gate_charge(record,vgs):
    rows = table(record,[k for k in record['params'] if re.fullmatch(r'qg(_\w+V\w?)?_nC',k)])
    if vgs in rows:
        return rows[vgs]*1e-9
    for name in ('gate_charge','gate_charge_model'):
        c = record['curves'].get(name)
        if c and c['x']=='gate_charge_nC' and c['y']=='vgs_V':
            q,v = np.array(c['points']).T
            if v[0]<=vgs<=v[-1]:
                return float(np.interp(vgs,np.maximum.accumulate(v),q))*1e-9
    higher = [v for v in rows if v>vgs]
    return rows[min(higher)]*1e-9 if higher else None


def output_charge(record,volts):
    """(Qoss in C, Eoss in J) at VDS = volts, or None. The curve gives the shape; the rated Qoss,
    where there is one, sets the scale."""
    for name in ('capacitance_vs_vds','coss_vs_vds_model'):
        c = record['curves'].get(name)
        if c and c['y']=='coss_pF' and c['points'][-1][0]>=volts:
            break
    else:
        return None
    x,y = np.array(c['points']).T
    if x[0]>0:
        x,y = np.r_[0,x],np.r_[y[0],y]
    def integral(v):
        g = np.r_[x[x<v],v]
        k = np.interp(g,x,y)*1e-12
        d = np.diff(g)
        # Exact for the piecewise-linear capacitance.
        return (float(np.sum(d*(k[1:]+k[:-1])/2)),
                float(np.sum(d*(g[:-1]*(2*k[:-1]+k[1:])+g[1:]*(k[:-1]+2*k[1:]))/6)))
    q,e = integral(volts)
    rated = table(record,['qoss_nC'],'VDS') or table(record,['qoss_nC'],'VDD')
    for v,nc in rated.items():
        if v<=x[-1]:
            scale = nc*1e-9/integral(v)[0]
            return q*scale,e*scale
    return q,e


def switch(record,position,rail_V,drive_V):
    """One switch between its higher and lower node. rail_V = (lowest, highest) blocking voltage."""
    require(record.get('class')=='mosfet' and not check(record),'invalid MOSFET record')
    mpn,p,kind = record['mpn'],record['params'],record['polarity']
    high = position in HIGH
    require(kind=='N' or high,f'{mpn}: a P-channel low-side switch needs a gate voltage below ground')
    # Pulling a P gate to ground gives at most the rail; an N gate has its own supply.
    vgs = drive_V if kind=='N' else min(drive_V,rail_V[0])
    limit = p['vgs_max_V']['max']
    require(vgs<=limit,f'{mpn}: gate drive {vgs:g} V above its {limit:g} V rating')
    vds = p['vds_max_V'].get('max',p['vds_max_V'].get('min',p['vds_max_V'].get('typ')))
    require(rail_V[1]<vds,f'{mpn}: {rail_V[1]:g} V rail against a {vds:g} V rating')
    vth = p['vgs_th_V'].get('max',p['vgs_th_V'].get('typ'))
    if vth is None:                     # only a minimum is printed: on is guaranteed from the lowest drive with a rated RDS(on)
        low = min(table(record,[k for k in p if re.fullmatch(r'rds_on(_\w+V\w?)?_mohm',k)]))
        require(vgs>=low,f'{mpn}: gate drive {vgs:g} V is below {low:g} V, the lowest drive with a rated on-resistance')
    else:
        require(vgs>vth,f'{mpn}: gate drive {vgs:g} V does not exceed the {vth:g} V threshold')
    ron,basis = on_resistance(record,vgs)
    terminals = dict(drain='upper',source='lower') if kind=='N' else dict(drain='lower',source='upper')
    return dict(mpn=mpn,position=position,polarity=kind,**terminals,vgs_on_V=vgs if kind=='N' else -vgs,
                boosted_gate=kind=='N' and high,ron_ohm=ron,ron_basis=basis,record=record)


def external(card,fets,drive_V,vin,vout):
    """A stage card whose switches are external MOSFETs. fets = {position: record}; vin = (min, max)."""
    order = POSITIONS[card['kind']]
    require(set(fets)==set(order),f"{card['kind']} stage needs MOSFETs at "+', '.join(order))
    parts = [switch(fets[n],n,tuple(vin) if n.startswith('in_') else (vout,vout),drive_V) for n in order]
    return dict(card,switches=parts,ron_typ_ohm=[s['ron_ohm'] for s in parts])


def switching_loss(card,mode,vin,vout,fs):
    """(W, list of terms the records cannot price) for the half bridges that switch in `mode`.

    Per period a hard-switched half bridge at V, with positive inductor current, loses the control
    switch's Eoss, Qoss*V - Eoss and Qrr*V of the synchronous one, and Qg*drive of each gate. The
    control switch is the input high side when bucking and the output low side when boosting."""
    s = {x['position']:x for x in card['switches']}
    pairs = []
    if mode in ('buck','crossing'):
        pairs.append(('in_high','in_low',vin))
    if mode in ('boost','crossing'):
        pairs.append(('out_low','out_high',vout) if 'out_low' in s else ('low','high',vout))
    energy,unpriced = 0.,[]
    def add(value,name,what):
        nonlocal energy
        if value is None:
            unpriced.append(f"{s[name]['mpn']} {what}")
        else:
            energy += value
    for control,sync,v in pairs:
        for n in (control,sync):
            if n in s:
                drive = abs(s[n]['vgs_on_V'])
                q = gate_charge(s[n]['record'],drive)
                add(None if q is None else q*drive,n,'gate charge')
        c = output_charge(s[control]['record'],v)
        add(c and c[1],control,'output charge')
        if sync in s:
            c = output_charge(s[sync]['record'],v)
            add(c and c[0]*v-c[1],sync,'output charge')
            q = s[sync]['record']['params'].get('qrr_nC',{})
            q = q.get('typ',q.get('max'))
            add(None if q is None else q*1e-9*v,sync,'reverse recovery')
    return energy*fs,unpriced
