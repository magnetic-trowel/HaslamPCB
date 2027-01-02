# SPDX-License-Identifier: GPL-3.0-or-later
from unittest import TestCase

from judge_heat14 import evidence, limits, reference_interval


class Checks(TestCase):
    def test_order_is_not_a_preference(self):
        reply = dict(order=["b","a"],heat_coverage={"board":["b","a"]},
                     measurements={"board_K":[[3,4],[2,2.5]]},holds={})
        self.assertEqual(evidence(reply,"a",("a","b")),{"b":[3,4],"a":[2,2.5]})
        for bad in (dict(reply,order=["a","b"]),dict(reply,heat_coverage={"board":["a"]}),
                    dict(reply,holds={"charge":["unsupported"]}),
                    dict(reply,measurements={"board_K":[[2,2.5],[2,2.5]]})):
            with self.assertRaises(ValueError):
                evidence(bad,"a",("a","b"))

    def test_held_and_missing(self):
        self.assertEqual(evidence({"holds":{"charge":[]}},"",("a","b")),{})
        self.assertIsNone(reference_interval({},"primary"))
        for values in ([2,1], [1], [-1,2], [float("nan"),3]):
            with self.assertRaises(ValueError):
                limits(values)
