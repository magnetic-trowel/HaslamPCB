# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression checks for the separate origin and contact diagnostics."""
from copy import deepcopy
import unittest

import score10 as score
import stability10 as stress


class SensitivityChecks(unittest.TestCase):
    @staticmethod
    def fixture(name, watts):
        return dict(board="b", seed=1, arm=name, case="case", job=name, strict=True,
                    axes={k:{"peec":score.interval([watts])}
                          for k in ("dc_W","max_drop_V","concentration_A_mm2")},
                    projection={"fixed":{"peec":score.interval([watts+.5])}}, missing={})

    @staticmethod
    def contacts(watts):
        values = [dict(pitch_mm=p, triangle=dict(loss_W=watts),
                       fv=dict(land=[dict(loss_W=watts)])) for p in (.035,.018)]
        return dict(rails={"net":dict(distinct_triangle_meshes=2,samples=values)})

    @staticmethod
    def origins(default, shifted):
        def measurement(w):
            return dict(loss_W=w, rail_W={"net":w}, max_drop_V=w, concentration_A_mm2=w)
        return dict(grids=[dict(pitch_mm=.2, original=measurement(default),
                                half=measurement(shifted))])

    def test_translation_and_replacement_are_separate(self):
        a,b = self.fixture("a",1.), self.fixture("b",2.)
        saved = deepcopy((a,b))
        origins = {"a":self.origins(1.,3.),"b":self.origins(2.,2.)}
        contacts = {"a":self.contacts(4.),"b":self.contacts(2.)}
        q = stress.pair(a,b,origins.get,contacts.get)
        self.assertEqual(q["primary"],"left-dominates")
        for name in ("dc_W","subtotal/fixed","concentration_A_mm2","max_drop_V"):
            axis = q["axes"][name]
            self.assertTrue(axis["primary_sign_reversal"] and axis["any_origin_reversal"])
            self.assertEqual(axis["any_contact_reversal"],name in ("dc_W","subtotal/fixed"))
        self.assertEqual(saved,(a,b))

    def test_unrelated_missing_axis_does_not_hide_a_dc_reversal(self):
        a,b = self.fixture("a",1.), self.fixture("b",2.)
        a["missing"]["thermal"] = "not measured"
        origins = {"a":self.origins(1.,3.),"b":self.origins(2.,2.)}
        contacts = {"a":self.contacts(1.),"b":self.contacts(2.)}
        q = stress.pair(a,b,origins.get,contacts.get)
        self.assertEqual(q["primary"],"incomplete")
        self.assertIn("incomplete primary coverage", q["gaps"])
        self.assertTrue(q["axes"]["dc_W"]["primary_sign_reversal"])

    def test_missing_support_never_fabricates_a_reversal(self):
        a,b = self.fixture("a",1.), self.fixture("b",2.)
        origins = {"a":self.origins(1.,3.),"b":self.origins(2.,2.)}
        origins["a"]["grids"][0]["half"] = {"unsupported":"topology"}
        contacts = {"a":self.contacts(1.),"b":self.contacts(2.)}
        contacts["b"]["rails"]["net"]["distinct_triangle_meshes"] = 1
        q = stress.pair(a,b,origins.get,contacts.get)
        self.assertTrue(q["gaps"])
        self.assertFalse(q["axes"]["dc_W"]["primary_sign_reversal"])
        self.assertFalse(q["axes"]["dc_W"]["any_origin_reversal"])


if __name__ == "__main__":
    unittest.main()
