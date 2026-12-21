# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from kit13 import read
from power18g import PARTS,COILS,scenario,groups,plan,metrics,capacitor
from escape18g import devices,ports
import numpy as np


class Discharge(TestCase):
    def setUp(self):
        self.raw = read(Path(__file__).with_name('cell18g.json'))
        for obj in (PARTS,COILS):
            p = patch.dict(obj)
            p.start()
            self.addCleanup(p.stop)
        self.s = scenario(self.raw)

    def test_domain(self):
        self.assertAlmostEqual(sum(w for v,w in self.s['states']),1000)
        self.assertAlmostEqual(self.s['mean'],.01845)
        self.raw['battery']['states'] = [[3.6,1]]
        with self.assertRaises(ValueError):
            scenario(self.raw)

    def test_discharge(self):
        self.raw['battery']['discharge_mAh_V'] = [[0,3.6],[10,3.6]]
        s = scenario(self.raw)
        combos,_ = groups(s,.2)
        p = next(iter(next(iter(combos.values())).values()))
        m = metrics(p,np.zeros((4,4)),np.zeros((4,4)),0,0)
        self.assertAlmostEqual(m['hours'],.036/(m['battery_W']+s['mean']))
        self.assertGreaterEqual(m['loss_W'],m['battery_W'])

    def test_fabrication(self):
        for gap,n in ((.075,6),(.1,5),(.2,4)):
            options,_ = groups(self.s,gap)
            self.assertEqual(n,len({x['d']['part'] for g in options.values() for x in g.values()}))
            for g in options.values():
                lands = set()
                for x in g.values():
                    d = x['d']
                    a = PARTS[d['part']]
                    p = devices(a,d)
                    lands.add(str(p['C2']['lands']))
                    self.assertTrue(all(t.split('.')[1] in p[t.split('.')[0]]['pins']
                                        for group in ports(a) for pair in group for t in pair))
                self.assertEqual(1,len(lands))

    def test_bias(self):
        k = 'CL21A226MAQNNNE'
        c = capacitor(k,1.8)
        self.assertAlmostEqual(c['typ'],14.3346,places=2)
        self.assertAlmostEqual(c['low'],.8*c['typ'])
        self.assertNotEqual(c['typ'],capacitor(k,1.8,60)['typ'])
        with self.assertRaises(ValueError):
            capacitor(k,26)
        with self.assertRaises(ValueError):
            capacitor(k,1.8,200)
