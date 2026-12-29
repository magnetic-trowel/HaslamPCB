# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import magnetic_check10 as test


def predict(v,**fine):
    return dict(rows={"sense":{"term":v,"refinement":dict(term=v,**fine)}})


class CouplingAudit(unittest.TestCase):
    def test_uncertain_not_a_magnitude_win(self):
        rows={"a":predict(4.),"b":predict(1.,kernel_intervals={"term":[-.1,1.]})}
        truth={("a","sense"):[4.,5.],("b","sense"):[1.,.9]}
        record=test.summarize("term",rows,truth,{"trial":{"a","b"}})
        self.assertEqual(record["pairs"],{"prediction_sign_change_or_uncertain":1})
        self.assertEqual(record["diagnostics"],{"uncertain_sign":1,"same_sign":1})

    def test_repeated_labels_and_reference_overlap(self):
        rows={"a":predict(4.),"b":predict(1.)}
        truth={("a","sense"):[4.,5.],("b","sense"):[3.,4.]}
        record=test.summarize("term",rows,truth,{"first":{"a","b"},"again":{"a","b"}})
        self.assertEqual(record["pairs"],{"overconfident":1})
        self.assertEqual(record["predicted"],2)

    def test_no_missing_as_zero(self):
        rows={"a":dict(rows={"sense":{"error":"unknown"}}),"b":predict(1.)}
        truth={("a","sense"):[4.,5.],("b","sense"):[1.,.9]}
        record=test.summarize("term",rows,truth,{"first":{"a","b"}})
        self.assertEqual(record["pairs"],{"unsupported":1})
        self.assertEqual(record["predicted"],1)
