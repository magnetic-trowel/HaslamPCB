# SPDX-License-Identifier: GPL-3.0-or-later
import math
import unittest
import shapely as sh
from contact_grid10 import contact_limit, schedule, missed


class Support(unittest.TestCase):
    def test_wall_between_four_lattice_points(self):
        coarse=.221538
        hole=sh.Point(0.,0.).buffer(.15,quad_segs=24)
        cap=contact_limit(hole)
        self.assertLess(cap,coarse)
        h,fine=schedule((coarse,.144),cap)
        self.assertEqual(fine,.144)
        self.assertLess(h,cap)
        self.assertLess(cap-h,1.01e-6)
        self.assertFalse(hole.intersects(sh.Point(coarse/2,coarse/2)))
        for angle in range(360):
            import shapely.affinity as affinity
            point=affinity.rotate(sh.Point(h/2,h/2),angle,origin=(0.,0.))
            self.assertTrue(hole.contains(point))

    def test_refuse_insufficient_budget_and_use_real_interior(self):
        slot=sh.box(-4,-4,4,4).difference(sh.box(-3,-3,3,3))
        self.assertAlmostEqual(contact_limit(slot),math.sqrt(.5))
        with self.assertRaises(ValueError):
            schedule([.2,.1],.1)
        self.assertEqual(schedule([.2,.1],1.),[.2,.1])
        with self.assertRaises(ValueError):
            contact_limit(sh.Point(0,0))

    def test_only_trigger_on_observed_miss(self):
        row={"samples":[dict(error="cell limit")]}
        self.assertFalse(missed({"rails":{"r":row}}))
        row["samples"].append(dict(error="unresolved contact, refine"))
        self.assertTrue(missed({"overlay_rails":{"r":row}}))
