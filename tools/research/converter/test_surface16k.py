# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later


from collections import Counter
import unittest
import numpy as np
from scipy import sparse
import shapely as sh
from shapely.affinity import rotate
from surface16k import patches,partition,restrict,surface,update,stats,EPS
from paths16k import chain_options,paths,Track,CLEAR,squares


class Surface(unittest.TestCase):
    def test_polygon(self):
        g = rotate(sh.box(2,3,9,8)-sh.box(3,4,6,5),22.5)
        a = np.zeros((12,12))
        j,i,f = patches(g.wkb,0,0,1,12,12)
        a[j,i] = f
        y,x = np.indices(a.shape)
        np.testing.assert_allclose(a,sh.area(sh.intersection(g,sh.box(x,y,x+1,y+1))),atol=1e-13)

    def test_parallel_plates(self):
        # Full coverage, insulating sides. Uniform field is exact, no fringing.
        grid = partition({('A','F.Cu'):sh.box(0,0,8,6),('B','B.Cu'):sh.box(0,0,8,6)},
                         .25,(0,0,8,6))
        for g,h in [(grid,.25),(restrict(grid),.5)]:
            C = surface(g,h,.8,4.2)
            np.testing.assert_allclose(C/(EPS*48*4.2/.8),[[1,-1],[-1,1]],rtol=1e-11)

    def test_subcell(self):
        def solve(x):
            g = partition({('A','F.Cu'):sh.box(2,1,2.08,9),('B','F.Cu'):sh.box(x,1,x+.08,9)},
                          .5,(0,0,10,10))
            return surface(g,.5,.8,4.2)[0,0]
        self.assertGreater(solve(3),solve(7))
        self.assertGreater(solve(7),0.)

    def test_update(self):
        a = sparse.eye(40,format='csc')*4
        b = np.arange(80.).reshape(40,2)
        level = object()
        update(a,b,'COLAMD',level)
        count = stats['updated']
        a,b = a.copy(),b.copy()
        a[2,2] += 1.
        b[7] += .5
        x = update(a,b,'COLAMD',level)
        self.assertEqual(stats['updated'],count+1)
        np.testing.assert_allclose(x,np.linalg.solve(a.toarray(),b))


class Paths(unittest.TestCase):
    def test_styles_alternate_even_when_seeds_do_not(self):
        from stream16h import plan
        records = {'k':dict(layout='p',metrics=Counter(),model={},intent={})}
        layouts = {'p':dict(name='p',stack='test',pour=False)}
        bank = dict(front=['k'],methods={'test':['k']})
        visits = []
        for index in (9,15,21):
            stats = dict(merit={'k':1},trials=Counter(),worker_s=Counter(),credit=Counter())
            job = ('q',{}, {},171301+101*index,None,'test',1.,False)
            action = plan(job,index,records,{},layouts,bank,stats,visits,[1.],(),7)
            self.assertEqual(action[1],'paths')
            self.assertEqual(action[0][4]['path_grade'],len(visits)==1)
            visits.append(dict(strategy='paths',parent='p'))

    def test_shift(self):
        t = Track((30.,30.),(40.,30.),0,'P',.25)
        wall = sh.LineString([(30.,29.6),(40.,29.6)])
        result = chain_options([t],[(wall,0,'Q',0.)],2.,True)
        self.assertEqual((result[0].a,result[-1].b),t[:2])
        self.assertLess(squares(result),squares([t]))
        self.assertTrue(any(e.width>1 and e.a[1]>30 for e in result))
        self.assertTrue(all(wall.distance(e.line())>=CLEAR+e.width/2 for e in result))

    def test_protected(self):
        t = Track((30.,30.),(40.,34.),0,'P',.25)
        self.assertEqual(paths([t],[],[],2.,{'P':1},['P'],Counter(),True),[t])
