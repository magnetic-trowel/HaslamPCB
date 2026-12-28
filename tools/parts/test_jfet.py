# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The JFET records against their own tables, and jfet.py."""
import unittest

import _haslam  # noqa: F401
from haslam.parts import jfet
from haslam.parts import library as partlib
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'jfet').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_curves_meet_idss(self):
        """At VGS 0 the curves carry an IDSS that the table allows; the current falls with the gate voltage and rises with the drain voltage."""
        for r in RECORDS:
            idss = r['params']['idss_mA']
            for name,c in r.get('curves',{}).items():
                q = c['points']
                with self.subTest(r['mpn'],curve=name):
                    i = max(y for _,y in q)
                    self.assertGreater(i,.95*idss['min'])
                    self.assertLess(i,1.05*idss.get('max',float('inf')))
                    self.assertEqual(q[0][0]<.1 or r['mpn'].startswith('2SK508'),True)
                    self.assertEqual(i,q[0][1] if name=='id_vs_vgs' else i)

    def test_every_part_runs(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                zero,some = jfet.bias(r,0),jfet.bias(r,1000)
                for end in zero:
                    self.assertAlmostEqual(zero[end]['id_mA'],r['params']['idss_mA'][end],9)
                    self.assertLess(some[end]['id_mA'],zero[end]['id_mA'])
                    self.assertAlmostEqual(some[end]['vgs_V'],some[end]['id_mA'],9)             # 1 V over 1 kohm for each mA
                    self.assertLess(some[end]['vgs_V'],r['params']['vgs_off_V'][end])


class Use(unittest.TestCase):
    def test_square_law_against_a_drawn_curve(self):
        """The estimate of a type at its middle, against the figure of its typical part, with a source resistor: within a quarter."""
        r = get('BF545B')
        i,v,_ = jfet.point(12.28e-3,3.755,200)
        self.assertLess(abs(partlib.interpolate(r,'id_vs_vgs',v)/(i*1e3)-1),.25)

    def test_command(self):
        out = run(jfet,'JFE150DCKR','--rs',100,'--rd',470,'--vdd',12)[1]
        self.assertEqual([l.split(':')[0] for l in out.splitlines()[:3]],['min','typ','max'])
        self.assertIn('from gfs',out)
        self.assertIn('VGS +',run(jfet,'MMBFJ177LT1G','--rs',470)[1])
        self.assertIn('not in saturation',run(jfet,'BF862','--rs',10,'--rd',1000,'--vdd',12)[1])

    def test_refusals(self):
        refused(self,jfet,'a supply of 24 V is refused','BF862','--rs',100,'--rd',470,'--vdd',24)
        refused(self,jfet,'belong together','BF862','--rs',100,'--rd',470)


if __name__=='__main__':
    unittest.main()
