# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from charge_front14 import (models,compare,classify,compressed,heat_envelope,veto,HEAT,
                            direction,interval,peers,heat_records)
from report14 import pareto


def caps(a,b):
    return {"victim_F/run/sense":{"panel":a,"coverage":b}}


def value(a=1,b=2,count=2):
    return {"low":a,"median":(a+b)/2,"high":b,"count":count}


class ChargeFrontTest(unittest.TestCase):
    def test_all_electrodes_and_charge_required(self):
        q={"axes":{"dc_W":{"peec":value()}},"electric":{"world_F/p":{"panel":value()}}}
        self.assertIsNone(models(q,"axes","dc_W"))
        self.assertIsNone(models(q,"electric","world_F/p"))
        for name in ("wall","land","overlay_wall","overlay_land"):
            q["axes"]["dc_W"][name]=value(count=4)
        q["electric"]["world_F/p"]["coverage"]=value()
        self.assertEqual(len(models(q,"axes","dc_W")),5)
        self.assertEqual(len(models(q,"electric","world_F/p")),2)
        q["electric"]["victim_F/p/s"]={k:value(count=4) for k in ("panel","coverage")}
        self.assertEqual(len(models(q,"electric","victim_F/p/s")),2)
        q["electric"]["victim_F/p/s"]["panel"]["count"]=2
        self.assertIsNone(models(q,"electric","victim_F/p/s"))
        q["axes"]["dc_W"]["land"]["count"]=2
        self.assertIsNone(models(q,"axes","dc_W"))
        with self.assertRaises(ValueError):
            interval(value(2,1))

    def test_disjoint_and_sensitive_conventions(self):
        hi,mid,lo=(10,11),(5,6),(1,2)
        other=caps(mid,mid)
        for a,b,out in [(hi,hi,"opposite"),(hi,mid,"sensitive"),(lo,hi,"sensitive"),
                        (mid,lo,"overlap"),(lo,lo,"confirmed"),((2,5),lo,"confirmed")]:
            with self.subTest(out=out):
                self.assertEqual(veto(caps(a,b),other)[0],out)
        with self.assertRaises(ValueError):
            veto(caps(hi,lo),{})
        bad=caps(lo,lo)
        bad["victim_F/run/sense"].pop("coverage")
        with self.assertRaises(ValueError):
            veto(bad,other)

    def test_no_vote_across_reversal(self):
        self.assertEqual(classify({"x":"lower","y":"reversal"}),"tradeoff")
        self.assertEqual(classify({"x":"overlap","y":"reversal"}),"tradeoff")
        self.assertEqual(classify({"x":"higher","y":"equal"}),"right-dominates")
        self.assertEqual(classify({"x":"higher","y":"overlap"}),"unresolved")
        a,b=caps((1,2),(5,6)),caps((3,4),(2,3))
        k="victim_F/run/sense"
        self.assertEqual(direction(a[k],b[k]),"reversal")

    def test_invert_dominance(self):
        a,b=[dict(arm=k,id="a",artifact_sha=k,
                  measurements={"paired":{"probe_mm":[1,2]}}) for k in ("x","y")]
        c=dict(left="x/a",right="y/a",direction={"e":"higher"},outcome="right-dominates",
               electric={"victim_F/run/sense":"lower"},full=True,same=False,
               scope="paired",common_mm=[1,2])
        field={"x":{"e":{"p":(5,6)}},"y":{"e":{"p":(1,2)}}}
        values={"x":caps((1,2),(1,2)),"y":caps((3,4),(3,4))}
        r=compare(c,a,b,field,values,True)
        self.assertEqual((r["winner"],r["loser"],r["charge"]),("y","x","opposite"))
        c.update(outcome="left-dominates")
        with self.assertRaises(ValueError):
            compare(c,a,b,field,values,True)

    def test_heat_union_requires_matched_evidence(self):
        x=dict(probe_mm=[1,2],complete=True,missing=[],axes={HEAT:{"steady":value(3,6)}})
        h=dict(pitches=[2,1],original_complete=True,original_missing=[],electrical_coverage=True,
               original_thermal=x["axes"][HEAT],secondary=value(1,4))
        self.assertEqual(heat_envelope(x,h),{"steady":(1,6)})
        h.update(pitches=[2,3])
        with self.assertRaises(ValueError):
            heat_envelope(x,h)
        x.update(complete=False,missing=["thermal"],axes={})
        h.update(original_complete=False,original_missing=["thermal"],pitches=[1,2],original_thermal=None)
        self.assertEqual(heat_envelope(x,h),{"steady":(1,4)})
        h.update(electrical_coverage=False)
        self.assertIsNone(heat_envelope(x,h))
        with self.assertRaises(ValueError):
            heat_records(dict(manifest="a"),dict(primary="b"))

    def test_deduplicate_and_reference(self):
        x=dict(arm="fit",chosen=True,strict=True,artifact_sha="x",measurements={"paired":{}})
        y=dict(x,arm="capacity")
        h=dict(x,arm="human",artifact_sha="h")
        r=[x,y,h]
        self.assertEqual(len(compressed(peers(r,"paired",False),"paired")),1)
        self.assertEqual(len(compressed(peers(r,"paired",True),"paired")),2)
        y.update(measurements={})
        with self.assertRaises(ValueError):
            compressed(r,"paired")

    def test_display_generated_only_after_full_support(self):
        x=dict(arm="fit",strict="True",artifact_sha="x",phase="both",board="sample",
               seed="123",support_mm="2 1",front="survives")
        h=dict(x,arm="human",artifact_sha="h",front="reference")
        self.assertIn("0 / 1","".join(pareto([x,h])))
        r="".join(pareto([x,dict(x,arm="capacity",artifact_sha="y"),h]))
        self.assertIn("1 / 1",r)
        self.assertNotIn("Human only",r)
