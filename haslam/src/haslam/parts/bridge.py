# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a bridge rectifier record (class `bridge`): conduction loss, drop and junction temperature.

    python -m haslam.parts.bridge MPN --io 1 [--shape dc|sine] [--theta 60] [--ta 25]

    loss(record, io_A, shape)     # two diodes in series carry the output current: W, V, and what the forward voltage came from

shape is that of the current in the diodes: `dc` is flat (inductive filter), `sine` half waves (resistive load). Behind a capacitor the
current comes in short peaks: the loss is higher than either, and the command says so. The forward voltage is the curve of a typical diode
at 25 C where the record has one that reaches the peak, else the table value at vf_at_A, for currents up to that one only. Beyond both the command
refuses and says how far they go: nothing is extrapolated.
"""
import argparse
from math import pi,sin
import sys

from . import library as partlib
from . import refuse

STEPS = 90
SMOOTHED = 'behind a smoothing capacitor the current flows in short peaks and the loss is higher'


def forward(record,i_A):
    """(V, basis) of one diode at a current. Below the curve its lowest point is used, which is more than the diode drops there."""
    c = record.get('curves',{}).get('vf_vs_if')
    if c and i_A<=c['points'][-1][0]:
        return partlib.interpolate(record,'vf_vs_if',max(i_A,c['points'][0][0]),logx=True),'typical curve'
    p,at = record['params'].get('vf_V'),record['params'].get('vf_at_A')
    if p and at and i_A<=at['typ']:
        return p.get('max',p.get('typ')),f"table value at {at['typ']:g} A"
    raise refuse.beyond(record,'vf_V',i_A,'vf_vs_if' if c else None,'vf_at_A')


def loss(record,io_A,shape='dc'):
    """Conduction loss of the whole bridge at an average output current. With three phases too, two diodes conduct at any time."""
    refuse.within(record,'an output current',io_A,'io_avg_A','A')
    if shape=='dc':
        waves = [io_A]
    elif shape=='sine':
        waves = [io_A*pi/2*sin(pi*(k+.5)/STEPS) for k in range(STEPS)]
    else:
        raise ValueError(f'shape {shape}: dc or sine')
    try:
        forward(record,max(waves))
    except ValueError as e:
        if shape=='sine':
            raise ValueError(f'{e}; half waves of {io_A:g} A on average peak at {max(waves):.4g} A') from None
        raise
    drops = [forward(record,i) for i in waves]
    watt = sum(2*v*i for (v,_),i in zip(drops,waves))/len(waves)
    return dict(loss_W=watt,drop_V=2*max(v for v,_ in drops),peak_A=max(waves),basis=max(drops)[1])


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--io',type=float,required=True,help='average output current, A')
    ap.add_argument('--shape',choices=['dc','sine'],default='sine')
    ap.add_argument('--theta',type=float,help='K/W of the whole bridge on the board; without it no junction temperature is given')
    ap.add_argument('--ta',type=float,default=25.)
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'bridge'/partlib.filename(a.mpn))
    refuse.ambient(r,a.ta)
    x = loss(r,a.io,a.shape)
    print(f"loss {x['loss_W']:.2f} W, {x['drop_V']:.2f} V over two diodes at {x['peak_A']:.2f} A ({x['basis']}, 25 C); {SMOOTHED}")
    if a.theta:
        tj = a.ta+x['loss_W']*a.theta
        print(f'junction {tj:.0f} C{refuse.hot(r,tj)}')
    elif 'theta_K_W' in r['params']:
        print(f"thermal resistance of the record: {r['params']['theta_K_W'].get('typ',r['params']['theta_K_W'].get('max')):g} K/W ({r['params']['theta_K_W']['cond']})")


if __name__=='__main__':
    sys.exit(main())
