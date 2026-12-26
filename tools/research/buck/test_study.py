# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from study import brief, evaluate


class StudyTests(unittest.TestCase):
    def test_full_load(self):
        record = evaluate(brief())
        self.assertEqual(record["status"], "ideal_full_load_only")
        self.assertAlmostEqual(record["load_A"]*3.32, 5)
        self.assertEqual([x["vin_V"] for x in record["nominal"]], [11, 13, 15])
        cases = record["sensitivity"]
        self.assertEqual(len(cases), 54)
        for x in cases:
            self.assertAlmostEqual(x["duty"]*x["vin_V"], 3.32)
            self.assertGreater(x["valley_A"], 0)
            self.assertAlmostEqual(x["valley_A"]+x["peak_A"], 2*record["load_A"])
            # Small ripple approximation, independent of the LC orbit solution.
            di = 3.32*(1-x["duty"])/(x["inductance_H"]*x["frequency_Hz"])
            approx = di/(8*x["frequency_Hz"]*x["effective_cout_F"])
            self.assertAlmostEqual(x["ripple_Vpp"]/approx, 1, delta=.005)

    def test_bad_inputs(self):
        for invalid in ("duplicate", "missing", "feedback", "power"):
            doc = brief()
            parts = doc["candidate"]["branches"]
            if invalid == "duplicate":
                parts.append(parts[0])
            elif invalid == "missing":
                parts.pop()
            elif invalid == "feedback":
                parts[-1]["ohm"] *= 2
            else:
                doc["required"]["power_out_W"] = float("nan")
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                evaluate(doc)
