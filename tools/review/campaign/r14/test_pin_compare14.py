# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from pin_compare14 import probe,sign,compare


class ContactTest(unittest.TestCase):
    def test_sweep_only_enlarges(self):
        a=dict(issues=[],area_K=[1.,2.],equal_pin_K=[7.,6.],meshes=["x","y"],max_defect=2.e-9)
        b=dict(a,area_K=[4.,5.],equal_pin_K=[4.,4.5])
        x,y=probe(a),probe(b)
        self.assertEqual(sign(x["area"],y["area"]),"lower")
        self.assertEqual(sign(x["equal"],y["equal"]),"higher")
        self.assertEqual(sign(x["union"],y["union"]),"overlap")
        self.assertEqual(compare("higher","lower"),"opposite")
        self.assertEqual(compare("overlap","lower"),"screen_only")
        self.assertEqual(compare("higher","overlap"),"reference_only")
        self.assertEqual(compare("lower","missing"),"missing")
        self.assertEqual(probe(dict(issues=["held"]))["union"],None)
        with self.assertRaises(ValueError):
            probe(dict(a,meshes=["x","x"]))
        with self.assertRaises(ValueError):
            probe(dict(a,equal_pin_K=[float("nan"),3.]))
