# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks for selector replays and alternative nominations."""
from copy import deepcopy
import unittest

import lock10
import test_ballot10
import votes10


class VoteChecks(unittest.TestCase):
    def setUp(self):
        self.report,self.manifest = test_ballot10.ChoiceChecks.records()
        self.rows = deepcopy(self.manifest["rows"][1:])
        for v in self.rows:
            v["chosen"] = v["id"] == "b"
        self.pick = dict(eligible=3,choice="b",alternatives=dict(loss="b",heat="a",signal=None))
        self.picks = {"case-1-trial":self.pick}

    def evaluate(self):
        replay = dict(rows=self.rows,manifest_sha256=lock10.digest(self.rows))
        return votes10.audit(self.report,self.manifest,replay,"baseline",["trial"],self.picks)

    def test_pair_vote_against_both_controls_and_never_rescore_nominations_as_primary(self):
        prior = deepcopy((self.report,self.rows,self.picks))
        result = self.evaluate()
        row = result["records"][0]
        self.assertTrue(row["changed"])
        self.assertEqual(row["against_reference"]["outcome"],"tradeoff")
        self.assertEqual(row["against_previous"]["direction"]["dc_W"],"lower")
        self.assertEqual(row["against_previous"]["median_delta"]["dc_W"],{"peec":-1})
        self.assertEqual(row["opportunity"]["front"]["preserved_artifacts"],["b"])
        self.assertEqual(row["axis_support"]["dc_W"]["nominations"],["loss"])
        self.assertTrue(row["nominations"]["loss"]["same_artifact"])
        self.assertEqual(set(row["nominations"]),{"loss","heat"})
        self.assertEqual((self.report,self.rows,self.picks),prior)

    def test_missing_heat_keeps_dc_evidence_but_no_full_front_credit(self):
        self.report["candidates"][2]["missing"] = {"heat":"unavailable"}
        row = self.evaluate()["records"][0]
        self.assertEqual(row["against_reference"]["outcome"],"incomplete")
        self.assertTrue(row["axis_support"]["dc_W"]["primary"])
        self.assertEqual(row["opportunity"]["front"]["preserved_artifacts"],[])
        self.assertIsNone(row["nominations"]["loss"]["front_member"])

    def test_rejects_changed_before_image_even_on_losing_candidate(self):
        self.rows[-1]["lock"]["before"]["source"] = "second"
        with self.assertRaisesRegex(ValueError,"changed menu"):
            self.evaluate()

    def test_rejects_omission_and_replacement_of_labels(self):
        omitted = self.rows.pop()
        with self.assertRaisesRegex(ValueError,"omitted"):
            self.evaluate()
        self.rows.append(dict(omitted,id="a"))
        with self.assertRaisesRegex(ValueError,"changed menu"):
            self.evaluate()

    def test_rejects_missing_previous_or_multiple_votes(self):
        self.rows[0]["chosen"] = True
        with self.assertRaisesRegex(ValueError,"exactly one"):
            self.evaluate()
        self.rows[0]["chosen"] = False
        self.manifest["rows"][1]["chosen"] = self.report["candidates"][1]["chosen"] = False
        self.manifest["manifest_sha256"] = self.report["manifest_sha256"] = lock10.digest(self.manifest["rows"])
        with self.assertRaisesRegex(ValueError,"exactly one"):
            self.evaluate()

    def test_prevents_posthoc_nominations(self):
        self.pick.update(choice="a")
        with self.assertRaisesRegex(ValueError,"mismatched choice"):
            self.evaluate()
        self.pick.update(choice="b",alternatives={"loss":"outside"})
        with self.assertRaisesRegex(ValueError,"outside menu"):
            self.evaluate()
        self.picks["not-a-ballot"] = self.pick
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            self.evaluate()

    def test_sidecarless_replay_keeps_all_ineligible_arms(self):
        self.picks = None
        self.report["candidates"][2]["strict"] = False
        row = self.evaluate()["records"][0]
        self.assertEqual(row["against_reference"]["outcome"],"right-only-clean")
        self.assertFalse(row["axis_support"]["dc_W"]["primary"])
        self.assertFalse(row["nominations"])


if __name__ == "__main__":
    unittest.main()
