# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks for search economics, physical proposals and separation of controls."""
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from fusion16u import credit_share,loading,temper,priorities,pitch_for
from adaptive16t import gaps
from evolve16d import Track
from study16u import manifest
from study16t import manifest as prior


class FusionChecks(TestCase):
    def test_no_double_credit(self):
        v = [[1,3],[1,3],[3,1],[4,4]]
        gain = credit_share(v)
        self.assertEqual(gain[[0,1,3]].tolist(),[0,0,0])
        self.assertGreater(gain[2],0)

    def test_reversed_host_preference(self):
        r = {k:dict(layout=k,metrics=dict(loss_W=1.),loading=load)
             for k,load in [('a',[[0,0],[1,1]]),('b',[[1,1],[0,0]])]}
        base = {k:dict(fits=[[0,0],[1,0]]) for k in r}
        c = priorities(r,base,['loss_W'],r,0)
        self.assertAlmostEqual(c['a'],c['b'])
        self.assertGreater(c['a'],0)

    def test_host_port_moment(self):
        with patch('interference16j.currents',return_value=np.array([[1j,2j]])):
            z = loading({},[dict(loss_W=.5,port_moment=[[1,-2],[-2,4]])],dict(R=1,L=1),
                        [([[2.,.5],[.5,1.]],[2.,-1.])])
            self.assertEqual(z,[[4.,0.]])

    def test_shoulder(self):
        ts = [Track((0,0),(1,1),0,net,.2) for net in ['LX','SW','VIN']]
        grown = [t._replace(width=.8) for t in ts]
        score = lambda tracks:dict(noise_V=tracks[0].width,weighted_squares=1/tracks[0].width)
        self.assertEqual(temper(ts,grown,score,1),ts[:2]+grown[2:])
        self.assertEqual(temper(ts,grown,score,0),grown)

    def test_live_and_serialized_comparisons(self):
        from audit16s import check
        def row(k,f,c):
            return dict(key=k,fast=dict(flags=[],v=[np.float64(f)]),control=dict(flags=[],v=[c]))
        self.assertEqual(check([row('a',1,1),row('b',2,1)])['flips'],1)
        self.assertEqual(check([row('a',1,1),row('b',2,2)])['flips'],0)

    def test_coverage_precedes_repeated_variants(self):
        from fusion16u import verification_order
        def rec(layout,h):
            return dict(layout=layout,metrics=dict(loss_W=1.),coverage=[[0,h]],loading=[[0.,0.]])
        records = {'a':rec('u',1),'b':rec('v',0),'c':rec('w',1),'d':rec('w',1)}
        groups = dict(u=['a'],v=['b'],w=['c','d'])
        order = list(verification_order(records,groups,['loss_W']))
        self.assertEqual(set(order[:2]),{'u','v'})
        self.assertEqual(order[2:],['w'])

    def test_keep_finer_promotion(self):
        self.assertEqual(pitch_for({'a':dict(layout='a',pitch_mm=.24)},'a',[]),.24)

    def test_compatible_interfaces(self):
        j = next(iter(manifest().values()))
        sites = [dict(s,cases=[h for h in j['hosts'] if h['site']==i]) for i,s in enumerate(j['sites'])]
        missing,fit = gaps(sites,{'a':dict(layout='a',status='verified')},
                           {'a':dict(fits=[[0,1],[1,1]])},[],[])
        self.assertEqual(len(missing),38)
        self.assertEqual(fit[1],{1})

    def test_equal_inputs(self):
        old = prior()
        for name,j in manifest().items():
            for arm in ('regrow','unified','adaptive'):
                k = old[name.replace('fusion',arm)]
                for field in ('spec','hosts','sites'):
                    self.assertEqual(j[field],k[field])
                for field in ('seconds','workers','variants','budget','seed'):
                    self.assertEqual(j['options'][field],k['options'][field])
