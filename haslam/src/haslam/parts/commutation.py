# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How long a MOSFET takes to hand its current over at turn-off, from its record and its gate driver's.

    turn_off(fet, driver, amps, ...)    # Time(typ, lo, hi, known, basis); fet and driver are haslam.part/1 records or None

At turn-off into an inductive load the drain voltage rises first, with the gate at its plateau, and then the current falls while the gate
goes from the plateau to the threshold. Only the second part is the current's time, and the ring of the hot loop is L I / t over it:

    t = (R Q2 + L_s I) / V      Q2 = the gate charge between threshold and plateau, V = (V_th + V_plateau) / 2, R the resistance in the
                                gate's path, L_s the source inductance inside the package: the falling current's voltage on it holds the
                                gate up. At least Q2 over the driver's peak current

Q2 is what the sheet prints for that stretch (Qgs2, Qsw - Qgd or Qgs - Qg(th)), else C_iss (V_plateau - V_th), else Qgs - C_iss V_th.
L_s is that of the maker's model, else the library's median. Q2 holds at the sheet's test current. At another current the plateau lies
elsewhere: V_plateau - V_th goes with I in a short channel (velocity saturation) and with its square root in a long one (the square law).
These two limits are the interval, their geometric mean the typical value.

A sheet's fall time t_f is no such time. It is taken with a RESISTIVE load, where the drain voltage rises while the current falls, both from
90 % to 10 %, and the gate gives up the plateau charge Qgd and Q2 together. The current's own part is t_f / 0.8 x Q2 / (Q2 + Qgd), at the
gate drive the sheet names. It answers where the board's driver is not known and the board has no resistor in the gate's path.

What is not known is taken from the library's records and marked: an unknown driver from the outputs of all gate drivers and
controllers that publish one, an unknown MOSFET from all MOSFETs, as 10 % to 90 % of what they give. Source inductance that the
board's copper shares between the gate's loop and the current's slows it further and is left out: the time is then the shorter one.
"""
from collections import namedtuple
from functools import lru_cache
import re

import numpy as np

from . import gate_driver
from . import library
from .switches import condition

Time = namedtuple('Time','typ lo hi known basis')
Gate = namedtuple('Gate','mpn channel vth dv q2 qgd rg ls amps tf drive how')     # V, V, C, C, ohm, H, A, s; at the test current `amps`
SHARE = (.1,.9)                 # the part of the library's answers that an unknown part's interval spans
FULL_SWING = .8                 # a rise or fall time covers 10 to 90 % of the swing
# s: 10 % and 90 % of the current's fall of the library's MOSFETs, each at its sheet's own test current, fall time and gate drive: the class
# range of a switch of which nothing is known, not even the current (tests/test_parts_commutation.py compares it with the records)
DISCRETE_S = (1.0e-9,1.15e-8)
CONTROLLER_OUT = dict(sink=(('gate_pulldown_ohm','driver_pulldown_ohm'),(('gate_sink_A',1.),('gate_sink_mA',1e-3))),
                      source=(('gate_pullup_ohm','driver_pullup_ohm'),(('gate_source_A',1.),('gate_source_mA',1e-3))))


def _typ(record,name):
    p = record['params'].get(name) or {}
    return p.get('typ',p.get('max',p.get('min')))


def gate(record):
    """The turn-off numbers of a MOSFET record, or None where it does not give the charge between threshold and plateau."""
    p = record['params']
    vth,ciss,qgs = (_typ(record,k) for k in ('vgs_th_V','ciss_pF','qgs_nC'))
    vpl,qth = _typ(record,'vgs_plateau_V'),_typ(record,'qg_th_nC')
    amps = next((a for k in ('qgs_nC','qg_nC','qg_10V_nC','vgs_plateau_V') if k in p for a in [condition(p[k],r'I_?DS?')] if a),None)
    if not (vth and ciss and amps):
        return None
    ciss *= 1e-12
    qgd,qsw,said2 = _typ(record,'qgd_nC'),_typ(record,'qsw_nC'),next((k for k in ('qgs2_nC','qgs_th_pl_nC') if k in p),None)
    if said2:
        q2,how = _typ(record,said2)*1e-9,'Qgs2'
    elif qsw and qgd and qsw>qgd:
        q2,how = (qsw-qgd)*1e-9,'Qsw - Qgd'
    elif qgs and qth and qgs>qth:
        q2,how = (qgs-qth)*1e-9,'Qgs - Qg(th)'
    elif vpl and vpl>vth:
        q2,how = ciss*(vpl-vth),'Ciss (Vplateau - Vth)'
    elif qgs and qgs*1e-9>ciss*vth:
        q2,how = qgs*1e-9-ciss*vth,'Qgs - Ciss Vth'
    else:
        return None
    tf = p.get('tf_ns')
    if tf and 'turn-on' in tf['cond']:
        tf = None                                       # the drain's fall as the switch turns ON
    cond = ' '.join(p[k]['cond'] for k in ('tf_ns','tr_ns','td_on_ns') if k in p) if tf else ''
    said = [m[0].strip() for m in (re.search(r'R_?G\w*(?:,ext|\(ext\))?\s*=?\s*[\d.]+ ?(?:ohm|Ω)?',cond),re.search(r'V_?G(?:S|EN)\w*\s*=?\s*-?[\d.]+ V',cond)) if m]
    ls = _typ(record,'ls_model_nH')
    return Gate(record['mpn'],record.get('polarity','N'),vth,vpl-vth if vpl and vpl>vth else q2/ciss,q2,qgd and qgd*1e-9,_typ(record,'rg_ohm'),
                ls and ls*1e-9,amps,tf and tf.get('typ',tf.get('max'))*1e-9,', '.join(said) or 'the sheet\'s gate drive',how)


def output(record,side):
    """(ohm, peak ampere or None) of a driver's or controller's gate output while it sinks or sources; None when the record has neither."""
    if record['class']=='gate_driver':
        try:
            o = gate_driver.output(record,side)
        except (KeyError,ValueError):
            return None
        return o['ohm'],o['limit']
    ohms,amps = CONTROLLER_OUT[side]
    ohm = next((_typ(record,k) for k in ohms if k in record['params']),None)
    limit = next((_typ(record,k)*x for k,x in amps if k in record['params']),None)
    return None if ohm is None and limit is None else (ohm or 0.,limit)


@lru_cache(maxsize=1)
def library_gates():
    return tuple(g for p in sorted((library.ROOT/'mosfet').glob('*.json')) if (g := gate(library.load(p))))


@lru_cache(maxsize=2)
def library_outputs(side):
    return tuple(o for kind in ('controller','gate_driver') for p in sorted((library.ROOT/kind).glob('*.json')) if (o := output(library.load(p),side)))


@lru_cache(maxsize=1)
def library_medians():
    """(gate resistance in ohm, source inductance in H) of the MOSFETs that publish them."""
    return tuple(float(np.median([v for g in library_gates() if (v := getattr(g,k)) is not None])) for k in ('rg','ls'))


def laws(g,amps):
    """The factor on V_plateau - V_th at `amps`: (velocity saturation, square law)."""
    x = amps/g.amps
    return x,x**.5


def driven(g,out,amps,ohm=0.,n=1):
    """[seconds] by the two laws, for n equal MOSFETs side by side that share the current and the driver."""
    rg,ls = (m if v is None else v for v,m in zip((g.rg,g.ls),library_medians()))
    times = []
    for x in laws(g,amps/n):
        volts = g.vth+g.dv*x/2
        q = n*g.q2*x
        times.append(max(((out[0]+ohm+rg/n)*q+ls*amps/n)/volts,q/out[1] if out[1] else 0.))
    return times


def sheet(g,amps,n=1):
    """[seconds] by the two laws from the sheet's fall time, at least what the source inductance alone takes; or None."""
    ls = library_medians()[1] if g.ls is None else g.ls
    return [max(g.tf/FULL_SWING*g.q2*x/(g.q2+g.qgd),ls*amps/n/(g.vth+g.dv*x/2)) for x in laws(g,amps/n)] if g.tf and g.qgd is not None else None


def _mid(ts):
    return float(np.prod(ts)**(1/len(ts)))


def _range(values):
    return tuple(float(x) for x in np.quantile(values,(SHARE[0],.5,SHARE[1])))


def turn_off(fet,driver,amps,ohm=None,n=1):
    """The Time in which the current `amps` leaves a MOSFET at turn-off. fet, driver: their records, None where not known. ohm: the board's
    resistance in the gate's path, None where none was found. n: equal MOSFETs side by side."""
    g = fet and gate(fet)
    side = 'source' if (g.channel if g else (fet or {}).get('polarity'))=='P' else 'sink'      # a P-channel's gate is pulled up to turn it off
    out = driver and output(driver,side)
    r,r_said = ohm or 0.,'' if ohm is None else f' and {ohm:g} ohm on the board'
    if g:
        head = f'{g.mpn}: {g.q2*1e9:.2g} nC from threshold to plateau ({g.how} at {g.amps:g} A)'
        scale = f'at {amps:.3g} A by the limits of a short and a long channel'
        rg,ls = library_medians()
        rg = '' if g.rg is not None else f'; gate resistance not published, the library\'s median {rg:g} ohm taken'
        rg += '' if g.ls is not None else f'; source inductance not published, the library\'s median {ls*1e9:g} nH taken'
        if out:
            ts = driven(g,out,amps,r,n)
            what = ' and '.join(([f'{out[0]:.2g} ohm'] if out[0] else [])+([f'at most {out[1]:g} A'] if out[1] else []))
            return Time(_mid(ts),min(ts),max(ts),True,f"current's fall at turn-off, {head}, driven by {driver['mpn']} ({what}){r_said}, {scale}{rg}")
        many = [t for o in library_outputs(side) for t in driven(g,o,amps,r,n)]
        lo,mid,hi = _range(many)
        ts = None if ohm else sheet(g,amps,n)               # a resistor on the board: the sheet's gate drive is not the board's
        why = f'the driver\'s strength is not known: {100*SHARE[0]:.0f}-{100*SHARE[1]:.0f} % of the {len(library_outputs(side))} gate drives in the library'
        if ts:
            mid = _mid(ts)
            return Time(mid,min(lo,*ts),max(hi,*ts),False,f"current's fall at turn-off, {head}; typical: its share Q2 / (Q2 + Qgd) of the sheet's "
                        f"resistive-load fall time {g.tf*1e9:g} ns (voltage and current together; {g.drive}), {scale}; {why}{r_said}{rg}")
        return Time(mid,lo,hi,False,f"current's fall at turn-off, {head}, {scale}; {why}{r_said}{rg}")
    gates = [q for q in library_gates() if out is None or (q.channel=='P')==(side=='source')]
    drive = out or ohm and (float(np.median([o[0] for o in library_outputs(side)])),None)
    ts = [_mid(t) for q in gates for t in [driven(q,drive,amps,r,n) if drive else sheet(q,amps,n)] if t]
    lo,mid,hi = _range(ts)
    return Time(mid,lo,hi,False,f"current's fall at turn-off at {amps:.3g} A; no gate charge of the switch is known: {100*SHARE[0]:.0f}-{100*SHARE[1]:.0f} % "
                f"of the library's {len(ts)} MOSFETs, "+(f"driven by {driver['mpn'] if out else f'the median gate drive of the library ({drive[0]:.2g} ohm)'}{r_said}" if drive else "each from its sheet's fall time and gate drive"))
