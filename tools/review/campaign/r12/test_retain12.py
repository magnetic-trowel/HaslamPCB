# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from test_outcomes12 import make
from retain12 import attrition,receipt,opportunity,replay


def record(key,value,selected=False):
    return dict(make("r12",value),id=key,chosen=selected,file_sha=key,artifact_sha=key)


class Tests(unittest.TestCase):
    def test_identical_copper_declined_does_not_lose_a_survivor(self):
        a=record("fit",1,True)
        b=dict(a,id="hybrid",chosen=False)
        r=receipt([a,b],dict(eligible=2,choice="fit",frontier=["fit"]),"nominal")
        self.assertEqual((r["eligible"],r["unique"],r["eligible_decisions"]),(2,1,0))
        self.assertEqual(r["survivors"],0)

    def test_held_is_not_rejected_or_offered(self):
        a=record("fit",1)
        b=record("hybrid",3,True)
        p=dict(eligible=2,choice="hybrid",frontier=["hybrid"],held={"fit":"uncertain"})
        r=receipt([a,b],p,"all")
        self.assertEqual((r["retained"],r["absent"],r["held_survivors"]),(0,0,1))
        self.assertEqual(r["selected_dominated"],1)
        p["held"]={}
        self.assertEqual(receipt([a,b],p,"all")["absent"],1)

    def test_counterfactual_offer_distinct_from_selected(self):
        a=record("fit",1)
        b=record("hybrid",3,True)
        x=dict(eligible=2,choice="hybrid",frontier=["fit","hybrid"])
        rs=dict(k={k:dict(status="routed",sha256=k,errors={},opens=0) for k in ("fit","hybrid")})
        user=dict(trials=[dict(board="c",seed=1,arm="r12",key="k")])
        v=replay(dict(records=[a,b]),rs,{"k-r12":x},user)["observations"]["all"]
        self.assertEqual(v["slots"]["hybrid-fit"]["right-dominates"],1)
        self.assertEqual(v["pooled"]["r12"]["picks_any"],0)
        self.assertEqual(v["menu"]["r12"]["retained"],1)
        with self.assertRaises(ValueError):
            replay(dict(records=[a,b]),rs,{"k-r12":dict(x,choice="fit")},user)

    def test_withheld_reference_and_failures(self):
        a,b=record("fit",1,True),record("hybrid",3)
        b["measurements"]["all"]["complete"]=False
        r=receipt([a,b],dict(eligible=2,choice="fit",frontier=["fit","hybrid"]),"all")
        self.assertEqual((r["multiple_valid"],r["kept_unknown"],r["eligible_decisions"]),(1,1,0))
        self.assertEqual(opportunity(None,a,"all")["second_only"],1)
        t=attrition({"x":{"raw":dict(status="missing drawing")}})
        self.assertEqual((t["raw"]["clean"],t["raw"]["missing_native"]),(0,1))
