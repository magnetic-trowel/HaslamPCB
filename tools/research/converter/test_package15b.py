# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent land, branch, compensation and spectral regression checks."""
from unittest import TestCase
import numpy as np
from scipy.linalg import expm
from stage15 import SPECS,synthesize
from package15b import parts,lands,terminals,drives,network
from control15b import startup,loop
from broad15b import spectrum


class Packages(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = {m['kind']:m for spec in SPECS.values() for m in synthesize(spec)
                      if m['L']==10e-6}

    def test_operating_domain(self):
        from package15b import filter_limits
        from catalog13 import lookup
        m = self.models['sync']
        self.assertFalse(filter_limits(m))
        self.assertTrue(filter_limits(dict(m,L=15e-6)))
        self.assertFalse(filter_limits(dict(self.models['diode'],L=15e-6)))
        entry = lookup('TPS61088',True)['matches']['components/TPS61088']
        self.assertEqual(entry['application']['lands_mm'],lands('sync')[0])
        self.assertFalse(entry['application']['release'])

    def test_lands(self):
        for kind,n,pitch,ep,first in [
            ('sync',20,.5,(2.05,3.05),2),('diode',14,.65,(2.60,2.59),1),('four',28,.65,(3.05,7.56),1)]:
            pads,exits = lands(kind)
            self.assertEqual(set(p[0] for p in pads),set(range(1,n+2)))
            self.assertEqual(len(exits),n)
            self.assertEqual(tuple(pads[n][3:]),ep)
            self.assertAlmostEqual(pads[first][2]-pads[first-1][2],pitch)
            self.assertEqual(len(pads),n+(7 if kind=='sync' else 1))

    def test_nets(self):
        for kind,model in self.models.items():
            p = parts(model)
            def net(pin):
                ref,pad = pin.split('.')
                return p[ref]['pins'][pad]
            for g in terminals(kind):
                self.assertEqual(len(set(map(net,g))),1)
            self.assertEqual(len(drives(kind)),5)
            for branch in drives(kind):
                for a,b in branch:
                    self.assertEqual(net(a),net(b))
            self.assertEqual(net('R3.1'),net('C4.1'))
            self.assertEqual(net('R3.2'),net('C3.1'))
            self.assertEqual(net('C3.2'),'GND')
            self.assertEqual(net('R4.2'),'SW' if kind=='sync' else 'GND')
        four = parts(self.models['four'])
        self.assertEqual([four['U1']['pins'][str(i)] for i in (3,12,13,17,18,26,29)],
                         ['BST2','FB','COMP','RT','EN','BST1','GND'])

    def test_control(self):
        for kind,m in self.models.items():
            c = network(m)
            self.assertAlmostEqual(c['beta']*m['vo'],m['card']['feedback_typ_V'])
            self.assertAlmostEqual(c['rc']*c['cp']*m['fs']*np.pi,1.)
            row = dict(stress=1.,vin=min(m['lines']),loss_W=1.,edge_W=.1,mode='boost')
            self.assertTrue(loop(m,row)['positive_margin'])
            run = startup(m,row)
            self.assertIsNotNone(run['rise90_s'])
            self.assertAlmostEqual(run['final_V'],m['vo'],places=3)
            self.assertEqual(run['prebias_V']==0,kind=='four')

    def test_square_pulse(self):
        # Unit-height half-period pulse, Fourier series known analytically.
        from stage15 import ASSUMPTIONS
        f = np.zeros((4,4))
        p = np.zeros((5,4))
        p[0,3] = 1
        seq = [(.5,f,g,None,None,None,expm(f),0,0) for g in (p,0*p)]
        hz,j = spectrum(seq,[dict(start=[0,0,0])]*2,400000,4e6)
        exact = -1j*np.sqrt(2)*np.sinc(hz*ASSUMPTIONS['edge_s'])/(np.pi*np.arange(1,11))
        exact[1::2] = 0
        np.testing.assert_allclose(j[:,0],exact,atol=1e-14)
        self.assertFalse(j[:,1:].any())
