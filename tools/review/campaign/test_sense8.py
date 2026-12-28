# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Analytic, reciprocal and failure controls. Run python -m unittest test_sense8."""
import json
from pathlib import Path
import tempfile
import unittest

try:
    import sense8 as audit
except ModuleNotFoundError as exc:
    if exc.name.split(".")[0] not in {"haslam","numpy","scipy","shapely"}:
        raise
    raise unittest.SkipTest("requires the full Haslam environment") from exc


def terminal(ref, x, width=.2, y=0.):
    return f'''(footprint "terminal" (layer "F.Cu")(at {x} {y})
                (property "Reference" "{ref}")
                (pad "1" smd rect (at 0 0)(size {width} 1)(layers "F.Cu")(net "S")))'''


def strip(extra=""):
    # Each sense pad spans the strip width. The exposed length from
    # the right edge of P to the left edge of N is exactly 2.8 mm.
    return f'''(kicad_pcb (version 20260101)
              (layers (0 "F.Cu" signal)(2 "B.Cu" signal))
              {terminal("A",-.5,1.)}{terminal("P",1.5)}{terminal("N",4.5)}
              {terminal("B",6.5,1.)}{extra}
              (segment (start 0 0)(end 6 0)(width 1)(layer "F.Cu")(net "S")))'''


class SenseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.board = Path(folder.name)/"bar.kicad_pcb"
        self.board.write_text(strip())
        self.loads = Path(folder.name)/"loads.json"
        self.drive = {"A.1":1., "B.1":-1.}
        self.pair = ("P.1","N.1")
        self.expected = 1.72e-5 * 2.8 / (.035 * 1.)

    def test_signed_voltage_and_reciprocal_currents(self):
        s = audit.Snapshot(self.board)
        for drive,pair,factor in [
                (self.drive, self.pair, 1.), (self.drive, self.pair[::-1], -1.),
                ({"A.1":-.25,"B.1":.25}, self.pair, -.25),
                ({"A.1":.5,"N.1":.5,"B.1":-1.}, self.pair, .5)]:
            self.loads.write_text(json.dumps({"S":drive}))
            rows, reused = audit.cartesian(self.board, self.loads, pair, "S", (.10,.05,.025))
            self.assertFalse(reused)
            self.assertEqual(len(rows), 6)
            # A shifted Cartesian grid clips both strip edges. Verify
            # second-order convergence separately for each grid origin.
            for start in range(2):
                a,b,c = [r["signed_V"] for r in rows[start::2]]
                err = [abs(v-factor*self.expected) for v in (a,b,c)]
                self.assertLess(err[1], .30*err[0])
                self.assertLess(err[2], .30*err[1])
                self.assertLess(err[2], 5e-5*abs(factor*self.expected))
                self.assertAlmostEqual((4*c-b)/3, factor*self.expected, places=9)
            sheets, links = audit.fv8.net_model(s.saved, s.board, "S", {**dict.fromkeys(pair,0.), **drive})
            aligned = audit.fv8.transfer(sheets, drive, pair, .10, phase=(.5,.5), links=links)
            self.assertAlmostEqual(aligned["sense_V"], factor*self.expected, places=9)
            for row in rows:
                self.assertAlmostEqual(row["signed_V"], row["reverse_V"], places=9)
                self.assertLess(row["reciprocity_relative_to_bound"], 1e-8)
            for h in (.50,.25):
                row = audit.finite_element(s, "S", drive, pair, h)
                self.assertAlmostEqual(row["signed_V"], factor*self.expected, places=9)
                self.assertAlmostEqual(row["reverse_V"], factor*self.expected, places=9)
                self.assertLess(row["reciprocity_relative_to_bound"], 1e-8)

    def test_rejects_invalid_or_inactive_taps(self):
        self.loads.write_text(json.dumps({"S":self.drive}))
        for extra,pair in [("",("P.1","P.1")), ("",("P.1","missing")),
                           (terminal("P",3.),self.pair),
                           (terminal("X",3.,y=3.),("P.1","X.1"))]:
            self.board.write_text(strip(extra))
            s = audit.Snapshot(self.board)
            with self.assertRaises(ValueError):
                audit.finite_element(s, "S", self.drive, pair, .25)
            with self.assertRaises(ValueError):
                audit.cartesian(self.board, self.loads, pair, "S", (.1,))
        with self.assertRaises(ValueError):
            audit.finite_element(s, "S", {"A.1":1.}, self.pair, .25)

    def test_sign_crossing_does_not_prove_lower_magnitude(self):
        a,b = [-4.,-2.],[-.5,.5]
        self.assertEqual(audit.direction(a,b), "higher")
        self.assertEqual(audit.direction(audit.magnitude(a), audit.magnitude(b)), "lower")
        self.assertEqual(audit.polarity(b), "uncertain")
        self.assertEqual(audit.magnitude(b), (0., .5))
        self.assertEqual(audit.direction(audit.magnitude(b), (.01,.1)), "overlap")
        sample = dict(fv=[dict(signed_V=.1)],
                      fem=[dict(signed_V=x, repeated=i==2) for i,x in enumerate((.2,.1,.1))])
        self.assertNotIn("fem_refined", audit.offsets(sample))
        self.assertFalse(audit.offsets(dict(sample, error="failed")))


if __name__ == "__main__":
    unittest.main()
