# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Analytic controls for fitted laminate conduction and source conservation."""
from unittest import TestCase
import numpy as np
from shapely.geometry import box
from thermal86 import Domain,Native,triangulate,conduction,operators,K_CU,K_FR4_IN
from mesh2 import Copper,Contact,Barrel,build


class ThermalTests(TestCase):
    def test_front_only(self):
        # Back laminate remains a cooling surface even without any back traces.
        foil = Copper('A',.000409,box(0,0,.004,.003),18e-6)
        mesh = build([foil],[Contact('U.1','A',.000409,box(.001,.001,.002,.002))],span=.0008)
        d = Domain(mesh,box(0,0,4,3),{'U':18})
        job = Native(d,triangulate(d.lines,d.outline,.4,holes=d.holes))
        self.assertTrue(d.foils[1].is_empty)
        grid,_ = job.solve_j(np.zeros(job.shape),[.01])
        self.assertAlmostEqual(job.h*(grid*job.p2).sum(),.01)

    def test_pad_altitude(self):
        from mesh2 import Mesh
        from bench86 import condition
        # A nearly flat contact triangle with the third vertex off center.
        a,b,c,d = [np.array(x) for x in [(0.,0.,0.),(.7,0.,0.),
                                           (.16,.0005,0.),(.3,-.4,0.)]]
        mesh = Mesh(np.array([[a,b,c],[b,a,d]]),np.ones(2),np.ones(2),(),
                    (-1,0),('VIN','VIN'))
        fitted = condition(mesh)
        self.assertEqual(len(fitted.xyz),4)
        self.assertIs(condition(fitted),fitted)
        self.assertEqual(fitted.pads.count(0),2)
        for tri in fitted.xyz:
            self.assertTrue(np.any(np.all(np.isclose(tri,[.16,0.,0.]),axis=1)))
        def area(m):
            a,b,c = m.xyz.transpose(1,0,2)
            return np.linalg.norm(np.cross(b-a,c-a),axis=1).sum()/2
        self.assertAlmostEqual(area(mesh),area(fitted))

    def test_slit(self):
        # Exact 1-D series conductance across two copper regions with a
        # laminate-only slit. Narrower than either thermal mesh pitch.
        for gap in (.04,.15,.35):
            g = box(0,0,4,1)
            slit = box(2-gap/2,0,2+gap/2,1)
            tri = triangulate([g.boundary,slit.boundary],g,.4)
            xy,f = tri.points,tri.simplices
            area,grads = operators(xy,f)
            metal = abs(xy[f].mean(1)[:,0]-2)>gap/2
            base = K_FR4_IN*.382e-3/2
            cu = K_CU*18e-6
            expected = 1/((4-gap)/(base+cu)+gap/base)
            hot = xy[:,0]==0
            free = ~hot & (xy[:,0]<4)
            for ref in (False,True):
                K = conduction(xy,f,area,grads,base+metal*cu,ref).toarray()
                t = hot.astype(float)
                t[free] = np.linalg.solve(K[free][:,free],-(K @ t)[free])
                self.assertAlmostEqual((K @ t)[hot].sum(),expected,places=10)

    def test_uniform_and_reciprocal(self):
        shape = box(0,0,.004,.003)
        foil = [Copper('A',z,shape,18e-6) for z in (.000009,.000409)]
        mesh = build(foil,[Contact('U.1','A',.000409,box(.001,.001,.002,.002))],
                     [Barrel('A',(.003,.0015),.000009,.000409,.00016,20e-6,8)],span=.0008)
        d = Domain(mesh,box(0,0,4,3),{'U':18})
        tri = triangulate(d.lines,d.outline,.4,holes=d.holes)
        a,b = [Native(d,tri,ref) for ref in (True,False)]
        np.testing.assert_allclose(a.K.toarray(),b.K.toarray(),atol=1e-11)
        for job in (a,b):
            power = np.broadcast_to(job.h*job.p2*30,job.shape)
            grid,part = job.solve_j(power,[0])
            np.testing.assert_allclose(grid,30,atol=1e-6)
            np.testing.assert_allclose(part,30,atol=1e-6)
            watts = np.arange(1,len(mesh.xyz)+1,dtype=float)
            watts *= .01/watts.sum()
            cells = (job.transfer @ watts).reshape(job.shape)
            u,p = job.solve_j(cells,[0])
            v,q = job.solve_j(cells*0,[.01])
            self.assertAlmostEqual(.01*p[0],watts @ (job.transfer.T @ v.ravel()),places=10)
            self.assertAlmostEqual(job.h*(u*job.p2).sum(),.01,places=10)
        updated = a.refine(watts,[.01])
        self.assertGreater(updated.shape[1],a.shape[1])
