# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent dimensional, time-domain, intake and search controls for the review."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from validate13 import supported_quote
from brief12 import conflicts
from replay13 import Inputs,Tracked
from stage15 import SPECS,synthesize,bridge_current
from density15d import plan,pins,BODY,BODIES,parts,weights
from real8c import simulate,Corner,IO,VO,REFS


class Contract(TestCase):
    def test_signed_and_scaled(self):
        for key,target,quote in [('vout_nominal_V',3.32,'\u22123.32 V out'),
                ('vout_nominal_V',5,'\u00b15 V'),('current_out_A',.5,'1,500 mA'),
                ('power_out_W',5,'5 MW'),('vin_V',[3.3,5],'3.3 V and 5 V rails'),
                ('vout_nominal_V',3.32,'-3.32 V')]:
            self.assertFalse(supported_quote(key,target,quote),quote)
        self.assertTrue(supported_quote('vin_V',[12,12],'12 V input'))
        self.assertTrue(supported_quote('vout_nominal_V',-3.32,'\u22123.32 V out'))

    def test_topologies(self):
        buck = 'single_nonisolated_synchronous_buck'
        for s in ('non-isolated non-synchronous buck','non-isolated synchronous buck-boost',
                  'nonisolated asynchronous buck'):
            self.assertFalse(supported_quote('topology',buck,s))
        self.assertFalse(supported_quote('topology','auto','single nonisolated synchronous buck'))
        for t in ('auto','buck_boost','boost',buck):
            self.assertEqual(conflicts('Maximum ripple 20 mV, max loss 0.5 W, must fit 10 x 10 mm.',
                dict(topology=t)),['loss_W','other','ripple_V'])

    def test_guard(self):
        access = Inputs()
        row = Tracked(access,'request',dict(topology='boost',extra=True))
        self.assertFalse(access.reads)
        self.assertEqual(row['topology'],'boost')
        self.assertEqual(access.reads,{'request.topology'})
        with self.assertRaises(KeyError):
            _ = row['extra']


class Physics(TestCase):
    def test_sense_periodic_rc(self):
        # Reconstruct voltage by KVL and integrate the RC ODE in time,
        # independently of the production winding model and transfer function.
        from scipy.signal import lfilter
        c = Corner()
        n = 128
        tau = 160e-6
        probe = {}
        request = dict(vin=13.,temperature_C=dict.fromkeys(['U1','L1',*REFS],25.),
                       R_ohm=np.zeros((9,9)),L_H=np.zeros((9,9)),sense_tau_s=tau)
        v = simulate(request,c,n,True,probe)
        self.assertAlmostEqual(v['duty']*(13-.045*IO*v['duty']),
                               VO+IO*(c.dcr+c.rds)+1.4*c.dead*c.fs)
        count = 8*n*128
        u = np.fft.irfft(np.r_[0,probe['drive']+probe['volts']],n=count)*count/np.sqrt(2)
        alpha = np.exp(-1/(count*c.fs*tau))
        mid = .5*(u+np.roll(u,-1))
        def step(x):
            return lfilter([1-alpha],[1,-alpha],mid,zi=[x*alpha])[0]
        start = step(0)[-1]/(1-alpha**count)
        sampled = step(start)[127::128]
        self.assertAlmostEqual(IO+max(sampled)/c.dcr,v['sensed_peak_A'],places=6)
        self.assertGreater(abs(v['sensed_peak_A']-v['peak_A']),.01)

    def test_bridge_charge(self):
        for vin in (11.,12.,13.):
            ratio = 12/vin
            output_fraction = 1.7/(1+ratio)
            self.assertAlmostEqual(bridge_current('four',vin,12,2)*output_fraction,2.)

    def test_loss_screen(self):
        from stage15 import current_screen
        m = synthesize(SPECS['crossing'])[0]
        for vin in (8,12):
            mean,half = current_screen('four',vin,12,2,m['L'],m['fs'],m['dcr'],m['card'])
            self.assertGreater(mean,bridge_current('four',vin,12,2))
            self.assertGreater(half,0)

    def test_packages(self):
        BODY.update(BODIES)
        for kind in ('sync','diode','four'):
            m = next(m for m in synthesize(dict(SPECS['boost'],topology='auto')) if m['kind']==kind)
            p = parts(m)
            self.assertEqual(p['L1']['package'],'XGL6060')
            self.assertEqual(p['L1']['lands'][1][1:],[2.02,0,1.43,5.5])
            if kind=='sync':
                self.assertEqual(pins(p)['U1'][21][:2],[0,0])
            if kind=='diode':
                self.assertEqual(p['D1']['pins'],{'1':'OUT','2':'SW'})
                self.assertEqual(m['card']['max_duty'],.89)
            for seed in range(5):
                fixed,sites,hub = plan(m,p,Random(seed),None,weights(m,p,None))
                x,y = np.subtract(sites[hub],fixed['U1'])
                for _,a,b,w,h in p['U1']['lands']:
                    self.assertTrue(abs(a-x)>w/2+.3 or abs(b-y)>h/2+.3)

    def test_via_conductance(self):
        from board15 import PLATING_M
        # k*A/L for a 0.3 mm finished hole, 1.6 mm span, 20 um wall.
        actual = 400*np.pi*.00030*PLATING_M/.0016
        self.assertAlmostEqual(actual,.00471238898038469)

    def test_recovery(self):
        from search14 import try_full_board
        with patch('search14.full_board',side_effect=ArithmeticError('unresolved')):
            self.assertEqual(try_full_board((None,None,{'name':'n'})),('n',None,'unresolved'))

    def test_cache(self):
        from audit15 import reusable,file_hash
        from kit13 import save
        with TemporaryDirectory() as root:
            out = Path(root)
            save(out/'x.json',dict(value=1))
            save(out/'x.cold',dict(revision='v1',input_sha=file_hash(out/'x.json')))
            self.assertTrue(reusable(out,'x','v1'))
            self.assertFalse(reusable(out,'x','v2'))
            save(out/'x.json',dict(value=2))
            self.assertFalse(reusable(out,'x','v1'))

    def test_budgets(self):
        from audit_limits import check
        check({'errors':{'loss_W':1e-8}},{'errors.loss_W':1e-8})
        for value in (2e-8,None,float('nan'),float('inf'),False):
            with self.assertRaises(ValueError):
                check({'errors':{'loss_W':value}},{'errors.loss_W':1e-8})

    def test_prompt_limits(self):
        from test_stage15 import prepare
        from kit13 import read,save,digest,header
        from validate13 import evaluate
        with TemporaryDirectory() as root:
            folder = Path(root)/'job'
            prepare(folder,SPECS['boost'])
            data = {n:read(folder/(n+'.json')) for n in ('request','parts','applications','sources','gaps')}
            brief = data['request']['brief']+' Maximum ripple 20 mV, max loss 0.5 W, must fit 10 x 10 mm.'
            project = header(brief,{})
            data['request'].update(id=digest(project),brief=brief)
            issues = {i['path'] for i in evaluate(project,data)['issues']}
            self.assertTrue({'request.requirements.'+k for k in ('other','loss_W','ripple_V')}<=issues)


    def test_broken_bound_aborts(self):
        from joint16 import solve,digest
        from unittest.mock import Mock
        m = synthesize(SPECS['boost'])[0]
        r = dict(name='board',model=m,sha='hash',copper='cu',stack='heavy')
        key = 'board-'+digest(m)[:12]
        measures = dict(flags=[],start_end_error_V=0.,start_peak_V=0.)
        with patch.multiple('joint16',file_hash=Mock(return_value='hash'),copper=Mock(return_value='cu'),
                envelope=Mock(return_value=1.),extract=Mock(return_value=dict(cycles=1,modes=1)),
                simulate=Mock(return_value=[]),diagnostics=Mock(return_value=measures),
                measures=Mock(return_value={}),dominates=Mock(side_effect=['w',None])):
            with self.assertRaisesRegex(AssertionError,'broken bound'):
                solve((Path('.'),r,[m],['loss_W'],{'w':(0.,)},{},{key}))

    def test_failed_recovery_isolated(self):
        from pipeline15b import publish
        from kit13 import save,read
        from unittest.mock import Mock
        with TemporaryDirectory() as root:
            out = Path(root)
            save(out/'result.json',dict(names=['w','pruned'],fronts={}))
            save(out/'input.json',dict(routing=dict(incremental='spread')))
            for n in ['w','pruned']:
                save(out/(n+'.json'),dict(name=n,sha='ok',model={},rows=[],screen={},
                     witness=None if n=='w' else 'w'))
            with patch.multiple('pipeline15b',file_hash=Mock(return_value='ok'),
                    witness=Mock(return_value=None),diagnostics=Mock(side_effect=ArithmeticError('invalid loop'))), \
                    patch('broad15b.extract',return_value={}), \
                    patch('broad15b.simulate',side_effect=ValueError('current limit')):
                report = publish(out)
            self.assertEqual(report['unresolved_publish'],{'w':'invalid loop','pruned':'current limit'})
            self.assertIsNone(report['recommendation'])
