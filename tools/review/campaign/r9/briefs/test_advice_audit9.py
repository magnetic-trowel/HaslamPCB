# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The reported estimate, proposed trial and selected layout must stay distinct."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from advice_audit9 import diagnostic, paired


class AdviceTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        trials = self.root / "trials"
        trials.mkdir()
        files, rows, records = {}, {}, {}
        for i, name in enumerate(["input", "trial-e", "trial-w"]):
            pcb = trials / (name + ".kicad_pcb")
            pcb.write_text(name)
            files[name] = pcb.name
            rows[name] = {"id": None if i == 0 else str(i)}
            metrics = {k: [i + 1, i + 2] for k in ("probe_W", "pulse_W/SW", "charge_W/SW", "layout_W")}
            records[name] = {"board_sha256": sha256(pcb.read_bytes()).hexdigest(), "samples": metrics}
        parent = records["input"]["board_sha256"]
        self.save("next.out", dict(board_sha256=parent, trial={"id": "1", "estimated_layout_uW": 1.},
                                   switching={"SW": {}}))
        self.save("host.out", dict(selected="trial-w"))
        self.save("trials/result.json", dict(selected="trial-w", rows=rows,
                                              parent_sha256=parent, boards=files))
        self.save("trials/comparison.json", dict(records=records, baseline="input",
                                                  frontier=["trial-e", "trial-w"]))

    def save(self, name, data):
        (self.root / name).write_text(json.dumps(data))

    def test_unpaired_nonfinite_and_reversals(self):
        for vals in ([2], [float("inf"), 2], [None, 1]):
            with self.assertRaises(ValueError):
                paired([1, 2], vals, None)
        report = paired([1, 2], [2, 1], 0.)
        self.assertTrue(report["sign_reversal"])
        self.assertTrue(report["samples_overlap"])
        self.assertEqual(report["estimate_error"], -1.)

    def test_grid_dependence_despite_disjoint_ranges(self):
        report = paired([25.219, 23.954], [21.42, 23.950], 19.302)
        self.assertFalse(report["samples_overlap"])
        self.assertGreater(report["spread_of_deltas"], abs(report["paired_delta"][-1]))

    def test_selected_does_not_inherit_other_estimate(self):
        report = diagnostic(self.root)
        self.assertFalse(report["selected_proposal"])
        self.assertEqual(report["proposal"], "trial-e")
        self.assertEqual(report["matched"]["layout_uW"]["estimate_error"], 1. - 3e6)
        self.assertIsNone(report["residual"]["layout_uW"]["estimate"])
        self.assertEqual(report["residual"]["layout_uW"]["fine_after"], 4e6)

    def test_reject_changed_snapshot(self):
        (self.root / "trials/trial-e.kicad_pcb").write_text("changed")
        with self.assertRaisesRegex(ValueError, "changed snapshot"):
            diagnostic(self.root)


if __name__ == "__main__":
    unittest.main()
