# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Silicon carbide Schottky diode records: the curve inside a filled outline, and what every such record must say."""
from unittest import TestCase,main

import _haslam  # noqa: F401
import figvec
import partgen_sic_diode as sic
from haslam.parts import library as partlib


class Outline(TestCase):
    def test_the_curve_is_the_middle_of_its_filled_outline(self):
        """A line 2 wide that runs flat and then steep: the middle is found on both legs."""
        line = [(0,0),(50,5),(60,105)]
        outline = [(0,1),(49,6),(59,105),(61,105),(51,4),(0,-1)]
        for x,y in sic.middle(outline):
            on = min(abs((x-a)*(d-b)-(y-b)*(c-a))/((c-a)**2+(d-b)**2)**.5 for (a,b),(c,d) in zip(line,line[1:]))
            self.assertLess(on,.35,(x,y))

    def test_the_control_points_of_a_bezier_are_no_corners(self):
        p = figvec.outline(' 0 0 L 10 0 C 10 4 14 8 18 8 L 30 8 ')
        self.assertEqual(p[:2]+p[-2:],[(0,0),(10,0),(18,8),(30,8)])
        self.assertEqual(len(p),11)
        self.assertNotIn((10,4),p)
        self.assertEqual(p[5],(12.5,5.5))               # half way along the bend


class Records(TestCase):
    records = [r for r in partlib.records().values() if r['class']=='diode' and r['mpn'] in sic.PARTS or 'SiC) Schottky diode, ' in str(r.get('family'))]

    def test_the_curve_passes_near_the_table(self):
        self.assertGreater(len(self.records),15)
        for r in self.records:
            p,c = r['params'],r.get('curves',{}).get('vf_vs_if')
            if c and 'typ' in p['vf_V']:
                i = float(p['vf_V']['cond'].split('IF ')[1].split(' A')[0])
                q = [y for x,y in c['points'] if x>=i*.999]
                with self.subTest(r['mpn']):
                    self.assertGreater(q[0],p['vf_V']['typ']*.93)

    def test_no_recovery_charge_is_claimed(self):
        for r in self.records:
            self.assertTrue('qrr_nC' not in r['params'] and any(g['key']=='qrr_nC' for g in r['gaps']),r['mpn'])


if __name__=='__main__':
    main()
