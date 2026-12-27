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


def test_size_seed_keeps_its_own_project_and_current_inputs(tmp_path):
    out = tmp_path / "design/out"
    out.mkdir(parents=True)
    fp = out.parent / "footprints/custom.pretty"
    fp.mkdir(parents=True)
    (out / "previous.kicad_pcb").write_text("old")
    for seed in ("s1", "s2"):
        (out / "netlist.json").write_text(seed)
        (fp / "test.kicad_mod").write_text(seed)
        (out.parent / "width_injections.json").write_text(seed)
        dest = S.snapshot_inputs(out, tmp_path / seed)
        assert not (dest / "previous.kicad_pcb").exists()
        (dest / "board.kicad_pcb").write_text(seed)
    for seed in ("s1", "s2"):
        root = tmp_path / seed / "inputs"
        for name in ("out/board.kicad_pcb", "out/netlist.json", "width_injections.json",
                     "footprints/custom.pretty/test.kicad_mod"):
            assert (root / name).read_text() == seed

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


def test_mechanical_failure_identifies_current_layout_only(tmp_path):
    import hashlib
    run = run_dir(tmp_path, "trial")
    board = run / "test.kicad_pcb"
    board.write_bytes(b"board")
    receipt = dict(complete=False, schema="haslam.modules/1", implementation="M19m+M19n",
                   output_sha256=hashlib.sha256(board.read_bytes()).hexdigest(), cells=[],
                   mechanics=dict(clear=False, overlap=[dict(pair=["C1", "U1"])]))
    (run / "eval/modules.json").write_text(json.dumps(receipt))
    assert S.gates(run, True)["modules"] == (False, "mechanical audit failed: overlap C1/U1")
    board.write_bytes(b"changed")
    assert S.gates(run, True)["modules"] == (False, "module audit missing or stale")


def test_production_requires_current_track_and_component_receipts(tmp_path):
    import hashlib
    run=run_dir(tmp_path,"trial")
    (run/"test.kicad_pcb").write_bytes(b"board")
    study=dict(complete=True,components_sha256=None,track_check=S.TRACK_CHECK)
    receipt=dict(complete=True,schema="haslam.modules/1",implementation="M19m+M19n",
                 output_sha256=hashlib.sha256(b"board").hexdigest(),components_sha256=None,
                 cells=[dict(used=True,study=study)])
    path=run/"eval/modules.json"
    path.write_text(json.dumps(receipt))
    assert not S.gates(run,True)["drc"][0]
    assert S.classify(run)[0]=="size"
    drc=run/"eval/drc.json"
    drc.write_text(json.dumps(dict(track_check=S.TRACK_CHECK)))
    assert not S.gates(run,True)["drc"][0]
    drc.write_text(json.dumps(dict(track_check=S.TRACK_CHECK,violations=[],unconnected_items=[])))
    assert S.classify(run)[0]=="pass"
    for k in ("track_check","components_sha256"):
        old=study.pop(k)
        path.write_text(json.dumps(receipt))
        assert not S.gates(run,True)["modules"][0]
        study[k]=old


def rec(run, outline, seed=1):
    cls, why = S.classify(run)
    return {"outline": list(outline), "seed": seed, "ok": cls == "pass", "stage": "gates", "run": str(run),
            "class": cls, **({"local": why} if cls == "local" else {})}


def opts(**kw):
    d = dict(no_local=False, local_retries=1, seed=1, outline=None, start_density=0.35, max_density=0.55, shrink=0.85)
    d.update(kw)
    return argparse.Namespace(**d)


def test_estimated_currents_keep_uncertainty_in_host_gate(tmp_path):
    run = run_dir(tmp_path, "trial")
    path = run / "eval" / "width.json"
    path.write_text(json.dumps(dict(fail=[], warn=["VIN"], unresolved_inputs=["L7.1"])))
    ok, detail = S.gates(run)["width"]
    assert ok and "VIN" in detail and "L7.1" in detail
    path.write_text("{}")
    assert not S.gates(run)["width"][0]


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
    ol, seed, why = S.next_step([small, narrow], aspect, area, a)
    assert ol == (44, 44) and seed == 2 and "too narrow" in why              # the router's widths: another seed, same size
    ol, _, why = S.next_step([small, narrow, dict(narrow, seed=2)], aspect, area, a)
    assert ol is None and "too narrow" in why and "FRICTION" not in why


def test_a_width_failure_names_the_net_the_place_and_what_was_tried(tmp_path):
    """F7 audit, finding 3: the size stage said only 'a larger board will not fix the router's widths (obd-solar
    FRICTION.md #47)'."""
    r = run_dir(tmp_path, "71x36", [], width_fail=["/PWR/SW"])
    (r / "eval" / "width.json").write_text(json.dumps({"fail": ["/PWR/SW"], "nets": {"/PWR/SW": dict(
        i_max=1.0, margin=0.9, physics_fail=["heat"], hot_rise_c=12.51, rise_limit_c=10.0, min_mm=0.35,
        hot_at=dict(x=43.856, y=27.551, layer="F.Cu"))}}))
    (r / "eval" / "power_copper.json").write_text(json.dumps({"widths": {"lines": [
        "/PWR/SW: still fails the width gate at 1 A; routed 0.35 mm, needs 0.5 mm; widened 3 mm of track"]}}))
    rows = [rec(r, (71, 36), s) | {"detail": {"width": S.gates(r)["width"][1]}} for s in (1, 2)]
    ol, _, why = S.next_step(rows, 2.0, 1000.0, opts())
    assert ol is None
    for s in ("/PWR/SW at 1 A", "12.51 C rise at (43.86, 27.55) F.Cu", "narrowest track 0.35 mm", "needs 0.5 mm"):
        assert s in why
    assert S.next_step(rows[:1], 2.0, 1000.0, opts(outline=[71, 36]))[1] == 2
    ol, _, why = S.next_step(rows, 2.0, 1000.0, opts(outline=[71, 36]))
    assert ol is None and "/PWR/SW at 1 A" in why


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


def _edge(run, *fail):
    (run / "eval" / "edge.json").write_text(json.dumps(dict(parts={}, fail=list(fail), unknown=[])))
    return run


def test_a_part_off_its_edge_fails_the_attempt_and_does_not_grow_the_board(tmp_path):
    ok = _edge(run_dir(tmp_path, "ok"))
    assert S.classify(ok)[0] == "pass"
    bad = _edge(run_dir(tmp_path, "a", [STARVED]), "J2: 11.4 mm inside the east edge")
    cls, why = S.classify(bad)
    assert cls == "edge" and "J2: 11.4 mm" in why[0]
    r1 = rec(bad, (60, 30)) | {"detail": {k: v[1] for k, v in S.gates(bad).items()}}
    ol, seed, why = S.next_step([r1], 2.0, 500, opts())
    assert ol == (60, 30) and seed == 2 and "J2" in why                      # the placement's fault: another seed
    ol, _, why = S.next_step([r1, dict(r1, seed=2)], 2.0, 500, opts())
    assert ol is None and "J2" in why
    pre = dict(outline=[60, 30], seed=1, ok=False, stage="preflight", **{"class": "edge"}, detail=["FAIL board.edge: J2"])
    assert S.next_step([pre], 2.0, 500, opts())[0] is None                   # a fixed part: no seed moves it
