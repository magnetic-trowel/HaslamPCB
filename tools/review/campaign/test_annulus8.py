# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small R8 radial-contact controls. Run python -m unittest test_annulus8."""
from dataclasses import replace
import json
from types import SimpleNamespace
import unittest

try:
    import shapely as sh
    import annulus8 as audit
    import annulus_host8 as host
    import annulus_verify8 as verify
    import fv8
    from haslam.board.model import Via
except ModuleNotFoundError as exc:
    if exc.name.split(".")[0] not in {"haslam", "numpy", "scipy", "shapely"}:
        raise
    raise unittest.SkipTest("requires the full Haslam environment") from exc


class AnnulusTests(unittest.TestCase):
    def test_cartesian_adapter_preserves_pad_and_sheet_outlines(self):
        layers = ["F.Cu","B.Cu"]
        via = Via("v","GND",0.,0.,.6,.3,layers)
        board = SimpleNamespace(vias=[via],stackup=SimpleNamespace(copper=layers))
        pad = fv8.Contact("P",sh.box(-2.,-.5,-1.,.5))
        track = sh.box(-1.5,-.1,0.,.1)
        disc = sh.Point(0.,0.).buffer(.3,quad_segs=24)
        sheets = [fv8.Sheet(.035,track,(pad,fv8.Contact("via:0:"+layer,disc))) for layer in layers]
        faces = verify.finite_sheets(sheets,board,"GND")
        for old,new in zip(sheets,faces):
            self.assertIs(new.contacts[0], pad)
            self.assertEqual(old.contacts[1].shape, disc)
            self.assertEqual(new.contacts[1].shape.bounds,(-.15,-.15,.15,.15))
            self.assertTrue(new.metal.equals(track.union(disc)))
        with self.assertRaises(ValueError):
            verify.finite_sheets(sheets[:1],board,"GND")

    def test_cartesian_contact_model_reverses_the_choice(self):
        result = audit.reversal()
        json.dumps(result, allow_nan=False)
        groups = result["samples"]
        self.assertAlmostEqual(result["strap_V"]*1e6, 98.285714, places=5)
        for row in groups["strap"]:
            if row["phase"] == (.5,.5):
                self.assertAlmostEqual(row["signed_V"], result["strap_V"], places=9)
        for row in groups["ideal"]:
            self.assertEqual(row["signed_V"], 0.)
        # Require a material reversal across all pitches and phases.
        for metric in ("signed_V", "loss_W", "drop_V"):
            samples = {k:[r[metric] for r in v] for k,v in groups.items()}
            self.assertLess(max(samples["ideal"]), min(samples["strap"]))
            self.assertGreater(min(samples["annulus"]), max(samples["strap"]))
        self.assertGreater(min(r["signed_V"] for r in groups["annulus"]), 2*result["strap_V"])

    def test_radial_resistance_separate_from_barrel(self):
        result = audit.control()
        json.dumps(result, allow_nan=False)
        rows = result["rows"]
        self.assertEqual(tuple(r["pitch_mm"] for r in rows[:2]), audit.PITCHES)
        self.assertAlmostEqual(result["expected_ring_ohm"] * 1e6, 54.2133, places=3)
        self.assertAlmostEqual(result["expected_barrel_ohm"] * 1e6, 1321.6823, places=3)
        self.assertLess(rows[-1]["ring_relative_error"], .005)
        for row in rows:
            self.assertLess(row["barrel_relative_error"], 1e-7)
            self.assertLess(row["residual"], 1e-7)
            self.assertAlmostEqual(row["drop_V"], row["loss_W"])

    def test_outer_copper_added_on_every_face_without_changing_board(self):
        layers = ["F.Cu", "B.Cu"]
        via = Via("v", "GND", 3., 5., .6, .3, layers)
        disc = sh.Point(3.,5.).buffer(.3)
        fills = {"F.Cu":[disc]}
        new, copper = audit.annuli([via], fills, layers)
        self.assertEqual(via.size, .6)
        self.assertEqual(fills, {"F.Cu":[disc]})
        self.assertEqual(new, [replace(via, size=.3)])
        for layer in layers:
            self.assertTrue(sh.union_all(copper[layer]).equals(disc))
        for invalid in (replace(via, type="blind"), replace(via, layers=["B.Cu"]),
                        replace(via, size=.3), replace(via, drill=0.)):
            with self.assertRaises(ValueError):
                audit.annuli([invalid], fills, layers)

    def test_observations_without_separation_or_missing_result(self):
        def result(interval):
            return {"ranges":{model:{"probe_W":interval} for model in audit.MODELS}}
        a = result([2.,3.])
        self.assertEqual(audit.compare(a, {})["unresolved"], True)
        for bounds, direction in [([1.,2.],"overlap"), ([2.,3.],"same"), ([0.,1.],"lower"),
                                  ([4.,5.],"higher")]:
            for row in audit.compare(a, result(bounds)).values():
                self.assertEqual(row["probe_W"], direction)

    def test_host_combines_nets_at_matching_pitches(self):
        samples = {"loss_W/a":[1.,4.], "loss_W/b":[5.,3.],
                   "drop_V/a":[6.,2.], "drop_V/b":[1.,5.]}
        self.assertEqual(host.totals(samples), {"probe_W":[6.,7.], "max_drop_V":[6.,5.]})
        with self.assertRaises(ValueError):
            host.totals(dict(samples, **{"drop_V/b":[1.]}))

    def test_host_distinguishes_model_overlap_and_reversal(self):
        def board(ideal, annulus):
            def rows(values):
                return [dict(loss_W=v, drop_V=v, pitch_mm=h)
                        for v,h in zip(values,audit.PITCHES)]
            net = dict(via_count=1, ideal=rows(ideal), annulus=rows(annulus))
            return {"nets":{"A":net}}
        p = dict(selected="trial-01", boards={"input":board([2.,3.],[6.,7.]),
                                            "trial-01":board([.5,1.],[4.,5.])})
        row = next(host.compare("fixture",p))
        self.assertEqual(row["direction"], dict(ideal="lower", annulus="lower", envelope="overlap"))
        self.assertFalse(row["reversal"])
        p["boards"]["trial-01"] = board([.5,1.],[8.,9.])
        row = next(host.compare("fixture",p))
        self.assertTrue(row["reversal"])
        self.assertEqual(row["pitch_reversal_mm"], list(audit.PITCHES))
        p["boards"]["trial-01"]["nets"]["A"]["annulus"][1] = dict(error="bad mesh")
        self.assertTrue(next(host.compare("fixture",p))["unresolved"])


if __name__ == "__main__":
    unittest.main()
