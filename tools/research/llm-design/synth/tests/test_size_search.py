# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""size_search.py's attempt classes and search steps, on DRC reports shaped like doorman-bus-gw's size attempts
(2026-12-05 test: 70 x 72 mm with 1 starved_thermal and 2 router clearance errors, 0 unconnected, grew the board to
83 x 86 mm); no KiCad needed."""
import argparse
import importlib.util
import json
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S = _load("size_search")

STARVED = dict(type="starved_thermal", severity="error", description="Thermal relief connection to zone incomplete",
               items=[dict(description="Zone 'GND_F' [GND] on F.Cu, priority 0"),
                      dict(description="Pad 2 [GND] of U3 on F.Cu")])
SLIP = dict(type="clearance", severity="error", description="Clearance violation (rule 'IR:functional.ADC_IN.0.6mm')",
            items=[dict(description="Via [ADC_IN] on F.Cu - B.Cu"),
                   dict(description="Track [VIN] on F.Cu, length 7.2144 mm")])
SILK = dict(type="silk_overlap", severity="warning", items=[])


def run_dir(tmp, name, violations=(), unconnected=0, width_fail=()):
    r = tmp / name / "s1"
    (r / "eval").mkdir(parents=True)
    (r / "eval" / "drc.json").write_text(json.dumps(dict(violations=list(violations),
                                                         unconnected_items=[{}] * unconnected)))
    (r / "eval" / "width.json").write_text(json.dumps({"fail": list(width_fail)}))
    return r


def rec(run, outline, seed=1):
    cls, why = S.classify(run)
    return {"outline": list(outline), "seed": seed, "ok": cls == "pass", "stage": "gates", "run": str(run),
            "class": cls, **({"local": why} if cls == "local" else {})}


def opts(**kw):
    d = dict(no_local=False, local_retries=1, seed=1, outline=None, start_density=0.35, max_density=0.55, shrink=0.85)
    d.update(kw)
    return argparse.Namespace(**d)


def test_classify_local_size_width_pass(tmp_path):
    assert S.classify(run_dir(tmp_path, "a", [STARVED, SLIP, dict(SLIP), SILK]))[0] == "local"
    cls, why = S.classify(run_dir(tmp_path, "b", [STARVED]))
    assert cls == "local" and why == ["starved_thermal: Pad 2 [GND] of U3 on F.Cu"]
    assert S.classify(run_dir(tmp_path, "c", [STARVED], unconnected=1))[0] == "size"       # open: too small
    assert S.classify(run_dir(tmp_path, "d", [SLIP] * 4))[0] == "size"                     # > MAX_SLIPS
    assert S.classify(run_dir(tmp_path, "e", [dict(SLIP, type="courtyards_overlap")]))[0] == "size"
    assert S.classify(run_dir(tmp_path, "f", [STARVED], width_fail=["+5V"]))[0] == "width"
    assert S.classify(run_dir(tmp_path, "g", [SILK]))[0] == "pass"
    assert S.classify(run_dir(tmp_path, "h", [STARVED]), allow_local=False)[0] == "size"
    assert "clearance: Via [ADC_IN] vs Track [VIN] on F.Cu" in S.classify(run_dir(tmp_path, "i", [SLIP]))[1]


ANNULAR = dict(type="annular_width", severity="error",
               description="Annular width (board setup constraints min 0.1300 mm; actual 0.0750 mm)",
               items=[dict(description="PTH pad [<no net>] of J2")])


def test_footprint_only():
    """An error among one footprint's own pads, whatever the pads are and wherever the footprint stands."""
    F = _load("preflight").footprint_only
    assert F(ANNULAR) == "J2"
    pads = [dict(description="Pad 1 [VIN] of U1 on F.Cu"), dict(description="PTH pad 2 [A of B] of U1")]
    assert F(dict(ANNULAR, type="clearance", items=pads)) == "U1"
    assert F(dict(ANNULAR, type="clearance", items=[pads[0], dict(description="Pad 3 [VIN] of U2 on F.Cu")])) is None
    assert F(STARVED) is None and F(SLIP) is None
    assert F(dict(ANNULAR, items=[])) is None and F(dict(ANNULAR, items=[dict(description="Footprint J2")])) is None
    assert F(dict(ANNULAR, type="items_not_allowed", description="Items not allowed (keepout area of J2)")) == "J2"
    # a pad named alone because of where it stands: the outline or the placement can change these
    assert F(dict(ANNULAR, type="items_not_allowed", description="Items not allowed (keepout area of J9)")) is None
    assert F(dict(ANNULAR, type="copper_edge_clearance")) is None


def test_a_footprint_error_stops_the_search_at_any_outline(tmp_path):
    """Two annular_width errors inside one connector once grew a board 16 times (15.8 h of layout)."""
    a, area = opts(), 1360.0
    for name, kw in (("alone", {}), ("narrow", dict(width_fail=["GND"])), ("open", dict(unconnected=3))):
        cls, why = S.classify(run_dir(tmp_path, name, [ANNULAR, dict(ANNULAR), STARVED], **kw))
        assert cls == "footprint" and "annular_width: PTH pad [<no net>] of J2" in why[0], name
        ol, _, stop = S.next_step([rec(tmp_path / name / "s1", (85, 64))], 85 / 64, area, a)
        assert ol is None and "J2" in stop
        ol, _, stop = S.next_step([rec(tmp_path / name / "s1", (85, 64))], 85 / 64, area, opts(outline=(85, 64)))
        assert ol is None and "J2" in stop
    st = S.summarize({"attempts": [rec(tmp_path / "alone" / "s1", (85, 64))]})
    assert st["best"] is None                    # not a fit: no seed of the layout stage can pass there


def _design(tmp_path):
    d = tmp_path / "design" / "out"
    d.mkdir(parents=True)
    (d / "report.md").write_text("layout.density: courtyards 1000 mm2 on 4000 mm2")
    (d / "b.kicad_pro").write_text("{}")
    bj = tmp_path / "board.json"
    bj.write_text(json.dumps({"outline": [80, 50]}))
    return d, bj


def test_preflights_footprint_error_stops_the_search_before_any_layout(tmp_path, monkeypatch, capsys):
    d, bj = _design(tmp_path)
    calls = []

    def run(cmd, **kw):
        tool = next(Path(c).name for c in cmd if str(c).endswith((".py", ".sh")))
        calls.append(tool)
        if tool == "sch_to_board.py":
            (Path(cmd[-5]) / "b.kicad_pcb").write_text("")
        out = "FAIL board.footprint: 2 DRC errors within one footprint: annular_width: PTH pad [<no net>] of J2\n"
        return argparse.Namespace(returncode=int(tool == "preflight.py"), stdout=out if tool == "preflight.py" else "",
                                  stderr="")
    monkeypatch.setattr(S.subprocess, "run", run)
    assert S.main([str(d), str(bj), str(tmp_path / "wd"), "--max-attempts", "5"]) == 1
    assert calls == ["sch_to_board.py", "preflight.py"]
    st = json.loads((tmp_path / "wd" / "state.json").read_text())
    assert st["finished"] and st["attempts"][0]["class"] == "footprint" and "J2" in st["stop"]


def test_doorman_attempts_shrink_instead_of_growing(tmp_path):
    area, aspect = 1726.0, 70 / 72.5            # doorman-bus-gw: courtyards 1726 mm2, --start-density 0.35
    a = opts()
    assert S.next_step([], aspect, area, a)[0] == (70, 72)
    r70 = rec(run_dir(tmp_path, "70x72", [STARVED, SLIP, SLIP]), (70, 72))
    assert r70["class"] == "local"
    ol, seed, why = S.next_step([r70], aspect, area, a)
    assert ol == (65, 67) and seed == 1 and "shrink" in why                  # before: grew to 76 x 79
    assert S.next_step([r70], aspect, area, opts(no_local=True))[0] == (76, 79)   # the old search
    # the saved attempts as they happened (70 x 72, 76 x 79 local; 83 x 86 pass): the next step shrinks from the
    # smallest fit, and the state's best is 70 x 72 with its local errors, not 83 x 86
    r76 = rec(run_dir(tmp_path, "76x79", [STARVED, STARVED]), (76, 79))
    r83 = rec(run_dir(tmp_path, "83x86", [SILK]), (83, 86))
    assert S.next_step([r70, r76, r83], aspect, area, a)[0] == (65, 67)
    st = S.summarize({"attempts": [r70, r76, r83]})
    assert st["best"] == [70, 72] and st["best_class"] == "local" and st["best_pass"] == [83, 86]
    assert len(st["best_local"]) == 2 and any("starved_thermal" in w for w in st["best_local"])
    assert S.summarize({"attempts": [r70, r76, r83]}, allow_local=False)["best"] == [83, 86]


def test_local_best_is_retried_with_the_next_seed_then_stops(tmp_path):
    area, aspect, a = 1726.0, 70 / 72.5, opts()
    r70 = rec(run_dir(tmp_path, "70x72", [STARVED]), (70, 72))
    r65 = rec(run_dir(tmp_path, "65x67", [], unconnected=5), (65, 67))
    ol, seed, why = S.next_step([r70, r65], aspect, area, a)
    assert (ol, seed) == ((70, 72), 2) and "again with seed 2" in why
    r70b = dict(rec(run_dir(tmp_path / "b", "70x72", [STARVED]), (70, 72), seed=2))
    ol, seed, why = S.next_step([r70, r65, r70b], aspect, area, a)
    assert ol is None and "failed only locally on 2 seed(s)" in why
    r70p = rec(run_dir(tmp_path / "p", "70x72", [SILK]), (70, 72), seed=2)
    assert S.next_step([r70, r65, r70p], aspect, area, a)[0] is None
    st = S.summarize({"attempts": [r70, r65, r70p]})
    assert st["best"] == [70, 72] and st["best_class"] == "pass" and st["best_local"] == []


def test_grows_before_a_fit_and_stops_on_width(tmp_path):
    area, aspect, a = 1000.0, 1.0, opts()
    small = rec(run_dir(tmp_path, "40x40", [], unconnected=3), (40, 40))
    assert S.next_step([small], aspect, area, a)[0] == (44, 44)
    narrow = rec(run_dir(tmp_path, "44x44", [], width_fail=["+5V"]), (44, 44))
    ol, _, why = S.next_step([small, narrow], aspect, area, a)
    assert ol is None and "too narrow" in why


def test_max_density_ends_the_shrink(tmp_path):
    area, aspect = 1000.0, 1.0
    r = rec(run_dir(tmp_path, "45x45", []), (45, 45))
    ol, _, why = S.next_step([r], aspect, area, opts(max_density=0.5))
    assert ol is None and "max-density" in why


def test_required_outline_is_the_only_one_tried(tmp_path):
    a = opts(outline=[50, 35])
    assert S.next_step([], 50 / 35, 797.0, a)[:2] == ((50, 35), 1)
    loc = rec(run_dir(tmp_path, "50x35", [STARVED]), (50, 35))
    assert S.next_step([loc], 50 / 35, 797.0, a)[:2] == ((50, 35), 2)
    bad = rec(run_dir(tmp_path / "x", "50x35", [], unconnected=2), (50, 35))
    ol, _, why = S.next_step([bad], 50 / 35, 797.0, a)
    assert ol is None and "not only locally" in why
    other = rec(run_dir(tmp_path, "68x48", []), (68, 48))       # an earlier free search's pass does not count
    st = S.summarize({"attempts": [other, loc]}, only=[50, 35])
    assert st["best"] == [50, 35] and st["best_class"] == "local"


def test_old_state_records_are_judged_from_their_runs(tmp_path):
    run = run_dir(tmp_path, "70x72", [STARVED, SLIP])
    old = {"outline": [70, 72], "ok": False, "stage": "gates", "run": str(run), "not_size": False}
    assert S.attempt_class(old) == "local" and S.attempt_seed(old) == 1
    gone = {"outline": [70, 72], "ok": False, "stage": "gates", "run": str(tmp_path / "nope" / "s3")}
    assert S.attempt_class(gone) == "size" and S.attempt_seed(gone) == 3
