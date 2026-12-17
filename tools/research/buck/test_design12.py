# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from design12 import AXES, DOCS, FILES, PRIORITIES, contract, design


class Intent(unittest.TestCase):
    def setUp(self):
        self.request = json.loads(Path(__file__).with_name('intent12.json').read_text())
        self.req = self.request['required']

    def test_human_input(self):
        del self.req['vin_V']
        self.assertEqual(design(self.request)['missing'],['vin_V'])
        interface = contract()['parameters']
        self.assertEqual(interface['required'],['schema','brief'])
        self.assertNotIn('solver',interface['properties'])

    def test_no_silent_relaxation(self):
        for extra in [dict(vin_V=[9,15]),dict(other='must be isolated'),dict(area=13)]:
            r = design(dict(self.request,required=self.req|extra))
            self.assertEqual(r['status'],'unsupported')
            self.assertNotIn('candidate',r)
        self.req['ripple_V'] = 0
        self.assertEqual(design(self.request)['status'],'no_sampled_match')
        for x in [False,'12',float('nan')]:
            self.req['ripple_V'] = x
            with self.assertRaises(ValueError):
                design(self.request)

    def test_chip_lead_and_mandate(self):
        chip = 'TPS62933DRLR'
        plain = design(self.request)
        r = design(dict(self.request,suggested_controller=chip))
        self.assertEqual(r['candidate'],plain['candidate'])
        self.assertEqual(r['suggestion']['eligible'],8)
        self.assertGreater(r['suggestion']['change_with_suggested_part']['ripple_V'],0)
        self.req['controller'] = chip
        r = design(self.request,detail=True)
        self.assertEqual(r['controller'],chip)
        self.assertEqual(r['evidence']['components']['U1'],chip)
        self.assertNotIn('phase_deg',r['sampled_extrema'])
        self.req['controller'] = 'new-part'
        self.assertEqual(design(self.request)['status'],'needs_model')

    def test_independent_front(self):
        with (DOCS/'buck-m11-exploration.csv').open() as stream:
            rows = {r['candidate']:tuple(float(r['reference_'+a]) for a in AXES)
                    for r in csv.DictReader(stream)}
        def dominates(a,b):
            return a!=b and all(x<=y for x,y in zip(a,b))
        front = {k:v for k,v in rows.items() if not any(dominates(a,v) for a in rows.values())}
        self.assertEqual(len(front),56)
        def regret(v):
            return max((x-min(col))/(max(col)-min(col)) for x,col in zip(v,zip(*front.values())))
        r = design(self.request)
        self.assertEqual(regret(front[r['candidate']]),min(map(regret,front.values())))
        self.assertFalse(r['release'])
        self.assertFalse(r['coverage']['hardware'])
        self.assertTrue(r['assumptions'] and r['uncertainty'])
        self.assertNotIn('evidence',r)
        for p,i in PRIORITIES.items():
            r = design(dict(self.request,priority=p),detail=True)
            self.assertEqual(front[r['candidate']][i],min(v[i] for v in rows.values()))
            self.assertIn('change_from_balanced',r)
            self.assertIn('screen_minus_reference',r['evidence'])
        self.req['ripple_V'] = min(v[1] for v in rows.values())
        self.assertEqual(design(self.request)['sampled_extrema']['ripple_V'],self.req['ripple_V'])

    def test_optional_layouts(self):
        main = design(self.request)
        self.assertNotIn('alternatives',main['layouts'])
        for n,size in [(3,3),('front',10),('all',43),(100,43)]:
            r = design(dict(self.request,alternatives=n))
            self.assertEqual(main['candidate'],r['candidate'])
            others = r['layouts']['alternatives']
            self.assertEqual(len(others),size)
            ids = [a['candidate'].split('/')[0] for a in others]
            self.assertEqual(len(set(ids+[main['candidate'].split('/')[0]])),size+1)
            self.assertEqual(sum(a['pareto'] for a in others),min(size,10))
            for a in others:
                delta = a['change_from_recommendation']
                self.assertTrue(any(v>=0 for v in delta.values()))
                if a['pareto']:
                    self.assertTrue(any(v<=0 for v in delta.values()))
        for n in [True,0,-1,'invalid',None]:
            with self.assertRaises(ValueError):
                design(dict(self.request,alternatives=n))

    def test_stale_evidence(self):
        with TemporaryDirectory() as folder:
            for name in FILES:
                (Path(folder)/name).write_text('stale')
            with self.assertRaisesRegex(ValueError,'revision mismatch'):
                design(self.request,folder=Path(folder))
