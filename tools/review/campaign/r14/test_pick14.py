# SPDX-License-Identifier: GPL-3.0-or-later
from unittest import TestCase
from unittest.mock import patch

from pick14 import choose, objectives
from picked14 import check, decision, match, summarize


class Choices(TestCase):
    def test_no_fallback_when_direction_unknown(self):
        both = {"a":"1", "b":"2"}
        self.assertEqual(choose({}, ""), ("", "no route"))
        self.assertEqual(choose({"b":"2"}, ""), ("b", "only option"))
        self.assertEqual(choose({"a":"1","b":"1"}, ""), ("a", "same drawing"))
        self.assertEqual(choose(both, "screen_only", "b"), ("b", "revision"))
        for status in ("context hold","held","screen_only"):
            self.assertFalse(choose(both, status)[0])
        self.assertEqual(choose(both, "screen_only", "", True), ("", "polarity"))
        for args in (("held","a"), ("screen_only","a",True), ("screen_only","x")):
            with self.assertRaises(ValueError):
                choose(both, *args)

    def test_names_with_separators(self):
        table=objectives("chime")
        self.assertEqual(len(table),12)
        self.assertEqual(table["/SW","victim_pF//FB"],("electric","victim_F//SW//FB"))

    def test_all_members_and_favorable_rival(self):
        m = {"a":["lower","lower"], "b":["higher","mixed"]}
        self.assertEqual(decision(m, "a"), "wins")
        self.assertEqual(decision(m, "b"), "better rival")
        self.assertEqual(decision(m, ""), "no selection")
        self.assertEqual(decision(dict(m,b=["missing","lower"]), "a"), "missing")
        self.assertEqual(decision(dict(m,a=["same","lower"]), "a"), "shared")
        self.assertEqual(decision(dict(m,a=["lower","overlap"]), "a"), "unresolved")
        self.assertEqual(decision({"a":[]}, "a"), "no pair")

    def test_shared_hash_needs_measurements(self):
        board=dict(file_sha="1",artifact_sha="x")
        with patch("picked14.direct",return_value="overlap"):
            self.assertEqual(match(board,board,"axes","dc_W"),"same")
            with self.assertRaises(ValueError):
                match(board,dict(board,artifact_sha="y"),"axes","dc_W")
        with patch("picked14.direct",return_value="missing"):
            self.assertEqual(match(board,board,"axes","dc_W"),"missing")

    def test_one_drawing_vs_competing_portfolio(self):
        state={k:dict(file_sha=k,artifact_sha=k,strict=True)
               for k in ("raw","retry","capacity","capacity2")}
        slot=dict(method="R14",board="gain",seed="12721",section="axes",axis="dc_W",
                  initial="capacity",revision="capacity2",first_available="capacity",
                  picked="capacity2",pcb="capacity2",action="revision")
        def compare(x,y,*_):
            return "higher" if x["file_sha"]=="capacity" and y["file_sha"]=="raw" else "lower"
        with patch("picked14.direct",side_effect=compare):
            result=list(check(slot,state))
            x,=[x for x in summarize(result) if x["opponent"]=="Astra"]
            self.assertEqual([x[k] for k in ("readout","single","earliest","new")],[1,0,0,1])
            self.assertEqual(sum(r["identified"]=="no pair" for r in result),3)
            with self.assertRaisesRegex(ValueError,"different options"):
                list(check(dict(slot,pcb="retry"),state))
