# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import os
import numpy as np
from shapely.geometry import box,Point,Polygon,LineString
from paths10 import Land,plan,path
from return10 import Return
from loops10 import routed
from pareto10 import shortlist
from catalog9b import Choice
from pour10 import generate,fill,automatic


class Plan(TestCase):
    def setUp(self):
        self.board = box(0,0,24,18)
        self.pads = {'tx':Land('N',Point(4,7).buffer(.5)),
                     'rx':Land('N',box(19,6.8,20,7.2)),
                     'left':Land('quiet',box(3,9,4,10)),
                     'right':Land('quiet',Polygon([(20,10),(21,10),(21,9),(20,9.2)]))}

    def solve(self,**opts):
        return plan(self.board,self.pads,{'quiet':['N']},width=.3,half=.8,**opts)

    def test_detour(self):
        gap = LineString([(10,4),(14,10)]).buffer(.4)
        tracks,zones = self.solve(back=[gap])
        face = Polygon(zones['quiet'].outline)
        self.assertGreater(face.distance(gap),.25)
        self.assertTrue(all(face.covers(line.buffer(.15)) for line in tracks['N']))
        self.assertGreater(len(tracks['N'][0].coords),2)
        for site in zones['quiet'].sites.values():
            self.assertTrue(all(Point(site).distance(p.shape)>.55 for p in self.pads.values()))

    def test_reject_partition(self):
        with self.assertRaisesRegex(ValueError,'continuous corridor'):
            self.solve(back=[box(10,-1,12,20)])

    def test_no_stitch(self):
        with self.assertRaisesRegex(ValueError,'no stitch'):
            self.solve(front=[box(1,8,6,12)])

    def test_inconsistent_intent(self):
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            plan(self.board,self.pads,{'N':['quiet'],'quiet':[]},width=.25,half=1)

    def test_hole(self):
        free = self.board-box(8,5,12,11)
        self.assertTrue(free.covers(path(free,(3,8),(17,8))))

    def test_peel(self):
        v = {'a':[1,2],'b':[2,1],'c':[2,2],'d':[4,4]}
        self.assertEqual(shortlist(v,1),{'a','b'})
        self.assertEqual(shortlist(v,2),{'a','b','c'})
        self.assertEqual(shortlist(v,1,{k:[1,1] for k in v}),{'a','b','c'})

    @skipUnless(os.environ.get('HASLAM_KICAD_CLI'),'KiCad required')
    def test_refill(self):
        with TemporaryDirectory() as wd:
            for k in ['isolated','slot','filter']:
                _,r = routed(Path(wd)/(k+'.kicad_pcb'),k,2,1.15)
                self.assertGreater(r['area'],0)
                self.assertGreaterEqual(r['vias'],2)

    @skipUnless(os.environ.get('HASLAM_KICAD_CLI'),'KiCad required')
    def test_converter(self):
        d = Choice('discrete',500,'562',2,4,1,1000,68,'hot')
        routes = generate(d,8300,1.,planner=automatic(d,1.15))
        with TemporaryDirectory() as wd:
            area,_ = fill(Path(wd)/'example.kicad_pcb',d,routes,None)
            self.assertGreater(area,0)
