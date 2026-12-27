# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from unittest.mock import patch
from pathlib import Path
import numpy as np
from sample11 import samples,latin,FAB,PART,LANDS
from catalog9b import Choice
from decide11 import ambiguous,resolve
from searchadapt11 import changes,search
from optimize11 import THERMAL
from adaptfab11 import marking


def row(x,y=1.,z=50.):
    return dict(metrics=dict(loss_W=x,ripple_V=y,max_C=z),reasons=[])


class Samples(unittest.TestCase):
    def test_stratification(self):
        for bounds in (FAB,PART):
            rows = latin(bounds,32,10)
            self.assertEqual(rows,latin(dict(reversed(list(bounds.items()))),32,10))
            for k,(lo,hi) in bounds.items():
                self.assertEqual({int(32*(r[k]-lo)/(hi-lo)) for r in rows},set(range(32)))
        builds,cards = samples(18,5,32)
        self.assertEqual(builds,samples(18,5,8)[0])
        self.assertEqual(cards,samples(18,7,32)[1])
        self.assertNotEqual(cards,samples(19,5,32)[1])
        self.assertEqual(len({tuple(np.argsort([c.caps[i] for c in cards])) for i in range(len(LANDS))}),8)

    def test_devices(self):
        discrete = Choice('discrete',500,'562',4,4,1,820,68,'hot')
        integrated = Choice('integrated',500,'562',2,2,1,0,0,'internal')
        for draw in samples()[1]:
            c,caps,f = draw.parts(discrete)
            self.assertEqual(caps,dict(zip(LANDS,draw.caps)))
            self.assertIsNone(f)
            self.assertAlmostEqual(c.fs,400000+200000*draw.clock)
            self.assertEqual(draw.parts(integrated)[2],450000+100000*draw.clock)
            self.assertAlmostEqual(draw.network(discrete).series_R,820*draw.series)
            self.assertAlmostEqual(draw.network(discrete).shunt_C*1e12,68*draw.shunt)
        with self.assertRaises(ValueError):
            latin({'x':(2.,1.)},8,1)
        with self.assertRaises(ValueError):
            samples(parts=0)
        with self.assertRaises(ValueError):
            samples(fab={'x':(0,1)})

    def test_disputed_membership(self):
        coarse = {'a/x':row(1.),'b/x':row(1.001),'c/x':row(2.)}
        adaptive = dict(coarse,**{'b/x':row(.999)})
        self.assertEqual(ambiguous(coarse,adaptive,THERMAL),{'a','b'})
        seen = []
        def verify(name):
            seen.append(name)
            return {name+'/x':coarse[name+'/x']}
        final,todo = resolve(coarse,adaptive,{'heat':THERMAL},verify)
        self.assertEqual(seen,['a','b'])
        self.assertEqual(final,coarse)
        self.assertEqual(todo['heat'],seen)
        with self.assertRaises(ValueError):
            resolve(coarse,adaptive,{'heat':THERMAL},lambda name:{})

    def test_feasibility_and_ties(self):
        a = {'a/x':row(1.),'a/y':row(1.),'b/z':row(3.)}
        b = {'a/x':row(1.1),'a/y':row(1.1),'b/z':row(3.)}
        self.assertFalse(ambiguous(a,b,THERMAL))
        b['b/z']['reasons'] = ['current trip']
        self.assertEqual(ambiguous(a,b,THERMAL),{'b'})
        self.assertEqual(set(changes(a,b,dict(loss_W=.05))),{'a/x','a/y'})
        with self.assertRaises(ValueError):
            changes(a,b,dict(loss_W=-1))
        with self.assertRaises(ValueError):
            marking(None,[],0)

    def test_numerical_budget(self):
        a,b,c = [{'a/x':row(x)} for x in [1.,1.1,1.2]]
        with patch('searchadapt11.evaluate',return_value=([a,b],{})), \
             patch('searchadapt11.verify_board',return_value=c):
            result = search([(Path('a.pcb'),'hash','thin',None)],*samples(),{'thermal':THERMAL},
                            targets={'loss_W':.05})
        self.assertEqual(result['verified'],['a'])
        self.assertEqual(result['unresolved'],{'a/x':['loss_W']})
        self.assertFalse(result['release'])

    def test_implicit_protection_check(self):
        a,b = row(1.),row(1.)
        a['metrics']['headroom_A'] = .1
        b['metrics']['headroom_A'] = .01
        self.assertEqual(ambiguous({'a/x':a},{'a/x':b},THERMAL),{'a'})

    def test_calibration(self):
        coarse = {'a/x':row(.9),'b/x':row(1.2)}
        adaptive = {'a/x':row(1.),'b/x':row(1.1)}
        with self.assertRaises(ValueError):
            resolve(coarse,adaptive,{'p':THERMAL},lambda name:{},pilots=['none'])
        rows,review = resolve(coarse,adaptive,{'p':THERMAL},
                              lambda name:{name+'/x':row(1.001)},pilots=['a'])
        self.assertEqual(review,{'p':['a']})
        self.assertEqual(rows['b/x'],adaptive['b/x'])

    def test_refinement_budget_and_new_entrant(self):
        def eval_board(j,*args):
            k = j[0].stem
            r = {k+'/x':row(1. if k=='a' else 1.1)}
            return [r,r],{}
        def check(j,processes,cards,pitch):
            k = j[0].stem
            return {k+'/x':row(1.21 if k=='a' else 1.1)}
        jobs = [(Path(k+'.pcb'),'sha','thin',None) for k in 'ab']
        with patch('searchadapt11.evaluate',side_effect=eval_board), \
             patch('searchadapt11.verify_board',side_effect=check):
            result = search(jobs,*samples(),{'thermal':THERMAL},targets={'loss_W':.01},finer=(.4,.3))
        self.assertEqual(result['selection']['thermal']['front'],['b/x'])
        self.assertEqual([len(result['history'][k]) for k in 'ab'],[2,1])
        self.assertFalse(result['unresolved'])
