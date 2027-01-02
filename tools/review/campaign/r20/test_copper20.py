# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic controls for the common editor, native eligibility, and matched directions."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import copper20 as c
import copper_readback20 as readback
import copper_results20 as scores
import portfolio20 as p
import copper_return20 as supplement
from copper_return_readback20 import withheld
try:
    import shapely as sh
except ImportError:
    sh = None
from copper_return_results20 import percent
from copper_visual20 import Sheet, edit_counts, effects, highlights, reason, short


def row(name, low=1.0, high=2.0, fv=None):
    fields = {}
    for method in ("peec", "wall", "land", "overlay_wall", "overlay_land"):
        a, b = fv if fv and method != "peec" else (low, high)
        fields[method] = dict(low=a, median=(a + b) / 2, high=b, count=2 if method == "peec" else 4)
    paired = dict(probe_mm=[.2, .3], axes={"dc_W": fields})
    return dict(strict=True, arm=name, case="case", physical=name, artifact_sha=name,
                fv_mm=[.125, .15], measurements=dict(paired=paired))


class Equality(unittest.TestCase):
    def test_visible_partial_loss_is_marked_and_held(self):
        from types import SimpleNamespace
        probe = SimpleNamespace(format={"dc_W": (1., "µW", 3)},
                                ranges={("human", "dc_W"): (1., 2.)}, partial={("human", "dc_W")},
                                winners={("human", "dc_W"): dict(status="missing")},
                                roster={"human": dict(usable="True", changed_fill="True")})
        self.assertTrue(Sheet.text(probe, "human", "dc_W").endswith("†"))
        self.assertIn("held", Sheet.human_note(probe))
        probe.partial.clear()
        self.assertNotIn("†", Sheet.text(probe, "human", "dc_W"))

    def test_native_readback_preserves_active_and_excluded_categories(self):
        trial = dict(board="sample", seed="1", arm="fit", strict="True",
                     job="j", saved="s", artifact="a")
        base = dict(trial, kicad="10", drc="9"*64, receipt="8"*64, opens="0", errors="0",
                    errors_by_type="", excluded_errors="0", excluded_errors_by_type="",
                    warnings="1", warnings_by_type="silk_overlap=1", excluded_warnings="2",
                    excluded_warnings_by_type="silk_overlap=2")
        rows = [dict(base, stage=k) for k in ("submitted", "refill", "saved")]
        readback.validate_native([trial], rows)
        for change in (dict(warnings="3"), dict(excluded_warnings_by_type=""),
                       dict(excluded_errors="1", excluded_errors_by_type="clearance=1"),
                       dict(opens="1"), dict(job="k")):
            with self.assertRaises(ValueError):
                readback.validate_native([trial], [dict(rows[0], **change), *rows[1:]])

    def test_other_charge_can_hold_positive_reference_and_world_outputs(self):
        sample = dict(direct_pF="0.03", reciprocal_pF="0.03", other_pF="0.42",
                      reference_pF="2.4", world_pF="0.4", residual_V="1e-13", receiver="FB")
        self.assertEqual(withheld(sample), "")
        self.assertEqual(withheld(dict(sample, other_pF="-0.1")), "world_pF | reference_pF")
        self.assertEqual(withheld(dict(sample, direct_pF="-0.01", reciprocal_pF="-0.01")),
                         "victim_pF/FB | world_pF | reference_pF")
        with self.assertRaises(ValueError):
            withheld(dict(sample, reciprocal_pF="0.02"))

    @unittest.skipIf(sh is None, "the optional all-layer diagrams use Shapely")
    def test_copper_area_uses_layer_and_net_unions_and_retains_controls(self):
        from copper_changes20 import changes, surface
        from types import SimpleNamespace
        f, b = "F.Cu", "B.Cu"
        pad = sh.box(0, 0, 2, 2)
        wire = sh.box(1, 0, 3, 2)
        before = surface(SimpleNamespace(_shapes={f: [("V", pad, 1), ("V", wire, 2)],
                                                   b: [("GND", wire, 3)]}))
        after = {("V", f): wire, ("GND", b): pad, ("GND", f): pad.difference(wire)}
        items = {(r["net"], r["layer"]): r for r, _, _ in
                 changes(before, after, (f, b), "V", "FB", ["GND"])}
        self.assertEqual(items["V", f]["before_mm2"], 6.)
        self.assertEqual(items["V", f]["removed_mm2"], 2.)
        self.assertEqual(items["FB", f]["added_mm2"], 0.)
        self.assertEqual(items["FB", b]["removed_mm2"], 0.)
        self.assertEqual(items["GND", b]["function"], "reference")
        self.assertEqual(items["GND", b]["removed_mm2"], 2.)
        self.assertEqual(items["GND", b]["added_mm2"], 2.)
        self.assertEqual(items["GND", f]["added_mm2"], 2.)
        with self.assertRaises(ValueError):
            list(changes(before, after, (b,), "V", "FB", ["GND"]))

    @unittest.skipIf(sh is None, "the optional all-layer diagrams use Shapely")
    def test_copper_area_svg_has_holes_and_preserves_display_aspect(self):
        from copper_changes20 import path
        outer = sh.box(0., 0., 4., 4.)
        mask = outer.difference(sh.box(1., 1., 2., 2.))
        rendered = path(mask, "#333333", 10, 18, 4)
        self.assertEqual(rendered.count("M"), 2)
        self.assertIn('fill-rule="evenodd"', rendered)
        self.assertIn("26.000,34.000", rendered)
        self.assertEqual(path(sh.Polygon(), "#333333", 10, 18, 2), "")

    def test_all_families_receive_same_edits(self):
        self.assertEqual(len(c.ARMS), 16)
        self.assertEqual(set(c.WHEELS.values()), {c.TREATMENT})
        self.assertEqual(len(c.WHEELS), 12)
        self.assertEqual(scores.POOLS["R20"], c.ARMS)
        self.assertEqual(scores.POOLS["R19"], ("fit", "fitcombined", "fitbalanced", "retry",
                                              "retrycombined", "retrybalanced", "hybrid",
                                              "hybridcombined", "hybridbalanced"))
        self.assertEqual(len(scores.COMPARISONS), len(set(scores.COMPARISONS)))
        self.assertEqual(len(scores.MENU_PAIRS), len(set(scores.MENU_PAIRS)))
        self.assertEqual(len(scores.POOLS["R20_prior_edits"]), 12)
        self.assertEqual(len(scores.POOLS["R19_guarded"]), 12)
        self.assertEqual(set(scores.POOLS["R20_prior_edits"]) & set(scores.POOLS["R19_guarded"]),
                         set(scores.POOLS["R19"]))
        for k in c.PARENTS:
            self.assertEqual(scores.FAMILIES[k], (k, k + "combined", k + "balanced", k + "guarded"))
        self.assertEqual(len({short(a) for a in c.ARMS}), 16)

    def test_parent_precedence_retains_all_labels(self):
        rows = [dict(board="b", seed=1, arm=a, status="saved", physical_sha256=a) for a in c.ARMS]
        rows[1]["physical_sha256"] = "retry"
        marked = c.aliases(rows)
        self.assertEqual(marked[1]["alias"], "retry")
        self.assertNotIn("alias", marked[4])
        self.assertEqual(tuple(r["arm"] for r in marked), c.ARMS)

    def test_native_pass_before_dedup(self):
        rows = [dict(name=a, status="saved", physical_sha256="same", proof={}) for a in c.ARMS]
        rows[0]["status"] = "native hold"
        rows[-1].pop("proof")
        mapping = p.unique(list(reversed(rows)))
        self.assertEqual(set(mapping.values()), {"retry"})
        self.assertNotIn("fit", mapping)
        self.assertNotIn(c.ARMS[-1], mapping)
        self.assertEqual(len(mapping), 14)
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
        data = [dict(before="fit", after="fitcombined", axis="dc_W", board="atten", seed=1,
                     before_physical="route", after_physical=state, independent=state)
                for state in ("lower", "overlap", "mixed", "no pair")]
        self.assertIn("<strong>1 / 3</strong>edits", highlights(data))
        self.assertIn("<strong>1 / 3</strong>edits", highlights(data + data))
        with self.assertRaises(ValueError):
            highlights(data + [dict(data[0], independent="higher")])

    def test_paired_plate_holds_unavailable_edits_and_checks_identities(self):
        board = c.BOARDS[0]
        rows = {(s, a): dict(status="no draft") for s in c.SEEDS for a in ("human", *c.ARMS)}
        roster = [dict(board=board, seed=s, arm=a, usable=str((s,a) == (c.SEEDS[0], "fit")),
                       artifact=None) for s, a in rows]
        data = list(scores.assessments(board, c.SEEDS[0], rows, {}))
        plate = effects(roster, data, boards=(board,))
        self.assertEqual(plate.count(">No pair</text>"), 27)
        trades = effects(roster, data, boards=(board,), siblings=True)
        self.assertEqual(trades.count(">No pair</text>"), 27)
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

    def test_held_editor_has_no_report_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "direct.json"
            c.save(output, dict(status="held", trials=[], parent_sha256="parent", holds={"parent": "held"}))
            args = ["haslam_review.review", "board.kicad_pcb", "--assist", "--stage", "batch",
                    "--pitch", "auto", "--refine", *c.INPUTS]
            cmd = dict(args=args, wheel=c.TREATMENT, hash_seed=7)
            c.save(root / "direct.run.json", dict(status=0, binding=cmd, wall_s=1, output=c.stamp(output)))
            info = scores.menu_log(root, "parent")
            self.assertEqual((info["proposals"], info["editor_hold"]), (0, "held"))
            self.assertNotIn("replay_s", info)
            with self.assertRaises(ValueError):
                scores.menu_log(root, "another parent")

    def test_guard_projection_is_independent_of_posthoc_grades(self):
        probe = dict(source="A", victim="B", before_pF=[1., 2.], projected_pF=[3., 4.],
                     direction="higher", pitch_mm=[.4, .2])
        trial = dict(id="demo", kind="guarded-copper")
        row = dict(trial, guard_forecast=dict(profile="other-widths", accepted=1, receivers=[probe]))
        report = {"assist": {"variants": [row], "charge_request": {"sources": [dict(net="A", victims=["B"])]}}}
        summary = dict(scores.forecast(report, trial), arm="fitguarded", scheduled="saved")
        readback.validate_forecast(summary)
        self.assertEqual(summary["guard_direction"], "higher")
        for changed in (dict(guard_direction="lower"), dict(guard_projected_low_pF=-.1),
                        dict(guard_pitch_mm=".2 .2"), dict(arm="fitbalanced")):
            with self.assertRaises(ValueError):
                readback.validate_forecast(dict(summary, **changed))
        probe["victim"] = "C"
        with self.assertRaises(ValueError):
            scores.forecast(report, trial)

    def test_no_control_substitution(self):
        rows = {(s, a): dict(status="no draft") for s in c.SEEDS for a in ("human", *c.ARMS)}
        board = c.BOARDS[0]
        results = list(scores.assessments(board, c.SEEDS[0], rows, {}))
        self.assertEqual(len(results), 52 * 15)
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
    def test_supplement_never_replaces_a_saved_choice_or_general_failure(self):
        proposal = dict(status="no trial", role="guarded", guard_hold="Unresolved projected charge on Q")
        self.assertTrue(supplement.intended(proposal))
        for change in (dict(status="saved"), dict(status="no draft"), dict(role="combined"),
                       dict(guard_hold="Incompatible support"), dict(guard_hold="No editable loaded rail")):
            self.assertFalse(supplement.intended(dict(proposal, **change)))
        self.assertEqual(percent(-.001, .001), "-0.01 to +0.01%")
        self.assertEqual(percent(None, None), "—")

    def test_locked_feeds_and_empty_outcomes_are_visible(self):
        tile = dict(arm="fitcombined", usable="False", scheduled="no trial",
                    editor_hold="no editable loaded rail", all_loads_locked="True")
        self.assertEqual(reason(tile), "Locked loaded rails")
        self.assertEqual(highlights([]).count("No pairs"), 3)
        self.assertNotIn("0 / 0", highlights([]))

    def test_parity_separates_missing_edits_and_changed_route(self):
        slots = {k: dict(scheduled="native hold", saved="", route="") for k in c.ARMS}
        slots["fit"].update(scheduled="saved", saved="parent")
        slots["fitcombined"].update(scheduled="saved", route="same")
        slots["fitbalanced"].update(scheduled="saved", route="new")
        records = [dict(family=p, role=r, parent=slots[p]["saved"], status="no parent",
                        R19_routes="", R20_routes="") for p in c.PARENTS for r in c.ROLES[:2]]
        records[0].update(status="same", R19_routes="same", R20_routes="same")
        records[1].update(status="different", R19_routes="old", R20_routes="new")
        readback.validate_control(records, slots)
        records[1].update(status="same")
        with self.assertRaises(ValueError):
            readback.validate_control(records, slots)

    def test_fixed_roles_require_common_fit_and_keep_missing_slots(self):
        names = ("fit", "retry", "capacity2", "capacity2combined")
        ids = {k: k for k in names}
        slots = {a: dict(board="probe", seed="1", artifact=a, saved=a, parent_file="fit") for a in c.ARMS}
        data = {a: (1, ((1., 2.),) * 5) if a in names else None for a in c.ARMS}
        data["retry"] = (1, ((3., 4.),) * 5)
        comparisons = list(readback.same_role(slots, ids, data, "dc_W"))
        self.assertEqual(len(comparisons), 24)
        self.assertEqual(sum(v["independent"] == "no pair" for v in comparisons), 21)
        row, = [r for r in comparisons if r["left"] == "capacity2" and r["right"] == "retry"]
        self.assertEqual((row["left_physical"], row["right_physical"]), ("capacity2", "retry"))
        support = {name: ("0.2 0.15", "0.1 0.08", "area-split") for name in names}
        detail, = [r for r in readback.same_role(slots, ids, data, "heat_sensitivity", support)
                   if r["left"] == "capacity2" and r["right"] == "retry"]
        self.assertEqual((detail["left_contact"], detail["right_paired_mm"]), ("area-split", "0.2 0.15"))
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

    def test_area_readback_rejects_unbound_pair_missing_probe_or_impossible_gain(self):
        trials = [dict(board="a", seed="101", arm=arm, artifact=arm, usable="True",
                       guard_source="V", guard_victim="FB")
                  for arm in ("retry", "retrycombined", "retryguarded")]
        changes = [dict(board="a", seed="101", before="retry", after=name,
                        before_artifact="retry", after_artifact=name, layer=layer, net=net, function=role,
                        before_mm2="2", after_mm2="3", added_mm2="1", removed_mm2="0")
                   for name in ("retrycombined", "retryguarded") for layer in ("F.Cu", "B.Cu")
                   for net, role in (("V", "source"), ("FB", "receiver"))]
        readback.validate_areas(trials, changes)
        for field in (dict(added_mm2="1.5"), dict(added_mm2="4", removed_mm2="3"),
                      dict(before_artifact="fit"), dict(net="FB")):
            with self.assertRaises(ValueError):
                readback.validate_areas(trials, [dict(changes[0], **field), *changes[1:]])
        with self.assertRaises(ValueError):
            readback.validate_areas(trials, changes[1:])


if __name__ == "__main__":
    unittest.main()
