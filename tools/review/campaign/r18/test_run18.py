# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from types import SimpleNamespace as NS
from tempfile import TemporaryDirectory
from unittest import TestCase

from run18 import draft,save,select,sha


class TestR18(TestCase):
    def test_exact_offer(self):
        plan=dict(exit_plan=dict(route_order=["a","b"],evolved="b"),
                  alternatives=[dict(id="b"),dict(id="a")])
        self.assertEqual(select(plan,False)["id"],"a")
        self.assertEqual(select(plan,True)["id"],"b")
        plan["exit_plan"]["evolved"]=None
        self.assertIsNone(select(plan,True))
        plan["exit_plan"]["evolved"]="absent"
        with self.assertRaises(ValueError):
            select(plan,True)
        plan["alternatives"].append(dict(id="a"))
        with self.assertRaises(ValueError):
            select(plan,False)

    def test_draft_geometry(self):
        arc=NS(start=(1,2),end=(3,4),width=.2,mid=(2,3),net="P",layer="F.Cu")
        via=NS(x=1,y=2,size=.6,drill=.3,layers=["F.Cu","B.Cu"],type="through",net="P")
        d=draft.geometry(NS(tracks=[arc],vias=[via],zones=[]))
        self.assertEqual(d["tracks"]["P"]["F.Cu"],[[1,2,3,4,.2,2,3]])
        self.assertEqual(d["vias"]["P"][0], [1,2,.6,.3,via.layers,"through"])

    def test_parent_and_losses(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"runs/a/fit"
            p.mkdir(parents=True)
            saved=p/"board.kicad_pcb"
            saved.write_text("fixture")
            job=dict(seed=1,board="a",pcb="blank")
            save(p/"result.json",dict(seed=1,name="a",source_intact=True,start_sha256="blank",
                 sha256=sha(saved),opens=0,errors={}))
            save(p/"loads.json",dict(a={},b={},c={}))
            save(p/"measured.json",dict(board_sha256=sha(saved),results={
                k:dict(loss_W=v) for k,v in zip("abcd",[None,.01,0.,1.])}))
            self.assertEqual(draft.base(root,"a",job)[1],{"b":.01})
            self.assertNotIn("j_eff_A_mm2",draft.evolve(root,"a",job,"hybrid"))
            self.assertEqual(draft.evolve(root,"a",job,"capacity2")["j_eff_A_mm2"],{})
            save(p/"updated.json",dict(board_sha256=sha(saved),results={
                k:dict(loss_W=.1,j_eff_A_mm2=v) for k,v in zip("abcd",[None,3.,0.,1.])}))
            (p/"updated.json").replace(p/"measured.json")
            self.assertEqual(draft.evolve(root,"a",job,"capacity2")["j_eff_A_mm2"],{"b":3.})
            saved.write_text("changed")
            with self.assertRaises(ValueError):
                draft.base(root,"a",job)
