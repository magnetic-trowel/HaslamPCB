# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import unittest

import scorecard9 as card


def band(x, width=.01):
    return dict(low=x-width, median=x, high=x+width)


def choice(arm, key, x, chosen=True):
    return dict(arm=arm, board="a", seed=1, chosen=chosen, automatic=True,
                id=key, code=key, pcb=key, geometry_sha256=key,
                admissible=True, feasible_2d=True, strict_native=True,
                opens=0, submitted_opens=0, errors={}, excluded_errors={}, submitted_errors={}, issues=[],
                nominal_layout_subtotal_W={m:band(x,.03) for m in card.METHODS},
                dc_W={"terminal_W":band(x-.2)}, terminal_pulse_W={"SW":band(.15)},
                nominal={"SW":dict(L_nH=band(2),hard_cycle_W=band(.05))})


def data():
    records = [choice("ordinary","A",1),choice("ordinary-input","input",2,False),
               choice("r9","choice",.7),choice("r9-trial","trial",.5,False)]
    records[-1]["automatic"] = False
    support = dict(eligible=[r["code"] for r in records],nondominated_medians=["trial"],
                   not_strictly_dominated_over_observed_envelopes=["trial"])
    return dict(schema="haslam.review.verification/9", unavailable=[], candidates=records,
                frontiers=[dict(board="a",seed=1,selections_only=False,nominal_views={
                    "layout": {"strict":[support]}, "layout_and_exposure":{"strict":[]}})])


def results(d):
    return card.scorecard(d,("ordinary","r9"))


class TestCard(unittest.TestCase):
    def test_loss_and_coverage(self):
        c = results(data())
        pair = c["pairs"]["r9"]["ordinary"]
        self.assertAlmostEqual(pair["median_board_terminal_saving_pct"], 30)
        self.assertEqual(pair["sensitivity"],{"lower":1})
        self.assertEqual(c["starts"][0]["hindsight"]["r9"]["best_id"],"trial")
        self.assertEqual(c["counts"]["r9"]["layout_and_exposure"]["covered"],0)
        self.assertEqual(c["counts"]["r9"]["layout"]["point"],0)
        self.assertEqual(len(list(card.csv_rows(c))),4)

    def test_equal_copper_and_different_models(self):
        a, b = choice("ordinary","x",1),choice("r9","y",1.3)
        b["nominal_layout_subtotal_W"]["fv"] = band(.5)
        self.assertEqual(card.pair(a,b)["status"],"reversal")
        b["nominal_layout_subtotal_W"]["fv"] = band(1.01)
        self.assertEqual(card.pair(a,b)["status"],"overlap")
        a["geometry_sha256"] = "y"
        self.assertEqual(card.pair(a,b)["terminal_saving_pct"],0.)
        a["strict_native"] = False
        self.assertEqual(card.pair(a,b)["status"],"ineligible")

    def test_incomplete_and_duplicate(self):
        d = data()
        d["unavailable"].append("absent")
        with self.assertRaises(ValueError):
            results(d)
        d = data()
        d["frontiers"][0]["nominal_views"]["layout"]["strict"][0]["eligible"].pop()
        with self.assertRaisesRegex(ValueError,"support"):
            results(d)
        d = data()
        d["candidates"].append(copy.deepcopy(d["candidates"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate"):
            results(d)

    def test_structural_errors(self):
        d = data()
        d["candidates"][0]["dc_W"]["terminal_W"] = band(1.1)
        with self.assertRaisesRegex(ValueError,"add up"):
            results(d)
        d = data()
        d["candidates"][2]["nominal_layout_subtotal_W"]["triangle"]["low"] = float("nan")
        with self.assertRaisesRegex(ValueError,"interval"):
            results(d)


if __name__ == "__main__":
    unittest.main()
