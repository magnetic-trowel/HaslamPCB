# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from coverage10 import summarize


class Coverage(unittest.TestCase):
    def test_count_once_per_electrical_case_and_saved_copy(self):
        row=dict(case="test",artifact_sha256="one",strict=True,coverage={"thermal":{"h":1}},
                 axes={"dc_W":{"peec":[1]},"thermal_rise_K":{"steady":[1]}},
                 field_support={"grids":[[.3,2],[.2,2]]},missing={"dc_W":"incomplete FV"})
        other=dict(row,artifact_sha256="two",field_support={"grids":[[.3,2],[.3,2]]})
        report=summarize(dict(candidates=[row,dict(row,arm="other"),other]))
        self.assertEqual(report["distinct"],2)
        self.assertEqual(report["checks"]["peec_DC"],1)
        self.assertEqual(report["checks"]["FV_DC"],0)
        self.assertEqual(report["checks"]["thermal_rise_K"],1)
        self.assertEqual(report["missing"]["dc_W"],2)
        with self.assertRaises(ValueError):
            summarize(dict(candidates=[row,dict(row,axes={})]))
