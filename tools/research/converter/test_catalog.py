# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Adversarial checks independent of the SPICE measurement and M12 replay."""
from copy import deepcopy
from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from catalog13 import reviewed,compile_card,identities,selection,lookup
from kit13 import library,header,control,digest,CONTROL,create,save,read
from validate13 import evaluate,inspect_job


class Catalog(TestCase):
    def setUp(self):
        self.lib = library()
        self.db,self.review = reviewed()

    def compile(self,name):
        c = self.db['controllers'][name]
        return compile_card(c,self.db['networks'][c['family']],self.lib,self.db['components'])

    def test_curve_support(self):
        from catalog13 import curve
        points = [[1,1],[100,4]]
        self.assertAlmostEqual(curve(points,10,log=True),2)
        for bad,x in [(points,101),(points,.9),(points[::-1],50),([[1,2],[1,2]],1)]:
            with self.assertRaises(ValueError):
                curve(bad,x)

    def test_reconstruction(self):
        for name,f in self.lib['fixtures'].items():
            self.assertEqual(self.compile(name)['parts'],f['inputs']['parts'])
        u = self.compile('compact')['parts']['U1']
        self.assertEqual(u['mpn'],'TPS62932DRLR')
        self.assertEqual(u['open_pins'],['1'])
        self.assertFalse(self.review['policy']['rank'])
        self.assertFalse(self.review['policy']['release'])

    def test_compatibility_even_before_review(self):
        for key,value in [('recommended_V',[4,14]),('absolute_max_V',29),('rated_A',1.5),
                          ('ss_min_nF',34),('channels_mohm',[-1,20]),('clock_kHz',[400,500,600]),
                          ('feedback_V',[.78,.8,.82]),('package','other'),('en_V',[2,5.5])]:
            with self.subTest(key=key),patch.dict(self.db['controllers']['compact'],{key:value}):
                with self.assertRaises(ValueError):
                    self.compile('compact')
        c = self.db['controllers']['compact']
        c['pinout']['SW']='4'
        with self.assertRaises(ValueError):
            self.compile('compact')
        c['pinout']['SW']='5'
        c['lands_mm'][1][3]*=1000
        with self.assertRaises(ValueError):
            self.compile('compact')

    def test_variant_is_data_driven(self):
        c = self.db['controllers'].pop('compact')
        c.update(mpn='TEST-ORDER-CODE',label='TEST',high_min_A=2.75)
        self.db['controllers']['variant'] = c
        # Only the trusted repository decision can enable a new card.
        self.review['bindings'] = dict(identities(self.db,self.lib))
        with patch('catalog13.read',side_effect=[self.db,self.review]):
            refs = selection()
        self.assertEqual(refs['parts']['variant']['mpn'],c['mpn'])
        self.assertEqual(self.compile('variant')['parts']['U1']['value'],'TEST')
        self.assertEqual(self.compile('variant')['controller']['high_min_A'],2.75)

    def test_networks(self):
        for name,key,value in [('integrated','RT','GND'),('integrated','BST','VIN'),
                               ('discrete','CSP','CSN'),('discrete','EP','SW'),('discrete','VIN','OUT')]:
            with patch.dict(self.db['networks'][name]['functions'],{key:value}):
                with self.assertRaises(ValueError):
                    self.compile(name)
        self.db['networks']['discrete']['terminals']['R10']['2']='CSN'
        with self.assertRaises(ValueError):
            self.compile('discrete')
        self.db['controllers']['compact']['losses']['map']=['drive']
        with self.assertRaises(ValueError):
            self.compile('compact')
        self.db['components']['XGL4030-562MEC']['typical_drop_fraction_by_A'].pop()
        with self.assertRaises(ValueError):
            self.compile('integrated')

    def test_stale_and_commercial(self):
        def ids():
            return dict(identities(self.db,self.lib))
        before = ids()
        for item in self.lib['components'].values():
            item['source']['stock']=0
        self.assertEqual(before,ids())
        self.db['controllers']['compact']['revision']='new'
        self.assertNotEqual(before,ids())
        with patch('catalog13.read',side_effect=[self.db,self.review]):
            with self.assertRaisesRegex(ValueError,'stale'):
                reviewed()

    def test_selection_and_forgery(self):
        h = header(CONTROL,{})
        reply = dict(control(digest(h),self.lib),**selection())
        self.assertEqual(evaluate(h,reply)['eligible'],['compact','discrete','integrated'])
        item = lookup('tps62932d')['matches']['controllers/compact']
        chosen = dict(reply,**item['packet'])
        self.assertEqual(evaluate(h,chosen)['eligible'],['compact'])
        for section,key,value in [('parts','mpn','TPS62932PDRLR'),('parts','approved',True),
                                  ('applications','controller','integrated'),
                                  ('applications','library_digest','0'*64)]:
            bad = deepcopy(chosen)
            bad[section]['compact'][key] = value
            self.assertEqual(evaluate(h,bad)['status'],'invalid')
        self.assertEqual(len(lookup('vendors')['matches']),2)
        self.assertFalse(lookup('not-in-library')['matches'])

    def test_modified_job_copy(self):
        with TemporaryDirectory() as folder:
            job = Path(folder)/'job'
            project = create(CONTROL,job)
            for k,v in control(project['id'],self.lib).items():
                save(job/(k+'.json'),v)
            file = job/'catalog.json'
            catalog = read(file)
            catalog['policy']['rank']=['guaranteed']
            save(file,catalog)
            self.assertEqual(inspect_job(job)[0]['status'],'invalid')


class Measurements(TestCase):
    def test_bandwidth_and_window(self):
        try:
            import numpy as np
            from spice13 import measure
        except ModuleNotFoundError as exc:
            if exc.name not in ('numpy','scipy','haslam'):
                raise
            self.skipTest('simulation dependencies unavailable')
        t = np.arange(0,440.0001e-6,1e-9)
        phase = 2*np.pi*5e5*t
        wave = np.array([t,3.32+.003*np.cos(phase),1.506+.5*np.sin(phase),13*(t%2e-6<.5e-6)])
        for end in (220e-6,400e-6):
            result = measure(wave,end)
            self.assertAlmostEqual(result['ripple_V'],.006,places=6)
            self.assertAlmostEqual(result['ripple_A'],1,places=5)
            self.assertAlmostEqual(result['clock_Hz'],5e5,delta=50)
        with self.assertRaises(ValueError):
            measure(wave[:,:10000],400e-6)
