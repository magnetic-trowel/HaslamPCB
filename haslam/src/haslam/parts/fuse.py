# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of a fuse that opens once (class `fuse`).

    python -m haslam.parts.fuse MPN --i 1.2 [--pulse 20 --us 100]

    drop(record, i_A)                 # mV (cold, hot): by the cold resistance, and by the one at the rated current (None if the record has no drop)
    melting(record, i_A, us)          # I2t of a square pulse over the melting integral of the record

A fuse warms as its current rises, so the drop lies between the two. The melting integral holds for pulses too short for heat to leave the element
(its cond says at what multiple of the rating it was taken). The record says neither how a hot board lowers the rating nor what repeated pulses do.
"""
import argparse
import sys

from . import library as partlib
from . import refuse

nominal = lambda v:v.get('typ',v.get('max'))


def drop(record,i_A):
    p = record['params']
    hot = nominal(p['drop_mV'])/p['rated_current_A']['typ'] if 'drop_mV' in p else None
    return i_A*nominal(p['resistance_mohm']),None if hot is None else i_A*hot


def melting(record,i_A,us):
    if 'i2t_A2s' not in record['params']:
        raise ValueError(f"{record['mpn']}: the record gives no melting integral")
    return i_A**2*us*1e-6/record['params']['i2t_A2s']['typ']


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--i',type=float,required=True,help='continuous current, A r.m.s.')
    ap.add_argument('--pulse',type=float,help='a square pulse of this current, A')
    ap.add_argument('--us',type=float,help='and this length, us')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'fuse'/partlib.filename(a.mpn))
    p = r['params']
    if a.i<=0 or (a.pulse is None)!=(a.us is None) or (a.us or 1)<=0:
        raise ValueError('a current above 0, and --pulse with a --us above 0')
    share = a.i/p['rated_current_A']['typ']
    cold,hot = drop(r,a.i)
    print(f"{share:.0%} of the rated {p['rated_current_A']['typ']:g} A{'' if share<=1 else ' ABOVE THE RATING'}")
    print(f'{cold:.3g} mV, {a.i*cold:.3g} mW cold'+('' if hot is None else f'; {hot:.3g} mV, {a.i*hot:.3g} mW as hot as at the rated current'))
    if a.pulse is not None:
        part = melting(r,a.pulse,a.us)
        print(f"{a.pulse**2*a.us*1e-6:.3g} A2s, {part:.0%} of the typical melting integral {p['i2t_A2s']['typ']:g} A2s ({p['i2t_A2s']['cond']}){'' if part<1 else ' OPENS'}")


if __name__=='__main__':
    sys.exit(main())
