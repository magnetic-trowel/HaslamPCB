# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
from test_m9b import I,D
from escape10 import fanout,plan,box,overlap
from evolve10 import recover,place,mutate,build,render,inspect,write
from audit10 import population,shortlist,guarded
from report10 import direction
from dataclasses import asdict


class Layout(TestCase):
    def test_package(self):
        for d in (I,D):
            part = build(d)['U1']
            phase,paths = fanout(part)
            self.assertEqual(len(paths),8 if d==I else 16)
            used = []
            for path in paths.values():
                x,y = path[-1][-1]
                shapes = [box(*a,*b,1) for a,b in path]+[box(x,y,x,y,3)]
                self.assertFalse(any(overlap(s,q) for s in shapes for q in used))
                used.extend(shapes)
        with self.assertRaises(ValueError):
            plan(((1,-1,0,.4,.3),(2,-1,.3,.4,.3)),0)

    def test_local(self):
        for d in (I,D):
            p = build(d)
            a = place(p,20)
            b = mutate(p,a,7)
            self.assertEqual(a,place(p,20))
            self.assertTrue(1<=sum(a[k]!=b[k] for k in a)<=4)
            for k in ('J1','J2'):
                self.assertEqual(a[k],b[k])

    @skipUnless(os.environ.get('HASLAM_KICAD_CLI'),'KiCad required')
    def test_repair(self):
        with TemporaryDirectory() as wd:
            path = Path(wd)/'test.kicad_pcb'
            for d in (I,D):
                p = build(d)
                pos = place(p,7000000)
                errors = []
                tracks,vias = recover(p,pos,7000000,.65,errors)
                self.assertTrue(errors)
                path.write_text(render(p,pos,'standard',tracks,vias))
                inspect(path,p,'standard')

    def test_replay(self):
        a = dict(screen=dict(filtered_V=.017,peak_A=2.43),reference=dict(filtered_V=.014))
        b = dict(screen=dict(filtered_V=.016,peak_A=2.5),reference=dict(filtered_V=.016))
        self.assertTrue(shortlist(a))
        self.assertFalse(shortlist(b))
        self.assertEqual(direction([('a','b')],dict(a=a,b=b),'filtered_V'),[0,1,0,1])

    def test_guard(self):
        def row(name,x):
            return dict(id=name,screen=dict(loss_W=x,filtered_V=x*.01),length_mm=10,vias=4)
        self.assertEqual(guarded([row('a',1),row('b',1.04),row('c',1.2)]),{'a','b'})

    def test_modified_board(self):
        with TemporaryDirectory() as wd:
            out = Path(wd)
            write(out/'run.json',dict(generations=1,count=1))
            row = dict(id='i00-000-0',sha256='stale')
            write(out/'i00-000.json',dict(choice=asdict(I),id='i00-000',generation=0,rows=[row,row]))
            (out/'i00-000-0.kicad_pcb').write_text('changed')
            with self.assertRaisesRegex(ValueError,'changed board'):
                population(out)
