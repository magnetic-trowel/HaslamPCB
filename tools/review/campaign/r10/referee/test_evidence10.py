# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Adversarial checks for declarations held separately from evaluation."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import evidence10
import lock10


class CoverageChecks(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock10.write(root/"loads.json",{"bus":{"A.1":1.,"B.2":-1.}})
            probe = dict(net="bus",positive="A.1",negative="B.2")
            leg = ["bus","A.1","B.2"]
            loop = dict(drive=[leg],receiver=[leg])
            lock10.write(root/"checks.json",dict(sense={"tap":probe},loops={"drive":loop}))
            source = dict(drive="drive",corners=[{"name":"nominal"},{"name":"other"}])
            lock10.write(root/"switching.json",dict(nodes={"bus":source}))
            lock10.write(root/"observations.json",dict(victims=["feedback"]))
            self.spec = evidence10.declared(root)
        self.inputs = deepcopy(self.spec)
        self.inputs["observations"] = dict(victims=self.spec["victims"])
        self.axes = {name:{"peec":1} for name in self.spec["axes"]}
        for k in ("land","wall","overlay_land","overlay_wall"):
            for axis in ("dc_W","max_drop_V","sense_V/tap"):
                self.axes[axis][k] = 1
        self.axes["pulse_W/bus"] = {"nominal":1,"other":2}

    def issues(self):
        return evidence10.omissions(self.spec,dict(axes=self.axes),self.inputs,None)

    def test_available_axes(self):
        self.assertEqual(self.issues(),[])
        self.assertIn("transfer_ohm/bus",self.axes)
        self.assertIn("victim_A/bus/feedback",self.axes)

    def test_silent_tap_removal(self):
        self.inputs["sense"] = {}
        del self.axes["sense_V/tap"]
        self.assertIn("field sense",self.issues())
        self.assertIn("missing axis sense_V/tap",self.issues())

    def test_signed_load_and_reversed_loop(self):
        self.inputs["loads"]["bus"] = {"A.1":-1.,"B.2":1.}
        self.inputs["loops"]["drive"]["receiver"] = [["bus","B.2","A.1"]]
        self.assertEqual(self.issues(),["field loads","field loops"])

    def test_missing_corner_and_contact_variant(self):
        del self.axes["pulse_W/bus"]["other"]
        del self.axes["sense_V/tap"]["wall"]
        self.assertIn("pulse corners bus",self.issues())
        self.assertIn("DC support sense_V/tap",self.issues())

    def test_undeclared_heat_not_credited(self):
        self.inputs["thermal"] = {"part_W":{"A":1.}}
        self.assertIn("undeclared package heat",self.issues())


if __name__ == "__main__":
    unittest.main()
