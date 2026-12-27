# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Regression and conservation checks on prepared two-converter hosts."""
import unittest
import os
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import shapely as sh
from haslam.stage.portfolio import Portfolio
from haslam.stage.bargain import path_cost
from haslam.physics.copper_sheet import evaluate
from field19d import sources,waveforms,load
from report19d import read



class Bench(unittest.TestCase):
    def test_pulses(self):
        on,tri=waveforms()
        for a in (1.51,2.):
            pulse=on*(a+tri)
            ac=pulse-pulse.mean()
            coeff=np.fft.rfft(ac)/len(ac)
            self.assertAlmostEqual(np.mean(ac**2),2*np.sum(abs(coeff[1:-1])**2)+abs(coeff[-1])**2)
            self.assertGreater(2*np.sum(abs(coeff[1:8])**2),2*np.sum(abs(coeff[1:4])**2))
        self.assertAlmostEqual(tri.mean(),0,places=5)

    def test_balance(self):
        for h in ('east','north','fork'):
            b=load(Path('designs')/h/'out'/(h+'.kicad_pcb'))
            drive,_=sources(b)
            for row in drive.values():
                np.testing.assert_allclose(sum(row.values()),0,atol=1e-12)
            self.assertAlmostEqual(drive['OUT1']['J2.1'],-1.5)
            self.assertAlmostEqual(drive['OUT2']['J3.1'],-1.)

    def test_sheet(self):
        t=SimpleNamespace(layer='F.Cu',net='x',start=(0,0),end=(10,0),mid=None,width=1)
        pads=[('a',sh.box(-1,-1,0,1),['F.Cu']),('b',sh.box(10,-1,11,1),['F.Cu'])]
        for f in (0,1.35e6):
            def solve(sign):
                return evaluate('x',[t],[],pads,{},dict(a=sign,b=-sign),{'F.Cu':.07},.82,
                                {'F.Cu':.001},hz=f,electrical_only=True,loss_map=True)
            a,b=solve(1),solve(-1)
            self.assertAlmostEqual(a['power'],b['power'])
            self.assertAlmostEqual(a['power'],(a['pad_V']['a']-a['pad_V']['b']).real)
            self.assertAlmostEqual(a['power'],sum(w.sum() for _,_,w in a['loss_map']))
            if f==0:
                from haslam.materials import RHO_CU_OHM_MM
                self.assertAlmostEqual(a['power'],10*RHO_CU_OHM_MM/.07)

    def test_detour(self):
        chord=sh.LineString([(0,0),(10,0)])
        self.assertGreater(path_cost(chord,sh.box(4,-1,5,1),1),0)
        self.assertEqual(path_cost(chord,sh.box(4,2,5,4),1),0)

    def test_budget(self):
        def row(power):
            return dict(errors=[],parity=0,open=0,solves=[dict(total_W=power,peak_C=60,ground_V=.1,flyback_W=.01)])
        p=Portfolio(10)
        self.assertTrue(p.admit('ordinary',row(.5),3))
        self.assertTrue(p.admit('module',dict(row(.1),rejected=['displaced']),3))
        self.assertEqual(p.choose({'recover':3,'reserve':3}),'recover')
        self.assertFalse(p.admit('recover',row(.1),5))
        self.assertEqual(p.summary()['lowest_loss'],'ordinary')

    def test_fallback(self):
        results=Path(os.environ['M19D_RESULTS'])
        for file in results.glob('*/score.json'):
            r=read(file.parent)
            if r.get('rejected') or r['open'] or r['errors'] or r['parity']:
                self.assertFalse(r.get('solves'))


if __name__=='__main__':
    unittest.main()
