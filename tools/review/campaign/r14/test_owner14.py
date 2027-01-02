# SPDX-License-Identifier: GPL-3.0-or-later
from itertools import product
import unittest

from owner14 import member_map, restrict, outcome
from common_fv14 import check_samples
from common_return14 import pins, stimulus


class ScopeTest(unittest.TestCase):
    def test_lookup_alias_and_drop_foreign_records(self):
        labels=member_map({"raw":"abc","capacity2":"def","fit":"gh"},
                          {"capacity":{"file_sha":"abc"},"capacity2":{"file_sha":"def"}})
        self.assertEqual(labels,{"capacity":"raw","capacity2":"capacity2"})
        test=dict(blank="bare",boards={"raw":"in","capacity2":"new","fit":"other"},
                  refill_records={"raw":"receipt","fit":"x"},routes={"fit":"own"},
                  loads={"a":{"x":1,"y":-1}})
        own=restrict(test,labels)
        self.assertEqual(own,dict(blank="bare",boards={"capacity":"in","capacity2":"new"},
                                 refill_records={"capacity":"receipt"},loads=test["loads"]))
        self.assertIn("fit",test["boards"])
        self.assertRaises(ValueError,restrict,dict(test,baseline="raw"),labels)
        self.assertRaises(ValueError,member_map,{"a":"x","b":"x"},{})

    def test_no_winner_when_frontier_cannot_be_resolved(self):
        for case in ("mixed","missing","overlap"):
            self.assertEqual(outcome("b","b",case),"unconfirmed choice")
            self.assertEqual(outcome("","b",case),"unresolved")
        self.assertEqual(outcome("a","b","higher"),"confirmed")
        self.assertEqual(outcome("b","b","lower"),"confirmed")
        self.assertEqual(outcome("a","b","lower"),"opposite")
        self.assertEqual(outcome("","b","lower"),"missed change")

    def test_exact_four_terminal_configuration(self):
        signal=dict(drive=[["SW","T1","T2"],["return","d","e"]],
                    receiver=[["return","c","a"],["FB","A","B"]])
        self.assertEqual(pins(signal),("return","d","e","c","a"))
        a=stimulus(signal)
        self.assertEqual(a["loads"],{"return":{"d":1.,"e":-1.}})
        self.assertEqual(a["sense"]["pickup"],dict(positive="c",negative="a",net="return"))
        signal["drive"][0][0]="FB"
        self.assertRaises(ValueError,pins,signal)

    def test_distinct_coverage(self):
        d=[dict(contact=c,phase=p,pitch_mm=h,overlay=m,forward_uohm=-1.,
                reverse_uohm=-1.,kcl=0.,energy=0.,residual_uohm=0.)
           for c,p,h,m in product(("land","wall"),((.1,.2),(.3,.4)),(.125,.25),(False,True))]
        check_samples(dict(grid=[.125,.25],samples=d))
        self.assertRaises(ValueError,check_samples,dict(grid=[.125,.25],samples=d[:-1]))
        self.assertRaises(ValueError,check_samples,dict(grid=[.125,.25],samples=d[:-1]+[d[1]]))
        d[0]["kcl"]=float("inf")
        self.assertRaises(ArithmeticError,check_samples,dict(grid=[.125,.25],samples=d))
