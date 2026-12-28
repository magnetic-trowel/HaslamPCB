# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The bridge rectifier records against their own tables, and bridge.py."""
import unittest

import _haslam  # noqa: F401
from haslam.parts import bridge
from haslam.parts import library as partlib
from haslam.parts.charger import typ
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'bridge').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_curves_agree_with_the_table(self):
        for r in RECORDS:
            p,C = r['params'],r.get('curves',{})
            with self.subTest(r['mpn']):
                at = typ(r,'vf_at_A')
                if 'vf_vs_if' in C and at<=C['vf_vs_if']['points'][-1][0]:
                    v = partlib.interpolate(r,'vf_vs_if',at,logx=True)         # a typical diode against the maximum
                    self.assertTrue(.74*p['vf_V']['max']<v<=p['vf_V']['max'],v)
                if 'ir_vs_vr' in C:
                    v = partlib.interpolate(r,'ir_vs_vr',min(.98*p['vrrm_V']['max'],C['ir_vs_vr']['points'][-1][0]))
                    self.assertTrue(.003*p['ir_uA']['max']<v<p['ir_uA']['max'],v)
                if 'cj_vs_vr' in C and 'typ' in p.get('cj_pF',{}):
                    v = partlib.interpolate(r,'cj_vs_vr',5 if '5 V' in p['cj_pF']['cond'] else 4,logx=True)
                    self.assertTrue(.75<v/typ(r,'cj_pF')<1.25,v)

    def test_every_part_runs(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                i = min(r['params']['io_avg_A']['max'],typ(r,'vf_at_A'))
                x = bridge.loss(r,i)
                self.assertAlmostEqual(x['loss_W'],x['drop_V']*i,9)            # both diodes, flat current
                self.assertLessEqual(x['drop_V'],2*r['params']['vf_V']['max'])
                self.assertRaises(ValueError,bridge.loss,r,1.01*r['params']['io_avg_A']['max'])


class Use(unittest.TestCase):
    def test_a_sine_costs_more_than_a_flat_current(self):
        r = get('GBU6J')
        flat,sine = bridge.loss(r,3.),bridge.loss(r,3.,'sine')
        self.assertLess(flat['loss_W'],sine['loss_W'])
        self.assertAlmostEqual(sine['peak_A'],3*3.14159/2,2)
        self.assertIn('typical curve',run(bridge,'GBU6J','--io',3)[1])

    def test_refusals(self):
        refused(self,bridge,'an output current of 1 A is refused','MB6S','--io',1)
        refused(self,bridge,'no vf_V at 1.57','CD-MBL106SL','--io',1)
        refused(self,bridge,'vf_vs_if runs from','TS10P07G','--io',10)
        self.assertIn('at 10.00 A',run(bridge,'TS10P07G','--io',10,'--shape','dc')[1])
        self.assertIn('ABOVE THE LIMIT',run(bridge,'MB6S','--io',.5,'--theta',200)[1])


if __name__=='__main__':
    unittest.main()
