# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Adversarial controls for the separate choice analysis."""
from copy import deepcopy
import unittest

import ballot10
import lock10
import score10


class ChoiceChecks(unittest.TestCase):
    @staticmethod
    def records():
        proposals = [("baseline","a",True,2,3),("trial","a",True,2,3),
                     ("trial","b",False,1,5),("trial","c",False,4,4)]
        immutable, rows = [], []
        for arm,key,chosen,dc,heat in proposals:
            label = dict(board="case",case="signature",seed=1,arm=arm,id=key,
                         job=key,chosen=chosen)
            immutable.append(dict(**label,lock=dict(stage="edit",before={"source":"one"})))
            axes = {"dc_W":{"peec":score10.interval([dc])},
                    "thermal_rise_K":{"steady":score10.interval([heat])}}
            rows.append(dict(**label,strict=True,axes=axes,missing={},projection={},
                             artifact_sha256=key))
        stamp = lock10.digest(immutable)
        return dict(candidates=rows,manifest_sha256=stamp), dict(rows=immutable,manifest_sha256=stamp)

    def test_no_scalar_winner_or_extra_vote_from_a_second_alternative(self):
        report,manifest = self.records()
        before = deepcopy((report,manifest))
        out = ballot10.audit(report,manifest,"baseline")
        trial = out["ballots"][1]
        self.assertEqual(trial["unique_artifacts"],3)
        self.assertEqual(trial["alternatives"],["tradeoff","right-dominates"])
        self.assertEqual(trial["direction"],{"dc_W":"alternative-lower",
                                              "thermal_rise_K":"no-separated-improvement"})
        self.assertEqual(before,(report,manifest))

    def test_rejects_mismatched_before_even_when_fixture_matches(self):
        report,manifest = self.records()
        manifest["rows"][2]["lock"]["before"]["source"] = "different"
        manifest["manifest_sha256"] = report["manifest_sha256"] = lock10.digest(manifest["rows"])
        with self.assertRaisesRegex(ValueError,"before-image"):
            ballot10.audit(report,manifest,"baseline")

    def test_failed_candidate_cannot_create_physical_opportunity(self):
        report,manifest = self.records()
        report["candidates"][2]["strict"] = False
        row = ballot10.audit(report,manifest,"baseline")["ballots"][1]
        self.assertEqual(row["direction"]["dc_W"],"no-separated-improvement")
        self.assertEqual(row["alternatives"][0],"right-only-clean")

    def test_different_support_does_not_imply_no_opportunity(self):
        report,manifest = self.records()
        for i,r in enumerate(report["candidates"]):
            r["field_support"] = [1 if i == 2 else 2]
        row = ballot10.audit(report,manifest,"baseline")["ballots"][1]
        self.assertEqual(row["direction"]["dc_W"],"alternative-unavailable")


if __name__ == "__main__":
    unittest.main()
