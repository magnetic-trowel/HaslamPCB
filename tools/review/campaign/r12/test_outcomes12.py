# SPDX-License-Identifier: GPL-3.0-or-later
"""Unseen failures, conflicting models and correlated starts stay visible."""
import unittest
from copy import deepcopy

from outcomes12 import audit, coherent, disposition, outcome, boardsign, PRIMARY


def make(arm,score,seed=1):
    item={"peec":dict(low=score-.1,high=score+.1,median=score)}
    trial=dict(probe_mm=[.3,.2],complete=True,axes={k:deepcopy(item) for k in PRIMARY},
               electric={},electric_gaps=["unknown"])
    return dict(board="c",seed=seed,case=seed,arm=arm,id=arm,chosen=True,strict=True,
                fv_complete=True,fv=dict(dc_W=item,max_drop_V=item),fv_mm=[.3,.2],
                submitted_clean=True,mechanical=True,changed_fill=False,
                artifact_sha=arm,measurements={k:deepcopy(trial) for k in ("nominal","all","nominated","paired")},
                fields={str(h):dict(window=[1,2],shape=[4,5]) for h in trial["probe_mm"]})


class Tests(unittest.TestCase):
    def test_nonoverlap_or_hold(self):
        a,b=make("a",1),make("b",2)
        self.assertEqual(outcome(a,b,"all")[0],"left-dominates")
        self.assertEqual(disposition([a,b],"all"),({"a"},{"b"}))
        a["measurements"]["all"]["axes"]["dc_W"]=make("c",3)["fv"]["dc_W"]
        self.assertEqual(outcome(a,b,"all")[0],"tradeoff")
        self.assertEqual(disposition([a,b],"all"),({"a","b"},set()))
        a["measurements"]["all"]["axes"]["dc_W"]=b["fv"]["dc_W"]
        self.assertEqual(outcome(a,b,"all")[0],"unresolved")
        del a["measurements"]["all"]["axes"]["dc_W"]
        self.assertEqual(outcome(a,b,"all")[0],"missing")
        a["fields"]["0.3"]["window"]=[3,4]
        with self.assertRaises(ValueError):
            outcome(a,b,"all")

    def test_no_win_for_retained_input_or_electrical_only_human(self):
        a,b=make("a",1),make("human",1)
        b.update(strict=False,submitted_human=True,artifact_sha="a")
        self.assertEqual(outcome(a,b,"paired")[0],"same-artifact")
        self.assertEqual(outcome(a,b,"nominal",strict_humans=True)[0],"held")
        b["submitted_human"]=False
        self.assertEqual(outcome(a,b,"paired")[0],"held")

    def test_keep_absent_submissions_and_count_circuits(self):
        a,b=make("a",1),make("b",2)
        result=audit({"records":[a,b,make("b",3,2)],"pareto":{}},
                     {"c":dict(seeds=[1,2],movable=9),"d":dict(seeds=[1,2],movable=76)},["a","b"])
        group=result["summaries"]["overall"]
        self.assertEqual(group["starts"],4)
        self.assertEqual(group["totals"]["a"]["strict"],1)
        self.assertEqual(group["totals"]["b"]["dominated"],1)
        match=group["pairs"]["a-b"]["nominal"]
        self.assertEqual(match["counts"]["right_only"],1)
        self.assertEqual(match["counts"]["neither"],2)
        self.assertEqual(match["strict_per_board"],boardsign([-1,0]))
        self.assertEqual(boardsign([1,2,1])["two_sided"],.25)

    def test_conflicting_contacts_and_missing_coverage(self):
        lo,hi=dict(low=0,high=2),dict(low=3,high=4)
        self.assertEqual(coherent({"m":lo},{"x":hi}),"unavailable")
        self.assertEqual(coherent({"m":lo,"x":hi},{"m":hi,"x":lo}),"reversal")
        self.assertEqual(coherent({"m":lo},{"m":lo}),"overlap")
