# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How long a MOSFET takes to switch an inductive load's current, from its record and its gate driver's.

    commutate(fet, driver, amps, ...)    # Edges(off, on, overlap, voltage, known, basis); fet and driver are haslam.part/1 records or None
    over([Edges, ...], names)            # the same for a name that fits several MOSFETs

At turn-off the drain voltage rises first, with the gate at its plateau, and then the current falls while the gate goes from the plateau
to the threshold. At turn-on the same two parts run the other way round. With R the resistance in the gate's path:

    current   t_i = (R Q2 + L_s I) / V      Q2 the gate charge between threshold and plateau, L_s the source inductance inside the
                                            package: the changing current's voltage on it works against the driver
    voltage   t_v = R Qgd / V               the gate-drain charge

V is what drives the gate: turning off, the gate's own voltage, (V_th + V_plateau) / 2 for the current and V_plateau for the voltage; turning
on, the driver's supply less these. No part is shorter than its charge over the driver's peak current. The current's part is also no
shorter than the driver's published output edge takes for the same gate voltage: its sheet shows it no faster, though with a load that
may be larger than the gate. That gate voltage has a least value too (WEAK), so a small current does not commutate in no time. Either
current edge (`off`, `on`) rings the hot loop. The bus voltage limits how fast the turn-on's current can rise, not how far the node rings after it
(haslam.excite.harm.ring_edge). All four parts together are the time in which the switch carries current and voltage at once (`overlap`).

Q2 is what the sheet prints for that stretch (Qgs2, Qsw - Qgd or Qgs - Qg(th)), else C_iss (V_plateau - V_th), else Qgs - C_iss V_th, else
C_iss I / g_fs. Typical values only. A basis whose plateau lies above the gate voltage of the sheet's own test is refused: a maximum
charge read as a typical one gives such a plateau. Q2 holds at the sheet's test current. At another current the plateau lies elsewhere:
V_plateau - V_th goes with I in a short channel (velocity saturation) and with its square root in a long one (the square law). These two
limits are part of the interval, their geometric mean the typical value. Qgd is taken as printed, at the sheet's drain voltage.

L_s is the sheet's, or for a leadless package the maker's model's. Else it is a range by package: the makers' models for a leadless one, LEADED_LS for one with leads.

A sheet's rise and fall times are no such times. They are taken with a RESISTIVE load, where voltage and current move together, both from
10 % to 90 %, and the gate moves Qgd and Q2. The current's own part is t / 0.8 x Q2 / (Q2 + Qgd), at the gate drive the sheet names, and the
voltage's the rest. They answer where the board's driver is not known and the board has no resistor in the gate's path.

What is not known is taken from the library's records and marked: an unknown driver from all gate drivers and controllers that publish
an output, an unknown MOSFET from all MOSFETs, as 10 % to 90 % of what they give. Left out: source inductance that the board's copper
shares between the gate's loop and the current's (it slows the edges), and the reverse recovery of the other switch's body diode.
"""
from collections import namedtuple
from functools import lru_cache
import re

import numpy as np

from . import gate_driver
from . import library
from .switches import condition

Time = namedtuple('Time','typ lo hi')
Edges = namedtuple('Edges','off on overlap voltage known basis')
Gate = namedtuple('Gate','mpn channel vth dv q2 qgd rg ls ls_how amps tf tr drive volts how')     # V, V, C, C, ohm, H (typ, lo, hi), A, s, V (the sheet's gate voltage); at `amps`
Drive = namedtuple('Drive','ohm limit volts slew',defaults=(None,))     # an output's resistance, peak current, supply and slew in V/s (None: not known)
# V: the least a gate moves while the current goes from 10 % to 90 %, over FULL_SWING: at a small current a MOSFET is in weak inversion, where
# the current grows by at most e per kT/q (25 C)
WEAK = 0.02569*np.log(9)
SHARE = (.1,.9)                 # the part of the library's answers that an unknown part's interval spans
FULL_SWING = .8                 # a rise or fall time covers 10 to 90 % of the swing
LEADED_LS = (1e-9,5e-9)         # H: a package with leads or bond wires at its source (docs/topics/architecture/power-stage-synthesis.md)
LEADLESS = re.compile(r'DFN|QFN|SON|PowerPAK|LFPAK|SuperSO8|SO-8FL|HSMT|SOP Advance|CSP|BGA|DirectFET',re.I)
# s: 10 % and 90 % of the current's fall of the library's MOSFETs, each at its sheet's own test current, fall time and gate drive: the class
# range of a switch of which nothing is known, not even the current (tests/test_parts_commutation.py compares it with the records)
DISCRETE_S = (1.82e-9,1.71e-8)
CONTROLLER_OUT = dict(sink=(('gate_pulldown_ohm','driver_pulldown_ohm'),(('gate_sink_A',1.),('gate_sink_mA',1e-3))),
                      source=(('gate_pullup_ohm','driver_pullup_ohm'),(('gate_source_A',1.),('gate_source_mA',1e-3))))
SUPPLY = dict(controller=('drive_voltage_V','vcc_V'),gate_driver=('switching_supply_V','supply_V'))     # what an output swings up to


def _any(record,name):
    p = record['params'].get(name) or {}
    return p.get('typ',p.get('max',p.get('min')))


def _typical(record,name):
    return (record['params'].get(name) or {}).get('typ')


def _threshold(record):
    p = record['params'].get('vgs_th_V') or {}
    return p.get('typ') or ((p['min']+p['max'])/2 if 'min' in p and 'max' in p else p.get('min',p.get('max')))


@lru_cache(maxsize=8)
def typical_share(name):
    """The median of typ / max over the MOSFETs that print both: the typical value of one that prints the maximum only."""
    rows = [p for r in _mosfets() if (p := r['params'].get(name)) and p.get('typ') and p.get('max')]
    return float(np.median([p['typ']/p['max'] for p in rows]))


@lru_cache(maxsize=1)
def _mosfets():
    return tuple(library.load(p) for p in sorted((library.ROOT/'mosfet').glob('*.json')))


@lru_cache(maxsize=1)
def leadless_ls():
    """(typ, lo, hi) in H of the source inductance in the makers' models of leadless packages."""
    v = [r['params']['ls_model_nH']['typ']*1e-9 for r in _mosfets() if 'ls_model_nH' in r['params'] and leadless(r)]
    return float(np.median(v)),min(v),max(v)


def leadless(record):
    return bool(LEADLESS.search((record.get('package') or {}).get('name') or ''))


def source_inductance(record):
    """((typ, lo, hi) in H, how it is known or None where the record gives it). A model's value counts for a leadless package only: one
    maker's models of TO-220 and TO-263 parts mostly carry the 0.47 nH of its leadless ones, a tenth of what sheets give for the leads."""
    said = _any(record,'ls_nH') or leadless(record) and _any(record,'ls_model_nH')
    if said:
        return (said*1e-9,)*3,None
    name = (record.get('package') or {}).get('name') or ''
    if leadless(record):
        return leadless_ls(),'source inductance as in the makers\' models of leadless packages'
    lo,hi = LEADED_LS
    how = f'source inductance {lo*1e9:g}-{hi*1e9:g} nH, the range of packages with leads'
    if re.search(r'SOT|TO-236|Micro3|SC-',name):
        how += ' (no value for so small a package is known: its short leads put it in the lower part)'
    return ((lo*hi)**.5,lo if name else leadless_ls()[1],hi),how


def _gate_test_volts(record):
    """The gate voltage of the sheet's charge test, or None."""
    p = record['params']
    said = [abs(float(m[1])) for k in ('qg_nC','qgs_nC','qgd_nC') if k in p for m in [re.search(r'V_?GS[\s=]*(?:0 to )?(-?[\d.]+) ?V',p[k]['cond'])] if m]
    return max(said+[10.]*('qg_10V_nC' in p),default=None)


def gate(record):
    """The switching numbers of a MOSFET record, or None where it does not give the charge between threshold and plateau, or Qgd."""
    p = record['params']
    vth,ciss = _threshold(record),_any(record,'ciss_pF')
    amps = next((a for k in ('qgs_nC','qg_nC','qg_10V_nC','vgs_plateau_V') if k in p for a in [condition(p[k],r'I_?DS?')] if a),None)
    qgd = _typical(record,'qgd_nC') or ('qgd_nC' in p and _any(record,'qgd_nC')*typical_share('qgd_nC'))
    if not (vth and ciss and amps and qgd):
        return None
    ciss *= 1e-12
    vpl = _typical(record,'vgs_plateau_V') or _typical(record,'v_plateau_V')
    test = _gate_test_volts(record)

    def bases():
        """(Q2 in C, how) from the closest statement to the farthest."""
        for k in ('qgs2_nC','qgs_th_pl_nC'):
            if _typical(record,k):
                yield _typical(record,k)*1e-9,'Qgs2'
        for a,b,how in (('qsw_nC','qgd_nC','Qsw - Qgd'),('qgs_nC','qg_th_nC','Qgs - Qg(th)')):
            if _typical(record,a) and _typical(record,b):
                yield (_typical(record,a)-_typical(record,b))*1e-9,how
        if vpl:
            yield ciss*(vpl-vth),'Ciss (Vplateau - Vth)'
        if _typical(record,'qgs_nC'):
            yield _typical(record,'qgs_nC')*1e-9-ciss*vth,'Qgs - Ciss Vth'
        if _any(record,'gfs_S'):
            yield ciss*amps/_any(record,'gfs_S'),'Ciss I / gfs'
    for q2,how in bases():
        dv = vpl-vth if vpl and vpl>vth else q2/ciss
        if q2>0 and (test is None or vth+dv<test):
            break
    else:
        return None
    times = {k:p[k] for k in ('tf_ns','tr_ns') if k in p}
    if 'turn-on' in times.get('tf_ns',{}).get('cond',''):
        times = {}                                      # the drain's fall as the switch turns ON
    cond = ' '.join(p[k]['cond'] for k in ('tf_ns','tr_ns','td_on_ns') if k in p) if times else ''
    vgs = re.search(r'V_?G(?:S|EN)\w*\s*=?\s*(?:0 ?→ ?)?(-?[\d.]+) V',cond)       # else the charge test's: one sheet drives its tests alike
    said = [m[0].strip() for m in (re.search(r'R_?G\w*(?:,ext|\(ext\))?\s*=?\s*[\d.]+ ?(?:ohm|Ω)?',cond),re.search(r'V_?G(?:S|EN)\w*\s*=?\s*-?[\d.]+ V',cond)) if m]
    tf,tr = (times[k].get('typ',times[k].get('max'))*1e-9 if k in times else None for k in ('tf_ns','tr_ns'))
    return Gate(record['mpn'],record.get('polarity','N'),vth,dv,q2,qgd*1e-9,_any(record,'rg_ohm'),*source_inductance(record),amps,tf,tr,
                ', '.join(said) or 'the sheet\'s gate drive',abs(float(vgs[1])) if vgs else test,how)


def output(record,side):
    """The Drive of a driver's or controller's gate output while it sinks or sources; None when the record has neither resistance nor current."""
    volts = next((v for k in SUPPLY.get(record['class'],()) if (v := _typical(record,k))),None)
    if record['class']=='gate_driver':
        try:
            o = gate_driver.output(record,side)
        except (KeyError,ValueError):
            return None
        time = 'rise_time_ns' if side=='source' else 'fall_time_ns'
        t,v0 = _typical(record,time),_typical(record,'switching_supply_V') or volts
        a,b = t and gate_driver.span(record,time) or (.1,.9)
        return Drive(o['ohm'],o['limit'],volts,(b-a)*v0/(t*1e-9) if t and v0 else None)
    ohms,amps = CONTROLLER_OUT[side]
    ohm = next((_any(record,k) for k in ohms if k in record['params']),None)
    limit = next((_any(record,k)*x for k,x in amps if k in record['params']),None)
    return None if ohm is None and limit is None else Drive(ohm or 0.,limit,volts)


def outputs(record):
    """{side: Drive} of a driver with both sides known (one side's stands for a missing other), else None. Equal for a part's packages."""
    o = {s:output(record,s) for s in ('sink','source')}
    return None if not any(o.values()) else {s:o[s] or o[t] for s,t in (('sink','source'),('source','sink'))}


@lru_cache(maxsize=1)
def library_gates():
    return tuple(g for r in _mosfets() if (g := gate(r)))


@lru_cache(maxsize=1)
def library_outputs():
    return tuple(o for kind in ('controller','gate_driver') for p in sorted((library.ROOT/kind).glob('*.json')) if (o := outputs(library.load(p))))


@lru_cache(maxsize=1)
def library_rg():
    """The median gate resistance in ohm of the MOSFETs that publish it."""
    return float(np.median([g.rg for g in library_gates() if g.rg is not None]))


@lru_cache(maxsize=1)
def library_drive():
    """{side: the Drive of the library's median resistance and supply}."""
    return {s:Drive(float(np.median([o[s].ohm for o in library_outputs()])),None,float(np.median([o[s].volts for o in library_outputs() if o[s].volts]))) for s in ('sink','source')}


def laws(g,amps):
    """The factor on V_plateau - V_th at `amps`: (velocity saturation, square law)."""
    x = amps/g.amps
    return x,x**.5


def driven(g,out,amps,ohm=(0.,0.),n=1,volts=None,ls=None):
    """[(current, voltage) at turn-off, the same at turn-on or None where the driver's supply does not reach the plateau] by the two laws,
    for n equal MOSFETs side by side that share the current and the driver. ohm: the board's resistance at turn-on and at turn-off."""
    rg = library_rg() if g.rg is None else g.rg
    ls = g.ls[0] if ls is None else ls
    off,on = (out['source'],out['sink']) if g.channel=='P' else (out['sink'],out['source'])       # a P-channel's gate is pulled up to turn it off
    supply = volts or on.volts or library_drive()['source'].volts
    rows = []
    for x in laws(g,amps/n):
        x = max(x,WEAK/FULL_SWING/g.dv)
        mid,plateau,q,qd = g.vth+g.dv*x/2,g.vth+g.dv*x,n*g.q2*x,n*g.qgd

        def edge(o,r,v_i,v_v):
            r += o.ohm+rg/n
            return tuple(max(t,c/o.limit if o.limit else 0.,dv/o.slew if o.slew else 0.) for t,c,dv in (((r*q+ls*amps/n)/v_i,q,g.dv*x),(r*qd/v_v,qd,0.)))
        rows.append((edge(off,ohm[1],mid,plateau),edge(on,ohm[0],supply-mid,supply-plateau) if supply>plateau else None))
    return rows


def sheet(g,amps,n=1,ls=None):
    """The same by the two laws from the sheet's fall and rise times, a current's edge at least what the source inductance alone takes of the
    voltage that drives the gate; or None. A gate voltage the sheet does not say leaves the turn-on without that least time."""
    ls = g.ls[0] if ls is None else ls
    rows = []
    for x in laws(g,amps/n) if g.tf else ():
        x = max(x,WEAK/FULL_SWING/g.dv)
        mid = g.vth+g.dv*x/2
        part = lambda t,v:t and (max(t/FULL_SWING*g.q2*x/(g.q2+g.qgd),ls*amps/n/v if v else 0.),t/FULL_SWING*g.qgd/(g.q2+g.qgd))       # noqa: B023
        rows.append((part(g.tf,mid),part(g.tr,g.volts-mid if g.volts and g.volts>mid else None)))
    return rows or None


def together(row):
    """(the current's turn-off and turn-on, all four parts, the two voltage parts) of one switching cycle; an unknown turn-on is taken as the
    turn-off."""
    off,on = row[0],row[1] or row[0]
    return off[0],on[0],sum(off)+sum(on),off[1]+on[1]


def _typ(rows):
    return tuple(np.exp(np.mean(np.log([together(r) for r in rows]),axis=0)))


def _spread(rows,quantiles=(0.,1.)):
    return np.quantile([together(r) for r in rows],quantiles,axis=0)


def commutate(fet,driver,amps,ohm=None,n=1,volts=None):
    """The Edges of a MOSFET that switches the current `amps`. fet, driver: their records, None where not known. ohm: the board's
    resistance in the gate's path (at turn-on, at turn-off), None where the path was not found. n: equal MOSFETs side by side. volts:
    the driver's supply on the board, else its sheet's."""
    g,out = fet and gate(fet),driver and outputs(driver)
    r = ohm or (0.,0.)
    r_said = '' if ohm is None else ', no resistor in the gate\'s path' if not any(r) else ' and '+(f'{r[0]:.3g} ohm' if r[0]==r[1] else f'{r[0]:.3g} ohm at turn-on, {r[1]:.3g} ohm at turn-off')+' on the board'
    supply = volts or out and out['source'].volts or library_drive()['source'].volts
    fed = f'{supply:g} V '+('supply on the board' if volts else 'supply, its sheet\'s' if out and out['source'].volts else 'supply, the library\'s median')
    if g:
        head = f'{g.mpn}: {g.q2*1e9:.2g} nC from threshold to plateau ({g.how} at {g.amps:g} A), Qgd {g.qgd*1e9:.2g} nC'
        scale = f'at {amps:.3g} A by the limits of a short and a long channel'
        rest = ''.join('; '+x for x in (out and not all(o.slew for o in out.values()) and 'the driver\'s own output edge is not published and not counted',
                                        g.rg is None and f'gate resistance not published, the library\'s median {library_rg():g} ohm taken',g.ls_how) if x)
        ends = [ls for ls in dict.fromkeys(g.ls[1:])]
        if out:
            typ = driven(g,out,amps,r,n,volts)
            rows = typ+[x for ls in ends for x in driven(g,out,amps,r,n,volts,ls)]
            what = ', '.join(f'{k} '+' and '.join(([f'{o.ohm:.2g} ohm'] if o.ohm else [])+([f'at most {o.limit:g} A'] if o.limit else [])) for k,o in out.items())
            return _edges(typ,_spread(rows),True,f"{head}, driven by {driver['mpn']} ({what}; {fed}){r_said}, {scale}{rest}")
        rows = [x for o in library_outputs() for ls in ends for x in driven(g,o,amps,r,n,volts,ls)]
        spread = _spread(rows,SHARE)
        typ = None if any(r) else sheet(g,amps,n)           # a resistor on the board: the sheet's gate drive is not the board's
        why = f'the driver\'s strength is not known: {100*SHARE[0]:.0f}-{100*SHARE[1]:.0f} % of the {len(library_outputs())} gate drives in the library'
        if typ:
            at = _spread(typ)
            spread = np.minimum(spread[0],at[0]),np.maximum(spread[1],at[1])
            times = ' and '.join(f'{k} {t*1e9:g} ns' for k,t in (('fall time',g.tf),('rise time',g.tr)) if t)
            return _edges(typ,spread,False,f"{head}; typical: the shares of Q2 and Qgd of the sheet's resistive-load {times} (voltage and current "
                          f"together; {g.drive}), {scale}; {why}{r_said}{rest}")
        return _edges(None,spread,False,f'{head}, {scale}; {why}{r_said}{rest}',np.median([together(x) for x in rows],axis=0))
    gates = library_gates()
    drive = out or any(r) and library_drive()
    rows = [_typ(x) for q in gates for x in [driven(q,drive,amps,r,n,volts) if drive else sheet(q,amps,n)] if x]
    lo,mid,hi = np.quantile(rows,(SHARE[0],.5,SHARE[1]),axis=0)
    return _edges(None,(lo,hi),False,f"no gate charge of the switch is known: {100*SHARE[0]:.0f}-{100*SHARE[1]:.0f} % of the library's {len(rows)} MOSFETs at {amps:.3g} A, "+
                  (f"driven by {driver['mpn'] if out else f'the median gate drive of the library'}{r_said}" if drive else "each from its sheet's rise and fall times and gate drive"),mid)


def over(edges,names):
    """The Edges of a switch whose name fits several records: the median of their typical times, the least and the largest."""
    if len(edges)==1:
        return edges[0]
    join = lambda k:Time(float(np.median([e[k].typ for e in edges])),min(e[k].lo for e in edges),max(e[k].hi for e in edges))
    return Edges(*map(join,range(4)),all(e.known for e in edges),f"AMBIGUOUS (variant): the board text names a family, not one part; the median and the range over {', '.join(names)}. "+edges[0].basis)


def _edges(typ,spread,known,basis,mid=None):
    t,(lo,hi) = _typ(typ) if typ else mid,spread
    if typ and not all(on for _,on in typ):
        basis += '; no turn-on time ('+('the driver\'s supply does not reach the plateau' if known else 'no rise time in the sheet')+'): the turn-off\'s taken'
    return Edges(*(Time(*(float(v[k]) for v in (t,lo,hi))) for k in range(4)),known,basis)
