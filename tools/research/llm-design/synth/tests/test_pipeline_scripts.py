# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The design pipeline's scripts (synth/scripts) on synthetic inputs; no KiCad needed."""
import gzip
import importlib.util
import io
import json
import tarfile
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _result(neck, passes=20, timeout="00:08:00"):
    return json.dumps(dict(generated_at="2026-11-28T06:00:00Z", app_version="2.5.1", settings_snapshot=dict(
        autorouter=dict(start_necked=False, max_passes=passes), automatic_neckdown=neck, job_timeout=timeout,
        result_json="/x/y.json"))).encode()


def test_layout_settings_groups_runs_and_names_what_differs(tmp_path):
    ls = _load("layout_settings")
    d = tmp_path / "work" / "restarts" / "policy1" / "restarts"
    d.mkdir(parents=True)
    with tarfile.open(d / "fr-telemetry.tar", "w") as t:
        for name, raw in (("a0/1-1-board.result.json.gz", _result(True)),
                          ("a1/2-2-board.result.json.gz", _result(True, timeout="00:07:59")),
                          ("a4/3-3-board.result.json.gz", _result(False, passes=4)),
                          ("a4/3-3-board.log.gz", b"log")):
            data = gzip.compress(raw)
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    (tmp_path / "work" / "fr-raw").mkdir()
    (tmp_path / "work" / "fr-raw" / "9-9-board.result.json").write_bytes(_result(True))
    rep = ls.summary(tmp_path)
    assert rep["freerouting_runs"] == 4
    assert rep["differs"] == ["automatic_neckdown", "autorouter.max_passes"]     # job_timeout is a budget
    by = {json.dumps(sorted(g["where"].items())): g for g in rep["groups"]}
    assert len(rep["groups"]) == 2
    on = next(g for g in rep["groups"] if g["settings"]["automatic_neckdown"])
    assert on["runs"] == 3 and on["where"]["restarts/policy1/restarts"] == ["a0", "a1"]
    assert sorted(on["settings"]["job_timeout"]) == ["00:07:59", "00:08:00"]
    assert any("fr-raw" in w for w in on["where"])
    assert "result_json" not in json.dumps(by)
    txt = "\n".join(ls.lines(rep))
    assert "automatic_neckdown=false" in txt and "2 distinct settings" in txt


# ---------------------------------------------------------------------------------------------- pipeline warnings
def test_warning_table_counts_and_reasons():
    pl = _load("pipeline")
    v = lambda t, s="warning": dict(type=t, severity=s, items=[])
    drc = dict(violations=[v("silk_overlap")] * 3 + [v("track_dangling")] * 2 + [v("clearance", "error")])
    t = pl.warning_table(drc, {"silk_overlap": "assembly drawing only", "_note": "x", "track_dangling": " "})
    assert t == [dict(type="silk_overlap", count=3, reason="assembly drawing only"),
                 dict(type="track_dangling", count=2, reason="")]


def test_warning_table_counts_tombstones_as_a_type():
    pl = _load("pipeline")
    t = pl.warning_table(dict(violations=[]), {}, {"tombstone_risk": 2, "nothing": 0})
    assert t == [dict(type="tombstone_risk", count=2, reason="")]


def test_tombstone_judge():
    tc = _load("tombstone_check")
    att = lambda zone=None, tracks=0, w=0.0, spokes=0.0, name="GND": dict(
        zone=zone, zone_name=name, tracks=tracks, track_w_mm=w, spokes_w_mm=spokes)
    assert "solid pour (GND) on one pad, 1 track(s), 0.25 mm wide" in tc.judge(att("solid"), att(None, 1, 0.25), 0.8)
    assert "a thermal relief" in tc.judge(att("thermal", spokes=1.0), att("solid", name="PV"), 0.8)
    assert tc.judge(att("solid"), att("solid"), 0.8) is None                     # both poured: symmetric
    assert tc.judge(att("thermal", spokes=1.0), att(None, 1, 0.25), 0.8) is None  # thermal relief is the remedy
    assert "2 mm of track" in tc.judge(att(None, 1, 2.0), att(None, 1, 0.25), 0.8)
    assert tc.judge(att(None, 1, 0.6), att(None, 1, 0.15), 0.8) is None          # narrower than the pad
    assert tc.SIZE.search("R_0603_1608Metric").group(1) == "0603" and not tc.SIZE.search("SOT-23")


def test_preflight_probe_line():
    pf = _load("preflight")
    s = pf.probe_line(191, 3, 118.4, "1 connections the rules block, 2 congestion, 0 not diagnosed (3.1 s)")
    assert s == ("routed 188/191 connections in 118 s; blocked: 1 connections the rules block, 2 congestion, "
                 "0 not diagnosed (3.1 s)")
    assert pf.probe_line(None, None, 5, None).startswith("route ran 5 s (connection counts unavailable")


# ---------------------------------------------------------------------------------------------- connector facing
def test_face_from_footprint_gaps():
    bs = _load("board_spec")
    # KiCad's Phoenix MKDS horizontal terminal block and GCT USB4125 receptacle at rot 0 (pad-to-courtyard gaps, mm)
    tb = dict(north=4.455, south=3.845, west=1.785, east=1.795)
    usb = dict(north=0.545, south=2.295, west=0.545, east=0.545)
    assert bs.face_from_gaps(tb) == "north" and bs.face_from_gaps(usb) == "south"
    assert bs.face_from_gaps(dict(north=0.965, south=0.965, west=0.965, east=0.965)) is None    # pin header
    # obd-solar board.json: rot 90 puts the wire entry west and the USB mating face east
    assert bs.rot_for_face("north", "west") == 90 and bs.rot_for_face("south", "east") == 90
    assert bs.facing("north", 90) == "west" and bs.facing("south", 270) == "west" and bs.facing("east", 45) is None


def test_layout_fixed_rot_from_face():
    from haslamsynth import layout as LY
    pads = [LY.Pad("1", 0.0, 0.0, 1.0, 1.0, 0.0, True), LY.Pad("2", 2.0, 0.0, 1.0, 1.0, 0.0, True)]
    bbox = (-1.0, -4.0, 3.0, 1.0)                    # the body overhangs the pins to the north
    assert LY.fixed_rot({"face": "west", "x": 0, "y": 0}, pads, bbox) == 90.0
    assert LY.fixed_rot({"face": "west", "rot": 180}, pads, bbox) == 180.0     # an explicit rot wins here
    assert LY.fixed_rot({"face": "south", "face_at_rot0": "east"}, pads, None) == 270.0


# ---------------------------------------------------------------------------------------------- fab_outputs CPL
def _fp(ref, fpid, rot, bottom=False, smd=True, npads=2, x=10.0, y=20.0, pcx=None, pcy=None):
    return dict(ref=ref, fpid=fpid, rot=rot, bottom=bottom, smd=smd, npads=npads, x=x, y=y,
                pcx=x if pcx is None else pcx, pcy=y if pcy is None else pcy)


def test_cpl_rotation_table_and_convention():
    fo = _load("fab_outputs")
    table = fo.load_rotations()
    assert len(table) > 40 and table[0][1] == "^Bosch_LGA-"
    # first match wins, on the name without its library
    assert fo.match_rotation("Package_TO_SOT_SMD:SOT-23", table)[2] == 180
    assert fo.match_rotation("Package_TO_SOT_SMD:SOT-23-5", table)[1] == "^SOT-23"
    assert fo.match_rotation("Capacitor_SMD:C_0603_1608Metric", table) is None
    # top: KiCad's rotation + correction; Y negated (KiCad's Y-down board, JLC's Y-up frame)
    ref, mx, my, layer, rot, rec, hit = fo.cpl_row(_fp("Q1", "Package_TO_SOT_SMD:SOT-23", 270), table)
    assert (mx, my, layer, rot, hit) == ("10.0000mm", "-20.0000mm", "Top", "90", True)
    assert rec["pattern"] == "^SOT-23" and rec["kicad_rot"] == 270
    # bottom: 180 - KiCad's, then the correction; X kept positive
    *_, rot, rec, _ = fo.cpl_row(_fp("Q2", "Package_TO_SOT_SMD:SOT-23", 90, bottom=True), table)
    assert rot == "270" and rec["side"] == "bottom"
    *_, rot, _, hit = fo.cpl_row(_fp("R1", "Resistor_SMD:R_0603_1608Metric", -90), table)
    assert rot == "270" and not hit
    # through-hole: the pads' centre, not the footprint origin
    row = fo.cpl_row(_fp("J1", "TerminalBlock_Phoenix:X", 90, smd=False, npads=2, pcx=10.0, pcy=17.46), table)
    assert row[1:3] == ("10.0000mm", "-17.4600mm")


def test_cpl_rotations_against_tape_quadrants():
    """The tables disagree on SOT-23 (180 or -90) and QFN (90 or 270): the parts' tape orientation decides, and where it
    differs between parts of a package, or nothing states it, the part is listed for JLC's preview."""
    fo = _load("fab_outputs")
    table, quads = fo.load_rotations(fo.ROT_EXTRA) + fo.load_rotations(), fo.load_quadrants()
    assert all(src and set(q) <= set(fo.QUADRANT_CORRECTION) for _, q, src in quads)

    def judge(name):
        m = fo.match_rotation("Lib:" + name, table)
        return m and m[2], fo.rotation_doubt("Lib:" + name, m and m[2], quads, fo.load_rotations())
    for name, want in (("SOT-23", 180), ("SOT-23-5", 180), ("TSOT-23-6", 180), ("SOIC-8_3.9x4.9mm_P1.27mm", 270),
                       ("TSSOP-16_4.4x5mm_P0.65mm", 270), ("SOT-223-3_TabPin2", 180), ("VSSOP-8_2.3x2mm_P0.5mm", 180)):
        assert judge(name) == (want, None), name
    corr, why = judge("QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm")
    assert corr == 0 and "differs between parts" in why
    for name, want in (("SSOP-8_2.95x2.8mm_P0.65mm", 180), ("VSSOP-8_3x3mm_P0.65mm", 270)):     # ours, against the plugin's
        corr, why = judge(name)
        assert corr == want and "where the plugin's table has" in why
    assert "differs between parts" in judge("SOT-23-6")[1] and "would be 0" in judge("LQFP-64_10x10mm_P0.5mm")[1]
    assert judge("D_SMA") == (None, "no correction known for this package")
    assert judge("CP_Elec_8x10")[1] == "correction from the plugin's table only"


def test_cpl_polarised_parts_are_flagged():
    fo = _load("fab_outputs")
    assert fo.polarised("D3", "Diode_SMD:D_SMA", 2) and fo.polarised("C9", "Capacitor_SMD:CP_Elec_8x10", 2)
    assert fo.polarised("U1", "custom:LTC_FE20", 21) and fo.polarised("J3", "Connector_USB:USB_C", 8)
    assert not fo.polarised("R1", "Resistor_SMD:R_0603_1608Metric", 2)
    assert not fo.polarised("C1", "Capacitor_SMD:C_0805_2012Metric", 2)


def test_review_compose_recolours_layers_in_order():
    rr = _load("review_render")
    a = ('<?xml?>\n<svg width="10mm" height="5mm">\n<g style="stroke:#C83434; fill:#C83434">A</g>\n'
         '<g style="fill:#FFFFFF">h</g>\n</svg>\n')
    b = '<?xml?>\n<svg width="10mm" height="5mm">\n<g style="stroke:#B4DBD2">B</g>\n</svg>\n'
    s = rr.compose([(a, "#111111"), (b, "#222222")])
    assert s.count("<svg") == 1 and s.index(">A<") < s.index(">B<")
    assert "#C83434" not in s and "#B4DBD2" not in s and "#FFFFFF" in s and "#222222" in s


def test_provisional_best_is_the_least_bad_seed(tmp_path):
    """Provisional physics takes the seed with the fewest DRC errors, then the least too-narrow mm, not seed 1."""
    pl = _load("pipeline")

    def seed(name, errors, narrow):
        e = tmp_path / "layout" / name / "eval"
        e.mkdir(parents=True)
        (e / "drc.json").write_text(json.dumps({"violations": [{"severity": "error", "type": "x"}] * errors,
                                                "unconnected_items": []}))
        (e / "width.json").write_text(json.dumps({"verdict": "ipc", "fail": ["A"],
                                                  "nets": {"A": {"verdict": "fail", "short_mm": narrow},
                                                           "B": {"verdict": "pass", "short_mm": 99.0}}}))
        (e.parent / "RESULT").write_text("OK")

    seed("s1", 1, 10.0)
    seed("s2", 0, 60.0)
    seed("s3", 0, 30.0)
    pl.seed_changes = lambda c, run: []                      # all routed from the present design
    c = type("C", (), {"work": tmp_path, "status": {}, "provisional": True})()
    assert Path(pl._best(c)).name == "s3"


def test_edit_time_uses_commit_time_for_clean_tracked_files(tmp_path):
    """A fresh checkout's mtimes follow write order; a clean tracked file's edit time is its last commit's."""
    import os
    import subprocess
    pl = _load("pipeline")
    g = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "user.useConfigOnly=false", "-c", "core.hooksPath=/dev/null"]
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for name, when in (("REVIEW.md", "2026-01-02T00:00:00"), ("design.py", "2026-01-01T00:00:00")):
        (tmp_path / name).write_text(name)
        subprocess.run(g + ["add", name], cwd=tmp_path, check=True)
        subprocess.run(g + ["commit", "-q", "-m", name], cwd=tmp_path, check=True,
                       env=dict(os.environ, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when))
    os.utime(tmp_path / "design.py", (2e9, 2e9))            # checked out after REVIEW.md
    assert pl.edit_time(tmp_path / "REVIEW.md") > pl.edit_time(tmp_path / "design.py")
    (tmp_path / "design.py").write_text("edited")             # an uncommitted edit counts by its mtime
    assert pl.edit_time(tmp_path / "design.py") > pl.edit_time(tmp_path / "REVIEW.md")


def test_record_keeps_what_other_processes_recorded(tmp_path, monkeypatch):
    """Two stages in separate processes: the later writer keeps the earlier one's result."""
    pl = _load("pipeline")
    monkeypatch.setattr(pl, "REPO", tmp_path)
    (tmp_path / "d" / "obd").mkdir(parents=True)
    a, b = pl.Ctx(tmp_path / "d" / "obd"), pl.Ctx(tmp_path / "d" / "obd")   # both read the empty status
    a.record("warnings", False, "x")
    b.record("physics", True, "y")
    st = json.loads((tmp_path / "haslam-work" / "obd" / "pipeline" / "status.json").read_text())
    assert set(st) == {"warnings", "physics"}


# ---------------------------------------------------------------------------------------------- physics stage
def _status(hard=0.0, limit=0.0, cost=0.0, terms=(), complete=True):
    return dict(tiers=dict(hard=hard, limit=limit, cost=cost), complete=complete, terms=list(terms))


def test_physics_verdict_fails_a_hard_term_that_tested_nothing():
    """A hard term that matched no observation (heat with no closed DC flow) used to pass the gate."""
    pl = _load("pipeline")
    seen = dict(id="tj", tier="hard", matched=2)
    blind = dict(id="heat", tier="hard", matched=0, note="matched no observation on this board")
    taken = dict(id="loose", tier="hard", matched=0, overridden_by=["tight"])
    gap = dict(id="drop", tier="hard", matched=1, incomplete=True)
    report = dict(id="r", tier="report", matched=0)
    assert pl.physics_verdict(_status(terms=[seen, taken, report]))[0]
    ok, why, _ = pl.physics_verdict(_status(terms=[seen, blind, gap]))
    assert not ok and "['heat', 'drop']" in why[0]
    assert not pl.physics_verdict(_status(hard=0.2, terms=[seen]))[0]
    assert not pl.physics_verdict(_status(complete=False))[0]
    assert not pl.physics_verdict(None)[0]


def test_physics_stage_evaluates_every_passing_seed_and_keeps_the_best(tmp_path, monkeypatch):
    """Every seed that passed DRC and width is evaluated; the kept seed is the passing one with the lowest
    limit + cost, not the first; fab and warnings then use it."""
    pl = _load("pipeline")
    monkeypatch.setattr(pl, "REPO", tmp_path)
    (tmp_path / "d" / "obd").mkdir(parents=True)
    c = pl.Ctx(tmp_path / "d" / "obd")
    lay = c.work / "layout"
    verdicts = {"s1": _status(cost=5.0), "s2": _status(hard=0.1, cost=0.1), "s3": _status(cost=2.0)}
    for name in verdicts:
        (lay / name / "eval").mkdir(parents=True)
    c.status["layout"] = dict(ok=True, best=str(lay / "s1"), passing=[str(lay / n) for n in verdicts])
    c.save()
    calls = []

    def evaluate(c_, run, refresh=False):
        calls.append(run.name)
        return verdicts[run.name], None
    monkeypatch.setattr(pl, "_evaluate", evaluate)
    monkeypatch.setattr(pl, "_return_path", lambda c_, run, refresh=False: None)
    a = type("A", (), {"fresh": False})()
    assert pl.st_physics(c, a) == 0
    assert calls == ["s1", "s2", "s3"]
    st = json.loads(c.status_p.read_text())["physics"]
    assert Path(st["best"]).name == "s3" and st["seeds"]["s2"]["ok"] is False
    assert Path(pl._chosen(c)).name == "s3"
    verdicts["s3"] = _status(cost=2.0, terms=[dict(id="heat", tier="hard", matched=0)])
    verdicts["s1"] = _status(hard=1.0)
    assert pl.st_physics(c, a) == 1                     # every seed fails: the least bad is kept, the gate fails
    assert "route another seed" in json.loads(c.status_p.read_text())["physics"]["detail"]


def test_return_path_gate_fails_a_warning_on_a_net_with_a_stated_edge(tmp_path, monkeypatch):
    """--return-gate: a seed with a return-path warning on a net whose edge the intent states fails, and the next
    best seed is kept; without the flag the finding is reported only."""
    pl = _load("pipeline")
    monkeypatch.setattr(pl, "REPO", tmp_path)
    (tmp_path / "d" / "obd").mkdir(parents=True)
    c = pl.Ctx(tmp_path / "d" / "obd")
    lay = c.work / "layout"
    for name in ("s1", "s2"):
        (lay / name / "eval").mkdir(parents=True)
        (lay / name / f"{c.slug}.haslam_intent.json").write_text(json.dumps(
            {"schema": "haslam.intent/1", "facts": {"nets": {"USB_DP": {"t_r_s": 5e-10}, "VBUS": {"V_V": 5}}}}))
    c.status["layout"] = dict(ok=True, best=str(lay / "s1"), passing=[str(lay / n) for n in ("s1", "s2")])
    c.save()
    monkeypatch.setattr(pl, "_evaluate", lambda c_, run, refresh=False:
                        (_status(cost=1.0 if run.name == "s1" else 2.0), None))
    warn = dict(net="USB_DP", severity="warn", kind="void", at=[1, 2], dv=0.12, t_r_ns=0.5)
    other = dict(warn, net="LED")
    rps = {"s1": dict(findings=[warn, other]), "s2": dict(findings=[other])}
    monkeypatch.setattr(pl, "_return_path", lambda c_, run, refresh=False: rps[run.name])
    assert pl.edge_critical(lay / "s1" / f"{c.slug}.haslam_intent.json") == {"USB_DP"}
    a = type("A", (), {"fresh": False, "return_gate": False})()
    assert pl.st_physics(c, a) == 0
    st = json.loads(c.status_p.read_text())["physics"]
    assert Path(st["best"]).name == "s1" and st["seeds"]["s1"]["return_path"][0].startswith("USB_DP")
    a.return_gate = True
    assert pl.st_physics(c, a) == 0
    st = json.loads(c.status_p.read_text())["physics"]
    assert Path(st["best"]).name == "s2" and st["seeds"]["s1"]["ok"] is False


def test_probe_measures_placement_and_reports_router_failure(tmp_path, monkeypatch):
    from types import SimpleNamespace
    pf = _load("preflight")
    board = tmp_path / "a.kicad_pcb"
    board.touch()
    rows = []

    def fake(cmd, **kwargs):
        if "place" in cmd:
            Path(cmd[cmd.index("place") + 2]).touch()
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=2, stdout="", stderr="router failed")

    clock = iter([1., 82., 84., 85.])
    monkeypatch.setattr(pf, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    monkeypatch.setattr(pf, "run", fake)
    monkeypatch.setattr(pf, "open_connections", lambda *a: 3)
    monkeypatch.setattr(pf, "rec", lambda *a: rows.append(a))
    pf.probe(board)
    assert "81.0 s" in rows[0][2]
    assert rows[1][:2] == ("probe.route", "FAIL")


def test_a_seed_still_running_is_not_counted_and_keeps_its_number(tmp_path):
    """F7 audit, finding 9: 'PASS 3/3 seeds, 1 passing' while two of them were still routing."""
    pl = _load("pipeline")
    c = type("C", (), {"work": tmp_path})()
    for name in ("s1", "s2", "s3"):                      # layout.sh makes eval/ at its start, RESULT at its end
        (tmp_path / "layout" / name / "eval").mkdir(parents=True)
    (tmp_path / "layout" / "s1" / "RESULT").write_text("OK")
    assert [r.name for r in pl._seed_runs(c)] == ["s1"]
    assert pl._next_seed(c) == 4                         # not the folder of a seed that is routing


def test_open_blocking_questions_stop_the_fab_stage():
    from haslamsynth import Design
    from haslamsynth.emit.report import report_md
    pl = _load("pipeline")
    for blocking in (True, False):
        d = Design("obd")
        d.question("Q-1", "which connector?", blocking=blocking, default="JST")
        d.finalize()
        text = report_md(d, [], {"ran": False}, dict(ok=not blocking, error=0, warning=0, waived=0, unacknowledged=0))
        assert pl.blocking_open(text) == blocking
    assert "| Ready for fabrication | yes" not in text and "schematic checks pass" in text


def test_a_missing_venv_says_how_to_get_one(tmp_path):
    pl = _load("pipeline")
    rc, txt = pl.sh([str(tmp_path / ".venv/bin/haslamsynth"), "build"], tmp_path / "build.log")
    assert rc and "setup.sh --all" in txt and "setup.sh" in (tmp_path / "build.log").read_text()


def test_missing_kicad_libraries_say_how_to_set_them_up(monkeypatch):
    import pytest
    from haslamsynth import cli
    monkeypatch.setattr(cli, "footprint_dir", lambda: None)
    monkeypatch.setattr(cli, "symbol_dir", lambda: None)
    for cmd, var in (("fp", "KICAD10_FOOTPRINT_DIR"), ("sym", "KICAD10_SYMBOL_DIR")):
        with pytest.raises(SystemExit, match=var):
            cli.main([cmd, "USB_C"])


def test_pads_at_one_place_are_not_a_pitch_of_zero():
    from types import SimpleNamespace as P
    from haslamsynth.layout import pitch_of
    pads = [P(smd=True, number=n, x=x, y=0.0) for n, x in (("A1", 0.0), ("B12", 0.0), ("A4", 0.8))]
    assert pitch_of(pads) == 0.8


def _rank(tmp_path, **width):
    """The seeds in the order _provisional_rank puts them, all with a clean DRC and the given width.json."""
    for name, w in width.items():
        e = tmp_path / name / "eval"
        e.mkdir(parents=True)
        (e / "drc.json").write_text(json.dumps({"violations": [], "unconnected_items": []}))
        if w is not None:
            (e / "width.json").write_text(json.dumps(w))
    return [r.name for r in sorted((tmp_path / n for n in width), key=_load("pipeline")._provisional_rank)]


def _width(rise, short, verdict="physics", **over):
    net = {"verdict": "fail", "short_mm": short, "hot_rise_c": rise, "rise_limit_c": 10.0, "drop_mv": 5.0,
           "drop_allow_mv": 100.0, "j_a_mm2": 100.0, "j_limit_a_mm2": 280.0} | over
    return {"verdict": verdict, "fail": ["A"], "nets": {"A": {k: v for k, v in net.items() if v is not None}}}


def test_provisional_rank_follows_the_physics_verdict(tmp_path):
    """Same DRC and the same failing net: the seed less far past its physics limits ranks first, though more of its
    copper is too narrow by IPC. Under the IPC verdict the length decides."""
    assert _rank(tmp_path / "p", s1=_width(80.0, 1.0), s2=_width(20.0, 9.0)) == ["s2", "s1"]
    assert _rank(tmp_path / "i", s1=_width(20.0, 9.0, "ipc"), s2=_width(80.0, 1.0, "ipc")) == ["s2", "s1"]


def test_provisional_rank_puts_what_is_not_known_last(tmp_path):
    judged = _width(300.0, 9.0)
    cut = {k: v for k, v in _width(20.0, 1.0).items() if k != "fail"}
    assert _rank(tmp_path / "a", s1=cut, s2=None, s3=judged) == ["s3", "s1", "s2"]
    unsolved = _width(None, 1.0, drop_mv=None, j_a_mm2=None)
    within = _width(2.0, 1.0)                                 # fails for another reason than its values: an open
    assert _rank(tmp_path / "b", s1=unsolved, s2=within, s3=judged)[0] == "s3"
