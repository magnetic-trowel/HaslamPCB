# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls for observed front accounting with aliases and missing arms."""
import unittest

import opportunities10
import score10
import test_ballot10


class OpportunityChecks(unittest.TestCase):
    def records(self):
        return test_ballot10.ChoiceChecks.records()

    def test_deduplicate_aliases_before_counting_front(self):
        report,manifest = self.records()
        case = opportunities10.audit(report,manifest,"baseline")["cases"][0]
        self.assertEqual(case["pooled"]["submitted_artifacts"],3)
        self.assertEqual(case["pooled"]["front"]["not_ruled_out"],["a","b"])
        self.assertEqual(case["pooled"]["front"]["preserved_artifacts"],["a"])
        self.assertEqual(case["pooled"]["front"]["omitted_artifacts"],["b"])
        self.assertEqual(case["pooled"]["front"]["opposing_axes_with"],{"a":["b"],"b":["a","c"],"c":["b"]})

    def test_measure_every_voltage_tap_independently(self):
        report,manifest = self.records()
        for v in report["candidates"]:
            for k in ("fast","slow"):
                value = 1 if k == "fast" and v["id"] == "b" else 2
                v["axes"]["sense_V/"+k] = dict(peec=score10.interval([value]))
        case = opportunities10.audit(report,manifest,"baseline")["cases"][0]
        axes = case["by_arm"]["trial"]["axes"]
        self.assertEqual(axes["sense_V/fast"]["lower"],["b"])
        self.assertEqual(axes["sense_V/fast"]["lower_than_selection"],["b"])
        self.assertEqual(axes["sense_V/slow"]["lower"],[])
        self.assertEqual(axes["sense_V/slow"]["lower_than_selection"],[])

    def test_exclude_unsupported_and_unqualified_offers(self):
        report,manifest = self.records()
        report["candidates"][2]["missing"] = {"field":"absent"}
        report["candidates"][3]["strict"] = False
        panel = opportunities10.audit(report,manifest,"baseline")["cases"][0]["pooled"]
        self.assertEqual(panel["front"]["offered"],["a"])
        self.assertEqual(panel["axes"]["dc_W"]["lower"],[])
        self.assertEqual(len(panel["discarded"]),2)

    def test_inconsistent_aliases_stop_the_audit(self):
        report,manifest = self.records()
        report["candidates"][1]["axes"]["dc_W"] = {"peec":score10.interval([4])}
        with self.assertRaisesRegex(ValueError,"identical artifacts"):
            opportunities10.audit(report,manifest,"baseline")

    def test_overlapping_support_leaves_members_unresolved(self):
        report,manifest = self.records()
        report["candidates"][2]["axes"]["dc_W"] = {"peec":score10.interval([1,3])}
        panel = opportunities10.audit(report,manifest,"baseline")["cases"][0]["pooled"]
        self.assertEqual(panel["front"]["not_ruled_out"],["a","b"])
        self.assertEqual(panel["front"]["no_unresolved_peer"],[])
        self.assertEqual(panel["axes"]["dc_W"]["overlap"],["b"])


if __name__ == "__main__":
    unittest.main()
