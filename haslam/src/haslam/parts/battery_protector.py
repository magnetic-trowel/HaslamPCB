# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which current opens a battery protector (class `battery_protector`), and after how long.

    python -m haslam.parts.battery_protector MPN [--rds 25 [--rds-max 35]] [--fets 2] [--shunt 0] [--amps 3 [--ms 5]]

    trip(record, kind, rds, rds_max, fets, shunt)     # kind: one of KINDS
    outcome(record, amps, ms, rds, ...)               # what a discharge current of that length does: 'holds', 'may open' or 'opens', and on what that rests
    largest_path(record, amps)                        # mohm between ground and sense pin at which amps does not trip, and at which temperature

A protector with external MOSFETs compares the voltage across them, rds being the resistance of ONE in mohm at the gate voltage the cell gives
and at its temperature, `fets` how many in series (the usual two, charge and discharge) and shunt what else lies between the ground and the
sense pin. rds is the lowest resistance to expect and rds_max the highest: the part holds below the least threshold over the highest
resistance and opens above the largest threshold over the lowest. A protector with the switch inside has its thresholds in amperes
and takes no rds. A limit the sheet does not print stays None: no spread is made up.

Limits over temperature (`discharge_overcurrent_over_temp_V`) are used where the sheet prints them. Most sheets print limits at 25 C only: every
answer names the temperature of its limits, and at another one the threshold may lie outside them.
A level without a least value (short circuit, second overcurrent) is taken to lie above the first overcurrent level, so it holds up to the
current which that one holds and no further; the answer says so where it rests on this.
"""
import argparse
import re
import sys

from . import library as partlib
from . import refuse

KINDS = ('discharge_overcurrent','discharge_overcurrent_2','short_circuit','charge_overcurrent')
DELAY = {'short_circuit':('short_circuit_delay_us',1e-3)}               # the others: <kind>_delay_ms


def limits(p,scale=1.):
    """(least, typical, largest) magnitude of a parameter; None for what is not printed."""
    if any(p.get(k,0)<0 for k in partlib.NUMBERS):                     # a charge current is printed negative
        p = {new:-p[old] for new,old in (('min','max'),('typ','typ'),('max','min')) if old in p}
    return tuple(None if p.get(k) is None else p[k]*scale for k in ('min','typ','max'))


def temperature(p):
    """The temperature at which a parameter holds, as its cond names it."""
    found = re.search(r'(-?\d+ to )?-?\d+ C\b',p.get('cond',''))
    return found[0] if found else 'a temperature not stated'


def level(record,kind):
    """Name of the parameter with the threshold: the limits over temperature where the sheet prints them."""
    key = kind+('_A' if partlib.protector_switch(record)=='internal' else '_V')
    wide = f'{key[:-2]}_over_temp{key[-2:]}'
    return wide if wide in record['params'] else key


def path(record,rds,rds_max,fets,shunt):
    """(lowest, highest) resistance between ground and sense pin in ohm; None for a switch inside the part."""
    if partlib.protector_switch(record)=='internal':
        if rds is not None or rds_max is not None or shunt:
            raise ValueError(f"{record['mpn']}: the switch is inside the part and its thresholds are in amperes, give no resistance")
        return None
    if rds is None or not rds>0:
        raise ValueError(f"{record['mpn']}: the on-resistance of the external MOSFETs is needed, above 0 mohm")
    if fets<1 or shunt<0 or rds_max is not None and rds_max<rds:
        raise ValueError(f"{record['mpn']}: at least one MOSFET, no negative shunt, and rds_max not below rds")
    return (rds*fets+shunt)*1e-3,((rds_max or rds)*fets+shunt)*1e-3


def trip(record,kind='discharge_overcurrent',rds=None,rds_max=None,fets=2,shunt=0.):
    """dict(holds_A, typ_A, opens_A, at, delay_ms, delay_at): no trip up to holds_A, a trip from opens_A on, at the temperature `at`; None where the sheet prints no such limit."""
    if kind not in KINDS:
        raise ValueError(f'{kind}: one of '+', '.join(KINDS))
    r = path(record,rds,rds_max,fets,shunt)
    key = level(record,kind)
    if key not in record['params']:
        raise ValueError(f"{record['mpn']}: the record has no {key}")
    lo,typ,hi = limits(record['params'][key])
    if r is not None:
        lo,typ,hi = lo and lo/r[1],typ and typ/((r[0]+r[1])/2),hi and hi/r[0]
    name,scale = DELAY.get(kind,(kind+'_delay_ms',1.))
    delay = record['params'].get(name,{})
    return dict(holds_A=lo,typ_A=typ,opens_A=hi,at=temperature(record['params'][key]),delay_ms=limits(delay,scale),delay_at=temperature(delay))


def outcome(record,amps,ms=None,rds=None,rds_max=None,fets=2,shunt=0.):
    """What a discharge current does when it flows for ms (None: for good): dict(answer, basis).

    answer is 'holds', 'may open' (also where the sheet leaves a limit open) or 'opens'; basis lists the temperature of each limit used and
    what was assumed. The answer holds at those temperatures only.
    """
    if not amps>=0:
        raise ValueError('a discharge current is positive; for a charge current use trip(record, "charge_overcurrent", ...)')
    if ms is not None and not ms>=0:
        raise ValueError('a time below 0 ms')
    found,basis,first = [],[],None
    for kind in ('discharge_overcurrent','discharge_overcurrent_2','short_circuit'):
        name = kind.replace('_',' ')
        if level(record,kind) not in record['params']:
            if kind!='discharge_overcurrent_2':                        # only some parts have this one
                found.append('may open')
                basis.append(f'{name}: no level in the record')
            continue
        t = trip(record,kind,rds,rds_max,fets,shunt)
        least,_,most = t['delay_ms']
        if kind=='discharge_overcurrent':
            first = t['holds_A']
        if t['holds_A'] is not None and amps<=t['holds_A']:
            found.append('holds')
            basis.append(f"{name}: level at {t['at']}")
        elif ms is not None and least is not None and ms<=least:
            found.append('holds')
            basis.append(f"{name}: delay at {t['delay_at']}")
        elif t['holds_A'] is None and first is not None and amps<=first:
            found.append('holds')
            basis.append(f'{name}: no least level printed, assumed to lie above the overcurrent level, which holds')
        elif t['opens_A'] is not None and amps>=t['opens_A'] and (ms is None or most is not None and ms>=most):
            found.append('opens')
            basis.append(f"{name}: level at {t['at']}"+(f", delay at {t['delay_at']}" if ms is not None else ''))
        else:
            found.append('may open')
            basis.append(f"{name}: between the limits or a limit not printed, level at {t['at']}"+(f", delay at {t['delay_at']}" if ms is not None else ''))
    return dict(answer='opens' if 'opens' in found else 'may open' if 'may open' in found else 'holds',basis=basis)


def largest_path(record,amps):
    """(mohm, temperature): the highest resistance between ground and sense pin, hot MOSFETs and all, at which a discharge of amps does not trip with the protector at that temperature."""
    if partlib.protector_switch(record)=='internal':
        raise ValueError(f"{record['mpn']}: the switch is inside the part")
    p = record['params'].get(level(record,'discharge_overcurrent'),{})
    lo = limits(p)[0]
    if lo is None or not amps>0:
        raise ValueError(f"{record['mpn']}: the record has no least discharge_overcurrent_V" if lo is None else 'a current above 0 is needed')
    return lo/amps*1e3,temperature(p)


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    for k in ('rds','rds-max','amps','ms'):
        ap.add_argument('--'+k,type=float)
    ap.add_argument('--shunt',type=float,default=0.)
    ap.add_argument('--fets',type=int,default=2)
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'battery_protector'/partlib.filename(a.mpn))
    how = dict(rds=a.rds,rds_max=a.rds_max,fets=a.fets,shunt=a.shunt)
    say = lambda v,unit:'not printed' if v is None else f'{v:.3g} {unit}'
    for kind in KINDS:
        if level(r,kind) not in r['params']:
            if kind!='discharge_overcurrent_2':
                print(f"{kind.replace('_',' ')}: not in the record")
            continue
        t = trip(r,kind,**how)
        print(f"{kind.replace('_',' ')}, protector at {t['at']}: holds to {say(t['holds_A'],'A')}, typically opens at {say(t['typ_A'],'A')}, opens from {say(t['opens_A'],'A')}; "
              f"delay {', '.join(n+' '+say(v,'ms') for n,v in zip(('least','typical','largest'),t['delay_ms']))}"+(f" at {t['delay_at']}" if any(v is not None for v in t['delay_ms']) else ''))
    if a.amps is not None:
        o = outcome(r,a.amps,a.ms,**how)
        print(f"{a.amps:g} A"+(f' for {a.ms:g} ms' if a.ms is not None else '')+f": {o['answer']} ({'; '.join(o['basis'])})")


if __name__=='__main__':
    sys.exit(main())
