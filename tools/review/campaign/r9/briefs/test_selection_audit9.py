# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the independent blind selector audit on synthetic native diagnostics."""
from collections import Counter
from pathlib import Path
import json
import tempfile
import unittest

from selection_audit9 import warning_audit, warning_summary, verified


def report(*items, unit="mm"):
    return {"coordinate_units": unit, "violations": list(items)}


def issue(kind, *points, severity="warning"):
    return {"type": kind, "severity": severity, "items":
            [{"pos": {"x": p[0], "y": p[1]}, "description": "not for the selector"}
             for p in points]}


class TestWarningCoverage(unittest.TestCase):
    def test_motion_and_duplicate_items(self):
        old = issue("silk", (1, 1), (2, 3))
        swapped = issue("silk", (2, 3), (1, 1))
        new = issue("silk", (9, 9))
        before = report(old, old, old)
        count, delta = warning_summary(before, report(swapped, new, new))
        self.assertEqual(count, {"silk": 3})
        self.assertEqual(delta, {"silk": {"count": 2, "example_mm": [[9, 9]]}})

    def test_only_locations_with_explicit_mm_units(self):
        no_location = issue("free")
        error = issue("short", (2, 2), severity="error")
        invalid = issue("other", (float("inf"), 2))
        counts, delta = warning_summary(report(), report(no_location, error, invalid))
        self.assertEqual(counts, {"free": 1, "other": 1})
        self.assertFalse(delta)
        counts, delta = warning_summary(report(), report(issue("free", (2, 2)), unit="in"))
        self.assertEqual(counts, {"free": 1})
        self.assertFalse(delta)

    def test_legacy_history_is_flagged(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"drc.json"
            before = report(issue("copper", (1, 2)))
            path.write_text(json.dumps(report(issue("copper", (9, 9)))))
            checks = Counter()
            warning_audit(before, path, {"warnings": 1}, checks)
            self.assertEqual(checks["warning_types_missing"], 1)
            self.assertEqual(checks["new_warning_locations_missing"], 1)
            with self.assertRaises(ValueError):
                warning_audit(before, path, {"warning_types": {"silk": 1}}, Counter())
            with self.assertRaises(ValueError):
                warning_audit(before, path, {"new_warning_locations": {}}, Counter())
            with self.assertRaises(ValueError):
                verified(path, "0" * 64)

    def test_absent_evidence_does_not_imply_native_acceptance(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"missing.json"
            checks = Counter()
            warning_audit(report(), path, {"status": "invalid"}, checks)
            self.assertEqual(checks["no_native_report"], 1)
            with self.assertRaises(ValueError):
                warning_audit(report(), path, {"warnings": 0}, Counter())


if __name__ == "__main__":
    unittest.main()
