# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent invariants and fail-closed isolated provider tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
from unittest.mock import patch
from types import SimpleNamespace
from copy import deepcopy
import os
import numpy as np
from provider18 import create,read,save,inspect,validate,example,MODEL
from flyback18 import synthesize,point,windings
from score18 import moments
from feedback18 import transient
from island18 import parts,barrier,PRIMARY,SECONDARY,DRIVES

BRIEF = 'Isolated flyback from 18–30 V to 5 V at 5 W, 95% at 0.1 W and 5% full.'


class Flyback(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.job = dict(brief=BRIEF,model=read(MODEL),request=example())
        cls.options,_ = synthesize(cls.job)

    def test_packet_binding(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'job'
            create(BRIEF,folder,demo=True)
            report,doc,_ = inspect(folder)
            self.assertEqual(report['status'],'research_ready')
            self.assertFalse(report['release'])
            self.assertEqual(len(report['unresolved']),4)
            doc['brief'] = 'different'
            save(folder/'flyback.json',doc)
            self.assertEqual(inspect(folder)[0]['status'],'invalid')

    def test_rejections(self):
        for k,v in [('input_type','ac'),('secondary_return','PGND'),('vin_V',[0,325]),
                    ('vout_V',3.),('rated_W',7.),('corridor_mm',10.),('ambient_C',True),
                    ('profile',[dict(fraction=.9,power_W=1)])]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                validate(dict(self.job,request=dict(example(),**{k:v})))
        with self.assertRaisesRegex(ValueError,'contradicts'):
            validate(dict(self.job,request=dict(example(),profile=[dict(fraction=1.,power_W=5.)])))
        for section,key,v in [('controller','ron_ohm',0),('feedback','ctr_low',3),
                              ('core','area_mm2',float('nan'))]:
            job = deepcopy(self.job)
            job['model'][section][key] = v
            with self.assertRaises(ValueError):
                validate(job)

    def test_profile_and_ambient_binding(self):
        changed = example()
        changed['profile'][1]['power_W'] = 4.
        with self.assertRaisesRegex(ValueError,'rated fraction'):
            validate(dict(self.job,request=changed))
        with self.assertRaisesRegex(ValueError,'ambient'):
            validate(dict(self.job,brief=BRIEF+' 45 °C ambient.'))

    def test_physical_invariants(self):
        self.assertTrue(self.options)
        for x in self.options:
            d = x['design']
            for r in x['points']:
                self.assertGreater(r['reset_s'],0.)
                self.assertAlmostEqual(r['charge_C']*r['frequency_Hz'],r['power_W']/5+.001,places=8)
                self.assertLess(abs(r['energy_error_W']),1e-6)
                self.assertGreaterEqual(np.linalg.eigvalsh(moments(r))[0],-1e-12)
                self.assertLessEqual(r['flux_T'],self.job['model']['core']['B_limit_T'])
                self.assertLessEqual(r['frequency_Hz'],d['clock_Hz'])
                self.assertAlmostEqual(r['cm_charge_C'],d['winding']['C_F']*r['switch_V'])

    def test_geometry_and_limits(self):
        m = self.job['model']
        self.assertFalse(list(windings(dict(m,core=dict(m['core'],window_mm2=.01)))))
        d = self.options[0]['design']
        for bound in (5.,120.):
            with self.assertRaises(ValueError):
                point(m,dict(d,clamp_V=bound),18.,5.,5.)
        with self.assertRaises(ValueError):
            point(m,dict(d,clock_Hz=2e6),18.,5.,5.)
        r = point(m,d,18.,5.,.1)
        self.assertEqual(r['mode'],'skip')
        with self.assertRaises(ValueError):
            point(dict(m,core=dict(m['core'],B_limit_T=.001)),d,18.,5.,5.)

    def test_independent_return_networks(self):
        nets = {ref+'.'+pin:n for ref,p in parts().items() for pin,n in p['pins'].items()}
        self.assertFalse(PRIMARY & SECONDARY)
        self.assertEqual({k for k,p in parts().items() if set(p['pins'].values())&PRIMARY and
                          set(p['pins'].values())&SECONDARY},{'U2','T1'})
        for drive in DRIVES:
            for a,b in drive:
                self.assertEqual(nets[a],nets[b])

    def test_projected_barrier(self):
        packages = []
        for ref,p in parts().items():
            pads = [SimpleNamespace(net=v,number=k) for k,v in p['pins'].items()]
            packages.append(SimpleNamespace(ref=ref,pads=pads,x=0,y=0,rot=0,side='F'))
        board = SimpleNamespace(footprints=packages,tracks=[],vias=[],graphics=[],copper=[])
        def pad(x,layer):
            t = 32 if x.net in PRIMARY else 46
            return SimpleNamespace(bounds=(t,0,t+2,1))
        with patch('island18.load',return_value=board),patch('island18.saved_fills',return_value=[]),\
             patch('fab11.pad_shape',side_effect=pad),patch('fab11.place_geom',side_effect=lambda g,*a:g):
            self.assertEqual(barrier(None,4.),12.)
            board.vias.append(SimpleNamespace(x=37.9,size=.6,net='PGND'))
            with self.assertRaisesRegex(ValueError,'intrusion'):
                barrier(None,4.)

    def test_feedback_steps(self):
        for energy in (False,True):
            x = transient(self.job,self.options[0]['design'],30.,1.,360.,energy=energy,gain_scale=8.)
            self.assertGreater(x['skipped'],0)
            self.assertLess(x['min_V'],5)
            self.assertGreater(x['max_V'],5)

    @skipUnless(os.environ.get('NGSPICE'),'ngspice not configured')
    def test_ngspice(self):
        from spice18 import verify
        x = self.options[0]
        for r in x['points'][:2]:
            z = verify(self.job['model'],x['design'],r,5.)
            self.assertLess(max(z['relative'].values()),.002)
