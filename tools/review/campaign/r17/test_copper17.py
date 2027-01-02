# SPDX-License-Identifier: GPL-3.0-or-later
"""Small checks for role assignment and claim boundaries. No PCB required."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from copper17 import mark_aliases
from copper_results17 import compare_supported
from copper_visual17 import lower_bound


def fixture():
    def edit(arm, route):
        return dict(arm=arm, parent_sha256="draft", parent_route_sha256="p",
                    route_sha256=route, sha256=arm, status="saved", menu={})
    return [dict(arm="fit", sha256="draft", status="saved"),
            edit("r16combined", "combined"), edit("r17balanced", "balanced")]


class TrialAssignment(unittest.TestCase):
    def test_distinct_vs_selected_but_in_old_menu(self):
        rows = fixture()
        rows[1]["menu"] = {"quiet": dict(route_sha256="balanced")}
        child = mark_aliases(rows)[2]
        self.assertEqual(child["status"], "saved")
        self.assertEqual(child["same_as_r16_roles"], ["quiet"])

    def test_matching_routes_lose_one_vote_even_if_bytes_differ(self):
        rows = fixture()
        rows[2]["route_sha256"] = "combined"
        child = mark_aliases(rows)[2]
        self.assertEqual((child["status"], child["alias"]), ("alias", "r16combined"))

    def test_unchanged_is_parent(self):
        rows = fixture()
        rows[1]["route_sha256"] = "p"
        self.assertEqual(mark_aliases(rows)[1]["alias"], "fit")

    def test_hold_and_absence_never_replaced(self):
        rows = fixture()
        rows[1]["status"] = "held"
        rows[2] = dict(arm="r17balanced", status="no trial", menu={"quiet": {}})
        self.assertEqual([r["status"] for r in mark_aliases(rows)], ["saved", "held", "no trial"])

    def test_different_parent(self):
        rows = fixture()
        rows[2]["parent_sha256"] = "other"
        with self.assertRaisesRegex(ValueError, "different parents"):
            mark_aliases(rows)


def grade(h, x):
    probes = {k: dict(low=x, median=x, high=x, count=(2 if k == "peec" else 4))
              for k in ("peec", "wall", "land", "overlay_wall", "overlay_land")}
    return dict(strict=True, case="a", artifact_sha=h, fv_mm=[0.2, 0.15], fv_complete=True,
                measurements=dict(paired=dict(probe_mm=[0.2, 0.15], axes={"dc_W": probes})))


class DecisionTests(unittest.TestCase):
    @staticmethod
    def compare(first, last):
        screen = dict(measurements={"dc_uW": [[2., 2.], [1., 1.]]})
        return compare_supported(screen, first, last, "axes", "dc_W", ("dc_uW", "peec", 1e6))

    def test_bound_uses_least_separated_method(self):
        first, last = grade("a", 4), grade("b", 2)
        last["measurements"]["paired"]["axes"]["dc_W"]["land"]["high"] = 3
        row = self.compare(first, last)
        self.assertEqual(row["independent"], "lower")
        self.assertEqual(lower_bound(row), "25%")

    def test_one_missing_method_withholds_award(self):
        first, last = grade("a", 4), grade("b", 2)
        del last["measurements"]["paired"]["axes"]["dc_W"]["land"]
        row = self.compare(first, last)
        self.assertEqual(row["independent"], "missing")
        self.assertIsNone(lower_bound(row))

    def test_one_conflicting_method(self):
        first, last = grade("a", 4), grade("b", 2)
        last["measurements"]["paired"]["axes"]["dc_W"]["land"].update(low=5, median=5, high=5)
        row = self.compare(first, last)
        self.assertEqual(row["independent"], "mixed")
        self.assertIsNone(lower_bound(row))

    def test_changed_support_or_gate(self):
        first, last = grade("a", 4), grade("b", 2)
        last["fv_mm"] = [0.25, 0.15]
        self.assertEqual(self.compare(first, last)["independent"], "missing")
        last["strict"] = False
        self.assertEqual(self.compare(first, last)["independent"], "no pair")

    def test_no_ratio_with_zero_reference(self):
        row = self.compare(grade("a", 0), grade("b", 2))
        self.assertEqual(row["independent"], "higher")
        self.assertIsNone(lower_bound(row))

    def test_failed_local_review_does_not_claim_agreement(self):
        pair = dict(holds={"charge": "missing"}, measurements={"dc_uW": [[2., 2.], [1., 1.]]})
        row = compare_supported(pair, grade("a", 2), grade("b", 1), "axes", "dc_W",
                                ("dc_uW", "peec", 1e6))
        self.assertEqual(row["independent"], "lower")
        self.assertEqual(row["comparison"], "screen held")


if __name__ == "__main__":
    unittest.main()
