# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
import numpy as np
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
from dataclasses import replace
from test_m9b import D
from joint10 import cases,build,evaluate,compensation_sweep
from real8c import currents
from pour10 import generate,fill,verify
from trade10 import project,skyline
from evolve10 import select
from pareto10 import prune
from return10 import Return
from shapely.geometry import box
from types import SimpleNamespace


class Joint(TestCase):
    def test_interval_pruning(self):
        rng = np.random.default_rng(7833)
        for n in (1,2,4,7):
            x = rng.integers(0,10,(120,n))
            e = rng.integers(0,3,x.shape)
            for radii in (e,np.zeros_like(e)):
                keep = prune(dict(enumerate(x)),dict(enumerate(radii)))
                self.assertEqual(keep,{i for i,v in enumerate(x-radii)
                    if not np.any(np.all(x+radii<=v,axis=1)&np.any(x+radii<v,axis=1))})
        with self.assertRaises(ValueError):
            prune({'x':[np.nan]})

    def test_return_across_slot(self):
        plan = Return('AGND','In1.Cu',((0,0),(6,0),(6,3),(0,3)),{'ADC':(2,1)},'ADC')
        shape = box(0,0,6,3)
        via = SimpleNamespace(net='AGND',x=2,y=1,size=.5,layers=('F.Cu','In1.Cu'))
        self.assertEqual(plan.verify([('AGND','In1.Cu',shape)],[via]),18)
        for void in (box(3,-1,4,4),box(4,1,4.5,1.5)):
            with self.assertRaisesRegex(ValueError,'broken return'):
                plan.verify([('AGND','In1.Cu',shape-void)],[via])
        with self.assertRaisesRegex(ValueError,'missing return stitch'):
            plan.verify([('AGND','In1.Cu',shape)],[])
    def test_pareto(self):
        data = dict(quiet=dict(loss_W=.9,filtered_V=.011,reasons=[]),
                    efficient=dict(loss_W=.7,filtered_V=.026,reasons=[]),
                    worse=dict(loss_W=.95,filtered_V=.032,reasons=[]))
        self.assertEqual(skyline(project(data,['loss_W','filtered_V'])),{'quiet','efficient'})
        self.assertEqual(skyline(project(data,['filtered_V'])),{'quiet'})
        with self.assertRaises(ValueError):
            project(data,['missing'])

    def test_selection(self):
        pool = [dict(id=k,rows=[dict(id=k+'-0',length_mm=20,vias=1,
                    screen=dict(loss_W=x,filtered_V=y,reasons=[]))])
                for k,x,y in [('a',.9,.01),('b',.95,.03),('c',.65,.04)]]
        self.assertEqual({i['id'] for i in select(pool,2)},{'a','c'})

    def test_generalized_constraint(self):
        rng = np.random.default_rng(447)
        for m in [9,10,11]:
            a = rng.normal(size=(8,m,m))
            z = a @ a.transpose(0,2,1)+np.eye(m)*(1+1j)
            feed,drive = rng.normal(size=(2,8))
            i,v = currents(z,feed,drive,False)
            j,w = currents(z,feed,drive,True)
            np.testing.assert_allclose(i,j,atol=1e-12)
            np.testing.assert_allclose(v,w,atol=1e-12)
            np.testing.assert_allclose(i[:,6:-1].sum(axis=1),i[:,-1],atol=1e-12)

    def test_more_outputs(self):
        for n in (3,4):
            d = replace(D,outputs=n)
            p = build(d)
            self.assertEqual(p['C16']['pins'],{'1':'OUT','2':'GND'})
            field = dict(R_ohm=np.eye(7+n)*.002,L_H=np.eye(7+n)*1e-9)
            results = evaluate(d,p,cases(d,field),128)
            self.assertEqual(len(results['cases']),27)
            self.assertTrue(all(len(v['currents_A'])==4+n for v in results['cases']))

    def test_compensation_reuse(self):
        d = replace(D,outputs=4)
        bounds = cases(d,dict(R_ohm=np.eye(11)*.002,L_H=np.eye(11)*1e-9))
        point = compensation_sweep()
        for value in (820,1200):
            choice = replace(d,series=value)
            args = choice,build(choice),bounds,128,False
            fresh = evaluate(*args)
            cached = evaluate(*args,point_solver=point)
            self.assertEqual(fresh,cached)

    @skipUnless(os.environ.get('HASLAM_KICAD_CLI'),'KiCad required')
    def test_return(self):
        d = replace(D,inputs=2,outputs=4)
        routes = generate(d,8300,1.)
        with TemporaryDirectory() as wd:
            path = Path(wd)/'check.kicad_pcb'
            area,_ = fill(path,d,routes,2.5)
            self.assertGreater(area,200)
            with self.assertRaisesRegex(ValueError,'broken return'):
                verify(path,routes[0],3.6)
