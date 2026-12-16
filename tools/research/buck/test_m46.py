# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast M4.6 contracts. See audit46 and qualify46 for the slower controls."""
from dataclasses import replace
from importlib.util import find_spec
import unittest
from unittest import skipUnless
import numpy as np

if find_spec('numba'):
    from cases45 import CASES
    from network46 import replay_bank,solve
    from qualify46 import board,bank,check_mesh,coupons,PINS,DRIVE
    from thermal46 import HeatEngine,prism_sources,scenario_front,audited_front
    from broadband import BAND,GRANT
    from prism import extrude


@skipUnless(find_spec('numba'), "M4.6 requires Numba")
class HeatTests(unittest.TestCase):
    def test_balance(self):
        row,h = HeatEngine().solve(CASES['offset'],'screen',15.)
        self.assertAlmostEqual(sum(h.parts.values())+sum(h.copper),row['values'][0])
        self.assertAlmostEqual(sum(h.copper),row['values'][2])
        with self.assertRaises(ValueError):
            h.deposit({})
        xyz,w,parts = h.deposit(dict(Cin='A',Cout='B',QH='IC',QL='IC',GH='IC',GL='IC',L1='L'))
        self.assertEqual(xyz.shape,(len(w),3))
        self.assertAlmostEqual(sum(w)+sum(parts.values()),h.onboard)
        self.assertGreater(parts['IC'],h.parts['QL.channel'])
        self.assertIsNone(row['uncertainty_W'])
        self.assertFalse(row['hardware_validated'])
        self.assertLess(abs(h.residual_W),.001*w.sum())
        self.assertTrue(np.all(h.harmonic(1)>=0))
        self.assertGreater(h.harmonic(1).sum(),0)
        self.assertAlmostEqual(h.harmonic(0).sum(),h.cells.ac(0,h.amplitudes[0,:2]).sum())

    def test_hot_cold(self):
        e = HeatEngine()
        layout = CASES['tight']
        cold,h = e.solve(layout,'screen')
        a = e.assembly
        e.copper_C = (25.,103.,40.,80.)
        e.devices_C = 85.
        hot,j = e.solve(layout,'screen')
        self.assertIs(a,e.assembly)
        self.assertFalse(hot['cached'])
        self.assertGreater(hot['onboard_W'],cold['onboard_W'])
        fresh,k = HeatEngine(copper_C=e.copper_C,devices_C=85.).solve(layout,'screen')
        np.testing.assert_allclose(k.copper,j.copper,rtol=1e-4)
        e.copper_C = cold['copper_C']
        e.devices_C = 20.
        restored,k = e.solve(layout,'screen')
        self.assertTrue(restored['cached'])
        np.testing.assert_allclose(k.copper,h.copper,rtol=1e-4)
        e.devices_C = 151.
        with self.assertRaises(ValueError):
            e.solve(layout,'screen')

    def test_via(self):
        _,fixture,pairs = list(coupons())[-2]
        self.assertLess(check_mesh(fixture,pairs),.01)

    def test_prism_material(self):
        mesh,a = board()
        t = np.linspace(20.,80.,len(mesh.sheet))
        hot = prism_sources(a,10,t)
        fresh = replace(mesh,sheet=mesh.sheet*(1+.00393*(t-20)))
        drives = [[('T0','T'+k),('P'+k,'P0')] for k in ('1','2')]
        b = extrude(fresh,drives,3,band=BAND,grant=GRANT,assembly=True)
        check = prism_sources(b,10)
        np.testing.assert_allclose(hot.ac(5e7,[1,1j]),check.ac(5e7,[1,1j]),rtol=1e-6,atol=1e-13)
        grad = prism_sources(a,10,np.array([[20.],[40.],[75.]]))
        self.assertAlmostEqual(grad.ac(2e7,[1,0]).sum(),grad.model.impedance(2e7)[0,0].real)

    def test_corner_uncertainty(self):
        def case(v,ok=True):
            return dict(values=[v,v],manufacturing_feasible=ok,uncertainty_W=.1,uncertainty_V=.1)
        r = scenario_front({'near':{0:case(1.1),1:case(1.2)},'best':{0:case(1),1:case(1)},
                            'unknown':{0:case(.1)},'bad':{0:case(.2,False)},
                            'loser':{0:case(2.),1:case(2.)}})
        self.assertEqual(r['retained'],['best','near','unknown'])
        self.assertEqual(r['invalid'],['bad'])
        self.assertEqual(r['witness'],{'loser':'best'})

    def test_audit_restores_false_deferral(self):
        estimated = {'a':[1.,1.],'b':[2.,2.],'c':[3.,3.]}
        exact = dict(estimated,b=[1.,1.])
        result = audited_front(estimated,exact,.001)
        self.assertEqual(result['front'],['a','b'])
        self.assertEqual(result['witness'],{'c':'a'})
        with self.assertRaises(ValueError):
            audited_front(estimated,{'a':[1.,1.]},.001)

    def test_bank(self):
        model = prism_sources(board()[1],10)
        parts = bank([2e-6,12e-6],[.01,.003])
        _,h = HeatEngine().solve(CASES['near'],'screen')
        r = replay_bank(h,model,PINS,parts,DRIVE)
        np.testing.assert_allclose(r.amps['C1'][:,0]+r.amps['C2'][:,0],h.bank_A[1:],atol=1e-12)
        self.assertGreater(r.sites['b'],0)
        self.assertNotAlmostEqual(r.sites['b'],r.sites['a'])
        for invalid in [parts+[parts[0]],[replace(parts[0],R=((1,2),(2,1))),*parts[1:]],
                        [parts[0],replace(parts[1],band=5.),parts[2]]]:
            with self.assertRaises(ValueError):
                solve(model,PINS,invalid,DRIVE,[1e6],[1])
        with self.assertRaises(MemoryError):
            replay_bank(h,model,PINS,parts,DRIVE,grant=1)
        with self.assertRaises(ValueError):
            solve(model,PINS,parts,DRIVE,[0],[1])


if __name__=='__main__':
    unittest.main()
