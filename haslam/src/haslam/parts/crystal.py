# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of a quartz crystal or a ceramic resonator (classes `crystal` and `resonator`) in a Pierce oscillator.

    python -m haslam.parts.crystal MPN [--stray 3] [--c 18] [--gm 5]

    capacitors(record, stray_pF)          # pF of each of two equal capacitors to ground that give the load capacitance of the record
    gm_critical(record, load_pF, c0_pF)   # mA/V below which it does not start: 4.ESR.w^2.(C0 + CL)^2, with the largest ESR
    pulling(record, load_pF)              # ppm away from the nominal frequency at another load capacitance; needs C1 and C0
    amplitude_max(record, load_pF, c0_pF) # V, peak, across the crystal at the largest drive level

--stray is the capacitance of pins and tracks between the two pins, which adds to the two capacitors in series. An oscillator needs at least five times the
critical transconductance to start surely. C0 counts as its maximum, else as its typical value. Where the record has none, the command prints bounds only: the
critical transconductance is higher, and the margin and the voltage are lower, than with C0 = 0, so nothing passes.
"""
import argparse
from math import pi,sqrt
import sys

from . import library as partlib
from . import refuse

most = lambda p:p.get('max',p.get('typ'))
nominal = lambda p:p.get('typ',p.get('max'))


def need(record,key):
    if key not in record['params']:
        raise ValueError(f"{record['mpn']}: the record gives no {key}")
    return record['params'][key]


def load(record):
    """pF between the pins: the rated load of a crystal, or the two built-in capacitors of a resonator in series."""
    c = nominal(need(record,'load_capacitance_pF'))
    return c/2 if record['class']=='resonator' else c


def omega(record):
    return 2*pi*nominal(need(record,'frequency_Hz'))


def shunt(record):
    return most(need(record,'shunt_capacitance_pF'))


def capacitors(record,stray_pF=0.):
    if record['class']=='resonator':
        raise ValueError(f"{record['mpn']}: a resonator has its capacitors inside")
    c = load(record)
    if not 0<=stray_pF<c:
        raise ValueError(f"{record['mpn']}: a stray capacitance of {stray_pF:g} pF leaves nothing of the load of {c:g} pF")
    return 2*(c-stray_pF)


def gm_critical(record,load_pF,c0_pF=None):
    return 4*need(record,'esr_ohm')['max']*(omega(record)*((shunt(record) if c0_pF is None else c0_pF)+load_pF)*1e-12)**2*1e3


def pulling(record,load_pF):
    c1,c0 = nominal(need(record,'motional_capacitance_fF'))*1e-3,nominal(need(record,'shunt_capacitance_pF'))
    return c1/2*(1/(c0+load_pF)-1/(c0+load(record)))*1e6


def amplitude_max(record,load_pF,c0_pF=None):
    return sqrt(2*need(record,'drive_level_uW')['max']*1e-6/need(record,'esr_ohm')['max'])/(omega(record)*((shunt(record) if c0_pF is None else c0_pF)+load_pF)*1e-12)


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--stray',type=float,default=0.,help='pF between the two pins')
    ap.add_argument('--c',type=float,help='pF of each of the two capacitors on the board')
    ap.add_argument('--gm',type=float,help='transconductance of the oscillator, mA/V')
    a = ap.parse_args(argv)
    for what,value,least,unit in (('stray capacitance',a.stray,0,'pF'),('capacitance',a.c,1e-3,'pF'),('transconductance',a.gm,1e-9,'mA/V')):
        if value is not None and not value>=least:
            raise ValueError(f'a {what} of {value:g} {unit} is refused')
    r = next((partlib.load(p) for k in ('crystal','resonator') if (p := partlib.ROOT/k/partlib.filename(a.mpn)).exists()),None)
    if r is None:
        raise ValueError(f'no such record: {a.mpn}')
    if r['class']=='crystal' and 'load_capacitance_pF' in r['params']:
        print(f"{capacitors(r,a.stray):.3g} pF to ground at either pin give the rated load of {load(r):g} pF with {a.stray:g} pF stray")
    if a.c is not None and r['class']=='resonator':
        raise ValueError(f'{a.mpn}: a resonator has its capacitors inside')
    c = load(r)+a.stray*(r['class']=='resonator') if a.c is None else a.c/2+a.stray
    if a.c is not None:
        print(f'load {c:.3g} pF'+(f', {pulling(r,c):+.1f} ppm' if {'motional_capacitance_fF','shunt_capacitance_pF','load_capacitance_pF'}<=r['params'].keys() else ''))
    known = 'shunt_capacitance_pF' in r['params']
    c0 = shunt(r) if known else 0.
    gm = gm_critical(r,c,c0)
    print(f"critical transconductance {'' if known else 'above '}{gm:.3g} mA/V with the largest ESR of {r['params']['esr_ohm']['max']:g} ohm"
          +(f' and C0 of {c0:g} pF' if known else '; the record gives no C0, so this is only a bound'))
    if a.gm is not None:
        print(f"margin {'' if known else 'below '}{a.gm/gm:.1f}{' TOO SMALL, 5 is needed' if a.gm<5*gm else '' if known else ', NOT DECIDED without C0; 5 is needed'}")
    if 'max' in r['params'].get('drive_level_uW',{}):
        print(f"{'at most' if known else 'less than'} {amplitude_max(r,c,c0):.2g} V peak across it for {r['params']['drive_level_uW']['max']:g} uW")
    return 0


if __name__=='__main__':
    sys.exit(main())
