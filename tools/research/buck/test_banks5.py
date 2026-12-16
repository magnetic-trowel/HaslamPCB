# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 switching bank regression and review round trip. All data synthetic."""
from importlib.util import find_spec
import unittest
from unittest import skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from banks5 import Bank,Branch,example
    from cases45 import CASES
    from caps5 import INPUT,OUTPUT
    from electro5 import fixture,verify
    from intake import intake
    from review5 import Reviewed,prepare
    from study import brief
    from switch5 import Switching


def mock_review():
    s = brief()
    r = intake(s)['reply_template']
    def add(k,rows):
        r['answers'][k] = dict(kind='measured',source='synthetic unit test only',
            revision='1',conditions='generated control',uncertainty='unknown',rows=rows)
    paths = []
    for ref,cap,pair in [('C1',6e-6,INPUT),('C2',6e-6,INPUT),('C3',100e-9,None),
                         ('C6',16e-6,OUTPUT),('C7',16e-6,OUTPUT)]:
        j = int(ref[-1])
        paths.append(dict(ref_text=ref,part_text=pair.part if pair else 'test',
                          tolerance_fraction=pair.tolerance if pair else .1,
                          mount_ohm=.001*j,mount_H=.3e-9*j,coupled_ref_text='C2' if j==1 else 'none',
                          mutual_H=.1e-9 if j==1 else 0.))
        if j in (2,7):
            continue
        rows = []
        for t in (20.,125.):
            for v in (0.,15.):
                for f in np.geomspace(1e4,1e9,101):
                    w = 2j*np.pi*f
                    z = .003+t*1e-5+w*.7e-9+(1+.01*v)/(cap*w)
                    rows.append(dict(bias_V=v,temperature_C=t,Hz=float(f),plane_text='terminal',
                                     real_ohm=float(z.real),imag_ohm=float(z.imag)))
        add(ref+'.impedance',rows)
    add('capacitor_paths',paths)
    return s,r


def approved(s,r):
    v = prepare(s,r)
    for item in v['items'].values():
        item['apply'] = True
    return Reviewed(s,r,v)


@skipUnless(available,"M5 banks need Numba and HaslamPCB")
class BankTests(unittest.TestCase):
    def test_passivity(self):
        with self.assertRaises(ValueError):
            Branch('C',1e-6,.01,1e-9,rl=((1e-6,-.001),))
        with self.assertRaises(ValueError):
            Bank(example()[0].parts,((0,1,2e-9),)).matrices()

    def test_symmetry_and_feedback(self):
        p = Branch('A',6e-6,.004,1e-9)
        q = Branch('B',6e-6,.004,1e-9)
        def solve(first):
            return Switching(lambda *args:(first,example()[1])).score(CASES['nominal'],'screen')
        a = solve(Bank((p,q)))
        self.assertAlmostEqual(a['branch_rms_A']['A'],a['branch_rms_A']['B'],places=6)
        b = solve(Bank((p,Branch('B',6e-6,.004,1e-9,.003,2e-9))))
        self.assertGreater(abs(b['branch_rms_A']['A']-b['branch_rms_A']['B']),.01)
        self.assertGreater(abs(a['values'][3]-b['values'][3]),.0001)

    def test_recovery(self):
        a = verify(fixture(.2),engine=lambda **kw:Switching(lambda *args:example(),**kw))
        self.assertLess(a['start_delta_K'],.005)
        self.assertLess(abs(a['thermal_balance_W']),1e-8)
        self.assertNotIn('Cin.esr',a['losses'])
        self.assertAlmostEqual(a['branch_rms_A']['C3']**2*.001,a['losses']['Cin.C3.mount'])

    def test_review_and_resonance(self):
        s,r = mock_review()
        e = approved(s,r)
        bank,_ = e.sweeps(13.,3.32,65.,65.)
        p = bank.parts[0]
        f0 = 1/(2*np.pi*np.sqrt((p.L+p.mount_L)*p.C))
        self.assertAlmostEqual(p.C*1e6,6/1.13,places=5)
        self.assertAlmostEqual(f0/1e6,np.sqrt(1.13/6e-15)/(2*np.pi*1e6),places=5)
        a = verify(fixture(.2),engine=e)
        self.assertGreater(a['branch_rms_A']['C3'],0)
        self.assertLess(a['start_delta_K'],.005)
        with self.assertRaises(ValueError):
            e.sweeps(16.,3.32,65.,65.)
        r['answers']['C1.impedance']['rows'][0]['plane_text'] = 'mounted'
        with self.assertRaises(ValueError):
            approved(s,r)
        del r['answers']['C1.impedance']
        with self.assertRaises(ValueError):
            approved(s,r)
