# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest

from haslam.review.exchange import handoff


def sample():
    # Deliberately present clamped charge in a different order.
    return dict(schema="haslam.review.alternatives/1",solver_version="0.12.4",order=["base","more","turn"],
                baseline="base",case_sha256="f"*64,native="unchecked",status="screen_only",
                holds={},missing=[],flags={},retained=["base","more","turn"],pending_review=[],
                not_shown=2,board_sha256=dict(base="a"*64,more="b"*64,turn="c"*64),signed={},
                measurements={"dc_uW":[[5,6],[1,2],[1.5,3]],"loop_mm2/step":[[4,6],[2,3],9]},
                only_separated_minimum={"loop_mm2/step":"more"},
                vs_input={"dc_uW":{"lower":["turn","more"]},
                          "loop_mm2/step":{"lower":["more"],"higher":["turn"]}},
                charge=dict(order=["turn","base","more"],diagnostic_only=False,
                    sources={"/SW":dict(axes={"victim_pF//FB":[[0.1,0.2],[0.4,0.6],[1,1.5]],
                                              "reference_pF":[[1,2],[3,4],[5,6]]})},
                    only_separated_minimum=[dict(id="turn",axis="victim_pF//FB",source="/SW")]))


class Briefs(unittest.TestCase):
    def test_short_reply_includes_adverse_changes_and_does_not_pick(self):
        r=sample()
        before=copy.deepcopy(r)
        s,blocked=handoff(r)
        self.assertFalse(blocked)
        self.assertIsNone(s["recommended"])
        self.assertEqual(s["retained"],r["retained"])
        self.assertEqual(s["inspect"]["more"]["low"],{"loop_mm2/step":[2,3]})
        self.assertEqual(s["inspect"]["turn"]["low_charge"],{"/SW":{"victim_pF//FB":[0.1,0.2]}})
        self.assertEqual(s["inspect"]["more"]["higher_charge"],{"/SW":["victim_pF//FB"]})
        self.assertEqual(s["inspect"]["turn"]["higher"],["loop_mm2/step"])
        self.assertEqual(s["unresolved"],["dc_uW"])
        self.assertEqual(s["not_shown"],2)
        self.assertEqual(r,before)
        with self.assertRaises(ValueError):
            handoff(r,priorities=["loss"])

    def test_retained_without_minima_still_exposes_benefit_cost_and_sign(self):
        from haslam.review.alternatives_brief import brief
        r=sample()
        r["charge"]["only_separated_minimum"]=[]
        r["measurements"]["magnetic_uV/step"]=[20,1,100]
        r["flags"]={"turn":{"polarity_changed":["magnetic_V/step"]}}
        r["signed"]["magnetic_uV/step"]={"base":20,"turn":-100,"more":1}
        prior=copy.deepcopy(r)
        out,held=brief(r)
        self.assertFalse(held)
        self.assertEqual(out["polarity_changed"],{"turn":["magnetic_uV/step"]})
        self.assertNotIn("turn",out["inspect"])
        self.assertEqual(out["also_retained"]["turn"],dict(
            lower=["dc_uW"],higher=["loop_mm2/step","magnetic_uV/step"],
            lower_charge={"/SW":["victim_pF//FB"]}))
        self.assertEqual(out["also_retained"]["base"],{})
        pair,_=brief(r,"turn")
        key,=pair["flags"]["turn"]["polarity_changed"]
        self.assertEqual(pair["signed"][key],{"base":20,"turn":-100})
        self.assertIn(key,pair["measurements"])
        self.assertEqual(r,prior)

    def test_unmarked_historical_or_invalid_charge_fails_with_recovery(self):
        for invalid in [None,{},dict(diagnostic_only=0),dict(diagnostic_only="false")]:
            r=sample()
            r["charge"]=invalid
            with self.assertRaisesRegex(ValueError,"diagnostic_only.*--portfolio.*--charge"):
                handoff(r)

    def test_read_a_saved_choice(self):
        from haslam.review.alternatives_brief import brief
        r=sample()
        s,held=brief(r,"turn")
        self.assertFalse(held)
        self.assertEqual(s["order"],["base","turn"])
        self.assertEqual(s["board_sha256"],{"base":"a"*64,"turn":"c"*64})
        self.assertEqual(s["measurements"]["dc_uW"],[[5,6],[1.5,3]])
        self.assertEqual(s["charge"]["/SW"]["victim_pF//FB"],[[0.4,0.6],[0.1,0.2]])
        self.assertEqual(s["charge"]["/SW"]["reference_pF"],[[3,4],[1,2]])
        self.assertNotIn("more",s["board_sha256"])
        with self.assertRaises(ValueError):
            brief(r,"missing")

    def test_hold_preserves_every_drawing_without_cherry_picking(self):
        from haslam.review.alternatives_brief import brief
        r=sample()
        r.update(holds={"paired":{"more":["unstable contact"]}},status="held",
                 retained=["base","turn"],pending_review=r["order"])
        r["charge"].update(diagnostic_only=True,order=["turn","base"])
        for choice in (None,"more"):
            out,held=brief(r,choice)
            self.assertTrue(held)
            self.assertEqual(out["pending_review"],r["order"])
            self.assertNotIn("inspect",out)
            self.assertNotIn("measurements",out)
        r["pending_review"]=["turn"]
        with self.assertRaises(ValueError):
            handoff(r)

    def test_rounded_overlap_and_sign_changes_do_not_rank(self):
        r=sample()
        r["measurements"]["loop_mm2/step"][0]=[3,6]
        out,_=handoff(r)
        self.assertNotIn("more",out["inspect"])
        self.assertIn("loop_mm2/step",out["unresolved"])
        r=sample()
        r["flags"]={"turn":{"polarity_changed":["drive_area_mm2/step"]}}
        out,_=handoff(r)
        self.assertNotIn("more",out["inspect"])
        self.assertIn("turn",out["inspect_flags"])

    def test_duplicated_and_unbound_saved_columns_are_rejected(self):
        for mutate in (lambda r:r["order"].append("turn"),
                       lambda r:r["charge"].update(order=["turn","more","more"]),
                       lambda r:r["board_sha256"].pop("base"),
                       lambda r:r.update(holds={"missing":True}),
                       lambda r:r["measurements"]["dc_uW"].pop(),
                       lambda r:r["measurements"]["dc_uW"].__setitem__(1,[3,1]),
                       lambda r:r["charge"]["sources"]["/SW"]["axes"].clear(),
                       lambda r:r["only_separated_minimum"].update({"loop_mm2/step":"base"}),
                       lambda r:r["charge"]["only_separated_minimum"][0].update(id="more")):
            with self.subTest(change=mutate):
                r=sample()
                mutate(r)
                with self.assertRaises(ValueError):
                    handoff(r)

    def test_cli_replay_is_read_only(self):
        from haslam.review.__main__ import main
        with tempfile.TemporaryDirectory() as td:
            doc=Path(td)/"offline.json"
            doc.write_text(json.dumps(sample()),encoding="utf-8")
            before=doc.read_bytes()
            for args in (["--handoff"],["--variant","turn"]):
                stream=io.StringIO()
                with redirect_stdout(stream):
                    result=main(["--report",str(doc),*args])
                self.assertEqual(result,0)
                view=json.loads(stream.getvalue())
                self.assertIsNone(view["recommended"])
                self.assertEqual(view["status"],"screen_only")
            self.assertEqual(doc.read_bytes(),before)
            self.assertEqual(list(Path(td).iterdir()),[doc])

    def test_copy_costs_with_opposing_ground_rail(self):
        from haslam.review.contrast import contrasts
        from haslam.review.trade import rank
        def choice(total,gnd):
            return dict(samples={"probe_W":[total*1e-6]*2,"loss_W/GND":[gnd*1e-6]*2,
                                 "drop_V/GND":[gnd*2e-6]*2,"loss_W/SW":[(total-gnd)*1e-6]*2},
                        build=dict(stackup="assumed",copper_C=20,copper_mm=[.035,.035]),
                        signed={},issues=[],missing=[],signature="s")
        plan=rank({"base":choice(115,1.5),"trial":choice(45,2)},"base")
        view=contrasts(plan)
        self.assertEqual(set(view["retained"]),{"base","trial"})
        self.assertEqual(view["measurements"]["net_loss_uW/GND"],[1.5,2.])
        self.assertEqual(view["measurements"]["net_drop_uV/GND"],[3.,4.])
        self.assertEqual(view["only_separated_minimum"]["net_loss_uW/GND"],"base")
        self.assertEqual(view["only_separated_minimum"]["dc_uW"],"trial")
        self.assertEqual(view["build"]["stackup"],"assumed")
        self.assertEqual(view["heat_coverage"]["board"],[])
        self.assertEqual(view["not_shown"],0)

    def test_supplement_missing_and_provided_facts(self):
        r=sample()
        s,_=handoff(r)
        self.assertIsNone(s["build"])
        self.assertIsNone(s["heat_coverage"])
        self.assertIn("coverage_note",s)
        r.update(build={"stackup":"assumed"},heat_coverage={"board":["base"]},
                 conditional_nets={"turn":["GND"]})
        s,_=handoff(r)
        self.assertEqual(s["build"],r["build"])
        self.assertEqual(s["heat_coverage"],r["heat_coverage"])
        self.assertEqual(s["check_full_report"],{"conditional_nets":["turn"]})

    def test_trial_order_and_diversity_are_distinct(self):
        from haslam.review.sketch import trial_comparison
        def trial(n,j,v):
            return dict(id=n,estimates=dict(branches=j,exposure=v))
        p=dict(alternatives=[trial("a",0,2),trial("b",1,2),trial("c",2,1)],
               exit_plan=dict(route_order=["a","b","c"],advice=dict(
                   relative_to="a",alternative="b",estimate_changes=dict(branches=1,exposure=0))))
        before=copy.deepcopy(p)
        why=trial_comparison(p)
        self.assertEqual(p,before)
        self.assertEqual(why["purpose"],"exploration only")
        self.assertEqual(why["also_inspect"],dict(id="c",estimate_changes=dict(branches=2,exposure=-1)))
        p["exit_plan"]["route_order"].pop()
        self.assertNotIn("also_inspect",trial_comparison(p))
        p["alternatives"][1]["estimates"]["exposure"]=1
        with self.assertRaises(ValueError):
            trial_comparison(p)
        p["exit_plan"]["advice"]["estimate_changes"]["exposure"]=-1
        self.assertEqual(trial_comparison(p)["purpose"],"estimated tradeoff")

    def test_memory_refusal_never_returns_a_blank_success(self):
        from unittest.mock import patch
        from haslam.review.__main__ import main
        stream=io.StringIO()
        with patch("haslam.review.__main__._main",side_effect=MemoryError("private detail")),redirect_stdout(stream):
            self.assertEqual(main([]),1)
        view=json.loads(stream.getvalue())
        self.assertEqual(view["section"],"resources")
        self.assertNotIn("private detail",stream.getvalue())
        _,held=handoff(view)
        self.assertTrue(held)
