# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls for diagnostic-only human measurements."""
import unittest

import conditional10
import lock10


class ReferenceChecks(unittest.TestCase):
    def setUp(self):
        self.ref = dict(chosen=True,lock=dict(stage="layout",
                     fixture={"source"+lock10.PCB:"abc","source.kicad_pro":"def"},
                     files={lock10.PCB:"abc",".kicad_pro":"def"}))
        self.native = dict(strict=False,submitted_clean=True,refill_clean=True,
            geometry=dict(changed_anchors=[]),nets={"bus":dict(open_groups=0)},
            snapshots={"refill":dict(netless_zone_ids=[])},
            issues=["submitted mechanical feasibility"])

    def test_raw_numpy_values_and_partial_heat(self):
        import numpy as np
        from unittest.mock import patch
        dc = dict(loss_W=np.float64(.2),drop_V={"n":np.float64(.4)},
                  sense_V={"tap":np.float64(-.00005)},
                  concentration=dict(loss_weighted_rms_A_mm2=np.float64(12.)))
        a = dict(dc=dc,thermal=dict(rise_K=np.float64(9.)))
        b = dict(dc=dc,thermal_error="unresolved edge cell")
        field = dict(inputs=dict(drives={},loops={},sense={"tap":{}}),
                     grids=[dict(mesh_sha256="a",terminal=a),dict(mesh_sha256="b",terminal=b)])
        fv = dict(dc_W={},max_drop_V={},sense_V={})
        with patch.object(conditional10.score10,"finite_volume",return_value=fv):
            axes = conditional10.numerical_axes({},field)
            self.assertEqual(axes["sense_V/tap"]["peec"]["median"],.00005)
            self.assertNotIn("thermal_rise_K",axes)
            b["thermal"] = dict(rise_K=np.float64(7.))
            self.assertEqual(conditional10.numerical_axes({},field)["thermal_rise_K"]["steady"]["median"],8.)

    def test_original_with_uncertain_body(self):
        self.assertIsNone(conditional10.allowed(self.ref,self.native))
        self.assertFalse(self.native["strict"])

    def test_changed_rule_sidecar(self):
        self.ref["lock"]["files"][".kicad_pro"] = "different"
        self.assertIsNotNone(conditional10.allowed(self.ref,self.native))

    def test_open_conductor(self):
        self.native["nets"]["bus"]["open_groups"] = 1
        self.assertIsNotNone(conditional10.allowed(self.ref,self.native))

    def test_failed_original_or_refill(self):
        for key in ("submitted_clean","refill_clean"):
            self.assertIsNotNone(conditional10.allowed(self.ref,dict(self.native,**{key:False})))

    def test_moved_anchor_or_wrong_stage(self):
        self.native["geometry"]["changed_anchors"].append("J1")
        self.assertIsNotNone(conditional10.allowed(self.ref,self.native))
        self.native["geometry"]["changed_anchors"].clear()
        self.ref["lock"]["stage"] = "edit"
        self.assertIsNotNone(conditional10.allowed(self.ref,self.native))


if __name__ == "__main__":
    unittest.main()
