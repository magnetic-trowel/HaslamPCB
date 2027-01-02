# SPDX-License-Identifier: GPL-3.0-or-later
"""No model or CAD work. Exercise bindings with small local records."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

import run16
from runusage16 import equal_pose
from runadoption16 import summarize


def create(root):
    board,seed="sample",23017
    key=board+"-"+str(seed)
    case=dict(board=board,seed=seed,pcb="start")
    first=root/"runs"/key/"capacity"
    first.mkdir(parents=True)
    feedback=root/"capacity2"/"jobs"/key/"previous.json"
    feedback.parent.mkdir(parents=True)
    poses=[dict(id="a",place={"U":[1,2,0]}),dict(id="b",place={"U":[2,2,0]})]
    advice=dict(relative_to="a",alternative="b",nested=dict(evidence=[1,2]))
    plan=dict(alternatives=poses,exit_plan=dict(advice=advice))
    for name,d in {
            "result":dict(seed=seed,name=board,start_sha256="start",
                          source_intact=True,planner_sha256=run16.alternate.FROZEN),
            "plan":plan,"decision":poses[0],"request":{},"checks":{},"loads":{},
            "layout":dict(placement=plan,board_sha256="start",
                          inputs=dict(spec={},checks={},loads={}))}.items():
        (first/(name+".json")).write_text(json.dumps(d))
    feedback.write_text(json.dumps(dict(alternate_placement=advice)))
    return key,case,first,feedback


class ExactPlan(unittest.TestCase):
    def test_only_requested_dimensions(self):
        first={"A":[0,0,270],"B":[1,1,0]}
        alternate={"A":[1,1,-90],"B":[1,1,90]}
        revision={"A":[2,3,-90],"B":[4,3,45]}
        result=summarize(first,revision,alternate,alternate)
        self.assertEqual(result["author_mm_requested"],1)
        self.assertEqual(result["author_mm_farther"],1)
        self.assertEqual(result["author_deg_requested"],1)
        self.assertEqual(result["author_deg_closer"],1)
        self.assertEqual(result["fitted_exact"],2)

    def test_orientation_wrap_only(self):
        self.assertTrue(equal_pose({"K":[1,2,270]},{"K":[1,2,-90]}))
        self.assertFalse(equal_pose({"K":[1,2,270]},{"K":[1,2,90]}))
        self.assertFalse(equal_pose({"K":[1,2,270]},{"K":[1,2.000001,-90]}))
        self.assertFalse(equal_pose({"K":[1,2,270]},{"J":[1,2,270]}))

    def test_nested_evidence_preserved(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            key,case,first,feedback=create(root)
            cached=run16.original(root,key,case)
            self.assertEqual(cached["advice_id"],"b")
            feedback.write_text(feedback.read_text().replace("[1, 2]","[1]"))
            with self.assertRaises(ValueError):
                run16.original(root,key,case)

    def test_other_seed_and_reformatted_report(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            key,case,first,_=create(root)
            with self.assertRaises(ValueError):
                run16.original(root,key,dict(case,seed=58757))
            cached=run16.original(root,key,case)
            layout=first/"layout.json"
            layout.write_text(layout.read_text()+"\n")
            self.assertNotEqual(cached,run16.original(root,key,case))


if __name__=="__main__":
    unittest.main()
