# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of a resettable fuse, a polymer PTC (class `resettable_fuse`).

    python -m haslam.parts.resettable_fuse MPN --i 0.4 [--t 60] [--v 12]

    hold(record, t_C)                 # A that it carries without tripping in still air at t_C, from the derating points of the record
    tripped(record, v_V)              # A that still flows after it tripped, at v_V across it

Tripped, it holds its own temperature: it draws the power of the record whatever the voltage. The drop lies between a new part of least resistance
and the highest resistance an hour after it tripped or was soldered. The hold current is that of the maker's test board.
"""
import argparse
import sys

from . import library as partlib
from . import refuse


def hold(record,t_C):
    if 'ihold_vs_temperature' not in record.get('curves',{}):
        raise ValueError(f"{record['mpn']}: the record gives no hold current against temperature")
    return partlib.interpolate(record,'ihold_vs_temperature',t_C)


def tripped(record,v_V):
    p = record['params']
    if not 0<v_V<=p['rated_V']['max']:
        raise ValueError(f"{record['mpn']}: {v_V:g} V is outside 0 to the rated {p['rated_V']['max']:g} V")
    if 'pd_W' not in p:
        raise ValueError(f"{record['mpn']}: the record gives no power when tripped")
    return p['pd_W'].get('typ',p['pd_W'].get('max'))/v_V


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--i',type=float,required=True,help='continuous current, A r.m.s.')
    ap.add_argument('--t',type=float,help='temperature of the air, C; without it that of the hold current itself')
    ap.add_argument('--v',type=float,help='voltage across the part after it tripped, V')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'resettable_fuse'/partlib.filename(a.mpn))
    p = r['params']
    if a.i<=0:
        raise ValueError('a current above 0')
    may,where = (p['ihold_A']['typ'],p['ihold_A']['cond']) if a.t is None else (hold(r,a.t),f'{a.t:g} C')
    print(f"holds {may:.3g} A at {where}, {a.i/may:.0%} used{'' if a.i<=may else ' MAY TRIP'}")
    new,used = p.get('resistance_mohm',{}).get('min'),p.get('r1_mohm',{}).get('max')
    print('drop '+' to '.join(f'{a.i*x:.3g} mV ({a.i**2*x:.3g} mW)' for x in (new,used) if x))
    if a.v is not None:
        print(f'tripped at {a.v:g} V: {tripped(r,a.v)*1e3:.3g} mA')


if __name__=='__main__':
    sys.exit(main())
