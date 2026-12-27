# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from battery_corners26 import audit, integrate, start, check_inputs
from battery19n26 import paired
from power18g import PARTS, COILS, plan, scenario, metrics


class BatteryCorners(TestCase):
    def setUp(self):
        for mapping in (PARTS, COILS):
            restore = patch.dict(mapping)
            restore.start()
            self.addCleanup(restore.stop)
        raw = json.loads(Path(__file__).with_name("cell18g.json").read_text())
        design = dict(part="TPS628437DRLR", coil="LPS3015-102MRC", uH=1,
                      C1="CL10A475KO8NNNC", C2="CL21A106KAYNNNE", cout=10.)
        pins = {"1":"g", "2":"v", "3":"g", "4":"v"}
        self.deck = dict(request=raw, design=design, host=dict(members=dict(U1=dict(pins=pins))))

    def test_triangle(self):
        # Ideal 2 V to 1 V, 1 uH, 0.5 A peak. Each path conducts half the period.
        z = dict(valley=0., v=2., o=1., rh=0., rl=0., on=5e-7, off=5e-7, rate=1e6)
        out = integrate(z, 1e-6, np.diag([.1,.2]))
        self.assertAlmostEqual(out["average_A"], .25)
        self.assertAlmostEqual(out["peak_A"], .5)
        self.assertAlmostEqual(out["copper_W"], .3*.25/6)
        self.assertAlmostEqual(out["closure_A"], 0.)

    def test_corner_coverage_and_sweep_identity(self):
        p = plan(scenario(self.deck["request"]), self.deck["design"])
        support=p["support"]
        self.assertEqual(support["droop_model"],"ESR only")
        self.assertFalse(support["closed_loop_verified"])
        self.assertLess(support["loaded_V"][0],2.)
        self.assertEqual({x["load_mA"] for x in support["clamped_points"] if x["ocv_V"]==2.},{5,25,50})
        r = np.diag([.01,.02,0.,0.])
        l = r*1e-7
        row = dict(full=False, R=r, L=l, span_mm=1., metrics=metrics(p,r,l,None,None))
        result = audit(self.deck, [row])
        self.assertIsNone(result["declared_step_s"])
        self.assertFalse(result["closed_loop_verified"])
        self.assertAlmostEqual(result["output_W"], .01845)
        self.assertAlmostEqual(result["mean_loss_W"], row["metrics"]["battery_W"])
        self.assertEqual(len(result["points"]), 36)
        for q in result["points"]:
            self.assertEqual(q["within_efficiency_table"], q["ocv_V"]>2)
            self.assertEqual(len(q["process"]),4)
            unresolved = [c["uH"] for c in q["process"] if c["status"]=="requires timing change"]
            self.assertEqual(unresolved,[1.2,1.2] if (q["ocv_V"],q["load_mA"])==(2,50) else [])
            self.assertLess(q["copper_error_W"], 1e-12)
            self.assertGreater(q["step_one_clock_V"], q["step_esr_V"])
            for case in q["process"]:
                if case["status"] == "fixed on time":
                    self.assertAlmostEqual(case["average_A"], q["load_mA"]*.001)
                    self.assertLessEqual(case["rate_Hz"], 1.5e6)
        cases = result["points"][-1]["process"]
        self.assertEqual([(x["uH"],x["tolerance"]) for x in cases],
                         [(.8,"low"),(.8,"high"),(1.2,"low"),(1.2,"high")])
        self.assertGreater(cases[0]["peak_A"],cases[2]["peak_A"])
        self.assertGreater(cases[0]["ripple_screen_V"],cases[1]["ripple_screen_V"])
        row["metrics"]["hours"] *= 2
        with self.assertRaisesRegex(ValueError,"incompatible"):
            audit(self.deck,[row])

    def test_binding(self):
        with TemporaryDirectory() as folder:
            paths = [Path(folder)/name for name in ("parent","child")]
            for p in paths:
                p.write_text(p.name)
            fake = [dict(span_mm=h, full=False, metrics={"hours":1.}) for h in (1.,.5)]
            with patch("battery19n26.replay",return_value=fake):
                result = paired(*paths,self.deck)
            self.assertTrue(check_inputs(self.deck,result,paths)["boards_checked"])
            self.assertFalse(check_inputs(self.deck,result)["boards_checked"])
            with self.assertRaisesRegex(ValueError,"board pair"):
                check_inputs(self.deck,result,paths[::-1])
            with self.assertRaisesRegex(ValueError,"deck"):
                check_inputs({},result,paths)
            result["parent"][0]["full"] = True
            with self.assertRaisesRegex(ValueError,"checksum"):
                check_inputs(self.deck,result,paths)

    def test_pin_strap(self):
        startup = start(self.deck,25)
        self.assertLess(startup["charge_C"]["low"],startup["charge_C"]["typ"])
        self.assertFalse(startup["inrush_peak_verified"])
        self.deck["host"]["members"]["U1"]["pins"]["3"] = "other"
        with self.assertRaisesRegex(ValueError,"VSET"):
            start(self.deck,25)
