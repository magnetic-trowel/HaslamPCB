# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What haslam.joint reports to the commanding LLM: the "blocked" diagnosis, checks that did not
run, the --set keys, escalated window sizes, the kept board's last mile and partial runs.
Stand-in stages and stubs only (no KiCad, no router)."""
import copy
import json
import re
from pathlib import Path

from haslam.joint.feedback import PartGeom, Spot
from haslam.joint.loop import DEFAULTS, JointLoop, escalate
from haslam.joint.scorecard import Scorecard

from test_joint_loop import FakeStages, _run

PKG = [dict(ref="U1", balls=["A1"], summary="U1: 1 ball no routing can escape")]
DIAG = dict(blocked=[dict(net="N1", cause="rule", binding="clearance 0.2 mm")], congestion=[], summary=["N1: rule"],
            undiagnosed=0)


# ---- 1: the router's "blocked" diagnosis reaches the report
class Diagnosing(FakeStages):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.diagnosed = []

    def place(self, seed, time_s):
        lay = super().place(seed, time_s)
        lay.info = dict(route=dict(status="routed", blocked=dict(packages=PKG, summary=[PKG[0]["summary"]])))
        return lay

    def diagnose(self, lay, drc, it, time_s):
        self.diagnosed.append((lay.tag, it, time_s))
        return copy.deepcopy(DIAG)


def test_final_report_carries_the_blocked_diagnosis_and_escape_certificates():
    st = Diagnosing(broken=("R2",), bad=("R2",))
    rep = _run(st, max_attempts=1, finish=False)
    fin = rep["final"]
    assert fin["unconnected"] == 1 and st.diagnosed and st.diagnosed[0][0] == "placed"
    assert fin["blocked"]["blocked"] == DIAG["blocked"]
    assert fin["blocked"]["packages"] == PKG and fin["blocked"]["packages_iter"] == 0
    assert "final board" in fin["blocked_note"]


def test_final_report_uses_the_finishing_bridge_diagnosis_of_its_own_board():
    class Fin(Diagnosing):
        def route(self, lay, it, seed, time_s, finish=False):
            new = super().route(lay, it, seed, time_s, finish=finish)
            if finish:
                new = copy.deepcopy(new)
                new.broken = {"R2"}          # still open, but no new errors: physics better
                new.info = dict(route=dict(finish=True, blocked=dict(DIAG, summary=["from the finish"])))
            return new

        def evaluate(self, lay, it):
            c, fb = super().evaluate(lay, it)
            if (lay.info.get("route") or {}).get("finish"):
                c.modules = {"m": 0.5}
            return c, fb
    st = Fin(broken=("R2",), bad=("R2",))
    rep = _run(st, max_attempts=1, finish_min_s=0.0, finish_release=False)
    fin = rep["final"]
    assert fin["iter"] == rep["iterations"][-1]["iter"] and rep["iterations"][-1]["accepted"]
    assert fin["blocked"]["summary"] == ["from the finish"] and not st.diagnosed
    assert fin["blocked"]["packages"] == PKG          # the certificate of iteration 0 rides along


def test_clean_final_board_needs_no_diagnosis():
    st = Diagnosing()
    rep = _run(st)
    assert rep["final"]["blocked"] is None and rep["final"]["blocked_note"] == "nothing open" and not st.diagnosed


def test_route_carries_blocked_and_iteration_0_skips_it_when_a_finish_follows(tmp_path, monkeypatch):
    import haslam.route.bridge as BR
    import haslam.route.critical_write as W
    from haslam.joint.stages import HaslamStages, Layout
    seen = []

    def fake_route(inp, out, seed=0, time_s=0, workdir=None, opts=None, log=None):
        seen.append(dict(opts))
        Path(out).write_text("routed")
        return dict(status="routed", blocked=dict(packages=PKG), repair=dict(final=dict(errors=0, unconnected=3)))
    monkeypatch.setattr(BR, "route", fake_route)
    monkeypatch.setattr(W, "edit", lambda src, dst, **k: Path(dst).write_text(Path(src).read_text()))
    monkeypatch.setattr(W, "routing", lambda p: [])
    st = HaslamStages(tmp_path / "in.kicad_pcb", tmp_path / "wd", opts=dict(first_blocked=False), log=lambda m: None)
    b = tmp_path / "placed.kicad_pcb"
    b.write_text("placed")
    new = st.route(Layout(board=str(b)), 0, seed=1, time_s=100.0)
    assert seen[-1]["blocked"] is False
    assert new.info["route"]["blocked"] == dict(packages=PKG)
    st.opts = {}                                       # no finish follows: the bridge's default
    st.route(Layout(board=str(b)), 0, seed=1, time_s=100.0)
    assert "blocked" not in seen[-1]


def test_cli_turns_the_first_diagnosis_off_only_when_the_loop_finishes(tmp_path, monkeypatch):
    seen = _cli(tmp_path, monkeypatch, [])
    assert seen["sopts"]["first_blocked"] is False
    # the staged run finishes too (budget-alloc-a2): the diagnosis is the final board's
    seen = _cli(tmp_path, monkeypatch, ["--max-iters", "0"])
    assert seen["sopts"]["first_blocked"] is False and seen["lopts"]["finish"] is True
    seen = _cli(tmp_path, monkeypatch, ["--max-iters", "0", "--no-finish"])
    assert "first_blocked" not in seen["sopts"] and seen["lopts"]["finish"] is False


# ---- 3: --set keys
def _stub_menu(tmp_path, monkeypatch, seen):
    """The stage menu a default run builds (stage_modules=auto, STAGE_DEFAULTS), stubbed: an empty folder of modules."""
    from haslam.stage import menu as SM

    def build(board, workdir, **kw):
        seen.setdefault("menus", []).append(kw)
        d = tmp_path / "menu"
        d.mkdir(exist_ok=True)
        return d, dict(modules=[])
    monkeypatch.setattr(SM, "build", build)
    monkeypatch.setattr(SM, "need_s", lambda board, size=None: 1.0)


def _cli(tmp_path, monkeypatch, extra, run=None):
    import haslam.joint.cli as cli
    import haslam.joint.loop as L
    import haslam.joint.stages as S
    from haslam import settings
    monkeypatch.delenv(settings.ENV, raising=False)
    seen = {}

    # the stages and the loop resolve their options as the real ones do: what the caller passed, the run's on top
    class Stub:
        def __init__(self, inp, wd, opts=None, log=None):
            seen["sopts"] = settings.merge("stages", {}, opts)

    class Loop:
        def __init__(self, stages, opts=None, log=None):
            seen["lopts"] = settings.merge("loop", {}, opts)

        def run(self, out, **kw):
            return run(self, out) if run else {}

    monkeypatch.setattr(S, "HaslamStages", Stub)
    monkeypatch.setattr(L, "JointLoop", Loop)
    _stub_menu(tmp_path, monkeypatch, seen)
    report = tmp_path / "rep.json"
    seen["rc"] = cli.main(["run", str(tmp_path / "in.kicad_pcb"), str(tmp_path / "out.kicad_pcb"), "--time", "10",
                           "--report", str(report), *extra])
    seen["rep"] = json.loads(report.read_text())
    return seen


def test_cli_set_rejects_keys_nothing_reads(tmp_path, monkeypatch):
    seen = _cli(tmp_path, monkeypatch, ["--set", "marign=3"])
    assert seen["rc"] == 2 and seen["rep"]["status"] == "error" and "marign" in seen["rep"]["error"]
    assert "sopts" not in seen                          # nothing ran
    seen = _cli(tmp_path, monkeypatch, ["--set", "margin=3"])     # three modules have a different 'margin'
    assert seen["rc"] == 2 and "loop.margin" in seen["rep"]["error"] and "sopts" not in seen
    seen = _cli(tmp_path, monkeypatch, ["--set", "loop.margin=3", "--set", "replace_margin=0.5", "--set", "escape_band=0",
                                        "--set", "bridge.neckdown=true"])
    from haslam import settings
    assert seen["lopts"]["margin"] == 3                 # the loop's window margin
    assert seen["sopts"]["replace_margin"] == 0.5       # a stage key
    assert settings.overrides("")["escape_band"] == 0 and settings.overrides("bridge")["neckdown"] is True


def test_stage_keys_list_every_option_the_stages_read():
    from haslam.joint import stages
    src = Path(stages.__file__).read_text()
    read = {a or b for a, b in re.findall(r'(?<![\w.])o\.get\("(\w+)"|self\.opts(?:\.get\(|\[)"(\w+)"', src)}
    assert read and read <= stages.STAGE_KEYS, sorted(read - stages.STAGE_KEYS)
    assert "margin" not in stages.STAGE_KEYS            # margin is the loop's alone
    doc = stages.HaslamStages.__doc__
    assert "phys," not in doc and "route_share" not in doc


# ---- 4: checks that did not run read null
def test_scorecard_reports_unchecked_as_null():
    c = Scorecard(unconnected=10 ** 6, errors=10 ** 6, note="drc failed: timeout")
    c.checked.update(drc=False, physics=False)
    d = c.to_dict()
    assert d["unconnected"] is None and d["errors"] is None and d["physics"] is None and d["flagged"] is None
    assert d["legal"] is None and d["checked"] == dict(drc=False, physics=False, brief=True)
    assert d["note"] == "drc failed: timeout"
    assert 10 ** 6 not in json.loads(json.dumps(d)).values()
    ok = Scorecard(unconnected=2, modules={"a": 0.5}).to_dict()
    assert ok["unconnected"] == 2 and ok["physics"] == 0.5 and ok["checked"]["physics"] and ok["note"] is None


def test_evaluate_marks_failed_drc_and_recheck_as_not_checked(tmp_path, monkeypatch):
    import haslam.route.critical_recheck as CR
    import haslam.route.drc as D
    from haslam.joint.stages import HaslamStages, Layout

    def boom(*a, **k):
        raise RuntimeError("recheck exploded")

    def drc_fails(*a, **k):
        raise D.DrcError("kicad-cli timed out")
    monkeypatch.setattr(D, "stage_board", lambda src, proj, d: Path(src))
    monkeypatch.setattr(D, "run", drc_fails)
    monkeypatch.setattr(CR, "recheck", boom)
    st = HaslamStages(tmp_path / "in.kicad_pcb", tmp_path / "wd", log=lambda m: None)
    st.brief = dict(structures=[dict(id="m")], nets={}, parts={})
    lay = Layout(board=str(tmp_path / "b.kicad_pcb"), stage={"m": dict(u=0.5)}, status={"m": "routed"})
    card, _ = st.evaluate(lay, 1)
    d = card.to_dict()
    assert d["unconnected"] is None and d["errors"] is None and d["physics"] is None
    assert d["checked"] == dict(drc=False, physics=False, brief=True)
    assert "drc failed" in d["note"] and "recheck failed" in d["note"]
    assert card.unconnected == 10 ** 6                  # acceptance keeps its sentinel
    st.brief_error = "ValueError: no netlist"           # a brief that failed: physics off, said so
    monkeypatch.setattr(D, "run", lambda *a, **k: dict(violations=[], unconnected_items=[]))
    card, _ = st.evaluate(lay, 2)
    assert card.checked == dict(drc=True, physics=False, brief=False) and "brief failed" in card.note


def test_loop_rows_carry_checked_and_note():
    class NoPhys(FakeStages):
        def evaluate(self, lay, it):
            c, fb = super().evaluate(lay, it)
            c.modules, c.note = {}, "physics not checked: recheck failed (RuntimeError: x)"
            c.checked["physics"] = False
            return c, fb
    rep = _run(NoPhys())
    for r in rep["iterations"]:
        if "unconnected" in r:
            assert r["physics"] is None and r["flagged"] is None and "recheck failed" in r["note"]
            assert r["checked"]["physics"] is False
    assert rep["stop"] == "clean, physics not checked" and rep["final"]["physics"] is None


# ---- 5: escalated windows keep the part-share cap
def test_escalated_windows_respect_the_part_share_cap():
    parts = {f"u{k}": PartGeom(uuid=f"u{k}", ref=f"R{k}", bbox=(2.0 * k - 0.5, -0.5, 2.0 * k + 0.5, 0.5), pins=2)
             for k in range(15)}
    bounds = (-5, -5, 40, 5)
    spots = (Spot(kind="unrouted", x=14.0, y=0.0, points=((12.0, 0.0), (16.0, 0.0)), refs=("R6", "R8"), nets=("N",),
                  weight=3.0),)
    o = dict(DEFAULTS, max_parts=5)                     # the loop's cap on 15 movable parts: round(0.35 x 15) = 5
    from haslam.joint.feedback import plan_windows
    win = plan_windows(spots, parts, bounds, margin=o["margin"], max_parts=5, merge_factor=1.0)[0]
    sizes = [len(escalate(win, a, parts, bounds, o).parts) for a in range(3)]
    assert max(sizes) <= 5, sizes                       # before: 5 / 7 / 9 (60 % of the board)
    # with room under the share cap, two more parts per escalation
    big = {f"u{k}": PartGeom(uuid=f"u{k}", ref=f"R{k}", bbox=(2.0 * k - 0.5, -0.5, 2.0 * k + 0.5, 0.5), pins=2)
           for k in range(60)}
    o6 = dict(DEFAULTS)
    w6 = plan_windows(spots, big, (-5, -5, 130, 5), margin=30.0, max_parts=6, merge_factor=1.0)[0]
    o6["margin"] = 30.0
    assert [len(escalate(w6, a, big, (-5, -5, 130, 5), o6).parts) for a in range(4)] == [6, 8, 10, 10]


# ---- 7: the kept board always gets a last mile
class Closing(FakeStages):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.closed = []

    def close_open(self, lay, it, nets, time_s):
        self.closed.append((tuple(nets), time_s))
        new = copy.deepcopy(lay)
        new.broken = set()
        new.tag = "last mile"
        return new


def test_kept_board_gets_a_last_mile_when_no_finish_could_run():
    st = Closing(broken=("R2",))
    loop = JointLoop(st, opts=dict(min_iter_s=0.0, reserve=0.0, max_parts=2, margin=1.0, max_iters=0,
                                   finish_min_s=0.0, finish_share=0.0))
    rep = loop.run("out.kicad_pcb", time_s=30.0, seed=0)   # 30 s: no finishing try fits (<= 60 s left)
    assert st.closed and st.closed[0][0] == ("NR2",) and st.closed[0][1] >= DEFAULTS["last_mile_min_s"]
    last = rep["iterations"][-1]
    assert last["finish"] == "last mile" and last["accepted"] and rep["final"]["unconnected"] == 0
    assert st.final.tag == "last mile"


def test_no_extra_last_mile_after_a_finishing_try():
    st = Closing(broken=("R2",), bad=("R2",), finisher=True)
    rep = _run(st, max_attempts=1, finish_min_s=0.0)
    assert not st.closed and rep["iterations"][-1]["finish"] is True
    st2 = Closing(broken=("R2",))                        # no finish planned (staged baseline): untouched
    _run(st2, max_iters=0, finish=False)
    assert not st2.closed


# ---- 8: an exception after OUTPUT was written is a partial result
def test_cli_reports_partial_with_rows_when_a_stage_raises_after_output(tmp_path, monkeypatch):
    def raises_after_save(loop, out):
        loop.rep = dict(iterations=[dict(iter=0, unconnected=3)], seed=0)
        Path(out).write_text("board")
        raise RuntimeError("geometry exploded")
    seen = _cli(tmp_path, monkeypatch, [], run=raises_after_save)
    rep = seen["rep"]
    assert seen["rc"] == 0 and rep["status"] == "partial" and rep["output_exists"] is True
    assert rep["iterations"] == [dict(iter=0, unconnected=3)] and "geometry exploded" in rep["error"]

    def raises_before(loop, out):
        raise RuntimeError("place exploded")
    (tmp_path / "out.kicad_pcb").unlink()
    seen = _cli(tmp_path, monkeypatch, [], run=raises_before)
    assert seen["rc"] == 2 and seen["rep"]["status"] == "error" and seen["rep"]["output_exists"] is False


def test_close_open_bounds_the_last_mile_and_output_is_renamed_into_place(tmp_path, monkeypatch):
    import time as _t
    from types import SimpleNamespace

    import haslam.route.critical_write as W
    from haslam.joint.stages import HaslamStages, Layout
    st = HaslamStages(tmp_path / "in.kicad_pcb", tmp_path / "wd", log=lambda m: None)
    got = {}

    def lm(board, it, nets, crit, deadline=None):
        got.update(nets=nets, left=deadline - _t.monotonic())
        return dict(joined=1, failed=0, ripped=0, seconds=0.1)
    monkeypatch.setattr(st, "_last_mile", lm)
    b = tmp_path / "kept.kicad_pcb"
    b.write_text("kept")
    new = st.close_open(Layout(board=str(b)), 5, ["N1"], time_s=60.0)
    assert got["nets"] == ["N1"] and 55.0 < got["left"] <= 60.0
    assert new.info["route"]["finish"] == "last mile" and Path(new.board).read_text() == "kept"
    # OUTPUT is written beside and renamed: a kill mid-write leaves the previous incumbent
    (tmp_path / "in.kicad_pcb").write_text("input")
    monkeypatch.setattr(st, "_load", lambda p: SimpleNamespace(footprints=[]))
    seen = []
    monkeypatch.setattr(W, "transplant", lambda work, inp, dst: (seen.append(Path(dst)), Path(dst).write_text("out")))
    out = tmp_path / "out" / "board.kicad_pcb"
    st.finish(Layout(board=str(b)), out)
    assert seen[0] != out and out.read_text() == "out" and not seen[0].exists()


# ---- the writer's post-write hazards reach the joint report once per code
def test_pose_writes_pass_the_writers_hazards_up_once_per_code(tmp_path, monkeypatch):
    """kicad-io: the joint loop's pose writes (place.writer.write) and critical.write_joint
    (pcbnew_io.write_poses) dropped the writer's hazards. They are now collected over the run and
    reported once per code, naming the input and counting the writes."""
    from haslam.joint.stages import HaslamStages
    from haslam.place import writer
    from haslam.route import critical
    up = dict(code="kicad_format_upgraded", severity="warn", category="data", message="m",
              objects=["/tmp/x/it01/placed.kicad_pcb"], evidence=dict(stamp_in=20240108, stamp_out=20260206, op="write-poses"))
    monkeypatch.setattr(writer, "write", lambda s, d, p, mode="auto", log=None: dict(writer="pcbnew", hazards=[dict(up)]))
    monkeypatch.setattr("haslam.joint.stages._project", lambda *a, **k: None)
    inp = tmp_path / "in.kicad_pcb"
    inp.write_text("(kicad_pcb)")
    st = HaslamStages(inp, tmp_path / "wd", opts={})
    st._write_poses(inp, tmp_path / "a.kicad_pcb", {"u": (0, 0, 0, "F")})
    st._write_poses(inp, tmp_path / "b.kicad_pcb", {"u": (1, 0, 0, "F")})
    monkeypatch.setattr(critical.pcbnew_io, "write_poses", lambda s, d, p: dict(moved=1, hazards=[dict(up)]))
    monkeypatch.setattr(critical.W, "append_items", lambda *a, **k: None)
    critical.write_joint(inp, tmp_path / "c.kicad_pcb", {"u": (2, 0, 0, "F")}, [], hazards=st.writer_hz)
    hz = st.writer_hazards()
    assert len(hz) == 1 and hz[0]["code"] == "kicad_format_upgraded" and hz[0]["objects"] == ["in.kicad_pcb"]
    assert hz[0]["evidence"]["writes"] == 3 and "op" not in hz[0]["evidence"]


def test_cli_stage_modules_are_on_by_default_and_none_turns_them_off(tmp_path, monkeypatch):
    """The staged flow's default is the stage-module arm of stage-vs-elastic (STAGE_DEFAULTS): the run builds its stage
    menu with its own budget and holds stages from it; --set stage_modules=none is the plain staged flow."""
    from haslam.joint.stages import STAGE_DEFAULTS
    seen = _cli(tmp_path, monkeypatch, ["--max-iters", "0", "--no-modules"])
    assert len(seen["menus"]) == 1 and seen["menus"][0]["budget_s"] == 1.0
    so = seen["sopts"]
    assert so["stage_modules"] == str(tmp_path / "menu")        # the menu's folder replaces "auto"
    assert {k: so[k] for k in STAGE_DEFAULTS if k != "stage_modules"} == dict(
        stage_soft_price=1, stage_feed_copper=1, stage_soft_out=1, stage_pick_axes="W,displaced")
    seen = _cli(tmp_path, monkeypatch, ["--max-iters", "0", "--no-modules", "--set", "stage_modules=none"])
    assert "menus" not in seen and seen["sopts"]["stage_modules"] == "none"
    seen = _cli(tmp_path, monkeypatch, ["--set", "stage_pick_axes=W"])          # a key set wins over its default
    assert seen["sopts"]["stage_pick_axes"] == "W" and seen["sopts"]["stage_soft_out"] == 1 and seen["menus"]
    seen = _cli(tmp_path, monkeypatch, ["--start", str(tmp_path / "in.kicad_pcb")])   # nothing to place: no menu
    assert "menus" not in seen and seen["sopts"]["stage_modules"] == "none"


def test_stages_read_stage_modules_none_as_off(tmp_path, monkeypatch):
    from haslam import settings
    from haslam.joint.stages import HaslamStages, stage_modules_off
    monkeypatch.delenv(settings.ENV, raising=False)
    for v in ("none", "None", "off", "", "null", None, 0, False):
        assert stage_modules_off(v)
        assert HaslamStages(tmp_path / "in.kicad_pcb", tmp_path / "wd", opts=dict(stage_modules=v)).opts[
            "stage_modules"] is None
    for v in ("auto", "/some/dir", 1):
        assert not stage_modules_off(v)
    assert HaslamStages(tmp_path / "in.kicad_pcb", tmp_path / "wd").opts.get("stage_modules") is None   # not the CLI
