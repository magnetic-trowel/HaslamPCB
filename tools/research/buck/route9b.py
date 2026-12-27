# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed integrated routing control to exercise the M10 handoff, in mm."""
from pathlib import Path
import json
from circuit9 import board
from catalog9b import build,records,STACKS,Choice


def routed(parts,stack,rail=.55):
    pos = dict(U1=(35,30),L1=(41,32),J1=(22,30.25),J2=(52,32),
               C1=(29,26.5),C2=(29,28.9),C3=(29,31.6),C4=(29,34),
               C5=(32.8,27),C6=(46.5,30.5),C7=(46.5,33.5),
               C13=(38.6,29.1),C14=(37.4,25.5),R7=(31,23),R8=(33.8,23),
               R1=(33.1,14.5),R2=(34.7,17),R3=(36.3,20))
    if set(pos)!=set(parts) or parts['U1']['mpn']!='TPS62933DRLR' or parts['U1']['pins']['1']:
        raise ValueError('routing control requires integrated 500 kHz and all six bank sites')
    nets = records(parts)['nets']
    code = {name:i for i,name in enumerate(sorted(nets),1)}
    lines = [board(parts,nets,positions=pos,**STACKS[stack]).rstrip()[:-1]]

    def wire(net,w,*points,layer='F.Cu'):
        for (x,y),(u,v) in zip(points,points[1:]):
            if (x,y)!=(u,v):
                lines.append(f' (segment (start {x} {y}) (end {u} {v}) (width {w}) '
                             f'(layer "{layer}") (net {code[net]}))')

    def ground(x,y):
        lines.append(f' (via (at {x} {y}) (size 0.65) (drill 0.3) '
                     f'(layers "F.Cu" "B.Cu") (net {code["GND"]}))')
        wire('GND',rail,(x,y),(x,32),layer='B.Cu')

    wire('GND',rail,(24,32),(56,32),layer='B.Cu')
    for x,y,u,v in [(24,30.25,24,32.4),(47.975,30.5,47.975,29),
                    (47.975,33.5,47.975,35),(54,32,56,32),(33.8,27,33.8,28.25),
                    (34.6,23,34.6,24),(37.1,20,38,20),(38.2,25.5,39.2,25.5)]:
        wire('GND',.3,(x,y),(u,v))
        ground(u,v)
    wire('GND',rail,(30.475,26.5),(30.475,28.9))
    wire('GND',rail,(30.475,31.6),(30.475,34))

    for x,y in [(30.475,27.7),(30.475,32.8),(34.26,32)]:
        ground(x,y)
    wire('GND',.25,(34.26,30.75),(34.26,32))
    wire('VIN',rail,(20,30.25),(20,27.7),(27.525,27.7))
    wire('VIN',rail,(27.525,26.5),(27.525,34))
    wire('VIN',min(rail,.34),(27.525,30.25),(33.5,30.25))
    wire('VIN',.22,(33.5,30.25),(34.26,30.25))
    wire('VIN',.25,(31.8,27),(31.8,30.25))
    wire('VIN',.2,(27.525,26.5),(27.525,23),(30.2,23))
    wire('EN',.2,(31.8,23),(33,23))
    wire('EN',.2,(32.8,23),(32.8,29.75),(34.26,29.75))
    wire('SW',.25,(35.74,30.75),(35.74,31.5))
    wire('SW',rail,(35.74,31.5),(39.815,31.5),(39.815,32))
    wire('SW',.25,(39.6,29.1),(39.6,31.5))
    wire('BOOT',.2,(35.74,30.25),(37.6,30.25),(37.6,29.1))
    wire('SS',.2,(35.74,29.75),(36.6,29.75),(36.6,25.5))
    wire('FB',.2,(35.74,29.25),(35.5,29.25),(35.5,17))
    wire('DIV',.2,(33.9,17),(33.9,14.5))
    wire('OUT',.2,(32.3,14.5),(32.3,12),(44,12),(44,32))
    wire('OUT',rail,(42.185,32),(50,32))
    wire('OUT',rail,(45.025,30.5),(45.025,33.5))
    return '\n'.join(lines+[')','']).replace('F.SilkS','F.Fab')


if __name__=='__main__':
    import sys
    directory = Path(sys.argv[1])
    d = Choice(**json.loads((directory/'circuit.json').read_text())['choice'])
    for stack in STACKS:
        (directory/(stack+'-routed.kicad_pcb')).write_text(routed(build(d),stack))
