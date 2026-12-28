# SPDX-License-Identifier: GPL-3.0-or-later
"""Evidence bindings for the fresh pose to saved-board handoff."""
from pathlib import Path
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory

import fresh_finish8
import regrade8
import tap_replay8
from fixtures8 import save, sha


class Handoff(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.p=Path(folder.name)
        self.b=self.p/"board.kicad_pcb"
        self.b.write_text("one")
        self.pins={"A":1,"B":-1}
        self.tap=dict(key="case",choice="input",board_sha256=sha(self.b),net="V",
                      positive="C",negative="D",label="ref",injection_A=self.pins)

    def test_tap_cannot_change_drive_or_geometry(self):
        table=dict(baseline="input",boards={"input":self.b.name},pitch_mm=.5,
                   loads={"V":self.pins},checks={})
        save(self.p/"portfolio.json",table)
        spec,sense=tap_replay8.manifest(self.p,[self.tap])
        self.assertEqual(spec["loads"],table["loads"])
        self.assertEqual(sense["ref"]["negative"],"D")
        with self.assertRaisesRegex(ValueError,"different geometry"):
            tap_replay8.manifest(self.p,[dict(self.tap,injection_A={"C":1,"D":-1})])
        self.b.write_text("two")
        with self.assertRaisesRegex(ValueError,"different geometry"):
            tap_replay8.manifest(self.p,[self.tap])

    def test_signed_card_round_trip(self):
        plain=dict(samples={"probe_W":[1.,2.]},issues=[],board_sha256=sha(self.b))
        data=dict(plain,sense={"ref":self.tap},signed={"sense_V/ref":[-2.,-3.]},
                  samples={**plain["samples"],"sense_V/ref":[2.,3.]})
        self.assertEqual(tap_replay8.extract(self.tap,data,plain)["prior_samples"],2)
        data["samples"]["probe_W"]=[2.,3.]
        with self.assertRaisesRegex(ValueError,"changed on"):
            tap_replay8.extract(self.tap,data,plain)
        data["samples"]["probe_W"]=[1.,2.]
        data["signed"]["sense_V/ref"][-1]=0
        with self.assertRaisesRegex(ValueError,"magnitude"):
            tap_replay8.extract(self.tap,data,plain)

    def test_driver_cannot_relabel_the_checked_trial(self):
        d=self.p/"case"/"trials"
        d.mkdir(parents=True)
        info=dict(board_sha256=sha(self.b))
        compare=dict(records={"input":info,"t":info},recommended="t")
        record=dict(status="selected",selected="t",
                    rows={k:dict(status="checked",files={".kicad_pcb":sha(self.b)}) for k in compare["records"]})
        with patch.object(regrade8,"summarize",return_value=record):
            save(d/"comparison.json",compare)
            self.assertEqual(regrade8.collect(self.p,"case",{}),record)
            for bad in (dict(compare,recommended="input"),dict(compare,records={"t":info}),
                        dict(compare,records={"input":info,"t":dict(board_sha256="changed")})):
                save(d/"comparison.json",bad)
                with self.assertRaisesRegex(ValueError,"unmatched comparison"):
                    regrade8.collect(self.p,"case",{})

    def test_reject_partial_pose_cohort(self):
        save(self.p/"plan.json",dict(rows={},field_keys=[]))
        with self.assertRaisesRegex(ValueError,"full predeclared"):
            fresh_finish8.freeze(self.p,self.p,self.p.with_name("outside"))
        self.assertEqual([p.name for p in self.p.iterdir() if p.is_dir()],[])


if __name__=="__main__":
    unittest.main()
