# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with the standalone wheel's python -I. No board files or native tools required."""
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
from importlib.metadata import distribution
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


# Two parallel rails. Exactly one editable segment and no zones to refill.
BOARD = """(kicad_pcb (version 20260101)
  (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
  (gr_rect (start 0 0) (end 17 10) (stroke (width 0.05) (type default))
    (fill no) (layer "Edge.Cuts"))
  (footprint "Terminal" (layer "F.Cu") (at 3 3)
    (property "Reference" "J1") (property "Value" "Supply")
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "VIN"))
    (pad "2" smd rect (at 0 4) (size 1 1) (layers "F.Cu") (net "GND")))
  (footprint "Terminal" (layer "F.Cu") (at 14 3)
    (property "Reference" "U1") (property "Value" "Load")
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "VIN"))
    (pad "2" smd rect (at 0 4) (size 1 1) (layers "F.Cu") (net "GND")))
  {tracks})"""
VIN_ID = "14263410-08c5-444d-8d85-d7542ef9e4d1"
TRACKS = f"""(segment (start 3 3) (end 14 3) (width 0.2) (layer "F.Cu")
    (net "VIN") (uuid "{VIN_ID}"))
  (segment (start 3 7) (end 14 7) (width 0.5) (layer "F.Cu")
    (net "GND") (uuid "52942a80-ea5c-49ec-be3f-bad01253c4f0"))"""
LOADS = {"VIN": {"J1.1": 1, "U1.1": -1}, "GND": {"U1.2": 1, "J1.2": -1}}
CHECKS = {"preserve_nets": ["GND"], "compact_nets": []}
DRAFT = dict(layout=dict(fixed=["J1"], requested={"U1":[12,3,0]}),
             paths=dict(traces=[["VIN","F.Cu",.4,"J1.1","U1.1"],["GND","F.Cu",.5,"J1.2","U1.2"]],
                        route_sensitive=["GND"]))
COOLING = dict(CHECKS, heat=dict(ambient_C=25.,h_W_m2K=10.,part_W={"U1":.075},
                                pin_sharing="area_and_equal",
                                source="Illustrative operating point",
                                assumptions=["75 mW through U1. Two faces exposed to still air."]))

# Same geometry as a PWM source and a resistive load. The supply is
# commutated at J1. The return current follows U1 back to J1.
PWM = dict(
    compact_nets=["VIN"], preserve_nets=["GND"],
    loops=dict(load=dict(drive=[["VIN","J1.1","U1.1"],["GND","U1.2","J1.2"]])),
    switching=dict(schema="haslam.review.switching/1", loads="mean",
                   operating="run", hard_edges=2, nodes={"VIN":dict(
                       drive="load", source="Synthetic pulse fixture",
                       assumptions=["Resistive load, stiff return, one hard rise and fall per cycle"],
                       corners=[dict(name="run",frequency_Hz=1e6,rise_s=1e-8,fall_s=1e-8,
                                     duty=.5,swing_V=12.,current_A=2.)])}))


def smoke(root, cli):
    def save(name, data):
        path = root / name
        path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
        return path

    def run(*args, expected=0):
        stream = StringIO()
        with redirect_stdout(stream):
            code = cli(list(map(str, args)))
        assert code == expected, (code, stream.getvalue()[:500])
        return json.loads(stream.getvalue())

    board = root / "input.kicad_pcb"
    board.write_text(BOARD.format(tracks=TRACKS), encoding="utf-8")
    board.with_suffix(".kicad_pro").write_bytes(b"{}\n")
    board.with_suffix(".kicad_dru").write_bytes(b"(version 1)\n")
    original = {p: p.read_bytes() for p in root.iterdir()}
    inventory = run(board, "--netlist")
    assert {p[0] for p in inventory["parts"]} == {"J1", "U1"}
    assert inventory["board_sha256"] == sha256(original[board]).hexdigest()

    # Request a known width to make the staged result and comparison deterministic.
    # Also require automatic trials to exercise the installed proposal modules.
    diagnostics=save("native.json",dict(included_severities=["error","warning"],
        unconnected_items=[dict(severity="error")],violations=[]))
    log=save("router.json",dict(status="routed",router=dict(timed_out=False,report=dict(final_state="TIMED_OUT"))))
    attempt=run("--drc-report",diagnostics,"--router-report",log,expected=1)
    assert attempt["route"]["interrupted"] and attempt["native"]["opens"]==1 and not attempt["verified"]
    loads = save("loads.json", LOADS)
    checks = save("checks.json", CHECKS)
    idea = save("idea.json", {"tracks": {VIN_ID: .4}})
    assert not run(board, "--loads", loads, "--checks", checks, "--edit", idea, "--preflight")["conflict_count"]
    wide = save("wide.json", {"tracks": {VIN_ID: 8.}})
    refused = run(board,"--loads",loads,"--edit",wide,"--preflight","--limit",0,expected=1)
    fitted = refused["width_fit"]["edit"]
    assert .2 <= fitted["tracks"][VIN_ID] < 8.
    check = save("fitted.json",fitted)
    assert not run(board,"--loads",loads,"--edit",check,"--preflight")["conflict_count"]
    plane = root/"return.kicad_pcb"
    fill = '''(zone (net "GND") (layer "F.Cu") (uuid "34263410-08c5-444d-8d85-d7542ef9e4d1")
        (connect_pads yes (clearance 0.2)) (min_thickness 0.15)
        (polygon (pts (xy 2 6)(xy 15 6)(xy 15 8)(xy 2 8)))
        (filled_polygon (layer "F.Cu") (pts (xy 2 6)(xy 15 6)(xy 15 8)(xy 2 8))))'''
    plane.write_text(BOARD.format(tracks=TRACKS.split("(segment (start 3 7)")[0]+fill),encoding="utf-8")
    cut = dict(net="VIN",layer="F.Cu",start=[8,3],end=[8,8.5],width=.3)
    edited = save("crossing.json",dict(geometry=dict(tracks=[cut])))
    risk = run(plane,"--loads",loads,"--edit",edited,"--preflight")
    assert risk["fill_preview"]["splits"][0]["net"]=="GND"
    report = run(board, "--loads", loads, "--checks", checks, "--pitch", ".25",
                 "--refine", "--edit", idea, "--assist")
    saved = save("run.json", report)
    card = run("--report", saved, "--next")
    preview = run("--report", saved, "--handoff")["choices"]["projected"]
    assert preview["edit_exposure"]["available"] and "estimated_reflow" in preview
    assert card["largest_exclusive_stroke"]["direct_resize_mm"] == .4
    assert card["build"]["copper_source"] == "assumed"
    key = card["trial"]["id"]
    trials = run("--report", saved, "--variant", "all")["trials"]
    assert any(t["kind"] != "projected" for t in trials)
    choice = run("--report", saved, "--variant", key)
    assert choice["trial"]["edit"]["tracks"] == {VIN_ID: .4}

    trial = root / "trial"
    receipt = run(board, "--report", saved, "--variant", key, "--stage", trial)
    changed = trial / receipt["board"]
    assert receipt["refilled"] is False and receipt["pending"]
    assert receipt["parent_sha256"] == inventory["board_sha256"]
    assert receipt["board_sha256"] == sha256(changed.read_bytes()).hexdigest()
    assert changed.read_bytes() == original[board].replace(b"(width 0.2)", b"(width 0.4)")
    for suffix in (".kicad_pro", ".kicad_dru"):
        assert changed.with_suffix(suffix).read_bytes() == original[board.with_suffix(suffix)]
    spec = save("portfolio.json", dict(baseline="input", loads=LOADS, checks=CHECKS, pitch_mm=.25,
                boards={"input": board.name, "trial": changed.relative_to(root).as_posix()},
                routes={"trial":receipt}))
    assert not run(changed,"--before",board,"--preflight")["count"]
    comparison = run("--portfolio", spec, "--actions")
    loss = comparison["primary"]["probe_W"]
    assert comparison["recommended"] == "trial" and max(loss["after"]) < min(loss["before"])
    measured = save("comparison.json", run("--portfolio", spec))
    handoff = run("--report", measured, "--handoff")
    assert handoff["status"] == "screen_only" and handoff["recommended"] is None
    assert handoff["nominee"] == run("--report", measured, "--next")["recommended"]
    observed=run("--report",measured,"--tradeoffs")
    assert observed==run("--portfolio",spec,"--tradeoffs")
    assert observed["only_separated_minimum"]["dc_uW"]=="trial"
    card = run("--report", measured, "--next")
    assert card == run("--portfolio", spec, "--next")
    assert card["recommended"] == "trial" and card["primary"]["loss"] == "lower"
    assert card["primary"]["saved_uW"] > 0
    confirmed = run("--portfolio", spec, "--refine", "--next")
    assert confirmed["recommended"] == "trial"
    assert confirmed["refinement"]["requested_mm"] == [.25, .125, .0625]
    assert set(run("--report", measured, "--summary")["rows"]) == {"input", "trial"}

    pwm = save("pwm.json", PWM)
    pulse = run(board, "--loads", loads, "--checks", pwm, "--pitch", ".25", "--refine", "--assist")
    node = pulse["checks"]["switching"]["VIN"]["refinement"]
    case = node["corners"]["run"]
    assert abs(case["rms_ac_A"]**2 - (1.-4.*.02/6)) < 1.e-10
    assert abs(case["charge_W"] - node["node_pF"]*144.e-6) < 1.e-12
    assert case["pulse_W"] >= .034 * case["rms_ac_A"]**2
    # A DC authorization cannot authorize a PWM route. Check the error,
    # then replay the separately authored PWM example in the offline kit.
    stale = save("stale.json", dict(json.loads(spec.read_text()), checks=PWM))
    error = StringIO()
    with redirect_stderr(error), redirect_stdout(StringIO()):
        try:
            cli(["--portfolio",str(stale),"--next"])
        except SystemExit as exc:
            assert exc.code==2 and "same staged inputs: --checks" in error.getvalue()
        else:
            raise AssertionError("changed operating case accepted for staged route")
    comparison = root / "wider.kicad_pcb"
    comparison.write_text(BOARD.format(tracks=TRACKS.replace("(width 0.2)","(width 0.4)")),encoding="utf-8")
    for suffix in (".kicad_pro",".kicad_dru"):
        comparison.with_suffix(suffix).write_bytes(original[board.with_suffix(suffix)])
    sources = save("signals.json",dict(sources=[dict(net="VIN",victims=["GND"])]))
    shared=run("--portfolio",spec,"--tradeoffs","--charge",sources)
    assert shared["measurements"]==observed["measurements"] and shared["recommended"] is None
    assert shared["charge"]["sources"]["VIN"]["axes"]["victim_pF/GND"][1][0]>0
    menu = save("menu.json",shared)
    second = shared["order"][1]
    guide = run("--report",menu,"--handoff")
    assert guide["retained"] == shared["retained"] and guide["recommended"] is None
    assert guide["build"] and not guide["heat_coverage"]["board"]
    detail = run("--report",menu,"--variant",second)
    assert "net_loss_uW/GND" in detail["measurements"]
    assert detail["order"]==shared["order"][:2]
    # Exercise the archive launcher as well as the imported Python modules.
    # A dependency check in the launcher must not block the saved-file reader.
    archive = Path(sys.path[0])
    if archive.suffix==".pyz":
        import runpy
        from unittest.mock import patch
        for args,expected in [(["--handoff"],guide),(["--variant",second],detail)]:
            answer=StringIO()
            with (patch.object(sys,"argv",[str(archive),"--report",str(menu),*args]),
                  patch("importlib.metadata.version",side_effect=AssertionError("unexpected package lookup")),
                  redirect_stdout(answer)):
                launcher=runpy.run_path(str(archive),run_name="saved_reader")
                assert launcher["launch"]()==0
            assert json.loads(answer.getvalue())==expected
    charges = run(comparison,"--before",board,"--charge",sources,"--refine")
    response = charges["tests"]["VIN"]
    assert len(response["levels"]) == 3 and not charges["holds"]
    assert response["axes"]["victim_pF/GND"]["after"]["low"] > 0
    paired=run(changed,"--before",board,"--tradeoffs","--loads",loads,"--checks",checks,
               "--pitch",".25","--charge",sources,"--receipt",save("staged.json",receipt))
    assert paired["status"]=="screen_only" and paired["recommended"] is None
    assert paired["measurements"]==observed["measurements"]
    assert paired["staged"]["routes_matched"] and paired["staged"]["relative_to_before"]
    assert paired["charge"]["sources"]["VIN"]["axes"]["victim_pF/GND"]["ranges"][1][0]>0
    switched = save("switched.json",dict(baseline="input",loads=LOADS,checks=PWM,
                        pitch_mm=.25,boards=dict(input=str(board),trial=str(comparison))))
    choice = run("--portfolio", switched, "--next")
    assert choice["recommended"] == "trial"
    assert choice["switching"]["paired"]["layout_W"]["change"] == "lower"
    assert "linked_layout_W" in choice["switching"]["paired"]
    assert choice["switching"]["saved"]["VIN"]["pulse_leg_uW"][-1] > 0

    draft = root / "draft.kicad_pcb"
    draft.write_text(BOARD.format(tracks=""), encoding="utf-8")
    placed = root/"drawn"
    fixed = save("fixed.json",{"fixed":["J1"]})
    assert run(draft,"--sketch",fixed)["geometry"]["parts"]["U1"]["fixed"] is None
    cooling = save("cooling.json",COOLING)
    peers = save("peers.json",dict(fixed=["J1"],service=dict(suggest=True)))
    view = run(draft,"--sketch",peers,"--loads",loads,"--handoff")
    assert view["facts"]["fixed"]==["J1"] and "geometry" not in view["facts"]
    assert view["facts"]["loads_A"]==LOADS
    unconnected = save("open.json",run(draft,"--loads",loads,"--checks",checks,
                                       "--refine","--assist",expected=1))
    hold = run("--report",unconnected,"--handoff",expected=1)
    assert hold["connection_holds"]["split_nets"]==2 and "local" not in hold
    proof = save("hot.json",run(board,"--loads",loads,"--checks",cooling,
                                "--pitch",".25","--refine","--assist"))
    review = run("--report",proof,"--handoff","--priorities","thermal,loss")
    assert review["coverage"]["loaded_nets"]==2 and review["focus"]["group"]=="thermal"
    change = run(board,"--report",proof,"--spread","fin")
    assert change["verify"]["changed_driver"]=="VIN" and change["retain_input"]
    assert "edit" not in run(board,"--report",proof,"--spread","via",expected=1)
    first = save("pour.json",change["edit"])
    assert not run(board,"--loads",loads,"--checks",cooling,"--edit",first,"--preflight")["conflict_count"]
    receipt = run(draft,"--draft",save("drawing.json",DRAFT),"--checks",cooling,
                  "--loads",loads,"--stage",placed)
    assert receipt["ready"] and receipt["staged"] and not receipt["refilled"]
    assert receipt["routes"]["tracks"]["count"]==2
    routed = placed/receipt["board"]
    scored = run(routed,"--receipt",save("staged.json",receipt),"--loads",loads,
                 "--checks",cooling,"--pitch",".5","--refine")
    assert scored["staging_evidence"]["inputs_matched"]==["checks","loads"]
    assert scored["board_sha256"]==receipt["board_sha256"]
    assert not scored["connectivity"]["split_nets"] and not scored["connectivity"]["possible_shorts"]
    thermal = scored["checks"]["heat"]["board"]
    assert thermal["peak_board_C"]>25 and thermal["refinement"]["denser"]
    assert thermal["pin_sharing"]["status"]=="ok"
    assert thermal["pin_sharing"]["equal"]["mesh_sha256"]==thermal["mesh_sha256"]
    # The new centres are 9 mm apart. Only 8 mm separates the pad edges.
    exact = .0172e-3 * 8 / .035 * (1/.4+1/.5)
    assert abs(sum(r["loss_W"] for r in scored["results"].values())-exact)<1.e-6
    request = save("settle.json", {"fixed": ["J1"], "requested": {"U1": [12, 3, 0]}, "limit": 1})
    proposal = run(draft, "--settle", request, "--actions")["placement"]
    assert proposal["alternatives"][0]["place"] == {"U1": [12, 3, 0]}
    next_pose = run(draft, "--settle", request, "--next")
    assert next_pose["placement_id"] == proposal["alternatives"][0]["id"] and next_pose["split_nets"] == 2
    orientation = save("orientation.json", {"orientation": {"U1": {
        "side": "F", "angle_deg": 0, "confidence": "declared", "source": "fixture"}}})
    blocked = save("rotated.json", {"fixed": ["J1"], "requested": {"U1": [11, 4, 90]}, "limit": 1})
    stream = StringIO()
    with redirect_stdout(stream):
        assert cli([str(board), "--intent", str(orientation), "--settle", str(blocked), "--next"]) == 1
    result = json.loads(stream.getvalue())
    assert "trial" not in result and result["witness"]["kind"] == "orientation"
    feed = ["VIN", "J1.1", "U1.1"]
    loop = save("reversed.json", {"loops": {"drive": {"drive": [feed, ["GND", "J1.2", "U1.2"]]}}})
    stream = StringIO()
    with redirect_stdout(stream):
        assert cli([str(board), "--checks", str(loop), "--next"]) == 1
    assert "leg direction" in json.loads(stream.getvalue())["blocked_measurements"][0]["error"]
    assert all(p.read_bytes() == data for p, data in original.items())


def main():
    if not sys.flags.isolated or not __debug__:
        raise SystemExit("use python -I with assertions enabled")
    for dependency in ("haslam", "pcbnew", "ortools", "numba", "optuna"):
        assert find_spec(dependency) is None, dependency

    def block(event, params):
        if event in ("subprocess.Popen", "socket.connect", "os.system"):
            raise RuntimeError(event)
    sys.addaudithook(block)

    dist = distribution("haslam-review")
    entry, = dist.entry_points.select(group="console_scripts", name="haslam-review")
    with TemporaryDirectory() as directory:
        smoke(Path(directory), entry.load())
    print(f"haslam-review {dist.version} passed offline handoffs, spreading, netlist, switching, edit, staging, comparison, placement, drawing and thermal checks")


if __name__ == "__main__":
    main()
