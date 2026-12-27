# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from unittest.mock import patch
import shapely as sh
import numpy as np
from shared16aa import Ledger,Shared,distance
from duty16aa import energy,supports
from switch15 import operating
from stage15 import synthesize,SPECS


class Cooperative(TestCase):
    def test_exact_material(self):
        ledger = Ledger()
        route = dict(stack='s',pos={'C':(1,2)})
        square = {'A':sh.box(0,0,2,2)}
        split = {'A':sh.box(0,0,1,2).union(sh.box(1,0,2,2))}
        def check(cu,raw,holes=(),m=1):
            return ledger.match(route,m,holes,cu,lambda:raw)
        self.assertFalse(check(square,square))
        self.assertFalse(check(square,square))
        ledger.accept()
        self.assertTrue(check(split,split))
        self.assertFalse(check(split,{'A':sh.box(0,0,2,2.000001)}))
        self.assertFalse(check(split,split,[('A',1,1,.15)]))
        self.assertFalse(check(split,split,m=2))

    def test_diversity(self):
        a = dict(stack='s',pos={'R':(0,0),'C':(1,2)})
        self.assertEqual(distance(a,a),0)
        self.assertGreater(distance(a,dict(a,angles={'C':22.5})),0)
        self.assertGreater(distance(a,dict(a,stack='heavy')),0)

    def test_shared(self):
        league = Shared({'a':[1.]*12,'b':[2.]*12},True)
        moves = []
        for n in range(18):
            pool,k,m = league.propose(100.)
            self.assertNotIn((k,m),moves)
            moves.append((k,m))
            league.observe(m,1.,str(n),[.99**(n+1)]*12)
        self.assertIn('launch+flow',[m for _,m in moves])
        self.assertTrue(any(k.isnumeric() for k,_ in moves))

    def test_energy_balance(self):
        r = energy(.1,12.,.1,1.,.95)
        self.assertAlmostEqual(r['efficiency'],(.095+.6)/(.19+.65))
        self.assertAlmostEqual(energy(.1,12.,.1,1.,1.)['efficiency'],.5)
        self.assertAlmostEqual(energy(.1,12.,.1,1.,0.)['efficiency'],12/13)
        with self.assertRaises(ValueError):
            energy(.1,12.,-1.,1.,.95)

    def test_forced(self):
        f = dict(R=np.eye(5)*.01,L=np.eye(5)*1e-9,heat=np.eye(5)[None]*.01,
                 contacts=['U1','L1','C1','C6'])
        for spec in SPECS.values():
            for kind in ('four','sync','diode'):
                model = next((m for m in synthesize(spec) if m['kind']==kind),None)
                if not model:
                    continue
                m = dict(model,io=.1/model['vo'],forced_pwm_profile=True)
                if kind=='diode':
                    self.assertFalse(supports(m))
                    diode = dict(m,forced_pwm_profile=False,diode_profile=True)
                    f['contacts'].append('D1')
                    row = operating(diode,f,m['lines'][0],1.,circuit_only=True)
                    self.assertEqual(row['mode'],'dcm')
                    self.assertAlmostEqual(row['min_A'],0.)
                    self.assertAlmostEqual(sum(e['fraction'] for e in row['events']),1.)
                    with self.assertRaisesRegex(ValueError,'requires pulse skipping'):
                        operating(dict(diode,io=1e-5),f,m['lines'][0],1.,circuit_only=True)
                    continue
                self.assertTrue(supports(m))
                with patch('duty16aa.parts',return_value={'U1':{'pins':{'13':'NC','28':'GND'}}}):
                    self.assertFalse(supports(m))
                row = operating(m,f,m['lines'][0],1.,circuit_only=True)
                self.assertGreater(row['edge_W'],0.)
                self.assertLess(row['min_A'],0.)
                with self.assertRaisesRegex(ValueError,'requires DCM'):
                    operating(dict(m,forced_pwm_profile=False),f,m['lines'][0],1.,circuit_only=True)
