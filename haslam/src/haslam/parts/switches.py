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
Nothing is assumed when a record lacks a number: it is raised, or listed in `unpriced`. The order
for each quantity is: the exact row of the data sheet's table; the sheet's own figure; a curve run from the maker's SPICE model
(`*_model*`), only where it was compared with the table and agrees (`table_check` of the curve, written by tools/parts/modelcheck.py:
some models are of another part); the bound a neighbouring table row gives; nothing. The basis returned with each value says which
one it was.
"""
import re
import numpy as np
from .library import check


def require(ok,why):
    if not ok:
        raise ValueError(why)

# Order of card['ron_typ_ohm'] for each stage kind.
POSITIONS = dict(diode=('low',),sync=('low','high'),four=('in_high','in_low','out_low','out_high'))
HIGH = ('high','in_high','out_high')
MODEL = ", maker's model"       # ends the basis of a value read from a model's curve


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


def curves(record,figures,models):
    """(basis, curve) in the order of use: the sheet's figures, then the model's curves that agree with the sheet's table."""
    for name in figures:
        if name in record['curves']:
            yield name,record['curves'][name]
    for name in models:
        c = record['curves'].get(name,{})
        if c.get('table_check',{}).get('result')=='agrees':
            yield name+MODEL,c


def on_resistance(record,vgs):
    """Typical 25 C on-resistance in ohm at a gate drive of |VGS| = vgs, and where it came from."""
    rows = table(record,[k for k in record['params'] if re.fullmatch(r'rds_on(_\w+V\w?)?_mohm',k)])
    require(rows and vgs>=min(rows),f"{record['mpn']}: no rated on-resistance at or below VGS {vgs:g} V")
    if vgs in rows:
        return rows[vgs]*1e-3,'table'
    for basis,c in curves(record,('rds_on_vs_vgs_25C','rds_on_vs_vgs'),('rds_on_vs_vgs_model_25C',)):
        if c['x']=='vgs_V' and c['y']=='rds_on_mohm' and c['points'][0][0]<=vgs<=c['points'][-1][0]:
            return float(np.interp(vgs,*np.array(c['points']).T))*1e-3,basis
    # On-resistance falls with gate drive, so the next lower rated voltage is an upper bound.
    lower = max(v for v in rows if v<vgs)
    return rows[lower]*1e-3,f'upper bound: table at {lower:g} V'


def gate_charge(record,vgs):
    """(Qg in C to a gate drive of |VGS| = vgs, where it came from), or None."""
    rows = table(record,[k for k in record['params'] if re.fullmatch(r'qg(_\w+V\w?)?_nC',k)])
    if vgs in rows:
        return rows[vgs]*1e-9,'table'
    for basis,c in curves(record,('gate_charge',),('gate_charge_model',)):
        if c['x']=='gate_charge_nC' and c['y']=='vgs_V':
            q,v = np.array(c['points']).T
            if v[0]<=vgs<=v[-1]:
                return float(np.interp(vgs,np.maximum.accumulate(v),q))*1e-9,basis
    # The charge grows with gate drive, so the next higher rated voltage is an upper bound.
    higher = [v for v in rows if v>vgs]
    return (rows[min(higher)]*1e-9,f'upper bound: table at {min(higher):g} V') if higher else None


def output_charge(record,volts):
    """(Qoss in C, Eoss in J, where they came from) at VDS = volts, or None. The curve gives the shape; the rated Qoss,
    where there is one, sets the scale."""
    for basis,c in curves(record,('capacitance_vs_vds',),('coss_vs_vds_model',)):
        if c['y']=='coss_pF' and c['points'][-1][0]>=volts:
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
            return q*scale,e*scale,basis+', scaled to the rated Qoss'
    return q,e,basis


def recovery_points(record):
    """[(di/dt in A/us, junction temperature in C, charge in C)] the sheet prints: typical, else maximum; None where the condition
    does not say."""
    out = []
    for k,p in record['params'].items():
        if re.fullmatch(r'qrr(_\w+)?_nC',k) and ('typ' in p or 'max' in p):
            cond = p.get('cond','').replace('µ','u').replace('μ','u').replace('°','')
            slope = re.search(r'd[iI]\w* ?/ ?dt ?=? ?-?([\d.]+) A/u?s',cond)
            temp = re.search(r'(-?\d+) ?C\b',cond)
            out.append((slope and float(slope[1]),temp and float(temp[1]),p.get('typ',p.get('max'))*1e-9))
    return out


def _named(points):
    return ', '.join(f'{q*1e9:g} nC'+(f' at {s:g} A/us' if s else '')+(f' and {t:g} C' if t else '') for s,t,q in points)


def _between(points,x,what):
    """(charge, note or None) at x from [(x, charge)], of the nearest point where x lies outside them."""
    points = sorted(points)
    lo,hi = points[0],points[-1]
    if lo[0]<=x<=hi[0]:
        return float(np.interp(x,*zip(*points))),None
    q = lo if x<lo[0] else hi
    return q[1],f'no printed charge at {x:g} {what}: the nearest, at {q[0]:g} {what}, is used'


def recovery_charge(record,volts,slope_A_us=None,tj_C=None):
    """(charge in C or None, notes): what the reverse recovery of a synchronous switch adds to its output charge.

    Of the charges the sheet prints: between two current slopes, or two junction temperatures, one that is known is interpolated;
    outside them the nearest printed charge is taken, never an extrapolation. An unknown slope takes the highest printed charge
    of the temperature used, an unknown junction temperature the coolest printed one. The notes say so and name the other charges.

    A record whose sheet says that Qrr includes the charge of the output capacitance carries `qrr_includes_qoss_ratio` (the share
    of Qoss inside Qrr); that Qoss, at the voltage of the measurement, is taken off, never below zero. Other records count in full."""
    points,notes = recovery_points(record),[]
    if not points:
        return None,notes
    temps = {}
    for s,t,q in points:
        temps.setdefault(t,[]).append((s,q))
    def at_slope(t):
        g = temps[t]
        if slope_A_us is not None and all(s for s,_ in g):
            q,note = _between(g,slope_A_us,'A/us')
            if note:
                notes.append(note)
            return q
        top = max(g,key=lambda x:x[1])
        if len(g)>1:
            notes.append(f'current slope not known: the highest printed charge, {_named([(top[0],t,top[1])])}, is used; the sheet also prints '+
                         _named([(s,t,q) for s,q in g if (s,q)!=top]))
        elif slope_A_us is not None:
            notes.append('the sheet does not say at which current slope it measured')
        return top[1]
    known = sorted(t for t in temps if t is not None)
    if tj_C is not None and known and None not in temps:
        around = [max((t for t in known if t<=tj_C),default=known[0]),min((t for t in known if t>=tj_C),default=known[-1])]
        q,note = _between([(t,at_slope(t)) for t in dict.fromkeys(around)],tj_C,'C')
        if note:
            notes.append(note)
    else:
        t = None if None in temps else known[0]
        q = at_slope(t)
        others = [(s,u,x) for s,u,x in points if u!=t]
        notes.append(('junction temperature not known: the charge is that '+(f'at {t:g} C' if t is not None else 'of the sheet, which names no temperature') if tj_C is None else
                      'the sheet names no temperature for its charge')+('; the sheet also prints '+_named(others) if others else ''))
    share = record['params'].get('qrr_includes_qoss_ratio')
    if share:
        inside = output_charge(record,condition(record['params']['qrr_nC'],'VR') or volts) or output_charge(record,volts)
        if inside:
            inside = share['typ']*inside[0]
            if q<inside:
                notes.append(f'Qrr {q*1e9:.3g} nC is less than the Qoss {inside*1e9:.3g} nC that it includes: counted as 0')
            q = max(q-inside,0.)
    return q,notes


def switch(record,position,rail_V,drive_V):
    """One switch between its higher and lower node. rail_V = (lowest, highest) blocking voltage."""
    require(record.get('class')=='mosfet' and not check(record),'invalid MOSFET record')
    mpn,p,kind = record['mpn'],record['params'],record['polarity']
    high = position in HIGH
    require(kind=='N' or high,f'{mpn}: a P-channel low-side switch needs a gate voltage below ground')
    # Pulling a P gate to ground gives at most the rail; an N gate has its own supply.
    vgs = drive_V if kind=='N' else min(drive_V,rail_V[0])
    limit = p['vgs_max_V'].get('max')
    require(limit is not None,f'{mpn}: the gate is driven by a current, its record gives no highest gate voltage')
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


def switching_loss(card,mode,vin,vout,fs,slope_A_us=None,tj_C=None):
    """(W, terms the records cannot price, terms priced from a maker's model, notes on the printed charges used) for the half
    bridges that switch in `mode`.

    Per period a hard-switched half bridge at V, with positive inductor current, loses the control
    switch's Eoss, Qoss*V - Eoss and Qrr*V of the synchronous one (Qrr without a Qoss
    that the sheet says is in it: `recovery_charge`), and Qg*drive of each gate. The
    control switch is the input high side when bucking and the output low side when boosting.
    The overlap of voltage and current in the control switch is not priced and always listed.
    slope_A_us, tj_C: current slope at turn-on and junction temperature of the synchronous switch, where known."""
    s = {x['position']:x for x in card['switches']}
    pairs = []
    if mode in ('buck','crossing'):
        pairs.append(('in_high','in_low',vin))
    if mode in ('boost','crossing'):
        pairs.append(('out_low','out_high',vout) if 'out_low' in s else ('low','high',vout))
    energy,unpriced,modelled,notes = 0.,[],[],[]
    def add(value,name,what,basis=''):
        nonlocal energy
        if value is None:
            unpriced.append(f"{s[name]['mpn']} {what}")
        else:
            energy += value
            if MODEL in basis:
                modelled.append(f"{s[name]['mpn']} {what}: {basis}")
    for control,sync,v in pairs:
        for n in (control,sync):
            if n in s:
                drive = abs(s[n]['vgs_on_V'])
                q = gate_charge(s[n]['record'],drive)
                add(q and q[0]*drive,n,'gate charge',q[1] if q else '')
        c = output_charge(s[control]['record'],v)
        add(c and c[1],control,'output charge',c[2] if c else '')
        add(None,control,'overlap of voltage and current')
        if sync in s:
            c = output_charge(s[sync]['record'],v)
            add(c and c[0]*v-c[1],sync,'output charge',c[2] if c else '')
            q,said = recovery_charge(s[sync]['record'],v,slope_A_us,tj_C)
            notes += [f"{s[sync]['mpn']} reverse recovery: {n}" for n in said]
            add(None if q is None else q*v,sync,'reverse recovery')
    return energy*fs,unpriced,modelled,notes
