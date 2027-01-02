# SPDX-License-Identifier: GPL-3.0-or-later
from unittest import TestCase

from report14 import (COMPARATORS, LARGE, SEEDS, SMALL, consistency, grouped_decisions,
                      owner_counts, planned, vote_string)


def dataset():
    return [dict(phase="both",left="R14",right=r,board=b,seed=str(seed),axis=k,decision="missing")
            for b in sorted(LARGE|SMALL) for r in COMPARATORS for seed in SEEDS
            for _,k in sorted(planned(b))]


class TestPairedCoverage(TestCase):
    def test_eligible_denominator_keeps_context_failures(self):
        items=[dict(seed=str(s),board="a",state=state) for s,state in
               enumerate(("held","single","same file","screen_only","no layout","context hold"))]
        decisions=[dict(items[i],confirmed_choice=v) for i,v in [(0,""),(3,"first"),(3,"revision")]]
        self.assertEqual(owner_counts(items,decisions),(1,3))
        with self.assertRaisesRegex(ValueError,"unmatched"):
            owner_counts(items,decisions[1:])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            owner_counts(items+items[-1:],decisions)

    def test_repeated_seed_is_not_three_human_boards(self):
        data=dataset()
        for r in data:
            if r["right"]=="human" and r["board"]=="lights" and r["axis"]=="dc_W":
                r["decision"]="higher"
        html="".join(consistency(data,False))
        self.assertIn("cover Lights.",html)
        self.assertEqual(html.count("↑ ↑ ↑"),1)
        self.assertIn("? ? ?",html)
        self.assertEqual(len(grouped_decisions(data,False))*len(SEEDS),len(data))

    def test_unknown_duplicate_or_missing_seed(self):
        data=dataset()
        for patch in ({"board":""},{"axis":"unregistered"},{"seed":"-1"},{"decision":"won"}):
            with self.assertRaisesRegex(ValueError,"unregistered"):
                grouped_decisions([dict(data[0],**patch)],True)
        with self.assertRaisesRegex(ValueError,"repeated"):
            grouped_decisions(data+data[-1:],True)
        with self.assertRaisesRegex(ValueError,"missing"):
            grouped_decisions(data[1:],False)
        self.assertIn("↓ … ↑",vote_string({str(SEEDS[-1]):"higher",str(SEEDS[0]):"lower"}))

    def test_receiver_totals_do_not_inflate_display(self):
        from report14 import distinct_feedback
        plan={"reg":{"sources":[{"net":"/s","victims":["/v"]},
                                {"net":"/x","victims":["v1","v2"]}]}}
        parts=[dict(board="reg",axis=ax,phase="revision",seed="1",verdict="lower")
               for ax in ["victim_F//s//v","victims_F//s","victims_F//x"]]
        self.assertEqual(list(distinct_feedback(parts,plan)),[parts[0],parts[-1]])
        for fail in (parts[1:],parts*2,[dict(parts[0],verdict="higher"),*parts[1:]]):
            with self.assertRaises(ValueError):
                list(distinct_feedback(fail,plan))
