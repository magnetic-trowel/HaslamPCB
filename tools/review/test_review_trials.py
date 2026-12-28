# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with an installed reviewer using python -I test_review_trials.py -v.

The CLI, report, edits, saved files and electrical replay use the installed
package. Only KiCad's command is simulated, so failures can be reproduced
without an editor. No board, project or generated report is checked in.
"""
from contextlib import redirect_stdout
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from haslam_review.review.__main__ import main as review
except ModuleNotFoundError as exc:
    if exc.name != "haslam_review":
        raise
    raise unittest.SkipTest("install the review wheel to exercise its optional host") from exc


SCRIPT = Path(__file__).resolve().with_name("review_trials.py")
spec = importlib.util.spec_from_file_location("review_trials", SCRIPT)
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)

BOARD = """(kicad_pcb (version 20260101)
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
 (gr_rect (start -2 -3)(end 14 6)(stroke(width 0.1)(type solid))(fill no)(layer "Edge.Cuts"))
 (footprint "Terminal" (layer "F.Cu") (at 0 0) (property "Reference" "J1")
  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "V")))
 (footprint "Terminal" (layer "F.Cu") (at 11 0) (property "Reference" "J2")
  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "V")))
 (segment (start 0 0) (end 11 0) (width 0.2) (layer "F.Cu") (net "V")
  (uuid "abcd1234-abcd-1234-bcde-0123456789ab"))
 (segment (start 0 4) (end 11 4) (width 0.3) (layer "F.Cu") (net "G")
  (uuid "adcc4211-abcd-1234-bcde-0123456789ab")))"""
LOADS = {"V": {"J1.1": .001, "J2.1": -.001}}
CHECKS = {"compact_nets": [], "preserve_nets": ["G"]}


def drc():
    return dict(source="board.kicad_pcb", kicad_version="10.0.9",
                included_severities=["error", "warning"], unconnected_items=[],
                violations=[dict(type="silk_overlap", severity="warning")],
                ignored_checks=[dict(key="missing_courtyard")])


def fixture(folder):
    board = folder / "source.kicad_pcb"
    board.write_text(BOARD, encoding="utf-8")
    board.with_suffix(".kicad_pro").write_bytes(b"{}\r\n")
    board.with_suffix(".kicad_dru").write_bytes(b"(version 1)\r\n")
    board.with_suffix(".kicad_prl").write_bytes(b"private local settings")
    for name, value in (("loads", LOADS), ("checks", CHECKS)):
        (folder / (name + ".json")).write_text(json.dumps(value), encoding="utf-8")
    return [str(board), "--loads", str(folder / "loads.json"), "--checks", str(folder / "checks.json")]


class TrialHost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as buf:
            args = fixture(Path(tmp)) + ["--pitch", ".3", "--refine", "--assist"]
            if review(args) != 0:
                raise AssertionError("fixture did not produce a review")
            cls.report = json.loads(buf.getvalue())
        cls.ids = {r["kind"]: r["id"] for r in host.assist.options(cls.report)["trials"]}

    def setUp(self):
        tmp = TemporaryDirectory(prefix="trial host ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.args = fixture(self.folder)
        self.board = Path(self.args[0])
        report = self.folder / "review.json"
        report.write_text(json.dumps(self.report), encoding="utf-8")
        self.out = self.folder / "copies"
        self.args += ["--report", str(report), "--out", str(self.out)]
        self.exe = self.folder / "kicad-cli"
        self.exe.touch(mode=0o700)

    def test_provenance_requires_real_board_and_measured_injections(self):
        def check(b,r,match):
            with self.assertRaisesRegex(ValueError,match):
                host.run(b,r,LOADS,CHECKS,self.out)
            self.assertFalse(self.out.exists())
        check(self.board.with_suffix(".kicad_pro"),self.report,"kicad_pcb")
        report=deepcopy(self.report)
        report["results"]["V"]["injection_A"]={"J1.1":.01,"J2.1":-.01}
        check(self.board,report,"terminal currents")

    def execute(self, effect, *kinds, out=None, jobs=1, candidate=None):
        """Drive the real host and let each case control only the native result."""
        def command(argv, *, cwd, **kwargs):
            self.assertEqual(argv[:3], [str(self.exe), "pcb", "drc"])
            self.assertIn("--refill-zones", argv)
            self.assertIn("--save-board", argv)
            self.assertEqual(argv[-1], host.BOARD)
            self.assertFalse(kwargs.get("shell"))
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(kwargs["timeout"], 17)
            report = drc()
            effect(cwd, report)
            (cwd / "drc.json").write_text(json.dumps(report), encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0)

        with patch.object(host.subprocess, "run", command):
            return host.run(self.board, self.report, LOADS, CHECKS, out or self.out,
                            ids=[self.ids[k] for k in kinds], exe=self.exe, timeout=17, jobs=jobs,
                            candidate=candidate)

    def supplied(self):
        path = self.folder / "my own idea.kicad_pcb"
        path.write_text(BOARD.replace("width 0.2","width 1.5"), encoding="utf-8")
        for suffix in (".kicad_pro", ".kicad_dru"):
            path.with_suffix(suffix).write_bytes(self.board.with_suffix(suffix).read_bytes())
        return path

    def test_compare_external_idea_with_generated_copper(self):
        path = self.supplied()
        expected = host._files(path)
        result = self.execute(lambda *_: None, "joint", jobs=2, candidate=path)
        self.assertEqual(set(result["boards"]), {"input","trial-01","candidate"})
        row = result["rows"]["candidate"]
        self.assertIsNone(row["id"])
        self.assertEqual(row["kind"], "candidate")
        self.assertEqual(row["input_sha256"], host.sha256(expected[".kicad_pcb"]).hexdigest())
        self.assertEqual(row["status"], "checked")
        self.assertEqual(host._files(path), expected)
        self.assertEqual(host._files(self.out/"candidate"/host.BOARD), expected)
        self.assertFalse((self.out/"candidate"/"stage.json").exists())
        self.assertIn("candidate", host.read_json(self.out/"comparison.json")["records"])

    def test_candidate_stage_only_cannot_promote(self):
        path = self.supplied()
        with patch.object(host.subprocess, "run") as call, redirect_stdout(io.StringIO()) as buf, \
             patch.object(sys, "argv", [str(SCRIPT), *self.args, "--candidate", str(path), "--next"]):
            self.assertEqual(host.main(), 1)
        call.assert_not_called()
        card = json.loads(buf.getvalue())
        self.assertIsNone(card["selected"])
        self.assertEqual(card["trials"]["candidate"]["status"], "awaiting refill and checks")
        self.assertIn("candidate", host.read_json(self.out/"pending.json")["boards"])
        self.assertFalse((self.out/"comparison.json").exists())

    def test_invalid_candidate_never_displaces_automatic_trial(self):
        for i, (suffix, old, new) in enumerate([
            (".kicad_pro", "{}", "{ }"), (".kicad_dru", "(version 1)", "(version 1)\n"),
            (".kicad_pcb", "(width 0.3)", "(width 0.4)"),
            (".kicad_pcb", "(at 11 0)", "(at 11.1 0)"),
            (".kicad_pcb", "(size 1 1)", "(size 1 1.1)"),
        ]):
            path = self.supplied()
            target = path.with_suffix(suffix)
            target.write_bytes(target.read_bytes().replace(old.encode(), new.encode(), 1))
            with self.subTest(change=old):
                calls = []
                result = self.execute(lambda folder, _: calls.append(folder.name),
                                      "joint", candidate=path, out=self.out/str(i))
                self.assertEqual(calls, ["input","trial-01"])
                self.assertEqual(result["rows"]["candidate"]["status"], "failed")
                if old=="(width 0.3)":
                    self.assertEqual(host.brief(result)["trials"]["candidate"]["protected_changes"]["layers"][0]["net"],"G")
                self.assertEqual(set(result["boards"]), {"input","trial-01"})
                self.assertIn(result["selected"], result["boards"])

    def test_candidate_native_rejection_and_blocked_parent(self):
        for key in ("candidate","input"):
            def fail(folder, report):
                if folder.name == key:
                    report["unconnected_items"] = [{}]
            result = self.execute(fail, "joint", candidate=self.supplied(), out=self.out/key)
            self.assertEqual(result["rows"][key]["status"], "rejected")
            self.assertNotIn("candidate", result["boards"])
            if key == "input":
                self.assertEqual(set(result["rows"]), {"input"})
            else:
                self.assertIn(result["selected"], {"input","trial-01"})

    def test_changed_candidate_source_blocks_replay(self):
        path = self.supplied()
        def change(folder, report):
            if folder.name=="candidate":
                path.write_bytes(path.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError, "candidate or sidecar changed"):
            self.execute(change, "joint", candidate=path)
        self.assertFalse((self.out/"comparison.json").exists())

    def test_overlap_only_on_eligible_parent_and_same_decisions(self):
        from threading import Barrier
        for value in (0, -1, True, 1.5):
            with self.assertRaisesRegex(ValueError,"positive"):
                self.execute(None,jobs=value)
            self.assertFalse(self.out.exists())
        calls = []
        def fail(folder,report):
            calls.append(folder.name)
            report["unconnected_items"].append({"type":"open"})
        blocked = self.execute(fail,"joint","balanced",out=self.folder/"blocked",jobs=2)
        self.assertEqual(calls,["input"])
        self.assertFalse(blocked["boards"])
        self.assertIsNone(blocked["selected"])
        barrier = Barrier(2,timeout=15)
        def mixed(folder,report):
            if folder.name!="input" and folder.parent==self.out:
                self.assertTrue((folder.parent/"input"/"drc.json").is_file())
                barrier.wait()
            if folder.name=="trial-01":
                raise subprocess.TimeoutExpired("test-cli",17)
        parallel = self.execute(mixed,"paired","joint",jobs=2)
        serial = self.execute(mixed,"paired","joint",out=self.folder/"sequential")
        self.assertEqual(host.brief(serial),host.brief(parallel))
        self.assertEqual(list(parallel["rows"]),["input","trial-01","trial-02"])
        self.assertEqual(parallel["rows"]["trial-01"]["status"],"failed")
        self.assertEqual(parallel["selected"],"trial-02")
        self.assertGreater(parallel["compare_s"],0.)
        for row in parallel["rows"].values():
            self.assertGreater(row["native_s"],0.)

    def test_stage_only_cli_preserves_source_and_never_selects(self):
        before = {p: p.read_bytes() for p in self.folder.iterdir()}
        proc = subprocess.run([sys.executable, "-I", str(SCRIPT), *self.args],
                              cwd=self.folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        brief = json.loads(proc.stdout)
        self.assertIsNone(brief["selected"])
        self.assertNotIn("teardrops", brief)
        self.assertTrue(brief["pending"])
        self.assertEqual(set(brief["trials"]), {"input", "trial-01", "trial-02"})
        self.assertFalse((self.out / "comparison.json").exists())
        pending = host.read_json(self.out / "pending.json")
        self.assertEqual(pending["baseline"], "input")
        self.assertEqual(pending["loads"], LOADS)
        self.assertEqual(pending["checks"], CHECKS)
        for name, relative in pending["boards"].items():
            path = self.out / relative
            self.assertEqual(path, self.out / name / host.BOARD)
            self.assertFalse(path.with_suffix(".kicad_prl").exists())
            self.assertFalse((path.parent / "drc.json").exists())
            for suffix in (".kicad_pro", ".kicad_dru"):
                self.assertEqual(path.with_suffix(suffix).read_bytes(), before[self.board.with_suffix(suffix)])
            if name != "input":
                self.assertFalse(host.read_json(path.parent / "stage.json")["refilled"])
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        with self.assertRaises(FileExistsError):
            host.run(self.board, self.report, LOADS, CHECKS, self.out)

    def test_native_teardrop_counts_follow_the_checked_copies(self):
        self.board.write_text(BOARD.replace('(net "V")', '(net "V")(teardrops(enabled yes))', 1))
        with redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(review(self.args[:5] + ["--pitch", ".3", "--refine", "--assist"]), 0)
            self.report = json.loads(buf.getvalue())
        self.ids = {r["kind"]: r["id"] for r in host.assist.options(self.report)["trials"]}
        staged = host.run(self.board, self.report, LOADS, CHECKS, self.folder/"pending",
                          ids=[self.ids["joint"]])
        evidence = host.brief(staged)["teardrops"]
        self.assertEqual(evidence["source"]["enabled_items"], 1)
        self.assertEqual(evidence["source"]["generated_zones"], 0)
        self.assertEqual(evidence["after_refill"], {})
        self.assertIn("KiCad", evidence["action"])

        def regenerate(folder, report):
            if folder.name == "input":
                path = folder / host.BOARD
                pts = "(pts(xy 0 -.4)(xy 0 .4)(xy 2 .1)(xy 2 -.1))"
                zone = f'(zone(net "V")(layer "F.Cu")(attr(teardrop(type padvia)))' \
                       f'(polygon {pts})(filled_polygon {pts}))'
                path.write_text(path.read_text()[:-1] + zone + ")")

        result = self.execute(regenerate, "joint")
        evidence = host.brief(result)["teardrops"]
        self.assertEqual(evidence["source"]["generated_zones"], 0)
        self.assertEqual(evidence["after_refill"]["input"]["generated_with_fill"], 1)
        self.assertEqual(evidence["after_refill"]["trial-01"]["generated_zones"], 0)
        self.assertIn("equal counts", evidence["action"])
        short = host.brief(result,short=True)
        self.assertEqual(evidence,short["teardrops"])
        self.assertNotIn("teardrops",short["decision"])
        self.assertIn("teardrops",result["next"])
        self.assertEqual(result["rows"]["input"]["native"]["teardrops"]["generated_nets"], ["V"])
        self.assertIsNotNone(result["selected"])

    def test_replay_compares_only_eligible_copies(self):
        def effect(folder, report):
            if folder.name == "trial-01":
                report["violations"].append(dict(type="clearance", severity="error"))
            if folder.name == "trial-02":
                report["unconnected_items"].append(dict(type="unconnected_items"))
            if folder.name == "trial-03":
                report["violations"] = [dict(type="copper_sliver",severity="warning")]

        result = self.execute(effect, "paired", "balanced", "joint")
        self.assertEqual(result["selected"], "trial-03")
        self.assertEqual(result["rows"]["trial-01"]["status"], "rejected")
        self.assertEqual(result["rows"]["trial-02"]["status"], "rejected")
        self.assertEqual(result["rows"]["trial-03"]["id"], self.ids["joint"])
        self.assertEqual(host.brief(result)["trials"]["trial-02"]["opens"], 1)
        self.assertEqual(host.brief(result)["trials"]["trial-03"]["warnings"], 1)
        self.assertEqual(host.brief(result)["trials"]["trial-03"]["warning_delta_by_type"],
                         {"copper_sliver":1,"silk_overlap":-1})
        self.assertNotIn("warning_delta_by_type",host.brief(result)["trials"]["trial-01"])
        self.assertEqual(host.brief(result)["trials"]["input"]["ignored"], 1)
        card = host.brief(result,short=True)
        self.assertNotIn("table",card)
        self.assertEqual(card["selected"],card["decision"]["recommended"])
        self.assertEqual(card["decision"]["primary"]["loss"],"lower")
        self.assertEqual(card["trials"],host.brief(result)["trials"])
        self.assertEqual(card["pending"],host.brief(result)["pending"])
        comparison = host.read_json(self.out / "comparison.json")
        self.assertEqual(set(comparison["records"]), {"input", "trial-03"})
        self.assertEqual(comparison["compared_to_parent"]["probe_W"]["direction"], "lower")
        for key, r in comparison["records"].items():
            self.assertEqual(r["board_sha256"], result["rows"][key]["native"]["board_sha256"])

    def test_cli_explicit_id_and_missing_saved_fill(self):
        # A nominally clean DRC alone does not supply stripped zone fills.
        # The simulated native command makes no changes to any board.
        def command(argv, *, cwd, **kwargs):
            (cwd / "drc.json").write_text(json.dumps(drc()), encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0)

        for kind, expected in (("joint", 0), ("paired", 1)):
            args = [str(SCRIPT), *self.args[:-1], str(self.out / kind),
                    "--variant", self.ids[kind], "--kicad-cli", str(self.exe), "--next"]
            with self.subTest(kind=kind), patch.object(host.subprocess, "run", command), \
                 patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(host.main(), expected)
                brief = json.loads(buf.getvalue())
                self.assertEqual(brief["trials"]["trial-01"]["kind"], kind)
                if expected:
                    self.assertNotEqual(brief["selected"], "trial-01")
                    self.assertIn("trial-01", brief["decision"]["unresolved"])
                else:
                    self.assertEqual(brief["selected"], "trial-01")

    def test_host_carries_access_constraints_and_rechecks_native_copper(self):
        request={"access":[dict(kind="antenna",ref="J1",side="F",confidence="declared",
                                 ring=[[2,2],[8,2],[8,3],[2,3]],source="module datasheet")]}
        path=self.folder/"intent.json"
        path.write_text(json.dumps(request))
        edit=self.folder/"request.json"
        edit.write_text(json.dumps({"width":{"V":.4}}))
        with redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(review(self.args[:5]+["--refine","--pitch",".3","--intent",str(path),
                                                  "--edit",str(edit)]),0)
        self.report=json.loads(buf.getvalue())
        self.ids={r["kind"]:r["id"] for r in host.assist.options(self.report)["trials"]}
        result=host.run(self.board,self.report,LOADS,CHECKS,self.out/"pending",count=1)
        self.assertIsNone(result["selected"])
        self.assertEqual(host.read_json(self.out/"pending"/"pending.json")["intent"],request)
        def change(folder,report):
            if folder.name!="input":
                path=folder/host.BOARD
                # Simulate a clean native process putting metal inside a region
                # that only exists in the separate constraints.
                path.write_text(path.read_text().rstrip()[:-1]+
                      '(segment (start 3 2.1) (end 7 2.1) (width 0.2) (layer "F.Cu") (net "V")))')
        result=self.execute(change,"projected",out=self.out/"native")
        self.assertIsNone(result["selected"])
        self.assertEqual(result["rows"]["trial-01"]["status"],"failed")
        self.assertIn("antenna",result["rows"]["trial-01"]["reason"])

    def test_missing_report_or_timeout_stops_at_parent(self):
        for i, error in enumerate([None, subprocess.TimeoutExpired("kicad-cli", 1),
                                   subprocess.CalledProcessError(2, "kicad-cli")]):
            with self.subTest(error=error), patch.object(host.subprocess, "run", side_effect=error) as run:
                result = host.run(self.board, self.report, LOADS, CHECKS, self.out / str(i), exe=self.exe)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(set(result["rows"]), {"input"})
                self.assertEqual(result["rows"]["input"]["status"], "failed")
                self.assertFalse(result["boards"])
                self.assertIsNone(result["selected"])

    def test_malformed_child_preserves_independent_evidence(self):
        def effect(folder, report):
            if folder.name == "trial-01":
                del report["unconnected_items"]

        result = self.execute(effect, "paired", "joint")
        self.assertEqual(result["rows"]["trial-01"]["status"], "failed")
        self.assertEqual(result["selected"], "trial-02")
        self.assertNotIn("trial-01", result["boards"])

    def test_incomplete_native_evidence_cannot_pass(self):
        invalid = [dict(source="other.kicad_pcb"), dict(kicad_version="9.0"),
                   dict(kicad_version=None), dict(included_severities=["warning"]),
                   dict(included_severities="not-errors"), dict(ignored_checks={}),
                   dict(ignored_checks=[{}]), dict(ignored_checks=[dict(key=0)]),
                   dict(unconnected_items=[None]), dict(violations=[{}]),
                   dict(violations=[dict(type="clearance", severity="unknown")])]
        for case in [*invalid, *({k: None} for k in drc())]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                host.drc_summary(dict(drc(), **case))
        for field in drc():
            report = drc()
            del report[field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                host.drc_summary(report)
        for ignored in ("unconnected_items", "shorting_items", "shorting_items_net",
                        "shorting_nets", "short_circuit"):
            report = dict(drc(), ignored_checks=[dict(key=ignored)])
            with self.subTest(ignored=ignored), self.assertRaises(ValueError):
                host.drc_summary(report)

    def test_native_cannot_reassign_an_editable_route_after_clean_drc(self):
        def migrate(folder, report):
            if folder.name != "trial-01":
                return
            path = folder / host.BOARD
            head, segment = path.read_text().split("(segment", 1)
            self.assertIn('(net "V")',segment)
            path.write_text(head + "(segment" + segment.replace('(net "V")','(net "OTHER")',1))

        result = self.execute(migrate, "joint")
        self.assertTrue(result["rows"]["input"]["native"]["routes_verified"])
        self.assertIsNone(result["selected"])
        trial = host.brief(result)["trials"]["trial-01"]
        self.assertEqual(trial["status"],"failed")
        self.assertEqual(trial["route_changes"]["tracks"]["changed_net_example"],
                         dict(requested="V",saved="OTHER"))

    def test_native_cannot_change_rules_protected_copper_or_assembly(self):
        for i, (suffix, old, new) in enumerate([
            (".kicad_pro", "{}", "{ }"), (".kicad_dru", "(version 1)", "(version 1)\n"),
            (".kicad_pcb", "(width 0.3)", "(width 0.35)"),
            (".kicad_pcb", "(at 11 0)", "(at 11.1 0)"),
            (".kicad_pcb", "(size 1 1)", "(size 1 1.1)"),
        ]):
            def change(folder, report):
                if folder.name == "trial-01":
                    path = (folder / host.BOARD).with_suffix(suffix)
                    data = path.read_bytes()
                    self.assertIn(old.encode(), data)
                    path.write_bytes(data.replace(old.encode(), new.encode(), 1))

            with self.subTest(change=old):
                result = self.execute(change, "joint", out=self.out / str(i))
                self.assertEqual(result["rows"]["trial-01"]["status"], "failed")
                self.assertIsNone(result["selected"])
                self.assertNotIn("trial-01", result["boards"])
                if old=="(width 0.3)":
                    change=host.brief(result)["trials"]["trial-01"]["protected_changes"]
                    self.assertEqual(change["layers"][0]["net"],"G")
                    self.assertIn("solid",change["layers"][0]["changes"])

    def test_changed_prior_copy_blocks_replay(self):
        def effect(folder, report):
            if folder.name == "trial-01":
                prior = folder.parent / "input" / "board.kicad_pro"
                prior.write_bytes(prior.read_bytes() + b"\n")

        with patch.object(host.portfolio, "load") as replay, self.assertRaises(ValueError):
            self.execute(effect, "joint")
        replay.assert_not_called()
        self.assertFalse((self.out / "comparison.json").exists())

    def test_changes_while_replaying_invalidate_the_result(self):
        original = host.portfolio.load
        for name in ("board.kicad_pro", "board.kicad_dru", "board.kicad_pcb", "source.kicad_dru"):
            out = self.out / name

            def change_after_read(path):
                data = original(path)
                copy = (self.folder if name.startswith("source") else out / "trial-01") / name
                copy.write_bytes(copy.read_bytes() + b"\n")
                return data

            with self.subTest(name=name), patch.object(host.portfolio, "load", change_after_read):
                with self.assertRaises(ValueError):
                    self.execute(lambda *_: None, "joint", out=out)
                self.assertFalse((out / "comparison.json").exists())
                self.assertFalse((out / "result.json").exists())

    def test_rebound_report_cannot_relax_the_explicit_policy(self):
        report = deepcopy(self.report)
        policy = report["assist"]["policy"]
        policy["preserve_nets"] = []
        report["guide"]["policy"]["preserve_nets"] = []
        report["checks"].pop("preserve_nets")
        for proposal in report["assist"]["variants"]:
            proposal["id"] = host.assist._identity(report, policy, proposal)
        with self.assertRaisesRegex(ValueError, "policy|role"):
            host.run(self.board, report, LOADS, CHECKS, self.out)
        self.assertFalse(self.out.exists())

    def test_warning_moves_even_with_unchanged_count(self):
        def warning(x):
            source = dict(drc(),coordinate_units="mm")
            source["violations"][0]["items"] = [
                dict(pos=dict(x=x,y=1),description="private text"),
                dict(pos=dict(x=10.,y=1))]
            return dict(native=host.drc_summary(source),status="checked",kind="input")
        view = host.brief(dict(rows=dict(input=warning(2.),moved=warning(4.),same=warning(2.)),
                              pending=[],selected="input"),short=True)
        self.assertNotIn("private text",json.dumps(view))
        self.assertNotIn("new_warning_locations",view["trials"]["same"])
        self.assertNotIn("warning_delta_by_type",view["trials"]["moved"])
        new = view["trials"]["moved"]["new_warning_locations"]["silk_overlap"]
        self.assertEqual(new,dict(count=1,example_mm=[[4.,1],[10.,1]]))

    def test_report_cannot_authorize_additional_switch_branch_edits(self):
        for key in ("branch_widths_sha256","branch_paths_sha256","branch_vias_sha256"):
            with self.subTest(key=key):
                report = deepcopy(self.report)
                policy = report["assist"]["policy"]
                policy[key] = "0"*64
                for proposal in report["assist"]["variants"]:
                    proposal["id"] = host.assist._identity(report, policy, proposal)
                with self.assertRaisesRegex(ValueError,"policy|role"):
                    host.run(self.board, report, LOADS, CHECKS, self.out)
                self.assertFalse(self.out.exists())

    def test_invalid_edit_does_not_replace_requested_trial(self):
        report = deepcopy(self.report)
        variants = report["assist"]["variants"]
        item = deepcopy(next(r for r in variants if r["kind"] == "joint"))
        item["edit"] = dict(width={"G": .6})
        item["id"] = host.assist._identity(report, report["assist"]["policy"], item)
        variants.insert(0, item)
        result = host.run(self.board, report, LOADS, CHECKS, self.out,
                          ids=[item["id"], self.ids["joint"]])
        self.assertEqual(result["rows"]["trial-01"]["id"], item["id"])
        self.assertEqual(result["rows"]["trial-01"]["status"], "failed")
        self.assertEqual(set(result["boards"]), {"input", "trial-02"})
        self.assertFalse((self.out / "trial-01" / host.BOARD).exists())

    def test_stale_board_rules_loads_or_proposal_stop_before_staging(self):
        for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
            file = self.board.with_suffix(suffix)
            original = file.read_bytes()
            file.write_bytes(original + b"\n")
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                host.run(self.board, self.report, LOADS, CHECKS, self.out)
            file.write_bytes(original)
        stale = deepcopy(self.report)
        stale["assist"]["variants"][0]["edit"] = {}
        coarse = deepcopy(self.report)
        del coarse["results"]["V"]["refinement"]
        for report, loads, checks in ((self.report, {}, CHECKS), (self.report, LOADS, {}),
                                       (stale, LOADS, CHECKS), (coarse, LOADS, CHECKS)):
            with self.assertRaises(ValueError):
                host.run(self.board, report, loads, checks, self.out)
        for kwargs in (dict(ids=["unknown"]), dict(ids=[self.ids["joint"]] * 2),
                       dict(count=0), dict(timeout=float("inf")), dict(exe=Path("kicad-cli"))):
            with self.subTest(args=kwargs), self.assertRaises(ValueError):
                host.run(self.board, self.report, LOADS, CHECKS, self.out, **kwargs)
        self.assertFalse(self.out.exists())

    def test_second_default_respects_compact_fallback_and_explicit_ids(self):
        rows = [dict(id=k, kind=k) for k in ("first", "second", "safer")]
        rows[0].update(compact_additions=["SW"])
        rows[1].update(compact_additions=["SW"])
        card = dict(trial=dict(rows[0], without_compact_additions=rows[2]))
        with patch.object(host, "next_step", return_value=card), \
             patch.object(host.assist, "options", return_value=dict(trials=rows)):
            def selected(ids=(), count=2):
                return [r["id"] for r in host.select(self.report, ids, count)]
            self.assertEqual(selected(), ["first", "safer"])
            self.assertEqual(selected(count=1), ["first"])
            self.assertCountEqual(selected(count=3), ["first", "second", "safer"])
            rows.append(dict(id="middle",kind="switch-follow"))
            card["trial"]["limited_compact_additions"]=rows[-1]
            self.assertEqual(selected(), ["first","safer"])
            self.assertEqual(selected(count=3), ["first","safer","middle"])
            self.assertEqual(selected(count=4), ["first","safer","middle","second"])
            rows.extend([dict(id="held",kind="switch-held"),dict(id="bridge",kind="switch-bridge")])
            self.assertEqual(selected(count=4), ["first","safer","middle","held"])
            self.assertEqual(selected(count=5), ["first","safer","middle","held","bridge"])
            self.assertEqual(selected(count=6), ["first","safer","middle","held","bridge","second"])
            self.assertEqual(selected(["second", "first"]), ["second", "first"])
            rows[0]["kind"] = "projected"
            rows[2]["corridors_from_edit"] = {"nets":["V"],"pours":1}
            self.assertEqual(selected(), ["first","second"])
            self.assertEqual(selected(count=3), ["first","second","safer"])


if __name__ == "__main__":
    unittest.main()
