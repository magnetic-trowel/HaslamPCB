# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a gate driver record (class `gate_driver`) in a simulation.

    python -m haslam.parts.gate_driver MPN --qg 20 --qsw 6 --vplateau 3 --f 200 [--vdd 12] [--ron 0] [--roff 0] [--rg 1] [--cboot 0.1] [--duty 0.9]

    output(record, side)                    # the output as a source: ohm in series, at most `limit` ampere
    edge_ns(record, side, qsw, ...)         # time to move the switching charge at the plateau voltage
    loss(record, qg, f, ...)                # drive power, the part of it inside the chip, junction temperature
    bootstrap(record, qg, f, cboot, ...)    # ripple of the bootstrap capacitor and the margin to the high-side lockout
    dead_time(record, ...)                  # what remains of a dead time after delays and matching

An output is a resistance that cannot carry more than the published peak current. The resistance is fitted so that charging
switching_load_nF from switching_supply_V takes the published rise or fall time over the span its condition names; where the peak
current alone explains the time, or the sheet gives no time, rout_*_ohm is used. Typical values; charge in nC, frequency in kHz,
resistance in ohm. `assumed` lists what the record did not give. A supply or an ambient temperature outside the record is refused; a junction
above its limit is computed and flagged (`too_hot`). A record whose `control` is 'drain voltage' (a synchronous rectifier
controller) is refused by all but output(): it has no logic input and drives its gate at a voltage of its own. With `control` 'oscillator' the
frequency is that of the part's own oscillator, and so is the dead time. propagation_delay_on_ns and _off_ns are the delays to the rising and falling OUTPUT.
"""
import argparse
from math import log
import re
import sys

from . import library as partlib
from . import refuse
from .charger import typ

UNITS = dict(qg='total gate charge, nC',qsw='switching charge, nC',vplateau='plateau voltage, V',f='switching frequency, kHz',vdd='supply, V',ron='gate resistor of the turn-on, ohm',
             roff='gate resistor of the turn-off, ohm',rg='gate resistance of the transistor, ohm',cboot='bootstrap capacitor, uF',duty='on-time of the high side over the period',
             ta='ambient temperature, C',theta='junction to ambient of the board, K/W')
SIDES = {'source':('source_current_A','rout_high_ohm','rise_time_ns'),'sink':('sink_current_A','rout_low_ohm','fall_time_ns')}


def ramp_ns(ohm,limit,load_nF,v0,a,b):
    """Time for a source of v0 behind ohm, limited to `limit` ampere, to move load_nF from a to b (fractions of v0)."""
    knee = 1-ohm*limit/v0 if limit else -1.          # below this fraction the current limit holds
    t = 0.
    if limit and knee>a:
        t += load_nF*v0*(min(b,knee)-a)/limit
    if b>max(a,knee):
        t += ohm*load_nF*log((1-max(a,knee))/(1-b))
    return t


def span(record,key):
    """The part of the edge a rise or fall time covers, from its condition; None where the sheet does not say."""
    m = re.search(r'(\d+) to (\d+) %',record['params'][key]['cond'])
    return m and tuple(sorted(int(x)/100 for x in m.groups()))


def output(record,side):
    """dict(ohm, limit, how, assumed) of the output while it sources or sinks."""
    current,rout,time = SIDES[side]
    limit,ohm = typ(record,current),typ(record,rout)
    t,load,v0 = typ(record,time),typ(record,'switching_load_nF'),typ(record,'switching_supply_V')
    assumed = []
    if t and load:
        if v0 is None:
            s = record['params']['supply_V']
            v0 = s.get('typ',s.get('max'))
            assumed.append(f'the {time[:4]} time holds at {v0:g} V')
        ab = span(record,time)
        if ab is None:
            ab = (.1,.9)
            assumed.append(f'the {time[:4]} time spans 10 to 90 %')
        f = lambda r:ramp_ns(r,limit,load,v0,*ab)
        if f(1e-6)<t:
            lo,hi = 1e-6,1e4
            for _ in range(80):
                mid = (lo*hi)**.5
                lo,hi = (mid,hi) if f(mid)<t else (lo,mid)
            return dict(ohm=lo,limit=limit,how=time,assumed=assumed)
    if ohm is None and limit is None:
        raise ValueError(f"{record['mpn']}: neither an output resistance nor a peak current")
    if ohm is None:
        assumed.append(f'no {rout}: only the peak current limits')
    return dict(ohm=ohm or 0.,limit=limit,how=rout if ohm else current,assumed=assumed)


def driven(record):
    """Raise for a part that switches its MOSFET by itself, from the drain voltage."""
    if record.get('control')=='drain voltage':
        raise ValueError(f"{record['mpn']}: a synchronous rectifier controller, not a driver with a logic input: the drain voltage of its MOSFET switches the gate")


def edge_ns(record,side,qsw_nC,vplateau,vdd=None,rg_ext=0.,rg_fet=0.):
    """(ns, ampere) to move the switching charge with the gate held at the plateau voltage."""
    driven(record)
    o = output(record,side)
    vdd = supply(record,vdd)
    drive = vdd-vplateau if side=='source' else vplateau
    if drive<=0:
        raise ValueError(f'{vdd:g} V does not reach the plateau of {vplateau:g} V')
    i = drive/(o['ohm']+rg_ext+rg_fet) if o['ohm']+rg_ext+rg_fet else float('inf')
    i = min(i,o['limit'] or i)
    return qsw_nC/i,i


def supply(record,vdd=None):
    if vdd is None:
        s = record['params'].get('supply_V',{})
        vdd = s.get('typ',typ(record,'switching_supply_V') or s.get('max'))
        if vdd is None:
            raise ValueError(f"{record['mpn']}: the record names no supply to work at, give one (--vdd)")
        return vdd
    refuse.within(record,'a supply',vdd,'supply_V','V')
    refuse.within(record,'a supply',vdd,'supply_abs_max_V','V')
    return vdd


def loss(record,qg_nC,f_kHz,vdd=None,rg_on=0.,rg_off=0.,rg_fet=0.,ta=25.,theta=None,outputs=None):
    """Drive power of `outputs` outputs (default: all), each switching a gate of qg_nC at f_kHz."""
    driven(record)
    vdd = supply(record,vdd)
    refuse.ambient(record,ta)
    if f_kHz<=0 or qg_nC<0:
        raise ValueError(f"{record['mpn']}: the frequency must be above 0 kHz and the charge not negative")
    n = outputs or typ(record,'channels_count')
    gate = n*qg_nC*1e-9*vdd*f_kHz*1e3
    share = 0.
    for side,r in (('source',rg_on),('sink',rg_off)):          # each edge burns half the energy in the resistances in series
        o = output(record,side)['ohm']
        share += .5*(o/(o+r+rg_fet) if o+r+rg_fet else 1.)
    assumed = ['no logic input: f is the clock of its own oscillator (equations.clock_setting)']*(record.get('control')=='oscillator')
    iq = typ(record,'quiescent_uA')
    if iq is None:
        assumed.append('no quiescent current in the record: left out')
    boot = typ(record,'boot_quiescent_uA') or 0.
    chip = gate*share+vdd*((iq or 0.)+boot)*1e-6
    theta = theta if theta is not None else typ(record,'theta_ja_K_W')
    if theta is None:
        assumed.append('no theta_ja_K_W in the record: no junction temperature')
    tj = None if theta is None else ta+theta*chip
    return dict(gate_W=gate,chip_W=chip,tj_C=tj,too_hot=bool(refuse.hot(record,tj)),supply_A=gate/vdd+((iq or 0.)+boot)*1e-6,assumed=assumed)


def bootstrap(record,qg_nC,f_kHz,cboot_uF,vdd=None,duty=.9,vf=None,leakage_uA=0.):
    """The bootstrap capacitor over one on-time of the high side. vf is the diode drop: the record's on-chip diode without it."""
    P = record['params']
    if 'boot_supply_V' not in P:
        raise ValueError(f"{record['mpn']}: no bootstrap supply")
    vdd,assumed = supply(record,vdd),[]
    if vf is None:
        vf = typ(record,'boot_diode_vf_V')
        if vf is None:
            vf = .7
            assumed.append('external bootstrap diode of 0.7 V')
    i = leakage_uA
    for k in ('boot_quiescent_uA','boot_leakage_uA'):
        v = typ(record,k)
        if v is None:
            assumed.append(f'no {k} in the record: left out')
        i += v or 0.
    q = qg_nC+i*duty/f_kHz                                      # uA*ms = nC
    droop = q/cboot_uF*1e-3
    off = typ(record,'boot_uvlo_falling_V')
    low = vdd-vf-droop
    need = max(off or 0.,P['boot_supply_V'].get('min',0.))
    room = vdd-vf-need
    return dict(charge_nC=q,droop_V=droop,vboot_low_V=low,lockout_margin_V=None if off is None else low-off,cboot_min_uF=q/room*1e-3 if room>0 else None,assumed=assumed)


def dead_time(record,set_ns=None,edge_off_ns=0.,edge_on_ns=0.):
    """Time in ns with both gates off: the set dead time (or the driver's own) plus on-delay less off-delay, less the off edge, less the
    matching error (that of the turn-on where the sheet tells it from the turn-off: delay_matching_ns). The on edge adds to it: the other transistor conducts only after its gate has risen."""
    driven(record)
    if set_ns is not None and record.get('control')=='oscillator':
        raise ValueError(f"{record['mpn']}: no logic input, its own oscillator sets the dead time (dead_time_ns)")
    own = typ(record,'dead_time_ns')
    if set_ns is None and own is None:
        raise ValueError(f"{record['mpn']}: no dead time of its own, give set_ns")
    dt = max(set_ns or 0.,own or 0.)
    m = record['params'].get('delay_matching_ns',{})
    on,off = typ(record,'propagation_delay_on_ns') or 0.,typ(record,'propagation_delay_off_ns') or 0.
    shift = 0. if own and dt==own else on-off                  # the driver counts its own dead time between its outputs
    return dt+shift-m.get('max',m.get('typ',0.))-edge_off_ns+edge_on_ns


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    for k,d in (('qg',None),('qsw',None),('vplateau',None),('f',None),('vdd',None),('ron',0.),('roff',0.),('rg',0.),('cboot',.1),('duty',.9),('ta',25.),('theta',None)):
        ap.add_argument('--'+k,type=float,default=d,required=k in ('qg','f'),help=UNITS[k])
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'gate_driver'/partlib.filename(a.mpn))
    for side,ext in (('source',a.ron),('sink',a.roff)):
        o = output(r,side)
        print(f"{side}: {o['ohm']:.2f} ohm, at most {o['limit'] or float('inf'):g} A (from {o['how']})",*(f"assumed: {x}" for x in o['assumed']),sep='; ')
        if a.qsw and a.vplateau:
            t,i = edge_ns(r,side,a.qsw,a.vplateau,a.vdd,ext,a.rg)
            print(f'   {t:.1f} ns for {a.qsw:g} nC at {i:.2f} A')
    p = loss(r,a.qg,a.f,a.vdd,a.ron,a.roff,a.rg,a.ta,a.theta)
    print(f"drive {p['gate_W']*1e3:.0f} mW, {p['chip_W']*1e3:.0f} mW in the driver"+(f", TJ {p['tj_C']:.0f} C{refuse.hot(r,p['tj_C'])}" if p['tj_C'] is not None else ''),*p['assumed'],sep='; ')
    if 'boot_supply_V' in r['params']:
        b = bootstrap(r,a.qg,a.f,a.cboot,a.vdd,a.duty)
        print(f"bootstrap: {b['charge_nC']:.1f} nC a cycle, {b['droop_V']:.2f} V ripple on {a.cboot:g} uF, {b['vboot_low_V']:.1f} V at the end of the on-time",*b['assumed'],sep='; ')


if __name__=='__main__':
    sys.exit(main())
