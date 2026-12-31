# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from policy14 import choose, audit


class StopTest(unittest.TestCase):
    def test_native_vs_local(self):
        r=dict(submitted="True",status="unresolved")
        self.assertEqual([choose(mode,r) for mode in ("first","native","screen","both")],[1,1,2,2])
        r.update(status="measured")
        self.assertEqual(choose("screen",r),1)
        r.update(status="DRC")
        self.assertEqual(choose("native",r),2)
        r.update(status="measured",submitted="False")
        self.assertEqual(choose("native",r),2)
        with self.assertRaises(ValueError):
            choose("oracle",r)

    def test_same_copper_unqualified_and_held(self):
        a=dict(strict="True",front="survives",primary_complete="True",
               support_mm="0.2 0.3",artifact_sha="x")
        b=dict(a)
        pair=("a","b")
        members=dict(a=a,b=b)
        self.assertEqual(audit(members,pair),("no new layout",False))
        b.update(artifact_sha="y")
        self.assertEqual(audit(members,pair),("survives",True))
        members["human"]=dict(b)
        self.assertEqual(audit(members,pair),("survives",False))
        members["human"].update(primary_complete="False")
        self.assertEqual(audit(members,pair),("hold",False))
        members["human"].update(strict="False")
        self.assertEqual(audit(members,pair),("survives",True))
        b.update(support_mm="0.1 0.3")
        self.assertEqual(audit(members,pair),("hold",True))
        b.update(support_mm="0.2 0.3",front="dominated")
        self.assertEqual(audit(members,pair),("dominated",True))
        a.update(strict="False")
        self.assertEqual(audit(members,pair),("dominated",True))
        b.update(strict="False")
        self.assertEqual(audit(members,pair),("no new layout",False))
