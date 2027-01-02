# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from marginal14 import classify,deviations


class ControlTest(unittest.TestCase):
    def test_serialized_copies_cannot_supply_extra_frontier_credit(self):
        def r(v):
            return {"measurements":{"paired":dict(complete=True,probe_mm=[.2,.3],test={"k":v})}}
        def pair(a,b,v):
            return dict(left_arm=a,right_arm=b,full=True,scope="paired",outcome=v)
        geo=dict(a="x",b="y",c="y")
        options=dict(a=r(2),b=r(1.),c=r(1.+1.e-12))
        matches=[pair("a","b","right-dominates"),pair("a","c","right-dominates")]
        self.assertEqual(classify(options,geo,matches),{"y"})
        self.assertEqual(deviations(options["b"],options["c"])[2],"test/k")
        matches[1].update(outcome="tradeoff")
        self.assertIsNone(classify(options,geo,matches))
        matches[0].update(outcome="unresolved")
        self.assertEqual(classify(options,geo,matches),{"x","y"})
        matches[0].update(full=False)
        self.assertIsNone(classify(options,geo,matches))
        options["c"]["measurements"]["paired"]["probe_mm"]=[]
        self.assertIsNone(classify(options,geo,[]))
