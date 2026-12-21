# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Unit, physical invariant and intake regressions for weighted search."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
from profile17b import check,aggregate,packets,losses
from stage15 import synthesize,request_spec
from geometry16 import pilot
from switch15 import operating
from freeze17b import manifest
from study17b import submit
from attach16r import fields


class Profile(unittest.TestCase):
    def test_cycle(self):
        states = [dict(fraction=.95,power_W=.1),dict(fraction=.05,power_W=5)]
        def solve(v,s,p):
            base = {.1:.02,5:.25}[p]
            return dict(bounds_W=[base]*3,mode='ideal',min_A=0.)
        x = aggregate(states,[11,14],[1],solve)
        self.assertAlmostEqual(x['worst'],.345/(.345+.0315))
        self.assertNotAlmostEqual(x['worst'],.95*.1/.12+.05*5/5.25)
        self.assertEqual(fields(x['metrics'])[0],'cycle_loss_W')
        self.assertEqual(fields({})[0],'loss_W')

    def test_correlation(self):
        states = [dict(fraction=.3,power_W=1,vin_V=11),dict(fraction=.7,power_W=2,vin_V=14)]
        def solve(v,s,p):
            return dict(bounds_W=[v*s]*3,mode='ideal',min_A=0.)
        x = aggregate(states,[11,14],[1,2],solve)
        self.assertEqual(len(x['points']),2)
        self.assertAlmostEqual(x['metrics']['cycle_loss_W'],2*(11*.3+14*.7))
        for bad in ([],[{}],[dict(fraction=True,power_W=2)],[dict(fraction=1,power_W=6)],
                    [dict(fraction=1,power_W=2,vin_V=19)],[dict(fraction=.5,power_W=2)]):
            with self.assertRaises(ValueError):
                check(bad,[11,14],5)

    def test_standby(self):
        states = [dict(fraction=.8,power_W=0,standby_A=.001),dict(fraction=.2,power_W=2)]
        check(states,[10,12],2)
        def solve(v,s,p):
            self.assertEqual(p,2)
            return dict(bounds_W=[.1]*3,mode='CCM',min_A=.1)
        x = aggregate(states,[10,12],[1],solve)
        self.assertAlmostEqual(x['metrics']['cycle_loss_W'],.8*.012+.2*.1)
        del states[0]['standby_A']
        with self.assertRaises(ValueError):
            check(states,[10,12],2)

    def test_packets(self):
        v,vo,L,fs = 12.,3.,6e-6,500000.
        for amps,pulses,mode in [(.02,1,'skip'),(.02,4,'burst'),(.3,1,'DCM'),(1.,1,'CCM')]:
            row = packets(v,vo,L,fs,amps,pulses=pulses)
            self.assertEqual(row['mode'],mode)
            if not row['min_A']:
                peak = row['peak_A']
                width = L*peak*(1/vo+1/(v-vo))
                self.assertAlmostEqual(.5*peak*width*row['group_Hz']*pulses,amps)
                self.assertAlmostEqual(peak**2/3*width*row['frequency_Hz'],row['rms2'])

    def test_sensitivity(self):
        a = losses(.01,8,500000,12,.8,.003)
        b = losses(.01,8,500000,12,.8,.003,dict(node_pF=[30,160,800]))
        self.assertEqual(a[:2],b[:2])
        self.assertAlmostEqual(b[2]-a[2],200e-12*144*500000)
        with self.assertRaises(ValueError):
            losses(.01,8,500000,12,.8,.003,dict(gate_nJ=[100,50,5]))

    def test_intake(self):
        with TemporaryDirectory() as tmp:
            specs = []
            for i,b in enumerate(manifest()['briefs']):
                report,r = submit(Path(tmp)/str(i),b['brief'])
                self.assertEqual(report['status']=='research_ready',i<6)
                if i<6:
                    specs.append(request_spec(r))
            self.assertEqual(specs[::2],specs[1::2])
            self.assertNotIn('load_cases',specs[2])

    def test_research_model(self):
        from validate13 import inspect_job
        import json
        with TemporaryDirectory() as tmp:
            d = Path(tmp)/'new'
            _,request = submit(d,manifest()['briefs'][2]['brief'])
            models = request['profile_models'] = {'TPS61088':dict(basis='simulation test',
                reverse_limit_A=.75,loss_model={'gate_nJ':[2,5,10]})}
            (d/'request.json').write_text(json.dumps(request))
            report = inspect_job(d)[0]
            self.assertEqual(report['status'],'research_ready',report['issues'])
            ms = synthesize(request_spec(request))
            self.assertTrue(all(('loss_model' in m)==(m['kind']=='sync') for m in ms))
            models['TPS61088']['loss_model']['gate_nJ'][0] = True
            (d/'request.json').write_text(json.dumps(request))
            self.assertEqual(inspect_job(d)[0]['status'],'invalid')

    def test_diode_minimum_and_reverse(self):
        states = [dict(power_W=.1,fraction=1.)]
        options = synthesize(dict(topology='boost',vin_V=[5.7,8.5],vout_nominal_V=11.8,
                                  current_out_A=1.05,profile=states))
        sync = next(m for m in options if m['kind']=='sync')
        self.assertIn('cycle_loss_W',pilot(sync))
        with self.assertRaisesRegex(ValueError,'reverse limit'):
            pilot(dict(sync,reverse_limit_A=.001))
        m = next(m for m in options if m['kind']=='diode')
        f = dict(R=np.zeros((5,5)),L=np.zeros((5,5)),heat=np.zeros((0,5,5)),
                 contacts=['U1','L1','C1','C6','D1'])
        row = operating(dict(m,io=.0001,diode_profile=True,allow_skip=True),f,8.5,1.,circuit_only=True)
        self.assertTrue(row['pulse_skipping'])
        self.assertGreaterEqual(row['min_A'],-1e-8)
        self.assertLess(row['frequency_Hz'],m['fs'])
