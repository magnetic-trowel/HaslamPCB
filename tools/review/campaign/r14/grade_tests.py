# SPDX-License-Identifier: GPL-3.0-or-later
"""Run under the isolated referee interpreter, away from the portable tool."""
import copy
import csv
import tempfile
from pathlib import Path
import unittest

from grade_heat import tabulate
from grade_evidence import standalone
import gates12


class TestIntervals(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.common=dict(board="case",seed=1,id="first",arm="raw",job="test")
        self.primary={"records":[dict(self.common,artifact_sha="artifact",
                                     measurements={"paired":{"complete":False}})]}
        self.warm=dict(self.common,artifact="artifact",strict=True,
                       scopes={"paired":dict(pitches=[.3,.2],includes_split=True,
                       secondary=dict(low=2,median=3,high=4,contact_span=1,grid_span=.5))})
        self.proof={"records":[self.warm]}

    def test_supplement_does_not_clear_missing_primary(self):
        before=copy.deepcopy(self.primary)
        tabulate(self.root,self.primary,self.proof)
        self.assertEqual(before,self.primary)
        with (self.root/"heat.csv").open() as f:
            row,=list(csv.DictReader(f))
        self.assertEqual(row["primary_complete"],"False")
        self.assertEqual(row["median"],"3")
        self.warm["strict"]=False
        tabulate(self.root,self.primary,self.proof)
        with (self.root/"heat.csv").open() as f:
            row,=list(csv.DictReader(f))
        self.assertFalse(row["median"])

    def test_thermal_checks(self):
        for key,value in (("artifact","other"),("job","other")):
            changed=copy.deepcopy(self.proof)
            changed["records"][0][key]=value
            with self.assertRaises(ValueError):
                tabulate(self.root,self.primary,changed)
        for key,value in (("pitches",[.3,.3]),("pitches",[.3]),
                          ("secondary",dict(low=3,median=float("nan"),high=4))):
            changed=copy.deepcopy(self.proof)
            changed["records"][0]["scopes"]["paired"][key]=value
            with self.assertRaises(ValueError):
                tabulate(self.root,self.primary,changed)

    def test_dc_supplement_on_independent_grids(self):
        row=self.primary["records"][0]
        row["measurements"]["paired"]["probe_mm"]=[.3,.2]
        study=dict(fieldplan="plan")
        dest=self.root/"test"
        dest.mkdir()
        for pitch,loss in ((.3,1.),(.2,2.)):
            packet=dict(binding=dict(job="test",board="case",fieldplan="plan"),
                        mesh_sha256=str(pitch),pitch_mm=pitch,
                        inputs=dict(drives={},sense={},loops={}),stackup={},window_mm=[],
                        terminal=dict(dc=dict(loss_W=loss,drop_V=dict(rail=1.),
                            concentration=dict(loss_weighted_rms_A_mm2=4.))))
            gates12.save(dest/("probe-"+str(pitch)+".json"),packet)
        answer=standalone(self.root,study,row)
        self.assertEqual(answer["dc_W"]["peec"]["median"],1.5)
        self.assertFalse(row["measurements"]["paired"]["complete"])
        self.assertNotIn("direction",answer)
        packet["mesh_sha256"]=str(.3)
        gates12.save(dest/"probe-0.2.json",packet)
        with self.assertRaises(ValueError):
            standalone(self.root,study,row)


if __name__=="__main__":
    unittest.main()
