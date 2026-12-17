# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from itertools import combinations
from shapely.geometry import Point,LineString
from corners11 import corners,SCENARIOS
from process11 import closest,envelope,margins
from robust11 import select


class TestRobust(unittest.TestCase):
    def test_corners(self):
        cases = dict((k,(c,i)) for k,c,i in corners())
        self.assertEqual(len(cases),33)
        for key,(_,c,i) in zip(['nominal','00001','11110'],SCENARIOS):
            self.assertEqual(cases[key],(c,i))
        self.assertEqual(len({(c.fs,c.l_scale,c.c_in,c.c_out,c.tempco)
                              for k,(c,i) in cases.items() if k!='nominal'}),32)

    def test_selection(self):
        rows = dict(a=dict(area=1,margin=2),b=dict(area=2,margin=2),
                    c=dict(area=4,margin=4),d=dict(area=0),e=dict(area=1,margin=2))
        axes = dict(area='min',margin='max')
        r = select(rows,axes)
        self.assertEqual(r['front'],['a','c','e'])
        self.assertEqual(r['status']['d']['missing'],['margin'])
        self.assertEqual(select(rows,axes,minimum={'margin':3})['front'],['c'])
        self.assertEqual(select(rows,axes,maximum={'area':2},failures={'a':['short'],'e':['open']})['front'],['b'])
        with self.assertRaises(ValueError):
            select(rows,{},maximum={'margin':1})
        with self.assertRaises(ValueError):
            select(dict(a=dict(area=float('nan'))),dict(area='min'))

    def test_clearance(self):
        features = [('a',LineString([(0,0),(4,4)]),.1,'trace'),
                    ('a',Point(0,0),.2,'via'),('b',Point(2,3),.3,'contact')]
        features += [('b',Point(i+10,7),.5,str(i)) for i in range(70)]
        expected = min(g.distance(h)-r-s for (n,g,r,_),(m,h,s,_) in combinations(features,2) if n!=m)
        self.assertAlmostEqual(closest(features)[0],expected)
        self.assertAlmostEqual(expected,2**-.5-.4)

    def test_process(self):
        m = dict(width=.2,space=.2,edge=.5,drill=.3,ring=.15,hole_space=.4,hole_to_pad=.3,thickness=1.5)
        v = envelope(m,etch=.01,registration=.03,drill_radius=.01,edge_error=.1,thickness_error=.04)
        self.assertEqual(v,dict(width=.18,space=.18,edge=.39,drill=.28,ring=.1,hole_space=.32,
                                hole_to_pad=.25,aspect=5.5))
        self.assertEqual(margins(v,dict(aspect=5,space=.18)),dict(aspect=-.5,space=0))
        with self.assertRaises(ValueError):
            envelope(m,etch=-1)
        with self.assertRaises(ValueError):
            envelope(m,drill_radius=.15)
        self.assertIsNone(margins(dict(ring=None),dict(ring=.1))['ring'])

    def test_profile(self):
        from study11 import rank
        from unittest.mock import patch
        rows = {k:dict(board=k,reasons=[]) for k in 'abc'}
        process = {k:dict(slack=dict(ring=x)) for k,x in zip(rows,[.01,None,-.01])}
        with patch('study11.values',return_value={k:dict(loss=i) for i,k in enumerate('cba')}):
            result = rank(rows,process,objectives=dict(loss='min'))
        self.assertEqual(result['front'],['a'])
        self.assertEqual(result['status']['b']['missing'],['slack_ring'])
        self.assertEqual(result['status']['c']['violations'],['minimum slack_ring'])
