# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Winding polarity, model scope, field basis and calibration checks."""
from pathlib import Path
from unittest import TestCase
from collections import Counter
import numpy as np
from kit13 import read
from run18c import normalize
from cell18d import ADI,DD,COILS,bom,ports,options,state
from magnet18d import parts,winding,validate_windings,drives,variants
from fly18d import LT,TI
from power18c import prepare
from assembly18c import components
from supply18c import card


class Competition(TestCase):
    def test_cards(self):
        for part in DD+LT+TI:
            c = card(part)
            self.assertTrue(c['stock'][0]['count']>0)
            self.assertEqual(c['mpn'],part)

    def test_buck(self):
        s = normalize(read(Path(__file__).with_name('cell18b.json')))
        for part in (ADI,*DD):
            for u in COILS:
                p,top = bom(part,1.81,u)
                nets = {r+'.'+k:v for r,x in p.items() for k,v in x['pins'].items()}
                for group in ports(part):
                    for a,b in group:
                        self.assertEqual(nets[a],nets[b])
                config = options(s,part,top,u)
                for (v,power),opt in config['options'].items():
                    a = state(part,v,power/1.81,top,np.zeros((4,4)),option=opt)
                    self.assertGreaterEqual(a['valley'],-1e-10)
                    self.assertLess(a['peak'],COILS[u][1])
                    if u==(4.7 if part==ADI else 2.2):
                        self.assertAlmostEqual(a['packet']['event_only_W'],a['packet']['wake_only_W'])
                        self.assertGreaterEqual(a['stress_loss_W'],a['loss_W'])

    def test_incompatible_land_pattern(self):
        with self.assertRaises(ValueError):
            validate_windings(components(2,5,'MSD1260-103MLD'))

    def test_series(self):
        for q in (1,2,3):
            d = dict(units=3,winding=winding('ZA9672-BED',q,dict(B_limit_T=.26)))
            for chip in (LT[0],TI[0]):
                p = parts(d,5,chip)
                nets = {r+'.'+k:v for r,x in p.items() for k,v in x['pins'].items()}
                self.assertEqual(nets['T1.1'],'VIN')
                self.assertEqual(nets['T1.5'],'SGND')
                self.assertEqual(nets['T1.'+str(8*q)],'SEC')
                self.assertEqual(nets['T1.'+str(8*q-4)],'DRAIN')
                def incidence(group):
                    c = Counter()
                    for a,b in group:
                        self.assertEqual(nets[a],nets[b])
                        c[a] += 1
                        c[b] -= 1
                    return c
                a,b = [[incidence(g) for g in drives(3,chip in TI,q,side)] for side in (0,1)]
                for t in nets:
                    self.assertEqual(a[0][t]-b[0][t],a[1][t]-b[1][t])
                p['T1']['pins']['1']='DRAIN'
                with self.assertRaises(ValueError):
                    validate_windings(p)

    def test_screen(self):
        s = normalize(read(Path(__file__).with_name('flyback18c.json')))
        job,_ = prepare(s)
        cfg = dict(job=job)
        plan = variants(cfg,LT+TI,1)
        eligible = {x['part'] for x in plan['choices'].values()}
        self.assertEqual(eligible,{LT[0],TI[1]})
        self.assertTrue(any('magnetic frequency' in k for k in plan['rejected']))
