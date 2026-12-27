# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import numpy as np
from catalog9b import choices,build,records,Choice,STACKS,auxiliary
from circuit9 import board
from feedback9b import feedback,inspect
from mount5 import load
from route9b import routed
from search9b import evaluate,export,brief,fixtures
from real8c import simulate,REFS,Compensation
from spice8c import check

I = Choice('integrated',500,'562',4,2,1,0,0,'internal')
D = Choice('discrete',500,'562',4,2,1,1000,68,'hot')


class SynthesisB(TestCase):
    def test_catalog(self):
        self.assertEqual(len({d.key for d in choices()}),312)
        for d in choices():
            p = build(d)
            a = auxiliary(d,p)
            self.assertLess(a['divider_V'][0],3.32)
            self.assertGreater(a['divider_V'][1],3.32)
            self.assertEqual(set(REFS)&set(p),set(d.bank))
            self.assertGreater(records(p)['unselected'],0)
            self.assertEqual('Q1' in p,not d.integrated)
            if d.integrated:
                self.assertEqual(p['U1']['pins']['1'],'GND' if d.clock==1200 else '')

    def test_open_branches(self):
        p = fixtures()[0]['points'][0]
        bank = ('C1','C2','C6')
        trace = {}
        x = simulate(p,population=bank,probe=trace)
        self.assertLess(abs(trace['amps'][:,[4,5,7]]).max(),1e-10)
        np.testing.assert_allclose(trace['amps'][:,6],trace['amps'][:,8],atol=1e-10)
        # Inactive ports cannot affect power even with changed self terms.
        R = np.array(p['R_ohm'])
        R[[4,5,7],[4,5,7]] += 1
        y = simulate(dict(p,R_ohm=R),population=bank,reference=True)
        for k in ('loss_W','ripple_V'):
            self.assertAlmostEqual(x[k],y[k],places=9)

    def test_screen(self):
        for d in (I,D):
            v = evaluate(d,build(d),fixtures())
            self.assertFalse(v['release'])
            self.assertEqual(v['reasons'],[])
            self.assertEqual(len(v['cases']),27)
            self.assertEqual(v['stability'],'unknown' if d.integrated else 'averaged')
        for d in [Choice('integrated',1200,'222',2,1,2,0,0,'internal'),
                  Choice('discrete',500,'562',4,2,1,1000,68,'low')]:
            v = evaluate(d,build(d),fixtures())
            if d.integrated:
                self.assertGreater(v['filtered_V'],.015)
                self.assertNotIn('filtered ripple',v['reasons'])
                self.assertEqual({r['fs_Hz'] for r in v['cases']},{1e6,1.2e6,1.35e6})
            else:
                self.assertIn('hot DCR trip',v['reasons'])

    def test_unrouted_and_mismatch(self):
        with TemporaryDirectory() as wd:
            path = Path(wd)/'candidate.kicad_pcb'
            for d in (D,I):
                p = build(d)
                path.write_text(board(p,records(p)['nets']))
                self.assertEqual(len(load(path).footprints),len(p))
                with self.assertRaisesRegex(ValueError,'unrouted'):
                    inspect(path,p,'thin')
                with self.assertRaisesRegex(ValueError,'stack'):
                    inspect(path,p,'standard')
                p['U1']['value'] = 'other'
                with self.assertRaisesRegex(ValueError,'value'):
                    inspect(path,p,'thin')

    @skipUnless(os.environ.get('HASLAM_KICAD_CLI'),'requires KiCad')
    def test_feedback(self):
        with TemporaryDirectory() as wd:
            folder = Path(wd)/'design'
            p = build(I)
            export(folder,I,brief(),evaluate(I,p,fixtures(),128,False))
            for stack in STACKS:
                path = folder/(stack+'-routed.kicad_pcb')
                path.write_text(routed(p,stack))
                r = feedback(folder,path,stack)
                self.assertFalse(r['decision_changed'])
                self.assertEqual(r['routed']['filtered_V']>.015,stack=='thin')
                self.assertFalse(r['release'])
            payload = json.loads((folder/'circuit.json').read_text())
            payload['parts']['U1']['pins']['1'] = 'GND'
            (folder/'circuit.json').write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError,'stale'):
                feedback(folder,path,stack)

    @skipUnless(os.environ.get('NGSPICE'),'requires ngspice')
    def test_scaled_divider(self):
        self.assertLess(check(network=Compensation(divider_scale=2))['max_relative'],1e-8)
