# SPDX-License-Identifier: GPL-3.0-or-later
"""Identity and disclosure tests independent of enrolled PCB files."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import copper18 as c
import portfolio18 as p
from copper_results18 import OWN, assessments, distinct_counts, verdict
from copper_visual18 import panel_rows, plate, lower_bound, range_precision


class AssignmentTests(unittest.TestCase):
    def test_all_slots(self):
        self.assertEqual(len(c.ARMS), 7)
        self.assertEqual(tuple(c.WHEELS), ("r17combined", "r17balanced", "r18combined", "r18balanced"))
        self.assertEqual(len(set(c.WHEELS.values())), 2)

    def test_alias_keeps_label_and_job(self):
        rows = [dict(seed=1, arm=a, status="saved", sha256=str(i), physical_sha256="same")
                for i, a in enumerate(c.ARMS)]
        out = c.aliases(rows)
        self.assertEqual(len(out), 7)
        self.assertEqual(out[1]["alias"], "fit")
        self.assertTrue(all(r["status"] == "saved" for r in out))

    def test_seed_pair_never_borrows_different_fit(self):
        rows = [dict(seed=s, arm="fit", status="saved", physical_sha256="same") for s in c.SEEDS]
        self.assertFalse(any("alias" in r for r in c.aliases(rows)))

    def test_eligibility_then_physical_dedup(self):
        seats = [dict(name=a, status="saved", physical_sha256="shared", proof={}) for a in c.ARMS]
        seats[0]["status"] = "native hold"
        seats[-1]["physical_sha256"] = "another"
        # A held label cannot remove an eligible alias or count as an offer.
        labels = p.unique(list(reversed(seats)))
        self.assertNotIn("fit", labels)
        self.assertEqual(set(labels.values()), {"hybrid", "r18balanced"})
        self.assertEqual(labels["capacity2"], "hybrid")
        seats[0]["status"] = "saved"
        self.assertEqual(next(iter(p.unique(list(reversed(seats))))), "fit")

    def test_distinct_labels_and_native_proof_required(self):
        missing = dict(name="fit", status="saved", physical_sha256="x")
        self.assertEqual(p.unique([missing]), {})
        with self.assertRaisesRegex(ValueError, "unexpected"):
            p.unique([missing, missing])


class ComparisonTests(unittest.TestCase):
    def test_matching_edit_pairs_only_count_once(self):
        pair = dict(board="a", seed=1, before="hybrid", after="r17combined", axis="dc_W",
                    before_physical="source", after_physical="edit", independent="lower")
        alias = dict(pair, before="capacity2", after="r18combined")
        other = dict(alias, before_physical="second")
        self.assertEqual(distinct_counts([pair, alias, other], OWN, "dc_W"), {"lower": 2})
        with self.assertRaisesRegex(ValueError, "duplicate drawings disagree"):
            distinct_counts([pair, dict(alias, independent="mixed")], OWN, "dc_W")

    def test_plate_preserves_nearby_ranges(self):
        self.assertEqual(range_precision([None, (1., 1.), (2., 3.)], 1000.), 5)
        self.assertEqual(range_precision([(1., 1.00003), (1.00004, 2.)], 1000.), 6)

    def test_no_credit_for_repeat_or_native_hold(self):
        original = dict(strict=True, case="a", artifact_sha="one")
        saved = dict(strict=True, case="a", artifact_sha="two")
        self.assertEqual(verdict(original, saved, "axes", "dc_W", same=True), "same")
        self.assertEqual(verdict(original, original, "axes", "dc_W"), "same")
        self.assertEqual(verdict(original, dict(saved, strict=False), "axes", "dc_W"), "no pair")
        self.assertEqual(verdict(original, saved, "axes", "dc_W"), "missing")

    def test_heat_grid_agreement_and_overlap(self):
        original = dict(strict=True, case="a", artifact_sha="one", aux=(.3, .2, 3., 4.))
        saved = dict(strict=True, case="a", artifact_sha="two", aux=(.3, .2, 1., 2.))
        def check(before, after):
            return verdict(before, after, "aux", "heat_sensitivity")
        self.assertEqual(check(original, saved), "lower")
        self.assertEqual(check(saved, original), "higher")
        self.assertEqual(check(original, dict(saved, aux=(.3, .2, 2., 3.))), "overlap")
        self.assertEqual(check(original, dict(saved, aux=(.3, .1, 1., 2.))), "missing")
        with self.assertRaisesRegex(ValueError, "different operating"):
            check(original, dict(saved, case="b"))

    def test_percent_requires_every_method(self):
        # Closest interval edges, then the smallest separation over all five models.
        r = dict(independent="lower", section="axes", axis="dc_W")
        for k in ("peec", "wall", "land", "overlay_wall", "overlay_land"):
            r[k + "_before_low"], r[k + "_before_high"] = 100., 125.
            r[k + "_after_low"], r[k + "_after_high"] = 50., 60.
        r["overlay_land_after_high"] = 92.44
        self.assertEqual(lower_bound(r), "7.5%")
        r["overlay_land_after_high"] = 100.
        with self.assertRaisesRegex(ValueError, "contradictory"):
            lower_bound(r)
        r["independent"] = "mixed"
        self.assertIsNone(lower_bound(r))

    def test_missing_cases_stay_in_matrix(self):
        board = c.BOARDS[0]
        missing = {(s, a): {"status": "no draft"} for s in c.SEEDS for a in c.ARMS}
        records = [row for seed in c.SEEDS for row in assessments(board, seed, missing, {})]
        trials = [dict(board=board, seed=s, arm=a, scheduled="no draft", strict="False")
                  for s in c.SEEDS for a in c.ARMS]
        rendered = list(panel_rows(records, [board]))
        self.assertEqual(len(rendered), 2 * 8 * 9)
        self.assertEqual({r["independent"] for r in rendered}, {"no pair"})
        image = plate(Path("."), records, trials, board, c.SEEDS[0])
        self.assertIn("No draft", image)
        self.assertIn("Before edits", image)
        self.assertIn("Shared fit", image)
        self.assertEqual(image.count("Unavailable"), 3)


if __name__ == "__main__":
    unittest.main()
