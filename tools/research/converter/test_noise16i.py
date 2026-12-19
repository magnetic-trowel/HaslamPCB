# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from unittest.mock import patch
import numpy as np
from shapely import box
from noise16i import AXES,maxwell,EPS,evaluate,transfer
from joint16 import vector,prune,search,digest
from stage15 import synthesize,SPECS
from stream16h import finalist


class Coupling(TestCase):
    def test_plate_limit_reciprocity_and_distance(self):
        def mutual(distance):
            a = box(0,0,12,12)
            b = box(distance,0,12+distance,12)
            names,c = maxwell({('A','F.Cu'):a,('B','B.Cu'):b},.1,.1,4.)
            self.assertEqual(names,['A','B'])
            np.testing.assert_allclose(c,c.T,atol=1e-24)
            np.testing.assert_allclose(c.sum(axis=0),0,atol=1e-23)
            self.assertGreaterEqual(np.linalg.eigvalsh(c).min(),-1e-23)
            return -c[0,1]
        full = mutual(0)
        self.assertAlmostEqual(full/(144*EPS*4/.1),1,delta=.055)
        self.assertGreater(full,mutual(6))

    def test_exterior_crosses_grounded_strip(self):
        # A barrier spanning both sheets disconnects the old planar graph.
        cu = {(n,z):box(x,-4,x+1,4) for z in ('F.Cu','B.Cu')
              for n,x in [('FB',0),('GND',2),('SW',4)]}
        names,C = maxwell(cu,.4,.125,4.2)
        i,j,k = map(names.index,('FB','SW','GND'))
        self.assertGreater(-C[i,j],1e-16)
        self.assertGreater(-C[i,k],-C[i,j])

    def test_injection_and_loop(self):
        m = next(m for m in synthesize(SPECS['boost']) if m['kind']=='diode')
        row = dict(vin=6,current_A=1.,frequency_Hz=m['fs'],stress=1.,mode='boost',
                   loss_W=1.,edge_W=.1,events=[dict(a=1,b=i,fraction=.5) for i in range(2)])
        names = ['FB','SW','COMP','CZ','GND']
        def trial(c):
            u = np.array([1,-1,0,0,0])
            return names,c*np.outer(u,u),dict.fromkeys(names,(.01,1e-9))
        quiet = evaluate(m,row,trial(0))
        self.assertEqual(quiet['noise_V'],0)
        noisy = evaluate(m,row,trial(1e-12))
        self.assertGreater(noisy['harmonics_V'],noisy['clock_V'])
        self.assertLess(noisy['phase_deg'],quiet['phase_deg'])
        s = 2j*np.pi*m['fs']
        V,_ = transfer(m,trial(1e-12),np.array([s]))
        self.assertAlmostEqual(noisy['clock_V'],np.sqrt(2)*m['vo']/np.pi*abs(V[0,0,0])*
                               np.sinc(m['fs']*8e-9),places=11)

    def test_objectives(self):
        row = dict.fromkeys(AXES,1.)
        alt = dict(row,noise_V=.4,loss_W=1.1)
        bad = dict(alt,phase_deg=.3)
        self.assertEqual(prune({i:vector(x,AXES) for i,x in enumerate([row,alt,bad])}),{0,1})
        with self.assertRaises(ValueError):
            search({},None,axes=['noise_V'],relax=4)

    @patch('stream16h.signature',return_value='s')
    def test_sweep(self,_):
        m = dict(fs=1,L=2,C=3)
        options = [m]+[dict(m,**{a:4}) for a in m]
        rec = dict(x=dict(layout='board',model=m,metrics=dict(loss_W=1.)))
        for i in range(3):
            _,v,_ = finalist(rec,dict(board=dict(model=m)),dict(front=['x'],methods={}),
                       dict(s=options),{digest(x):{} for x in options},['loss_W'],4,(),(),5)
            rec[i] = dict(rec['x'],model=v)
        self.assertEqual({digest(x['model']) for x in rec.values()},set(map(digest,options)))
