# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-specification and boundary tests for the public handoff."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from audit14 import prepare
from catalog13 import reviewed
from kit13 import ROOT,read,library
from problem14 import Problem,plan


class GeneralBuck(TestCase):
    def setUp(self):
        self.specs = read(ROOT/'rails14.json')
        self.db,_ = reviewed()

    def request(self,spec):
        with TemporaryDirectory() as tmp:
            return prepare(Path(tmp)/'job',spec)

    def application(self,name,key='integrated'):
        report,data = self.request(self.specs[name])
        self.assertIn(key,report['eligible'])
        return plan(Problem.parse(data['request']),self.db['controllers'][key],self.db,library())

    def test_electrical_selection(self):
        original = self.application('original')
        high = self.application('industrial')
        self.assertEqual(high['parts']['U1']['pins']['1'],'GND')
        self.assertEqual(original['parts']['U1']['pins']['1'],'')
        self.assertIn('current limit',high['trials'][0]['reasons'])
        self.assertEqual(high['controller']['clock_kHz'][1],1200)
        self.assertEqual(high['parts']['L1']['mpn'],'XGL4030-332MEC')
        self.assertAlmostEqual(high['output_V'],5)
        self.assertEqual(high['cases'][0].current_A,3)
        self.assertEqual([r.vin_V for r in high['cases']],[24,18,30])
        self.assertAlmostEqual(original['cases'][0].current_A,5/3.32)
        self.assertEqual(original['parts'],library()['fixtures']['integrated']['inputs']['parts'])

    def test_solver_setpoint_is_not_command(self):
        a = self.application('logic','discrete')
        self.assertEqual(a['command_V'],2.5)
        self.assertAlmostEqual(a['cases'][0].output_V,2.506)

    def test_rejections(self):
        report,_ = self.request(self.specs['industrial'])
        self.assertEqual(report['eligible'],['integrated'])
        for spec in (self.specs['infeasible'],dict(self.specs['aux'],vin_V=[18,31]),
                     dict(self.specs['core'],current_out_A=.01),
                     dict(self.specs['industrial'],vin_V=[3,5])):
            report,_ = self.request(spec)
            self.assertFalse(report['eligible'])

    def test_correlated_load(self):
        _,data = self.request(self.specs['logic'])
        r = data['request']
        r['scenarios']['part'] = dict(r['scenarios']['full'],vin_V=11,current_A=.9)
        p = Problem.parse(r)
        self.assertEqual(len(p.conditions),4)
        self.assertIn((11,.9),p.conditions)
        r['scenarios']['part']['current_A']=1.3
        with self.assertRaises(ValueError):
            Problem.parse(r)

    def test_fixed_line_deduplicated(self):
        _,data = self.request(dict(self.specs['core'],vin_V=[12,12]))
        self.assertEqual(Problem.parse(data['request']).conditions,((12,1.5),))
