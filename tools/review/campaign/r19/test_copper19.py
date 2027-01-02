# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic controls for the common editor, native eligibility, and matched directions."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import copper19 as c
import copper_readback19 as readback
import copper_results19 as scores
import portfolio19 as p
from copper_visual19 import edit_counts, effects, highlights, reason, short


def row(name, low=1.0, high=2.0, fv=None):
    fields = {}
    for method in ("peec", "wall", "land", "overlay_wall", "overlay_land"):
        a, b = fv if fv and method != "peec" else (low, high)
        fields[method] = dict(low=a, median=(a + b) / 2, high=b, count=2 if method == "peec" else 4)
    paired = dict(probe_mm=[.2, .3], axes={"dc_W": fields})
    return dict(strict=True, arm=name, case="case", physical=name, artifact_sha=name,
                fv_mm=[.125, .15], measurements=dict(paired=paired))


class Equality(unittest.TestCase):
    def test_all_families_receive_same_edits(self):
        self.assertEqual(len(c.ARMS), 12)
        self.assertEqual(set(c.WHEELS.values()), {c.TREATMENT})
        self.assertEqual(len(c.WHEELS), 8)
        self.assertEqual(scores.POOLS["R18"], ("fit", "capacity2", "capacity2combined", "capacity2balanced"))
        self.assertEqual(scores.POOLS["R19"], c.ARMS)
        for k in c.PARENTS:
            self.assertEqual(scores.FAMILIES[k], (k, k + "combined", k + "balanced"))
        self.assertEqual(len({short(a) for a in c.ARMS}), 12)

    def test_parent_precedence_retains_all_labels(self):
        rows = [dict(board="b", seed=1, arm=a, status="saved", physical_sha256=a) for a in c.ARMS]
        rows[1]["physical_sha256"] = "retry"
        marked = c.aliases(rows)
        self.assertEqual(marked[1]["alias"], "retry")
        self.assertNotIn("alias", marked[3])
        self.assertEqual(tuple(r["arm"] for r in marked), c.ARMS)

    def test_native_pass_before_dedup(self):
        rows = [dict(name=a, status="saved", physical_sha256="same", proof={}) for a in c.ARMS]
        rows[0]["status"] = "native hold"
        rows[-1].pop("proof")
        mapping = p.unique(list(reversed(rows)))
        self.assertEqual(set(mapping.values()), {"retry"})
        self.assertNotIn("fit", mapping)
        self.assertNotIn(c.ARMS[-1], mapping)
        self.assertEqual(len(mapping), 10)
        with self.assertRaises(ValueError):
            p.unique(rows * 2)

    def test_missing_trial_keeps_assignment(self):
        self.assertEqual(reason(dict(arm="fitbalanced", usable="False", scheduled="no draft")),
                         "No eligible parent")
        self.assertEqual(reason(dict(arm="fitbalanced", usable="False", scheduled="no trial")), "No proposal")
        self.assertEqual(reason(dict(arm="human", usable="False", mechanical="False")), "Mechanical hold")
        self.assertEqual(edit_counts(dict(resize=12, tracks=0, vias=1, pours=2)),
                         "12 widened   1 via   2 pours")

    def test_paired_denominators_include_ambiguity_without_filling_absences(self):
        data = [dict(before="fit", after="fitcombined", axis="dc_W", board="bridge", independent=state)
                for state in ("lower", "overlap", "mixed", "no pair")]
        self.assertIn("<strong>1 / 3</strong>edits", highlights(data))

    def test_paired_plate_holds_unavailable_edits_and_checks_identities(self):
        board = c.BOARDS[0]
        rows = {(s, a): dict(status="no draft") for s in c.SEEDS for a in ("human", *c.ARMS)}
        roster = [dict(board=board, seed=s, arm=a, usable=str((s,a) == (c.SEEDS[0], "fit")),
                       artifact=None) for s, a in rows]
        data = list(scores.assessments(board, c.SEEDS[0], rows, {}))
        plate = effects(roster, data, boards=(board,))
        self.assertEqual(plate.count("No pair"), 27)
        data[0]["before_artifact"] = "other"
        with self.assertRaises(ValueError):
            effects(roster, data, boards=(board,))
        with self.assertRaises(ValueError):
            effects(roster + roster, data, boards=(board,))

    def test_replay_checks_unscored_dry_choices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("batch", "repeat"):
                work = root / folder / "quiet"
                work.mkdir(parents=True)
                board = work / "board.kicad_pcb"
                board.write_bytes(b"dry draft")
                ticket = dict(parent_sha256="parent", variant=7, files={board.name: c.stamp(board)})
                c.save(work / "receipt.json", ticket)
                offer = dict(id=7, role="quiet", receipt_sha256=c.digest(ticket))
                batch = dict(parent_sha256="parent", report_sha256=c.digest({}), trials=[offer])
                c.save(work.parent / "batch.json", batch)
                c.save(work.parent / "report.json", {})
            for tag, seed, rest in (
                ("direct", 7, ["--assist", "--stage", "batch", "--pitch", "auto", "--refine", *c.INPUTS]),
                ("replay", 41, ["--report", "batch/report.json", "--variant", "all", "--stage", "repeat"]),
            ):
                output = root / (tag + ".json")
                c.save(output, batch)
                args = ["haslam_review.review", "board.kicad_pcb", *rest]
                cmd = dict(args=args, wheel=c.TREATMENT, hash_seed=seed)
                c.save(root / (tag + ".run.json"), dict(status=0, binding=cmd, wall_s=1, output=c.stamp(output)))
            self.assertEqual(scores.menu_log(root, "parent")["proposals"], 1)
            board.write_bytes(b"different draft")
            with self.assertRaises(ValueError):
                scores.menu_log(root, "parent")

    def test_no_control_substitution(self):
        rows = {(s, a): dict(status="no draft") for s in c.SEEDS for a in ("human", *c.ARMS)}
        board = c.BOARDS[0]
        results = list(scores.assessments(board, c.SEEDS[0], rows, {}))
        self.assertEqual(len(results), 24 * 15)
        self.assertEqual({r["independent"] for r in results}, {"no pair"})
        leaders, menus = scores.opportunities(board, c.SEEDS[0], {})
        self.assertTrue(all(r["status"] == "empty" and not r["illustration"] for r in leaders))
        self.assertTrue(all(r["independent"] == "no pair" for r in menus))


class Direction(unittest.TestCase):
    def test_unopposed_and_duplicated_design_get_no_win(self):
        x = row("fit")
        y = dict(x, arm="retry", artifact_sha="different-file")
        self.assertEqual(scores.pick([x, y], "axes", "dc_W"), ("unopposed", []))
        self.assertEqual(scores.compare_pools([x], [y], "axes", "dc_W"), "same")
        state, leaders = scores.pick([x, y, row("hybrid", 3., 4.)], "axes", "dc_W")
        self.assertEqual(state, "separated")
        self.assertEqual(leaders, [x, y])

    def test_human_with_original_fill(self):
        x = dict(row("human"), strict=False, submitted_clean=True, mechanical=True)
        y = row("retry", 3., 4.)
        self.assertTrue(scores.usable(x))
        self.assertFalse(scores.eligible(x))
        self.assertEqual(scores.verdict(x, y, "axes", "dc_W"), "higher")
        self.assertFalse(scores.usable(dict(x, arm="fit")))
        self.assertFalse(scores.usable(dict(x, mechanical=False)))

    def test_mismatched_mesh_or_incomplete_reference(self):
        x, y = row("fit"), row("retry", 3., 4.)
        self.assertEqual(scores.pick([x, dict(y, fv_mm=None)], "axes", "dc_W")[0], "missing")
        y["measurements"]["paired"]["axes"]["dc_W"].pop("land")
        self.assertEqual(scores.compare_pools([x], [y], "axes", "dc_W"), "missing")

    def test_frontier_is_not_a_single_winner(self):
        x = row("fit", 1., 2., (4., 5.))
        y = row("retrycombined", 4., 5., (1., 2.))
        z = row("human", 2.5, 3.)
        self.assertEqual(scores.compare_pools([x,y], [z], "axes", "dc_W"), "lower")
        self.assertEqual(scores.pick([x,y], "axes", "dc_W"), ("unresolved", []))
        self.assertEqual(scores.illustration([x,y], []), ("retrycombined", "example"))
        self.assertEqual(scores.illustration([x], []), ("fit", "sole option"))

    def test_missing_grid_never_gives_a_winner(self):
        x, y = row("fit"), row("capacity2", 3., 4.)
        y["measurements"]["paired"]["probe_mm"] = [.3, .4]
        self.assertEqual(scores.pick([x,y], "axes", "dc_W"), ("missing", []))

    def test_loss_ratios_use_same_method_denominator(self):
        record = dict(axis="dc_W", independent="lower")
        for k in ("peec", "wall", "land", "overlay_wall", "overlay_land"):
            original, changed = ((100., 20.) if k == "peec" else (1., 0.75))
            for bound in ("low", "high"):
                record[f"{k}_before_{bound}"] = original
                record[f"{k}_after_{bound}"] = changed
        self.assertEqual(scores.dc_change(record), (-80., -25.))
        self.assertEqual(scores.dc_change(dict(record, independent="missing")), (None, None))
        self.assertEqual(scores.dc_change(dict(record, land_before_low=0)), (None, None))

    def test_heat_overlap_not_a_win(self):
        x, y = dict(row("fit"), aux=(.2, .3, 1., 2.)), dict(row("retry"), aux=(.2, .3, 2., 3.))
        self.assertEqual(scores.pick([x,y], "aux", "heat_sensitivity")[0], "unresolved")
        self.assertEqual(scores.pick([x,row("other")], "aux", "heat_sensitivity")[0], "missing")


class PublicEvidence(unittest.TestCase):
    def test_fixed_roles_require_common_fit_and_keep_missing_slots(self):
        names = ("fit", "retry", "capacity2", "capacity2combined")
        ids = {k: k for k in names}
        slots = {a: dict(board="probe", seed="1", artifact=a, saved=a, parent_file="fit") for a in c.ARMS}
        data = {a: (1, ((1., 2.),) * 5) if a in names else None for a in c.ARMS}
        data["retry"] = (1, ((3., 4.),) * 5)
        comparisons = list(readback.same_role(slots, ids, data, "dc_W"))
        self.assertEqual(len(comparisons), 18)
        self.assertEqual(sum(v["independent"] == "no pair" for v in comparisons), 15)
        row, = [r for r in comparisons if r["left"] == "capacity2" and r["right"] == "retry"]
        self.assertEqual((row["role"], row["independent"], row["dc_change_pct_low"]), ("original", "lower", -75.))
        slots["retry"]["parent_file"] = "different"
        with self.assertRaises(ValueError):
            list(readback.same_role(slots, ids, data, "dc_W"))

    def test_method_winners_can_differ(self):
        ids = {k: k for k in ("fit", "retry", "human")}
        values = {"fit": (1, [(1, 2), (6, 7)]), "retry": (1, [(5, 6), (1, 2)]),
                  "human": (1, [(3, 4), (3, 4)])}
        self.assertEqual(readback.compare(values, ids, ["fit", "retry"], ["human"]), "lower")
        self.assertEqual(readback.compare(values, ids, ["fit"], ["human"]), "mixed")
        unresolved = dict(eligible="3", distinct="3", status="unresolved", leaders="",
                          illustration="fit", display="example")
        readback.check_leader(unresolved, list(ids), values, ids)
        with self.assertRaises(ValueError):
            readback.check_leader(dict(unresolved, leaders="fit", status="separated"), list(ids), values, ids)
        values["fit"] = None
        self.assertEqual(readback.compare(values, ids, ["fit", "retry"], ["human"]), "missing")

    def test_changed_ratio_and_duplicate_key_are_rejected(self):
        result = dict(independent="lower", dc_change_pct_low="-75", dc_change_pct_high="-50")
        first, last = (1, [(2, 4)]), (1, [(1, 1)])
        readback.loss_change(result, first, last)
        with self.assertRaises(ValueError):
            readback.loss_change(dict(result, dc_change_pct_high="-55"), first, last)
        with self.assertRaises(ValueError):
            readback.index([result, result], {("lower",)}, ["independent"])


if __name__ == "__main__":
    unittest.main()
