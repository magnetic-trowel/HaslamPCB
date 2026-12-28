# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The output curves of the MOSFET records against RDS(on) of the table.

    python outputcheck.py [--all] [MPN ...]          (all transistor records without names)

VDS over ID of an output curve is an on-resistance only where the curve is straight. At the drain current of the table it is compared if the
curve is straight up to there, otherwise at the largest current up to which it is. What differs by more than the drawing can show is
listed, and in brackets whether the record says so in its ambiguities.
"""
import argparse
import re
import sys

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import library as partlib

STRAIGHT = .55           # of the current at VDS that flows at VDS/2: 0.5 for a line through zero, 0.55 where VDS/ID is 1.2 times the resistance at zero
LINE = .51               # the same for a point above the current of the table, where the bend itself must not count
FACTOR = 1.33            # against the typical value; a table without one is held against the maximum
SHOWN = .006             # of the voltage axis: a smaller difference in VDS cannot be read from the figure
SETTLED = {              # looked at: (part, row of the table): why it is not listed
    ('AON7544','rds_on_mohm'):'at the 20 A of the table the figure cannot decide, and at 88 A, where it could, the curve is no longer at the condition of the table',
}


def straight(points,current,bend=STRAIGHT):
    """(VDS, ID) of the curve at `current`, or at the largest current below it up to which the curve is straight; None if there is none."""
    v,i = np.abs(np.array(points,float)).T
    if not i[0]<=current:
        return None
    top = np.interp(current,i,v) if current<=i[-1] else v[-1]
    begin = max(v[0],top/200)
    for x in np.geomspace(top,begin,120) if top>begin else ():
        y = np.interp(x,v,i)
        if x/2>=v[0] and y>0 and np.interp(x/2,v,i)<=bend*y:
            return float(x),float(y)
    return None


def compare(rec):
    """[(key, curve, table current, (VDS, ID), mohm of the curve, table row, whether they disagree)]"""
    out = []
    curves = rec.get('curves',{})
    axis = max((abs(p[0]) for k,c in curves.items() if k.startswith('output_') for p in c['points']),default=0)
    for key,row in rec['params'].items():
        gate,drain = (re.search(p,row.get('cond','')) for p in (r'VGS (?:from )?-?([\d.]+) V',r'ID -?([\d.]+) (m?)A'))
        if not re.fullmatch(r'rds_on_(\w+_)?mohm',key) or 'TJ 25 C' not in row['cond'] or not gate or not drain:
            continue
        name = 'output_'+(f'{float(gate[1]):g}V' if float(gate[1])%1==0 else f'{float(gate[1]):g}'.replace('.','V'))
        if name not in curves:
            continue
        current = float(drain[1])*(1e-3 if drain[2] else 1)
        table = row.get('typ',row.get('max'))
        for limit,bend in ((current,STRAIGHT),(float('inf'),LINE)):       # a difference too small to be read at the current of the table may show further up the straight part
            at = straight(curves[name]['points'],limit,bend)
            if not at:
                break
            r = 1000*at[0]/at[1]
            wrong = not 1/FACTOR<r/table<FACTOR if 'typ' in row else r>table
            shown = abs(r-table)/1000*at[1]>SHOWN*axis
            if limit==current or wrong and shown:
                found = key,name,current,at,r,row,wrong and shown
            if not wrong or shown:
                break
        if at:
            out.append(found)
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('part',nargs='*')
    a.add_argument('--all',action='store_true',help='list what agrees too')
    a = a.parse_args(argv)
    for path in sorted((partlib.ROOT/'mosfet').glob('*.json')):
        rec = partlib.load(path)
        if a.part and rec['mpn'] not in a.part:
            continue
        for key,name,current,(v,i),r,row,wrong in compare(rec):
            settled = SETTLED.get((rec['mpn'],key)) if wrong else None
            if wrong and not settled or a.all:
                said = any({key,name}<=set(x['keys']) for x in rec.get('ambiguities',[]))
                where = f', read at {i:.3g} A' if i>1.001*current else '' if i>.999*current else f', straight only up to {i:.3g} A'
                print(f"{rec['mpn']} {key} {name} at {current:g} A{where}: {v:.3g} V, {r:.3g} mohm, table {row.get('typ')}/{row.get('max')}{' differs' if wrong else ''}{' (said)' if said else ''}{f' (settled: {settled})' if settled else ''}")


if __name__=='__main__':
    sys.exit(main())
