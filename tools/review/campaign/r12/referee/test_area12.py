# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservation and independent analytic checks for area12.py."""
import unittest
from types import SimpleNamespace as NS
import numpy as np
import shapely as sh
import area12 as a

def mesh(step=.5):
    nx, ny = int(6/step), int(4/step)
    z = NS(x0=0.,y0=0.,pitch=step,ny=ny,nx=nx,
           lab=np.zeros((2,ny,nx), int), layers=[NS(t=.035,name=k) for k in ("F","B")], vias=[])
    z.bars = lambda l,o: (np.full((ny-int(o=="y"),nx-int(o=="x")),step),1.)
    return z

class ClippedTests(unittest.TestCase):
    def test_uniform_exact_and_hole(self):
        shape = sh.Polygon([(.3,.2),(5.8,.31),(5.6,3.6),(.31,3.5)]).difference(sh.box(2.25,1.51,3.6,2.55))
        for step in (.5,.25,.125):
            m=mesh(step);g=a.Geometry(m,shape)
            self.assertAlmostEqual(float(g.area.sum()),shape.area,places=11)
            self.assertTrue(np.any(g.area==0))
            h=12.; target=7.3
            q=np.broadcast_to(g.area*1e-6*h*target,(1,*m.lab.shape))
            t=a.solve(m,g,[1.5],h,q)[0]
            self.assertAlmostEqual(t["rise_K"],target,places=8)
            self.assertAlmostEqual(t["released_W"],2*h*target*shape.area*1e-6,places=11)

    def test_uncut_native_and_via(self):
        m=mesh()
        m.cell=lambda x,y:(int(y/m.pitch),int(x/m.pitch))
        m.vias=[NS(x=3.,y=2.,layers=[0,1],drill=.28)]
        g=a.Geometry(m,sh.box(0,0,6,4))
        q=np.zeros_like(m.lab,dtype=float);q[0,2,4]=.015
        T=a.solve(m,g,[1.15],10.,[q])[0]
        original=a.th.Thermal(m,[1.15],h=10.,substrate=g.active)
        self.assertAlmostEqual(T["rise_K"],float(original.solve(q).max()),places=7)

    def test_face_and_pad_coverage(self):
        m=mesh()
        g=a.Geometry(m,sh.box(.15,.19,5.25,3.5))
        self.assertAlmostEqual(g.faces("x")[2][0,1],.31)
        bm=NS(m=m,pads={"X":[("F",sh.box(0.,0.,1.,.5),NS(net="V"))]},fp_of={"X":NS(ref="R")},li={"F":0})
        m.nets=["V"]
        q,s=a.contacts(bm,g,{"R":1})
        self.assertAlmostEqual(s["R"],.85*.31)
        np.testing.assert_allclose(q[0,0,0,:2],[.35/.85,.5/.85])
        np.testing.assert_allclose(q[1,0,0,:2],[.5,.5])

    def test_heat_outside_center(self):
        m=mesh();g=a.Geometry(m,sh.box(.42,.1,5.25,3.5))
        end=lambda i:(np.array([0]),np.array([0]),np.array([i]))
        pair=NS(n=NS(m=m),a=end(0),b=end(1))
        q=a.dissipate(g,pair,np.array([3.]))
        self.assertGreater(q[0,0,0,0],0.)
        np.testing.assert_allclose(q.sum(axis=(1,2,3)),3.)
        with self.assertRaises(ArithmeticError):a.dissipate(a.Geometry(m,sh.box(1.4,0.,5.25,3.5)),pair,np.array([3.]))

    def test_disjoint_fragment_refusal(self):
        with self.assertRaises(ValueError):
            a.Geometry(mesh(),sh.union_all([sh.box(.1,.1,.2,.2),sh.box(.3,.3,.4,.4)]))

if __name__=="__main__":unittest.main()
