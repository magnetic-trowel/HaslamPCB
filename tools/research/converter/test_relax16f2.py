# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter
from types import SimpleNamespace as Obj
import unittest
import numpy as np
import shapely as sh
from relax16f2 import sections,visible,relax,plan,reinforce
from evolve16d import Track,guard


class Relaxation(unittest.TestCase):
    def test_sections_units_layer_and_return_correlation(self):
        # 1 mm wide, Kx = 3000 - 1000 A/m. Two triangles per layer.
        faces = np.array([[[0,0,1],[2,0,1],[0,1,1]],[[0,1,1],[2,0,1],[2,1,1]]],float)
        xyz = np.vstack((faces,faces-[0,0,1]))*.001
        mesh = Obj(sheet=np.full(4,.0005),thickness=np.full(4,35e-6),nets=['x']*4,xyz=xyz)
        factors = np.zeros((4,6,5))
        factors[:2,0,:2] = 1000*np.sqrt(.0005*1e-6)
        factors[2:,0,0] = 1000*np.sqrt(.0005*1e-6)
        src = Obj(factors=factors,volume=mesh.thickness*1e-6)
        field = dict(domain=Obj(mesh=mesh,top=1.),sources=src)
        currents = [3,-1,0,0,0]
        t = Track((0,.5),(2,.5),0,'x',1.)
        values = sections([t,t._replace(layer=1),t._replace(net='other')],field,
                          [dict(port_moment=np.outer(currents,currents))])
        np.testing.assert_allclose(values[:2],[2.,3.])
        self.assertIsNone(values[2])

    def test_visibility_and_width(self):
        obs = [(sh.box(18,18,20,21),0,'other',0.)]
        calls = Counter()
        a,b = (15.,19.),(23.,20.)
        edges,vias = visible('signal',a,[b],obs,.2,calls)
        self.assertEqual(calls['visibility'],1)
        self.assertFalse(vias)
        self.assertEqual(edges[0].a,a)
        self.assertEqual(edges[-1].b,b)
        self.assertTrue(all(guard(obs)(t)>=t.width-1e-7 for t in edges))
        self.assertTrue(any(t.a[0]!=t.b[0] and t.a[1]!=t.b[1] for t in edges))

    def test_inherited_congestion_and_adaptation(self):
        t = Track((15.,19.),(23.,19.),0,'supply',.2)
        obs = [(sh.Point(20.,19.6),2,'sense',.3)]
        parent = dict(intent=dict(section_A=[2.]),relax=1)
        c = plan(parent,[t],obs,'flow')
        self.assertGreater(c['pressure']['sense'],0)
        u = plan(dict(parent,pressure=c['pressure'],stalls=2),[t],obs,'flow')
        self.assertGreater(u['pressure']['sense'],c['pressure']['sense'])
        self.assertGreater(u['groups'],c['groups'])
        self.assertGreater(u['radius'],c['radius'])

    def test_neck_width(self):
        t = Track((13.,13.),(20.,13.),0,'rail',.2)
        obs = [(sh.Point(13.,13.6),2,'aux',.3)]
        ctx = dict(amps={t:2.},groups=1,calls=Counter())
        self.assertEqual(reinforce([t],obs,ctx,2.,['rail']),[t])
        result = reinforce([t],obs,ctx,2.,[])
        self.assertEqual(len(result),2)
        self.assertEqual(result[0].b,result[1].a)
        self.assertGreater(result[1].width,result[0].width)
        self.assertTrue(all(guard(obs)(v)>=v.width-1e-7 for v in result))

    def test_protected_bend_and_incremental_edit(self):
        a = Track((12.,15.),(15.,18.),0,'x',.4)
        b = Track((15.,18.),(21.,15.),0,'x',.4)
        c = Track((22.,22.),(23.,23.),1,'z',.3)
        ctx = dict(radius=4,amps={a:1.},calls=Counter())
        self.assertEqual(relax([a,b,c],[],[],ctx,['x']),[a,b,c])
        x,y,z = relax([a,b,c],[],[],ctx,[])
        self.assertIs(z,c)
        self.assertEqual(x.b,y.a)
        self.assertAlmostEqual(x.b[1],15.)
