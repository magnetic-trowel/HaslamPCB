# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A stage's pass and a routed seed hold only for the inputs they came from (pipeline.py, design_inputs.py). After a
design edit, three seeds of the previous circuit passed `layout`, and its first went on to fab (audit 2026-12-24)."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import board_matches as BM  # noqa: E402
import circuit_warnings as CW  # noqa: E402
import design_inputs as DI  # noqa: E402


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ARGS = dict(collect=False, seed=None, time=0, fresh=False, return_gate=False)


class Bench:
    """A design folder, its build output and a pipeline whose child programs are replaced by file writers."""

    def __init__(self, tmp, monkeypatch):
        self.pl = _load("pipeline")
        monkeypatch.setattr(self.pl, "REPO", tmp)
        monkeypatch.setattr(self.pl, "sh", self.sh)
        monkeypatch.setattr(self.pl, "extent", lambda b: None)
        monkeypatch.setattr(self.pl, "_return_path", lambda c, run, refresh=False: None)
        self.dd = tmp / "designs" / "x"
        (self.dd / "out").mkdir(parents=True)
        self.calls = []
        self.during = None
        (self.dd / "parts.py").write_text("")
        self.design(r="150")

    def design(self, r="150", en="+5V", lcsc="C1", i_max=0.1, outline=(50, 40), note="", intent=1):
        """What `haslamsynth build` writes for this circuit."""
        o = self.dd / "out"
        (self.dd / "design.py").write_text(f"r={r} en={en} lcsc={lcsc} i={i_max} {outline} {intent} # {note}")
        (o / "netlist.json").write_text(json.dumps(dict(nets=[dict(name=en, i_max=i_max)], parts=[
            dict(ref="R1", value=r, footprint="R:R_0603", pins={"1": dict(net=en), "2": dict(net="GND")}),
            dict(ref="U1", value="LDO", mpn=lcsc, footprint="S:SOT", pins={"1": dict(net=en), "2": dict(net=None)})])))
        (o / "board.json").write_text(json.dumps(dict(outline=outline, layers=2, note=note)))
        for ext, text in ((".kicad_pro", "{}"), (".kicad_dru", "(version 1)"), (".kicad_sch", f"{r}{en}{lcsc}"),
                          (".haslam_intent.json", json.dumps(dict(x=intent)))):
            (o / f"x{ext}").write_text(text)
        (o / "report.md").write_text("")
        (o / "findings.json").write_text(json.dumps(dict(status={}, findings=self.findings)))

    findings = []

    def sh(self, cmd, log=None, env=None, cwd=None):
        cmd = [str(c) for c in cmd]
        what = next((Path(c).name for c in cmd if c.endswith((".py", ".sh"))), cmd[-1])
        self.calls.append(what)
        nl = (self.dd / "out" / "netlist.json").read_text()
        if what == "sch_to_board.py":
            (self.dd / "out" / "x.kicad_pcb").write_text(nl)
        if what == "layout.sh":
            run = Path(cmd[3])
            if env.get("EVAL_ONLY") != "1":
                (run / "eval").mkdir(parents=True)
                (run / "x.kicad_pcb").write_text((self.dd / "out" / "x.kicad_pcb").read_text())
                (run / "x.haslam_intent.json").write_text((self.dd / "out" / "x.haslam_intent.json").read_text())
            import hashlib
            board_hash = hashlib.sha256((run / "x.kicad_pcb").read_bytes()).hexdigest()
            (run / "eval" / "modules.json").write_text(json.dumps(dict(
                schema="haslam.modules/1", complete=True, implementation="M19m+M19n",
                cells=[], output_sha256=board_hash)))
            (run / "eval" / "drc.json").write_text(json.dumps(dict(
                violations=[], unconnected_items=[], track_check="all-track-errors/1")))
            (run / "eval" / "edge.json").write_text(json.dumps(dict(fail=[], unknown=[])))
            (run / "RESULT").write_text("OK")
            (run / "eval" / "width.json").write_text(json.dumps(dict(fail=[], of=nl)))
        if self.during:
            self.during()
        return 0, "ok"

    def run(self, stage, **kw):
        c = self.pl.Ctx(self.dd)
        c.began = c.upstream(stage)
        return self.pl.RUN[stage](c, argparse.Namespace(**dict(ARGS, **kw)))

    def route(self, n=3):
        for s in ("build", "board", "preflight"):
            assert self.run(s) == 0
        c = self.pl.Ctx(self.dd)                 # the size stage's verdict, at board.json's own outline
        assert c.record("size", True, "", best=[50, 40]) == 0
        for s in ("board", "preflight"):
            assert self.run(s) == 0
        return [self.run("layout") for _ in range(n)]

    def ok(self, *stages):
        c = self.pl.Ctx(self.dd)
        return [c.gate_ok(s) for s in stages]

    @property
    def status(self):
        return self.pl.Ctx(self.dd).status


@pytest.fixture
def b(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def test_seeds_of_an_edited_circuit_do_not_count(b):
    assert b.route() == [1, 1, 0]
    assert b.ok("build", "board", "preflight", "size", "layout") == [True] * 5
    b.design(r="330", en="+3V3")
    assert b.ok("build", "board", "preflight", "size", "layout") == [False] * 5
    for s in ("build", "board", "preflight"):
        b.run(s)
    b.pl.Ctx(b.dd).record("size", True, "", best=[50, 40])
    b.run("board"), b.run("preflight")
    assert b.run("layout", collect=True) == 1                       # was: PASS 3/3 seeds, best s1
    lay = b.status["layout"]
    assert lay["detail"].startswith("0/3 seeds") and "s1, s2, s3" in lay["detail"] and lay["best"] is None
    assert [b.run("layout") for _ in range(3)] == [1, 1, 0]         # new seeds take new numbers
    assert Path(b.status["layout"]["best"]).name == "s4"
    b.design()                                                       # the first circuit again: its seeds are its own
    b.run("build"), b.run("board"), b.run("preflight")
    b.pl.Ctx(b.dd).record("size", True, "", best=[50, 40])
    assert b.run("layout", collect=True) == 0 and Path(b.status["layout"]["best"]).name == "s1"


def test_edits_that_change_no_copper_keep_the_seeds(b):
    b.route()
    n = b.calls.count("layout.sh")
    b.design(note="a comment and a note in board.json")              # nothing the build writes for the router changed
    assert b.ok("build", "layout") == [False, False]                 # not known before the build has run again
    b.run("build")
    assert b.ok("build", "layout") == [True, True]
    b.design(lcsc="C2", intent=2)                                    # ordering edit only
    assert b.ok("layout") == [False]
    for s in ("build", "board", "preflight"):
        b.run(s)
    assert b.run("layout", collect=True) == 0
    assert b.calls.count("layout.sh") == n + 3
    assert json.loads((b.dd / "out/netlist.json").read_text()) == json.loads(json.loads(
        (Path(b.status["layout"]["best"]) / "eval/width.json").read_text())["of"])


def test_run_reports_partial_seed_count_without_claiming_failure_or_passing_gate(b, capsys):
    b.route(0)
    capsys.readouterr()
    assert b.run("layout", seed=1, batch_layout=True) == 1
    assert b.ok("layout") == [False]
    out = capsys.readouterr().out
    assert "1/3 seeds evaluated" in out and "layout: FAIL" not in out
    assert b.run("layout", seed=2, batch_layout=True) == 1
    assert b.run("layout", seed=3, batch_layout=True) == 0
    assert "layout: PASS" in capsys.readouterr().out


def test_new_routing_currents_require_new_seeds(b):
    b.route()
    seed = Path(b.status["layout"]["best"])
    b.design(i_max=0.5)
    assert "route.loads" in b.pl.seed_changes(b.pl.Ctx(b.dd), seed)
    b.design()
    (b.dd / "width_injections.json").write_text('{"rail":{"J1.1":1,"U1.1":-1}}')
    assert "route.loads" in b.pl.seed_changes(b.pl.Ctx(b.dd), seed)


def test_inputs_changed_while_a_seed_routes(b):
    b.route(2)
    b.during = lambda: b.design(r="330")
    b.run("layout")
    assert "0/3 seeds" in b.status["layout"]["detail"]
    assert not (b.pl.Ctx(b.dd).work / "layout" / "s3" / DI.SEED_FILE).exists()


def test_a_stage_whose_inputs_moved_while_it_ran_does_not_pass(b):
    b.during = lambda: b.design(r="330")
    b.run("build"), b.run("build")
    assert b.run("board") == 0
    b.design(r="150")
    assert b.run("board") == 1 and "changed while the stage ran" in b.status["board"]["detail"]


def test_layout_groups_keep_geometry_fill_and_multiplicity(b, tmp_path):
    arc = '(arc (start 1 0) (mid 0 1) (end -1 0) (uuid "abc"))'
    zone = '(zone (net "GND") (filled_polygon (pts (xy 0 0) (xy 1 0) (xy 0 1))))'
    rows = {}
    for name, contents in [
        ("a", arc + zone), ("b", zone + arc.replace("abc", "def")),
        ("c", zone + arc.replace("mid 0 1", "mid 0 -1")),
        ("d", zone.replace("xy 0 1", "xy 0 2") + arc), ("e", zone + arc + arc),
    ]:
        board = tmp_path / name
        board.write_text(f"(kicad_pcb {contents})")
        rows[name] = dict(board=str(board))
    assert b.pl.layout_groups(rows) == dict(groups=[["a", "b"], ["c"], ["d"], ["e"]], unclassified=[])


def test_cross_seed_interval_comparison_keeps_unsupported_and_ambiguous_choices(b):
    def layout(lo,hi,context="same",**kw):
        return dict(specialist=dict(comparison_context=context, objective_bounds={"loss.copper":[lo,hi]},
                                    refinement_confirmed=True, unstable=False, **kw))
    rows = dict(a=layout(1,2), b=layout(1.5,3), c=layout(4,5), d=layout(0,.5,"other"),
                e=layout(0,.1,holdout_escapes=["loss.copper"]), f=dict(specialist=dict(group="legacy")),
                g=layout(0,1), h=layout(0,.1))
    rows["g"]["specialist"]["refinement_confirmed"] = False
    rows["h"]["specialist"]["objective_bounds"]["pickup.peak"] = [0.,0.]
    result = b.pl.specialist_comparison(rows)
    assert result["groups"] == [
        dict(frontier=["a","b"], dominated_by={"c":["a","b"]}, unresolved=[["a","b"]]),
        dict(frontier=["d"], dominated_by={}, unresolved=[]),
        dict(frontier=["h"], dominated_by={}, unresolved=[])]
    assert set(result["unranked"]) == {"e","f","g"}
    rows["a"] = layout(2,1)
    with pytest.raises(ValueError,match="invalid objective bounds"):
        b.pl.specialist_comparison(rows)


def test_layout_mesh_ranges_preserve_missing_data_and_zero(b):
    proof = dict(cycle_meshes={"a": dict(axes=dict(loss=0., noise=None)),
                               "b": dict(axes=dict(loss=.4, noise=float("nan")))})
    assert b.pl.mesh_ranges(proof) == dict(loss=dict(low=0., high=.4, samples=2))
    assert b.pl.mesh_ranges({}) == {}


def test_finished_layout_selection_revalidates_and_rejects_changed_evidence(b, monkeypatch, capsys):
    b.route()
    fresh = []

    def evaluate(c, run, refresh=False):
        if refresh:
            fresh.append(run.name)
        return dict(tiers=dict(hard=0, limit=0, cost=int(run.name[1:])), complete=True, terms=[]), None

    monkeypatch.setattr(b.pl, "_evaluate", evaluate)
    assert b.run("physics") == 0
    assert b.run("physics", select_layout="../s2") == 2
    original = b.status["physics"]["best"]
    monkeypatch.setattr(b.pl, "audit_layout", lambda c, board: dict(ok=False, width=dict(fail=["SW"])))
    assert b.pl.main([str(b.dd), "physics", "--select-layout", "s2"]) == 2
    assert b.status["physics"]["best"] == original and not fresh
    assert "SW" in capsys.readouterr().out
    monkeypatch.setattr(b.pl, "audit_layout", lambda c, board: dict(ok=Path(board).parent.name == "s2"))
    assert b.pl.main([str(b.dd), "physics", "--select-layout", "s2"]) == 0
    best = Path(b.status["physics"]["best"])
    assert f"Selected board {best / 'x.kicad_pcb'}" in capsys.readouterr().out
    assert b.pl.main([str(b.dd), "status"]) == 0
    assert f"Evidence {best / 'eval'}" in capsys.readouterr().out
    assert b.pl.main([str(b.dd), "layouts"]) == 0
    menu = json.loads(capsys.readouterr().out)
    assert menu["selected"] == "s2" and set(menu["layouts"]) == {"s1", "s2", "s3"}
    assert menu["layouts"]["s2"]["board"] == str(best / "x.kicad_pcb")
    assert "specialist" not in menu["layouts"]["s2"]
    checked = []
    def audit(c, board):
        name = Path(board).parent.name
        checked.append(name)
        return dict(ok=name != "s3", opens=int(name == "s3"))
    monkeypatch.setattr(b.pl, "audit_layout", audit)
    assert b.pl.main([str(b.dd), "layouts", "--audit"]) == 1
    audited = json.loads(capsys.readouterr().out)
    assert sorted(checked) == ["s1", "s2", "s3"]
    assert audited["selected"] == "s2" and audited["layouts"]["s3"]["audit"]["opens"] == 1
    monkeypatch.setattr(b.pl, "audit_layout", lambda c, board: dict(ok=True))
    assert b.pl.main([str(b.dd), "layouts", "--audit"]) == 0
    assert json.loads(capsys.readouterr().out)["selected"] == "s2"
    assert fresh == ["s2"]
    assert Path(b.status["physics"]["best"]).name == "s2"
    alternative = Path(b.status["physics"]["choices"]["s3"]["run"])
    (alternative / "x.kicad_dru").write_text("changed")
    assert b.pl.main([str(b.dd), "layouts"]) == 2
    assert not capsys.readouterr().out
    assert b.pl.main([str(b.dd), "physics", "--select-layout", "s3"]) == 2
    assert "Selected board" not in capsys.readouterr().out
    assert fresh == ["s2"]


def test_no_operating_model_is_not_a_routing_retry(b, monkeypatch):
    b.route()
    monkeypatch.setattr(b.pl, "_evaluate", lambda *a, **k: (
        dict(complete=False, capabilities=dict(missing=["no operating model"])), None))
    assert b.run("physics") == 1
    assert b.status["physics"]["design_issue"] == "no operating model"
    assert "load currents" in b.status["physics"]["detail"]


def test_later_stages_lapse_when_physics_picks_another_seed(b, monkeypatch):
    b.route()
    cost = {"s1": 1.0, "s2": 2.0, "s3": 3.0}

    def evaluate(c, run, refresh=False):
        (run / "eval/excite.json").write_text(json.dumps(dict(cost=cost[run.name])))
        assert json.loads((run / "x.haslam_intent.json").read_text()) == json.loads(
            (b.dd / "out/x.haslam_intent.json").read_text())
        return dict(tiers=dict(hard=0, limit=0, cost=cost[run.name]), complete=True, terms=[]), None
    monkeypatch.setattr(b.pl, "_evaluate", evaluate)
    def tombstones(run, slug):
        import hashlib
        digest = hashlib.sha256((Path(run) / f"{slug}.kicad_pcb").read_bytes()).hexdigest()
        return dict(warnings=[], land_balance=dict(board_sha256=digest, incomplete=[]))

    monkeypatch.setattr(b.pl, "tombstones", tombstones)
    assert b.run("physics") == 0 and b.run("warnings") == 0
    assert b.ok("physics", "warnings") == [True, True]
    cost["s3"] = 0.5
    assert b.run("physics") == 0 and Path(b.status["physics"]["best"]).name == "s3"
    assert b.ok("physics", "warnings") == [True, False]              # was: warnings stayed PASS for s1
    (b.dd / "drc_warnings.json").write_text("{}")
    assert b.run("warnings") == 0
    (b.dd / "drc_warnings.json").unlink()
    assert b.ok("warnings") == [False]
    assert b.run("layout") == 0                                      # a fourth passing seed: physics has not seen it
    assert b.ok("layout", "physics") == [True, False]
    b.design(intent=2)                                               # new limits: the seed is judged under them
    b.run("build"), b.run("board"), b.run("preflight")
    cost["s4"] = 4.0
    assert b.run("layout", collect=True) == 0 and b.run("physics") == 0


def test_a_status_without_recorded_inputs_is_stale(b):
    b.route()
    c = b.pl.Ctx(b.dd)
    del c.status["layout"]["rests"]
    c.save()
    assert b.ok("layout") == [False] and c.lapsed("layout") == ["its inputs (not recorded)"]


UNUSED = dict(check="lib.unused_pads", severity="warning", message="U1: pad 2 has no pin", objects=["U1"])


@pytest.fixture
def fabbed(b, monkeypatch):
    """A design whose every stage before fab passed, with child programs that write a zip."""
    def sh(cmd, log=None, env=None, cwd=None):
        what = " ".join(map(str, cmd))
        if "--update" in what:
            Path(cmd[-1]).write_text("board")
        if "fab_outputs.py" in what:
            fab = Path(cmd[-1])
            fab.mkdir()
            (fab / "x-gerbers.zip").write_text("zip"), (fab / "fab-report.json").write_text("{}")
        return 0, "ok"
    monkeypatch.setattr(b.pl, "sh", sh)
    seed = b.pl.Ctx(b.dd).work / "layout" / "s1"
    seed.mkdir(parents=True)

    def earlier():
        for s in b.pl.STAGES[:-1]:
            b.pl.Ctx(b.dd).record(s, True, "", **(dict(best=str(seed), physics_schema=b.pl.PHYSICS_SCHEMA)
                                                 if s == "physics" else {}))
    b.earlier = earlier
    earlier()
    b.zip = b.pl.Ctx(b.dd).work / "fab" / "x-gerbers.zip"
    return b


def test_an_edit_makes_every_later_stage_stale(fabbed, capsys):
    """fab hashed what the earlier stages had recorded, so it stayed PASS beside a stale build (review R1)."""
    b = fabbed
    assert b.run("fab") == 0 and b.ok(*b.pl.STAGES) == [True] * 9
    text = (b.dd / "design.py").read_text()
    (b.dd / "design.py").write_text("another circuit")                # nothing run since
    assert b.ok(*b.pl.STAGES) == [False] * 9
    capsys.readouterr()
    b.pl.main([str(b.dd), "status"])
    out = capsys.readouterr().out
    assert "STALE fab" in out and "PASS" not in out and "next: build" in out
    (b.dd / "design.py").write_text(text)
    assert b.ok("fab") == [True]
    (b.dd / "REVIEW.md").write_text("changed")                        # one in the middle
    assert b.ok("warnings", "review", "fab") == [True, False, False]


def give(b, reason, **kw):
    rows = json.loads((b.dd / CW.FILE).read_text()) if (b.dd / CW.FILE).exists() else []
    rows.append(dict(check=UNUSED["check"], message=UNUSED["message"], reason=reason,
                     circuit=CW.circuit_hash(b.dd / "out"), **kw))
    (b.dd / CW.FILE).write_text(json.dumps(rows))


def test_fab_refuses_circuit_warnings_without_a_reason(fabbed, capsys):
    b = fabbed
    assert b.run("fab") == 0 and b.zip.exists()
    b.findings = [UNUSED, dict(check="bom.no_mpn", severity="warning", message="J1: no MPN", objects=[])]
    b.design()
    assert b.run("build") == 0 and "fab will refuse: 1 circuit warnings" in b.status["build"]["detail"]
    assert b.run("fab") == 1 and not b.zip.exists()                  # the zip of before is gone too
    assert "lib.unused_pads" in b.status["fab"]["detail"] and "pad 2 has no pin" in capsys.readouterr().out
    give(b, "  ")
    assert b.run("fab") == 1                                         # an empty reason is none
    give(b, "pad 2 is not connected inside the package (datasheet p. 3)")
    b.earlier()
    assert b.run("fab") == 0 and b.zip.exists() and b.ok("fab") == [True]
    b.design(note="a comment")                                       # the same circuit: the reason holds
    assert b.run("fab") == 0
    b.design(en="+3V3")
    assert b.run("fab") == 1 and not b.zip.exists()                  # another circuit: it lapses
    assert "given for another circuit: pad 2 is not connected" in capsys.readouterr().out
    (b.dd / CW.FILE).unlink()
    assert b.ok("fab") == [False]


def test_a_reason_in_design_py_names_no_circuit(fabbed):
    b = fabbed
    b.findings = [dict(UNUSED, waived_by="designer: NC pad")]
    b.design()
    assert b.run("fab") == 1
    give(b, "NC pad")
    assert b.run("fab") == 0


def test_circuit_warnings_that_cannot_be_judged_refuse(b):
    o = b.dd / "out"
    assert CW.open_warnings(o, b.dd) == (None, [])
    (o / "findings.json").write_text(json.dumps(dict(status=dict(unacknowledged=2), findings=[UNUSED])))
    assert "counted 2 circuit warnings and 1" in CW.open_warnings(o, b.dd)[0]
    (b.dd / CW.FILE).write_text("{")
    assert "not a JSON list" in CW.open_warnings(o, b.dd)[0]
    (o / "findings.json").unlink()
    assert "no readable findings.json" in CW.open_warnings(o, b.dd)[0]


def test_haslamsynths_own_list_of_circuit_checks_is_used(b, monkeypatch):
    import re

    from haslamsynth import checks
    b.findings = [dict(check="circuit.led_current", severity="warning", message="22 uA", objects=[])]
    b.design()
    monkeypatch.setattr(checks, "CONSEQUENCE", re.compile(r"circuit\."), raising=False)
    assert [r["check"] for r in CW.open_warnings(b.dd / "out", b.dd)[1]] == ["circuit.led_current"]


def test_board_matches_names_each_difference():
    nl = dict(parts=[dict(ref="R1", value="330", footprint="R:0603", dnp=False, pins={"1": dict(net="+3V3"), "2": dict(net=None)}),
                     dict(ref="C1", value="1u", footprint="C:0603", dnp=False, pins={"1": dict(net="GND")})])
    good = dict(R1=dict(footprint="R:0603", value="330", dnp=False, pins={"1": {"+3V3"}, "2": {""}}),
                C1=dict(footprint="C:0603", value="1u", dnp=False, pins={"1": {"GND"}, "MP": {""}}))
    assert BM.differences(good, nl) == []
    bad = dict(R1=dict(good["R1"], value="150", pins={"1": {"+5V"}, "2": {""}}), R9=good["R1"])
    assert BM.differences(bad, nl) == [
        "R9 is on the board but not in the design", "C1 is in the design but not on the board",
        "R1: value '150' on the board, '330' in the design", "R1.1: net +5V on the board, +3V3 in the design"]


def test_board_matches_compares_what_is_ordered():
    """A code removed from the schematic because it was wrong stayed on the board and in the BOM (review R1)."""
    def part(dnp=False, no_bom=False, **f):
        return dict(fields=f, dnp=dnp, no_bom=no_bom)
    b = dict(U1=part(LCSC="C25804", MPN="X"), R1=part(LCSC="C1"), R2=part())
    assert BM.order_differences(b, b) == []
    assert BM.order_differences(b, dict(U1=part(MPN="X"), R1=part(LCSC="C2", Assembly="by hand"), R2=part(dnp=True, no_bom=True))) == [
        "R1: Assembly None on the board, 'by hand' in the schematic", "R1: LCSC 'C1' on the board, 'C2' in the schematic",
        "R2: DNP is False on the board, True in the schematic", "R2: not in BOM is False on the board, True in the schematic",
        "U1: LCSC 'C25804' on the board, None in the schematic"]


@pytest.mark.kicad
def test_a_code_removed_from_the_schematic_leaves_the_board(tmp_path):
    """The real schematic, board, update and comparison: a code that was cleared and one that was added."""
    import subprocess

    from haslamsynth.build import build
    kpy = _load("pipeline").kpy()
    if subprocess.run([*kpy, "-c", "import pcbnew"], capture_output=True).returncode:
        pytest.skip("no pcbnew")

    def run(script, *args):
        r = subprocess.run([*kpy, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    text = (SCRIPTS.parent / "examples/usb-led/design.py").read_text()
    design, out = tmp_path / "design.py", tmp_path / "out"

    def write(r_led, r_gate):
        t = text
        for old, new in (('R("150", "0603")', r_led), ('R("10k", "0603")', r_gate)):
            assert t.count(old) == 1
            t = t.replace(old, new)
        design.write_text(t)
        build(design, out, use_kicad=False)
    write('R("150", "0603")', 'R("10k", "0603", fields={"LCSC": "C25804"})')
    (tmp_path / "board.json").write_text(json.dumps(dict(outline=[40, 30])))          # the example declares no board
    rc, said = run("sch_to_board.py", out, tmp_path / "board.json")
    assert rc == 0, said
    board, new = tmp_path / "seed.kicad_pcb", tmp_path / "new.kicad_pcb"
    next(out.glob("*.kicad_pcb")).rename(board)
    assert run("board_matches.py", board, out / "netlist.json")[0] == 0
    write('R("150", "0603", fields={"LCSC": "C22808"})', 'R("10k", "0603")')
    rc, said = run("board_matches.py", board, out / "netlist.json")
    assert rc == 1 and "LCSC 'C25804' on the board, None" in said and "LCSC None on the board, 'C22808'" in said
    assert run("sch_to_board.py", "--update", out, board, new)[0] == 0
    assert run("board_matches.py", new, out / "netlist.json")[0] == 0
    assert "C25804" not in new.read_text() and "C22808" in new.read_text()


def test_size_search_of_another_circuit_starts_again(tmp_path, monkeypatch, capsys):
    ss = _load("size_search")
    out, wd = tmp_path / "out", tmp_path / "size"
    out.mkdir()
    (out / "x.kicad_pro").write_text("{}")
    (out / "report.md").write_text("courtyards 100 mm2 on 400 mm2")
    (out / "board.json").write_text(json.dumps(dict(outline=[20, 20])))

    def circuit(net, value="1k"):
        (out / "netlist.json").write_text(json.dumps(dict(parts=[dict(ref="R1", value=value, footprint="R:0603",
                                                                    pins={"1": dict(net=net)})])))
    monkeypatch.setattr(ss, "attempt", lambda do, bj, w, ol, seed, t, env: dict(
        outline=list(ol), seed=seed, ok=True, stage="gates", detail={}, **{"class": "pass"}))
    circuit("A")
    args = [str(out), str(out / "board.json"), str(wd), "--max-attempts", "1"]
    ss.main(args), ss.main(args)
    assert len(json.loads((wd / "state.json").read_text())["attempts"]) == 2
    circuit("A", value="2k")                                          # a value changes nothing that needs room
    ss.main(args)
    n = len(json.loads((wd / "state.json").read_text())["attempts"])
    assert n > 2
    circuit("B")
    ss.main(args)
    assert len(json.loads((wd / "state.json").read_text())["attempts"]) == 1
    assert "circuit changed since this search" in capsys.readouterr().out and len(list(wd.glob("state-*.json"))) == 1
