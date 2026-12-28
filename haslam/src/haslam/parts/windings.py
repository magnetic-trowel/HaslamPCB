# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a part with several windings on one core (classes `coupled_inductor`, `transformer`, `common_mode_choke`).

    python -m haslam.parts.windings MPN [--currents 1.2 0.8 ...] [--k 0.98]

    circuit(record, k)           # inductance and resistance of each winding with its start and finish, and the coupling between any two
    spice(record, k)             # the same as a SPICE subcircuit whose nodes are the pins
    saturation(record, currents) # magnetizing current, seen from the measured winding, against the record's isat_A

The dotted end is the first node of every inductor, so K is positive. Each inductance follows from the measured one by the square of the turns.
The coupling follows from the leakage inductance, else it is the record's coupling_ratio: the circuit gives the recorded leakage back when all
windings other than the measured one are shorted, as the sheets measure it. One number cannot say more than that, so two things are assumed, and
said in the output: the same coupling between any two windings where there are more than two, and nearly full coupling between the sections of one
winding (halves on either side of a tap, windings the sheet connects in parallel). Nothing else is guessed: a record without inductance, leakage or
resistance is refused, or the caller gives k. Saturation, core loss and winding capacitance are not in the circuit.
"""
import argparse
from math import sqrt
import re
import sys

import numpy as np

from . import library as partlib
from . import refuse
from .charger import typ

INDUCTANCE = partlib.WOUND_MAIN
SECTIONS = 1e-3       # the sections of one winding are apart by this share of what is missing to full coupling between windings


def value(record,key):
    """The typical value, else the middle of the limits, else the one limit; None without the fact."""
    p = record['params'].get(key)
    if p is None or 'typ' in p:
        return typ(record,key)
    ends = [p[n] for n in ('min','max') if n in p]
    return sum(ends)/len(ends)


def sections(record):
    """[[names]]: the windings, each with its sections, the halves of a tapped one or those the sheet connects in parallel."""
    w = record['windings']
    group = {n:'parallel '+g[0] for g in w.get('parallel',[]) for n in g}
    out = {}
    for r in w['rows']:
        out.setdefault(group.get(r[0],re.sub(r'_[a-d]$','',r[0])),[]).append(r[0])
    return list(out.values())


def coupling(record,k=None):
    """(k between two windings, where it comes from)."""
    if k is not None:
        if not 0<k<1:
            raise ValueError(f'a coupling of {k:g} is refused: above 0 and below 1')
        return k,'given'
    main,leak = value(record,INDUCTANCE[record['class']]),value(record,'leakage_inductance_uH')
    if main and leak is not None:
        if not 0<leak<main:
            raise ValueError(f"{record['mpn']}: a leakage of {leak:g} uH in {main:g} uH")
        n,s = len(sections(record))-1,1-leak/main         # n others shorted leave 1-n*k^2/(1+(n-1)*k) of the inductance
        return (s*(n-1)+sqrt((s*(n-1))**2+4*n*s))/(2*n),'from the leakage inductance'
    got = value(record,'coupling_ratio')
    if got is None:
        raise ValueError(f"{record['mpn']}: neither leakage inductance nor coupling in the record; give k")
    return min(got,.9999),'coupling_ratio'


def resistance(record,row):
    """Ohm of one winding, from its own value, the value common to all, or half of a tapped winding measured end to end."""
    name,group = row[0],re.sub(r'_[a-d]$','',row[0])
    halves = [r for r in record['windings']['rows'] if re.sub(r'_[a-d]$','',r[0])==group]
    for key,share in ((f'dcr_{name}_mohm',1.),(f'dcr_{group}_mohm',row[3]/sum(r[3] for r in halves)),('dcr_mohm',1.)):
        v = value(record,key)
        if v is not None:
            return v*share*1e-3
    raise ValueError(f"{record['mpn']}: no resistance of winding {name} in the record")


def circuit(record,k=None):
    """dict(windings=[dict(name, start, finish, turns, L_uH, R_ohm)], k, basis, couplings {(name, name): k}, assumed [texts])."""
    if record.get('class') not in INDUCTANCE:
        raise ValueError(f"{record['mpn']}: a {record.get('class')} has no windings in its record")
    w,main = record['windings'],value(record,INDUCTANCE[record['class']])
    if main is None:
        raise ValueError(f"{record['mpn']}: no {INDUCTANCE[record['class']]} in the record")
    k,basis = coupling(record,k)
    turns = sum(r[3] for r in w['rows'] if r[0] in w['measured'])
    names,groups = [r[0] for r in w['rows']],sections(record)
    at = {n:i for i,g in enumerate(groups) for n in g}
    K = {(a,b):1-SECTIONS*(1-k) if at[a]==at[b] else k for i,a in enumerate(names) for b in names[i+1:]}
    M = np.array([[1. if a==b else K.get((a,b),K.get((b,a))) for b in names] for a in names])
    if np.linalg.eigvalsh(M)[0]<=0:
        raise ValueError(f"{record['mpn']}: no windings can couple like that, their inductance matrix is not positive definite")
    assumed = [f'the same coupling between all {len(groups)} windings, the sheet gives one number']*(len(groups)>2)
    assumed += ['nearly full coupling between the sections '+', '.join('+'.join(g) for g in groups if len(g)>1)]*(len(groups)<len(names))
    return dict(k=k,basis=basis,couplings=K,assumed=assumed,
                windings=[dict(name=r[0],start=r[1],finish=r[2],turns=r[3],L_uH=main*(r[3]/turns)**2,R_ohm=resistance(record,r)) for r in w['rows']])


def spice(record,k=None):
    c = circuit(record,k)
    pins = sorted({p for w in c['windings'] for p in (w['start'],w['finish'])},key=lambda p:(len(p),p))
    out = [f"* {record['mpn']} {record['manufacturer']}: linear, no saturation, core loss or capacitance; k {c['basis']}",
           *(f'* assumed: {a}' for a in c['assumed']),
           *["* WARNING: the data sheet prints no polarity dots, the starts are assumed; check the polarity on a sample"]*(record['windings']['dots']=='not printed'),
           '.subckt '+re.sub(r'\W','_',record['mpn'])+' '+' '.join('p'+p for p in pins)]
    for w in c['windings']:
        out += [f"L{w['name']} p{w['start']} m_{w['name']} {w['L_uH']:.9g}u",f"R{w['name']} m_{w['name']} p{w['finish']} {w['R_ohm']:.6g}"]
    out += [f'K{a}_{b} L{a} L{b} {k:.12g}' for (a,b),k in c['couplings'].items()]
    return '\n'.join(out+['.ends'])


def saturation(record,currents):
    """dict(current_A, limit_A, ratio): the sum of current times turns, currents into the starts, over the turns of the measured winding."""
    rows,measured = record['windings']['rows'],record['windings']['measured']
    if len(currents)!=len(rows):
        raise ValueError(f"{record['mpn']}: {len(rows)} currents, one for each of {', '.join(r[0] for r in rows)}")
    limit = value(record,'isat_A')
    if limit is None:
        raise ValueError(f"{record['mpn']}: no isat_A in the record")
    amps = abs(sum(i*r[3] for i,r in zip(currents,rows)))/sum(r[3] for r in rows if r[0] in measured)
    return dict(current_A=amps,limit_A=limit,ratio=amps/limit)


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--currents',type=float,nargs='+',help='A into the start of each winding, in the order of the record')
    ap.add_argument('--k',type=float,help='coupling, for a record that gives none')
    a = ap.parse_args(argv)
    path = next((p for c in INDUCTANCE if (p := partlib.ROOT/c/partlib.filename(a.mpn)).exists()),partlib.ROOT/'transformer'/partlib.filename(a.mpn))
    r = partlib.load(path)
    if a.currents:
        x = saturation(r,a.currents)
        print(f"* magnetizing current {x['current_A']:.3g} A of {x['limit_A']:.3g} A ({r['params']['isat_drop_pct']['typ']:g} % drop)"+(' ABOVE THE LIMIT' if x['ratio']>1 else ''))
    print(spice(r,a.k))


if __name__=='__main__':
    sys.exit(main())
