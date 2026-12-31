# SPDX-License-Identifier: GPL-3.0-or-later
"""Input, interval and refusal controls for the R14 portable comparison."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

import portable_coverage as pc


def deposits(a, b):
    return dict(area_weighted=dict(rise_K=a), equal_supported=dict(rise_K=b))


def sample(delta=0, step=0.25):
    thermal = pc.bounds([3 + delta, 3.2 + delta])
    loss = pc.bounds([0.1 + delta, 0.2 + delta])
    return dict(job=dict(hold="", eligible=True), score=dict(grid_mm=[step, 0.125]),
                pitches=[0.3, 0.2], portable=dict(thermal=thermal, dc=loss),
                secondary=dict(secondary=thermal, includes_split=False),
                original=dict(thermal_rise_K=dict(steady=thermal),
                              dc_W={k: loss for k in pc.DC_METHODS}))


def decision():
    return dict(common_mm=[0.3, 0.2], full=True, selected=True, scope="paired",
                direction=dict(thermal_rise_K="lower", dc_W="lower"))


def one(axis, left=None, right=None, signed=None):
    return pc.compare_pair(axis, dict(same=False, duplicate=False), signed or decision(),
                           left or sample(), right or sample(1))


class Coverage(unittest.TestCase):
    def test_two_contacts_two_grids(self):
        r = pc.interval([deposits(12, 13), deposits(10, 8)])
        self.assertEqual(r, dict(low=8, median=11, high=13, grid_span=2, contact_span=2))
        with self.assertRaises(ValueError):
            pc.interval([deposits(10, 11)])

    def test_steady_state_bound(self):
        self.assertEqual(pc.power_check(5, 0.1, 1000, 10), 5)
        with self.assertRaises(ValueError):
            pc.power_check(4.9, 0.1, 1000, 10)

    def test_source_and_balance(self):
        source = dict(part_W={"U1": 0.09}, h_W_m2K=10)
        m = dict(rise_K=6, relative_energy=0, residual=0, input_W=0.1, released_W=0.1)
        data = dict(status="solved", dc=dict(original_W=0.01, restored_W=0.01, relative_total_error=0),
                    area_relative=0, surface_mm2=1000, part_W=0.09, heater_contacts_mm2={"U1": 1},
                    area_weighted=m, equal_supported=m)
        pc.verify_heat(data, source, 0.01)
        for invalid in (dict(heater_contacts_mm2={"U1": 0}), dict(part_W=0.0),
                        dict(area_relative=1e-4), dict(area_weighted=dict(m, residual=1e-3)),
                        dict(equal_supported=dict(m, input_W=0.09)),
                        dict(equal_supported=dict(m, released_W=0.09))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                pc.verify_heat(data | invalid, source, 0.01)
        data.update(status="passive split solved", added_nodes=3, split_cells=2, relative_faces=0)
        pc.verify_heat(data, source, 0.01)
        data["relative_faces"] = 0.1
        with self.assertRaises(ValueError):
            pc.verify_heat(data, source, 0.01)

    def test_touching_ranges_and_method_reversal(self):
        x, y, z = map(pc.bounds, ([1, 2], [2, 3], [3, 4]))
        self.assertEqual(pc.compare_intervals(x, y), "overlap")
        self.assertEqual(pc.across_methods({"a": x, "b": z}, {"a": z, "b": x}), "reversal")
        self.assertEqual(pc.across_methods({"a": x}, {"a": z, "b": x}), "unavailable")

    def test_directions_and_overlaps(self):
        self.assertEqual(pc.outcome("higher", "lower"), "opposite")
        self.assertEqual(pc.outcome("lower", "overlap"), "portable_overlap")
        self.assertEqual(pc.outcome("overlap", "higher"), "reference_overlap")
        self.assertEqual(pc.outcome("overlap", "overlap"), "both_overlap")
        self.assertEqual(pc.outcome("reversal", "lower"), "reference_method_reversal")
        for axis in pc.AXES:
            self.assertEqual(one(axis)["result"], "agree")

    def test_primary_hold_preserved(self):
        held = decision() | dict(full=False)
        self.assertEqual(one("thermal_primary", signed=held)["result"], "missing_reference")
        self.assertEqual(one("thermal_secondary", signed=held)["result"], "agree")
        a = sample()
        a["job"]["hold"] = "mechanical"
        self.assertEqual(one("thermal_secondary", left=a)["result"], "ineligible")

    def test_unmatched_grids(self):
        alternate = sample(1, 0.30)
        self.assertEqual(one("thermal_secondary", right=alternate)["result"], "missing_portable")
        self.assertEqual(one("dc_primary", right=alternate)["result"], "agree")
        alternate["pitches"] = [0.25, 0.2]
        with self.assertRaises(ValueError):
            one("dc_primary", right=alternate)

    def test_insufficient_dc_methods(self):
        x, y = sample(), sample(1)
        for v in (x, y):
            v["original"]["dc_W"].pop("overlay_wall")
        self.assertEqual(one("dc_primary", x, y)["result"], "missing_reference")
        incorrect = decision()
        incorrect["direction"]["dc_W"] = "higher"
        with self.assertRaises(ValueError):
            one("dc_primary", signed=incorrect)

    def test_duplicate_labels(self):
        a, b = sample(), sample(1)
        def row(arm, artifact):
            return dict(job=artifact, artifact_sha=artifact, case="common", arm=arm, id="id")
        lookup = {("b", 1, "a"): row("a", "A"), ("b", 1, "copy"): row("copy", "A"),
                  ("b", 1, "b"): row("b", "B")}
        p = decision() | dict(board="b", seed=1, left="a", right="b", same=False)
        pairs = [p, p | dict(left="copy"), p | dict(right="copy", same=True)]
        results = list(pc.comparisons("study", dict(comparisons=pairs), lookup, {"A": a, "B": b}))
        self.assertEqual([r["result"] for r in results if r["axis"] == "dc_primary"],
                         ["agree", "duplicate", "same_artifact"])

    def test_portable_packet_and_holds(self):
        r = dict(job="j", board="b", file_sha="pcb")
        spec = dict(part_W={"U1": 0.09}, h_W_m2K=10)
        v = dict(job="j", board="b", sha256="pcb", issues=[], peak_rise_K=[6, 5.9],
                 board_mm2=[1000, 1000], dc_W=[0.01, 0.01], residual=[0, 0],
                 balance=[0, 0], grid_mm=[0.25, 0.125], triangles=[10, 20], mesh_sha256=["a", "b"])
        self.assertEqual(pc.portable(v, r, spec)["thermal"]["low"], 5.9)
        self.assertEqual(pc.portable(v | dict(issues=["capacity"]), r, spec), {})
        for bad in (dict(mesh_sha256=["a", "a"]), dict(grid_mm=[0.2, 0.2]),
                    dict(board_mm2=[1000, 990]), dict(balance=[0.001, 0]),
                    dict(job="other"), dict(triangles=[10, 9])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pc.portable(v | bad, r, spec)
        required = dict(manifest="m", eligible={"j": "pcb"})
        for bad in ([], [v, v], [v | dict(sha256="changed")]):
            with self.assertRaises(ValueError):
                pc.check_records(required, dict(records=bad, manifest="m"))

    def test_contours_preserve_junctions_and_corners(self):
        a, b, c, d = (0, 0), (1, 0), (2, 0), (1, 1)
        self.assertEqual(pc.graph_stats([[a, a, b, c]]), ({a, b, c}, 1, 1))
        self.assertEqual(pc.graph_stats([[a, b, c], [d, b]])[1], 0)
        self.assertEqual(pc.graph_stats([[a, b, d]])[1], 0)
        self.assertEqual(pc.graph_stats([[a, (10**10, 1), (2*10**10, 3)]])[1], 0)

    def test_reuse_key_covers_fixture_rules_and_board(self):
        row = dict(case="case", artifact_sha="files", file_sha="pcb", seed=1, arm="fit")
        key = pc.reusable_key(row)
        self.assertEqual(pc.reusable_key(row | dict(seed=2, arm="raw")), key)
        for item in ("case", "artifact_sha", "file_sha"):
            self.assertNotEqual(pc.reusable_key(row | {item: "different"}), key)

    def test_exact_replay_preserves_cost_and_origin(self):
        original = dict(job="source", sha256="pcb", board="board", seconds=12.0, cpu_s=7.5,
                        worker_peak_KiB=128, peak_rise_K=[3.1, 3.2])
        link = dict(source_job="source", receipt="original")
        row = dict(case="fixture", artifact_sha="files", file_sha="pcb")
        prior = {pc.reusable_key(row): (original, link)}
        stamp = dict(manifest="manifest", eligible={"target": "pcb"})
        locked = [dict(job="target", board="board", seed=12, arm="alternative")]
        inputs = (stamp, dict(records=[row]), {}, {}, locked)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "result.json"
            with patch.object(pc, "cached_scores", return_value=prior), \
                 patch.object(pc, "verify_inputs", return_value=inputs), \
                 patch.object(pc, "read", return_value=[{}]):
                links = pc.replay_screen(root, out, None, {}, None, ())
            data = pc.read(out)
            self.assertEqual(links["target"], link)
            self.assertEqual(data["replay"], links)
            target = pc.check_records(stamp, data)["target"]
            self.assertEqual(target["seed"], 12)
            for key in ("seconds", "cpu_s", "worker_peak_KiB", "peak_rise_K"):
                self.assertEqual(target[key], original[key])

    def test_corrupt_checksum(self):
        with TemporaryDirectory() as work:
            p = Path(work) / "check.json"
            pc.save(p, {"value": 0})
            self.assertEqual(pc.checked(p)["value"], 0)
            p.write_text(json.dumps(pc.read(p) | dict(value=1)))
            with self.assertRaises(ValueError):
                pc.checked(p)


if __name__ == "__main__":
    unittest.main()
