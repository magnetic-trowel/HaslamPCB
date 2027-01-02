# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from options14 import stamp
from post_edit14 import bind, classify, contrast
from thermal_retry14 import CLIENTS, by_label, compare
from verify_post14 import compare as direct


def electrode(arm,x):
    readings={k:dict(low=x,median=x+0.1,high=x+0.2,count=2 if k=="peec" else 4)
              for k in ("peec","wall","land","overlay_wall","overlay_land")}
    return dict(arm=arm,file_sha=arm,board="b",seed=4,case="c",strict=True,
                submitted_clean=True,mechanical=True,fv_mm=[.2,.1],
                measurements={"paired":dict(probe_mm=[.5,.25],axes={"dc_W":readings})})


class EditResults(TestCase):
    def test_closing_a_deficit_requires_the_same_clean_inputs(self):
        a,b,h=electrode("parent",4),electrode("option",2),electrode("human",3)
        h["strict"]=False
        self.assertEqual(contrast(a,b,h,"axes","dc_W"),
                         dict(before="higher",after="lower",vs_parent="lower",outcome="recovered"))
        self.assertEqual(contrast(a,None,h,"axes","dc_W")["outcome"],"abstained")
        self.assertEqual(classify("missing","lower"),"missing")
        self.assertEqual(classify("lower","lower"),"already lower")
        self.assertEqual(classify("lower","higher"),"lost")
        self.assertEqual(classify("overlap","lower"),"unresolved")
        h["mechanical"]=False
        self.assertEqual(contrast(a,b,h,"axes","dc_W")["outcome"],"no pair")
        b["strict"]=False
        with self.assertRaises(ValueError):
            contrast(a,b,h,"axes","dc_W")

    def test_one_model_cannot_override_the_others(self):
        a,b,h=electrode("parent",4),electrode("option",2),electrode("human",3)
        def check(expected):
            self.assertEqual(direct(b,h),expected)
            r=contrast(a,b,h,"axes","dc_W")
            self.assertEqual(r["after"],expected)
            self.assertNotEqual(r["outcome"],"recovered")
        b["fv_mm"]=[.2,.15]
        check("missing")
        b["fv_mm"]=h["fv_mm"]
        q=b["measurements"]["paired"]["axes"]["dc_W"]
        q["overlay_land"]["count"]=3
        check("missing")
        q["overlay_land"].update(count=4,low=3.5,median=3.6,high=3.7)
        check("mixed")
        del q["overlay_land"]
        check("missing")

    def test_proposal_and_original_are_pinned(self):
        a,b,h=electrode("parent",4),electrode("option",2),electrode("human",3)
        base=[dict(a,arm="fit"),h]
        c=dict(board="b",seed=4,arm="fit",sha256="parent")
        files={"option":"option","parent":"parent"}
        bind(c,base,[a,b,h],files)
        for cohort in ([a,b,dict(h,file_sha="swapped")],[a,dict(b,file_sha="replacement"),h],
                       [a,dict(b,seed=5),h],[a,b,h,b]):
            with self.assertRaises(ValueError):
                bind(c,base,cohort,files)


def menu(ver):
    return dict(solver_version=ver,status="held",case_sha256="same",
                board_sha256=dict(p="one",q="two"),order=["p","q"],baseline="p",
                measurements={"x":[1,2]},signed={"y":{"p":[1,2]}},
                charge=dict(scope="case",order=["p","q"],
                            sources={"a":dict(axes={"c":[[1,2],[3,4]]})}),
                confirmation={},retained=["p","q"])


def save(path,data):
    def dump(p,d):
        (path/p).write_text(json.dumps(d))
    (path/"run").mkdir(parents=True,exist_ok=True)
    dump("run/screen.json",data)
    dump("heat.json",{"heat":4})
    dump("run/result.json",dict(tool=CLIENTS[data["solver_version"]]))
    dump("observation.json",dict(screen=stamp(path/"run/screen.json")))


class ThermalRegression(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.a,self.b=(Path(temp.name)/i for i in "ab")
        self.x,self.y=menu("0.12.7"),menu("0.12.8")
        save(self.a,self.x)

    def test_sorting_a_held_menu_does_not_swap_evidence(self):
        self.y.update(status="screen_only",baseline="q",order=["q","p"],measurements={"x":[2,1]})
        self.y["charge"]["order"].reverse()
        self.y["charge"]["sources"]["a"]["axes"]["c"].reverse()
        save(self.b,self.y)
        self.assertTrue(compare(self.a,self.b)["all_old_values_unchanged"])
        for field in ("charge","measurements"):
            broken=copy.deepcopy(self.y)
            if field=="charge":
                broken["charge"]["sources"]["a"]["axes"]["c"].reverse()
            else:
                broken[field]["x"].reverse()
            save(self.b,broken)
            with self.assertRaises(ValueError):
                compare(self.a,self.b)
        with self.assertRaises(ValueError):
            by_label(["p","p"],{})

    def test_identity_and_existing_signed_evidence_are_mandatory(self):
        for key in ("signed","board_sha256","case_sha256","heat","receipt"):
            broken=copy.deepcopy(self.y)
            if key=="signed":
                broken["signed"]={}
            elif key=="board_sha256":
                broken[key]["q"]="replacement"
            elif key=="case_sha256":
                broken[key]="different"
            save(self.b,broken)
            if key=="heat":
                (self.b/"heat.json").write_text("{}")
            elif key=="receipt":
                (self.b/"run/screen.json").write_text(json.dumps(self.y,indent=1))
            with self.assertRaises(ValueError):
                compare(self.a,self.b)

    def test_an_existing_choice_must_be_preserved(self):
        self.x.update(status="screen_only")
        save(self.a,self.x)
        for delta in (dict(status="held"),dict(status="screen_only",baseline="q"),
                      dict(status="screen_only",retained=["p"])):
            save(self.b,dict(self.y,**delta))
            with self.assertRaises(ValueError):
                compare(self.a,self.b)
