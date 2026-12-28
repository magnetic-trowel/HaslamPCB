# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small R8 contact fixtures. Run python -m unittest test_contacts8."""
import json
from pathlib import Path
import tempfile
import unittest

try:
    import shapely as sh
    import contacts8 as audit
    from haslam.board.model import Via
    from haslam.physics import copper_sheet
    from haslam.review.dc import Snapshot
except ModuleNotFoundError as exc:
    if exc.name.split(".")[0] not in {"haslam", "numpy", "scipy", "shapely"}:
        raise
    raise unittest.SkipTest("requires the full Haslam environment") from exc


def pair(gap_nm, bridge=True):
    x = .3 + gap_nm*1e-6
    pads = [("pad", sh.box(-.6,-.4,0,.4)), ("via", sh.Point(x,0).buffer(.3))]
    traces = [("bridge", sh.box(-.5,-.1,x,.1))] if bridge else []
    row, = audit.labels(pads, traces, [])
    json.dumps(row, allow_nan=False)
    return row


def probe(gap_nm, bridge, pitch):
    """One ampere crosses one finite barrel and a trace on the opposite face."""
    x = .3 + gap_nm*1e-6
    pads = [("A", sh.box(-.6,-.4,0,.4), ["F.Cu"]), ("B", sh.box(1.9,-.4,2.5,.4), ["B.Cu"])]
    vias = [Via("via","GND",x,0.,.6,.3,["F.Cu","B.Cu"])]
    metal = {"B.Cu":[sh.box(x,-.1,2,.1)]}
    if bridge:
        metal["F.Cu"] = [sh.box(-.5,-.1,x,.1)]
    return copper_sheet.evaluate("GND", [], vias, pads, metal, {"A":1., "B":-1.},
        {"F.Cu":.035,"B.Cu":.035}, 1.6, {"F.Cu":0., "B.Cu":0.}, pitch=pitch,
        z={"F.Cu":0., "B.Cu":1.6}, electrical_only=True, loss_map="review")


class ContactTests(unittest.TestCase):
    def test_tangent_is_not_evidence_of_a_finite_contact(self):
        single = pair(0., False)
        self.assertEqual(single["kind"], "boundary only")
        self.assertEqual(single["overlap_mm2"], 0)
        self.assertTrue(single["merged"])
        self.assertFalse(single["bridge_tracks"])
        self.assertEqual(pair(0.)["bridge_tracks"], ["bridge"])
        edge = audit.contact(sh.box(-1.,0.,0.,1.), sh.box(0.,0.,1.,1.), [("touch",sh.box(-1.,0.,0.,1.))])
        self.assertEqual(edge["kind"], "shared edge")
        self.assertEqual(edge["shared_edge_mm"], 1.)
        self.assertFalse(edge["bridge_tracks"])
        # The frozen kernel reports a finite result even without a bridge.
        # That demonstrates the ideal-contact assumption only.
        r = probe(0., False, .25)
        self.assertAlmostEqual(r["via_dc"][0][3], 1.)
        self.assertGreater(r["via_dc"][0][4], 0.)

    def test_subgrid_and_nearly_tangent_gaps(self):
        for gap in (.022312, .156252):
            row = pair(gap)
            self.assertEqual(row["kind"], "gap")
            self.assertFalse(row["merged"])
            self.assertEqual(row["bridge_tracks"], ["bridge"])
            self.assertEqual([r["pitch_mm"] for r in row["collisions"]], [.5, .25])
            for pitch in (.5,.25):
                with self.assertRaisesRegex(copper_sheet.Unsupported, "overlapping contacts"):
                    probe(gap, True, pitch)
                with self.assertRaises(copper_sheet.OpenCircuit):
                    probe(gap, False, pitch)
        # Well outside the union and labeling distances. Proximity alone
        # must not merge these contacts or manufacture a collision.
        self.assertFalse(pair(.885233)["collisions"])
        self.assertFalse(pair(1.)["merged"])
        with self.assertRaises(copper_sheet.OpenCircuit):
            probe(1., False, .25)
        self.assertAlmostEqual(probe(1., True, .25)["via_dc"][0][3], 1.)

    def test_real_narrow_overlap_and_transitive_ideal_contacts(self):
        row = pair(-1., False)
        self.assertEqual(row["kind"], "area")
        self.assertGreater(row["overlap_mm2"], 0.)
        self.assertTrue(row["merged"])
        self.assertAlmostEqual(probe(-1., False, .25)["via_dc"][0][3], 1.)
        a, b = sh.box(-1,-1,0,1), sh.box(.156252e-6,-1,1,1)
        self.assertEqual(audit.contact(a, sh.box(-.02e-6,-1,1,1), [])["kind"], "subgrid overlap")
        rows = audit.labels([("a",a),("b",b),("third",sh.box(-.2,-.5,.2,.5))], [], [])
        self.assertTrue(all(r["merged"] and r["joined_by_area"] and not r["collisions"] for r in rows))

    def test_saved_board_contact_and_terminal_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"contact.kicad_pcb"
            for x, kind in [(.299999, "area"), (.3, "boundary only"), (.300001, "gap")]:
                path.write_text(f'''(kicad_pcb (version 20260101)
                  (layers (0 "F.Cu" signal)(2 "B.Cu" signal))
                  (footprint "pin" (layer "F.Cu")(at -.3 0)(property "Reference" "A")
                    (pad "1" smd rect (at 0 0)(size .6 .8)(layers "F.Cu")(net "GND")))
                  (footprint "pin" (layer "B.Cu")(at 2.2 0)(property "Reference" "B")
                    (pad "1" smd rect (at 0 0)(size .6 .8)(layers "B.Cu")(net "GND")))
                  (via (at {x} 0)(size .6)(drill .3)(layers "F.Cu" "B.Cu")(net "GND"))
                  (segment (start {x} 0)(end 2.2 0)(width .2)(layer "B.Cu")(net "GND")))''')
                s = Snapshot(path)
                view = audit.inspect(s, "GND", "F.Cu")
                self.assertEqual(view["nearby"][0]["kind"], kind)
                self.assertEqual(view["merged_without_area"], int(kind == "boundary only"))
                # Only the direct kernel fixture above pins the old point-only
                # behavior. A reviewer can reject it before the sheet solve.
                if kind != "boundary only":
                    r = s.solve("GND", {"A.1":1., "B.1":-1.}, pitch=.25)
                    self.assertEqual("error" in r, kind == "gap")


if __name__ == "__main__":
    unittest.main()
