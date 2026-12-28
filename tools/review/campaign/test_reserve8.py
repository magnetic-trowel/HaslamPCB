# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with the campaign directory and haslam/src on PYTHONPATH."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

try:
    import shapely as sh
    import reserve8 as reserve
except ModuleNotFoundError as exc:
    if exc.name.split(".")[0] not in ("haslam", "numpy", "shapely"):
        raise
    raise unittest.SkipTest("requires the Haslam review environment") from exc


def record(a, b=(0., 0.)):
    return dict(issues=[], missing=[], signature="matched",
                samples={"loss_W/feed": a, "loss_W/return": b,
                         "probe_W": [x + y for x, y in zip(a, b)]})


class Reserve(unittest.TestCase):
    def setUp(self):
        self.records = {
            "start": record([10., 10.]), "front": record([1., 1.]),
            "unresolved": record([0., 0.]), "copy": record([1., 1.]),
            "cancel": record([1., 4.], [4., 1.]), "first": record([6., 6.]),
            "alias": record([6., 6.]), "second": record([7., 7.])}
        self.records["unresolved"]["issues"] = ["incomplete"]
        self.boards = {n: n for n in self.records}
        self.boards.update(copy="front", alias="first")
        self.decision = dict(attempts=[*self.records, "failed"], retained=["front"],
                             unresolved={"unresolved": ["incomplete"]}, failed=["failed"])

    def test_conservative_loss_order_and_duplicates(self):
        plan = reserve.nominate(self.decision, self.records, self.boards)
        self.assertEqual(plan["base"], ["front", "start", "unresolved"])
        # Both totals for cancel are 5 W but the upper per-net sum is 8 W.
        self.assertEqual(plan["queue"], ["alias", "second", "cancel"])
        self.assertLess(reserve.order("z", record([2., 0.], [2., 3.])),
                        reserve.order("a", record([5., 1.])))
        self.assertLess(reserve.order("z", record([5., 1.])),
                        reserve.order("a", record([1., 5.])))
        self.assertEqual(reserve.nominate(self.decision, dict(reversed(self.records.items())),
                                          self.boards), plan)

    def test_invalid_or_unmatched_records(self):
        self.records["first"]["signature"] = "different"
        self.records["second"]["missing"] = ["mutual_nH"]
        plan = reserve.nominate(self.decision, self.records, self.boards)
        self.assertEqual(plan["excluded"], ["first", "second"])
        with self.assertRaises(ValueError):
            reserve.nominate(self.decision, self.records, {})
        with self.assertRaises(ValueError):
            reserve.order("x", record([float("nan"), 1.]))

    def test_queue_precedes_any_verification_including_partial_check(self):
        events = []
        decision = dict(attempts=["test"], retained=["start"], unresolved={}, failed=[],
                        branch="start")

        def receipt(path):
            return dict(key="board", arm=path.stem,
                        record=dict(record([1., 2.]), board_sha256=path.stem))

        def checker(*args):
            events.append("check")
            return None

        nominate = reserve.nominate

        def queue(*args):
            result = nominate(*args)
            events.append(result["queue"])
            return result

        with patch.object(reserve, "read", receipt), \
             patch.object(reserve, "identify", lambda path, sha, cache: sha), \
             patch.object(reserve, "nominate", queue), \
             patch.dict("sys.modules", selection_audit8=NS(check=checker, load=None)):
            self.assertIsNone(reserve.inspect("board", decision, Path("reviewed"), True))
        self.assertEqual(events, [["test"], "check"])

    def test_no_backfill_or_implicit_credit_for_rejected_alias(self):
        plan = reserve.nominate(self.decision, self.records, self.boards)
        frozen = deepcopy(plan)
        verified = {n: x for n, x in self.boards.items() if n not in ("alias", "unresolved")}
        verified["second"] = "first"  # same copper only after independent refill
        fronts = dict(extended_sampled=dict(front=["copy", "first", "second", "cancel"]))
        budgets = reserve.compare(plan, verified, fronts)
        self.assertEqual(plan, frozen)
        self.assertEqual([r["slots_used"] for r in budgets.values()], [0, 1, 2, 3])
        self.assertEqual([r["unique_boards"] for r in budgets.values()], [3, 4, 5, 6])
        self.assertEqual(budgets["1"]["ineligible_nominees"], ["alias"])
        self.assertEqual(budgets["1"]["nominees"], ["alias"])
        scores = [r["fronts"]["extended_sampled"] for r in budgets.values()]
        self.assertEqual([s["retained_labels"] for s in scores], [0, 0, 1, 2])
        self.assertEqual([s["retained_unique_boards"] for s in scores], [1, 1, 2, 3])
        self.assertEqual(scores[-1]["unique_boards"], 3)
        group = dict(plan=plan, eligible_layouts=verified, budgets=budgets)
        summary = reserve.summarize([group, group])
        self.assertEqual(summary["1"]["unique_boards"], 8)
        self.assertEqual(summary["1"]["global_unique_boards"], 4)
        self.assertEqual(summary["1"]["global_unique_eligible_boards"], 2)
        self.assertEqual(summary["all"]["fronts"]["extended_sampled"]["starts_missing_layouts"], 0)

    def test_geometry_ignores_serialization_but_respects_drills_and_net(self):
        via = NS(net="g", x=.5, y=.5, size=.4, drill=.2, layers=["F.Cu", "B.Cu"], type="through")
        board = NS(stackup=NS(to_dict=lambda: {}), footprints=[], vias=[via],
                   outline=[sh.box(-1, -1, 3, 3)])
        snap = NS(board=board, _shapes={"F.Cu": [("g", sh.box(0, 0, 2, 1), "old")]})
        key = reserve.layout(snap)
        snap._shapes["F.Cu"] = [("g", sh.box(1, 0, 2, 1), "new"),
                               ("g", sh.box(0, 0, 1, 1), "extra")]
        self.assertEqual(key, reserve.layout(snap))
        via.drill = .3
        self.assertNotEqual(key, reserve.layout(snap))
        via.drill = .2
        snap._shapes["F.Cu"] = [("v", sh.box(0, 0, 2, 1), "old")]
        self.assertNotEqual(key, reserve.layout(snap))


if __name__ == "__main__":
    unittest.main()
