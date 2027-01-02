# SPDX-License-Identifier: GPL-3.0-or-later
"""Small synthetic controls. No layout generation, solver launches or network."""
import tempfile
from pathlib import Path
import unittest

import copper_results as c
import copper_sheets as sheets


def interval(low, high, count=2):
    return dict(low=low, median=(low + high) / 2, high=high, count=count)


def example(loss, signed):
    fields = {k: interval(loss * 1e-6, (loss + 1) * 1e-6, 4) for k in c.FV_MODELS}
    fields["peec"] = interval(loss * 1e-6, (loss + 1) * 1e-6)
    mutual = "copper_mutual_H/transient"
    q = dict(probe_mm=[0.3, 0.2], axes={"dc_W": fields, mutual: {
        "peec": interval(abs(signed) * 1e-12, (abs(signed) + 1) * 1e-12)}},
        extra={"signed_" + mutual: {"peec": interval((signed - 1) * 1e-12, signed * 1e-12)}})
    return dict(strict=True, measurements={"paired": q}, fv_mm=[0.15, 0.1])


class CopperStudy(unittest.TestCase):
    def setUp(self):
        self.before = example(4., -9.)
        self.after = example(1., -3.)
        self.maps = c.axis_table({"sources": [{"net": "+V", "victims": ["/IN"]}]})
        self.pair = {"measurements": {
            "dc_uW": [[4, 5], [1, 2]], "board_K": [[1., 3.], [1., 2.]],
            "magnetic_uV/transient": [[1, 2], [6, 7]],
            "copper_partial_pH/transient": [[9, 10], [3, 4]]},
            "signed": {"copper_partial_pH/transient": {"before": [-10, -9], "after": [-4, -3]}}}

    def get(self, key="dc_W", section="axes"):
        return c.compare(self.pair, self.before, self.after, section, key, self.maps[key])

    def test_method_disagreement(self):
        row = self.get()
        self.assertEqual("agree", row["comparison"])
        self.assertAlmostEqual(row["shown_after_high"], 2.)
        c.paired(self.after)["axes"]["dc_W"]["wall"] = interval(7e-6, 9e-6, 4)
        self.assertEqual("mixed", self.get()["independent"])
        self.assertIn("wall higher", self.get()["mixed_methods"])
        self.assertIn("peec lower", self.get()["mixed_methods"])
        self.assertEqual("lower", self.get()["shown_direction"])

    def test_no_volume_imputation(self):
        c.paired(self.after)["axes"]["dc_W"].pop("overlay_wall")
        self.assertEqual("missing", self.get()["independent"])
        self.assertEqual("lower", self.get()["shown_direction"])
        self.after = example(1., -3.)
        self.after["fv_mm"] = [0.15, 0.11]
        self.assertEqual("missing", self.get()["independent"])
        self.after["strict"] = False
        self.assertEqual("no pair", self.get()["independent"])

    def test_signed_copper_excludes_closures(self):
        row = self.get("copper_mutual_H/transient")
        self.assertEqual("lower", row["screen"])
        self.assertEqual("agree", row["comparison"])
        self.assertAlmostEqual(row["shown_signed_after_low"], -4.)
        self.assertEqual(row["screen_signed_before_low"], -10.)
        c.paired(self.before)["probe_mm"] = [0.3, 0.3]
        self.assertEqual("missing", self.get("copper_mutual_H/transient")["independent"])

    def test_missing_heat_separate_from_sensitivity(self):
        self.before.update(aux=(0.3, 0.2, 2.9, 3.), contact_policy="area")
        self.after.update(aux=(0.3, 0.2, 1., 2.), contact_policy="area")
        self.assertEqual("missing", self.get("thermal_rise_K")["independent"])
        self.assertEqual("lower", self.get("heat_sensitivity", "aux")["independent"])
        self.after["aux"] = (0.3, 0.125, 1., 2.)
        self.assertEqual("missing", self.get("heat_sensitivity", "aux")["independent"])

    def test_two_way_charge_required(self):
        key = "victim_F/+V//IN"
        self.pair["charge"] = {"sources": {"+V": {"axes": {"victim_pF//IN":
            {"ranges": [[0.1, 0.2], [0.3, 0.4]], "direction": "higher"}}}}}
        for r, low in ((self.before, 1e-13), (self.after, 3e-13)):
            c.paired(r)["electric"] = {key: {k: interval(low, low + 0.5e-13, 4)
                                           for k in ("coverage", "panel")}}
        self.assertEqual("agree", self.get(key, "electric")["comparison"])
        c.paired(self.before)["electric"][key]["coverage"]["count"] = 2
        self.assertEqual("missing", self.get(key, "electric")["independent"])

    def test_auxiliary_fv_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            study = Path(tmp) / "edit-sampler"
            (study / "a").mkdir(parents=True)
            path = study / "a/fv-active.json"
            packet = dict(binding=dict(job="a", fieldplan=c.PLAN, script=c.FV_PROGRAM,
                                       reference=c.FV_REFERENCE),
                          dc=dict(pitches_mm=[.15, .125], complete=False), axes={})
            c.save(path, dict(packet, sha256=c.digest(packet)))
            self.assertEqual({}, c.supplemental_fv(study, dict(job="a")))
            packet["binding"]["fieldplan"] = c.INSTALLED
            path.unlink()
            c.save(path, dict(packet, sha256=c.digest(packet)))
            with self.assertRaises(ValueError):
                c.supplemental_fv(study, dict(job="a"))

    def test_auxiliary_fv_keeps_contact_models_separate(self):
        parent = {m: [2., 3., 4., 4] for m in c.FV_MODELS}
        child = {m: [.5, .6, .7, 4] for m in c.FV_MODELS}
        parent["land"] = [10., 11., 12., 4]
        child["land"] = [6., 7., 8., 4]
        extra = c.supplement(parent, child, 1000)
        self.assertEqual("lower", extra["extra_fv"])
        self.assertEqual(8000, extra["extra_fv_after_high"])
        self.assertEqual(700, extra["wall_after_high"])
        self.assertEqual("missing", c.supplement(parent, None, 1.)["extra_fv"])

    def test_sheet_preserves_narrow_gap(self):
        data = [(None, (13.9945, 14.048)), ("lower", (13.876, 13.993))]
        self.assertGreater(sheets.precision(data, 1), 4)
        self.assertEqual("—", sheets.interval_text(None, 1, "K", 4))
        with self.assertRaises(ValueError):
            sheets.range_of({"pickup_low": "-1", "pickup_high": "2"}, "pickup", True)

    def test_source_named_like_expression(self):
        self.pair["charge"] = {"sources": {"+V": {"axes": {}}}}
        row = self.get("victim_F/+V//IN", "electric")
        self.assertEqual("charge/+V:victim_pF//IN", row["screen_axis"])
        self.assertEqual("missing", row["screen"])
        self.assertEqual("missing", row["independent"])


if __name__ == "__main__":
    unittest.main()
