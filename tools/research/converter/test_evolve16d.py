# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M16d geometry, search and serialization regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from types import SimpleNamespace

from evolve16d import (ANGLES,Track,allocate,check_angles,extent,guard,profile,
                       render_angles,shapes,shortcut,transform,stitch,obstacles,
                       remove_redundant,flux)
from board15 import load,Return
import numpy as np
import shapely as sh


class Evolution(TestCase):
    def test_angles(self):
        from circuit9 import board
        from kit13 import library
        pad = dict(package='R',lands=[(1,1.5,0,.8,1.2)],pins={'1':'N'},value='x')
        with TemporaryDirectory() as d:
            path = Path(d)/'test.kicad_pcb'
            raw = board({'X':pad},['N'],positions={'X':(35,25)},header=library()['kicad_header'])
            self.assertEqual(len(ANGLES),16)
            for a in ANGLES:
                path.write_text(render_angles(raw,{'X':a}))
                b = load(path)
                check_angles(b,{'X':a})
                p = b.footprints[0].pads[0]
                np.testing.assert_allclose([p.x,p.y],transform((1.5,0),(35,25),a),atol=1e-6,rtol=0)
                _,g,_ = next(shapes(pad,(35,25),a))
                x,y,u,v = g.bounds
                np.testing.assert_allclose([u-x,v-y],extent((.8,1.2),a))

    def test_rf(self):
        self.assertEqual(profile([1,.1,1],[.2]*3,[.3,1,.3],0),(.3,1,.3))
        self.assertEqual(profile([1,.1,1],[.2]*3,[.3,1,.3],1),(.3,.3,.3))
        t = [Track((i,0),(i+1,0),0,'RF',w) for i,w in enumerate([1,.2,1])]
        self.assertEqual(allocate(t,[],[],{'RF':1},[],2,1,['RF']),t)
        self.assertCountEqual(shortcut(t,[],[],['RF']),t)

    def test_choke(self):
        a = Track((0,0),(3,4),0,'A',.2)
        b = Track((0,1),(3,5),0,'B',.2)

        r,s = allocate([a,b],[],[],dict(A=1,B=1),[['B',0,1,.1]],1.,0,[])
        self.assertGreater(s.width,r.width)
        self.assertLessEqual((s.width+r.width)/2+.2,.600001)

    def test_shortcut(self):
        a = Track((0,0),(0,1),0,'A',.2)
        b = a._replace(a=(0,1),b=(1,1))
        self.assertEqual(len(shortcut([a,b],[],[],[])),1)
        obs = [(sh.Point(.5,.5),0,'B',.1)]
        self.assertEqual(len(shortcut([a,b],obs,[],[])),2)
        self.assertEqual(len(shortcut([a,b],[],[(0,1,'A')],[])),2)

    def test_only_coincident_pad_edges(self):
        from mesh2 import Contact,Copper
        from board15 import align_contacts
        sheet = Copper('A',0.,sh.box(0,0,.01,.01))
        pad = Contact('P','A',0.,sh.box(0,0,.01+1e-17,.01))
        fixed, = align_contacts([sheet],[pad])
        self.assertTrue(fixed.shape.equals(sheet.shape))
        with self.assertRaises(ValueError):
            align_contacts([sheet],[Contact('P','A',0.,sh.box(0,0,.010001,.01))])

    def test_local_heat(self):
        tri = np.array([[[0.,0.,1.],[1.,0.,1.],[0.,1.,1.]],
                        [[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        domain = SimpleNamespace(mesh=SimpleNamespace(xyz=tri*.001,nets=('A','A')),top=1.)
        t = Track((0,0),(1,0),0,'A',.2)
        data = flux(dict(domain=domain,element_peak=np.array([.1,.7])),[t,t._replace(layer=1)])
        self.assertEqual([x[-1] for x in data],[.1,.7])

    def test_contained(self):
        from evolve16d import redundant_tracks
        t = Track((0,0),(4,0),0,'A',1.)
        small = Track((1,0),(2,0),0,'A',.25)
        spur = small._replace(b=(2,.5))
        self.assertCountEqual(redundant_tracks([t,small,spur],[]),[t,spur])
        self.assertCountEqual(redundant_tracks([t,small],['A']),[t,small])

    def test_swap_and_pin_identity(self):
        from random import Random
        from evolve16d import move
        p = {k:dict(package='0603',lands=[(1,-.8,0,.8,.9),(2,.8,0,.8,.9)],
                    pins={'1':k+'1','2':k+'2'}) for k in ('A','B')}
        pos = {'A':(25,30),'B':(35,30)}
        traces = [Track((x+dx,30),(60-x+dx,y),0,k+str(i),.2)
                  for k,(x,y) in {'A':(25,24),'B':(35,36)}.items()
                  for i,dx in enumerate((-.8,.8),1)]
        after,angles,updated,moved,_ = move(p,pos,{},traces,[],None,{},Random(1),True,[])
        self.assertEqual(moved,['A','B'])
        self.assertEqual(after['A'],pos['B'])
        self.assertEqual(after['B'],pos['A'])
        for old,new in zip(traces,updated,strict=True):
            self.assertEqual(old[1:],new[1:])
            self.assertEqual(new.a[0],old.b[0])

    def test_parallel_return(self):
        from random import Random
        bus = Return('G','B.Cu',[(11,11),(20,11),(20,14),(11,14)],{'P':(13,12)},'P')
        v = [(13,12,'G')]
        t = [Track((13,10),(13,12),0,'G',.3)]
        obs = obstacles({}, {}, {},v,bus)
        new,holes = stitch(t,v,bus,obs,[],Random(1))
        self.assertEqual(len(new),2)
        self.assertEqual(len(holes),2)
        self.assertEqual(remove_redundant(new,holes,bus,[]),holes)
        self.assertEqual(remove_redundant(new,holes,None,['G']),holes)
