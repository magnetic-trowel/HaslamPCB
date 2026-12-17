# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end tests on a two-net fixture board. Need KiCad 10; Freerouting optional."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from haslambench import adapters, prepare, report, runner, tools

FIXTURE = Path(__file__).parent / "fixtures" / "two_pads.kicad_pcb"


def _have(fn):
    try:
        fn()
        return True
    except tools.ToolError:
        return False


needs_kicad = pytest.mark.skipif(not (_have(tools.kicad_cli) and _have(tools.kicad_python)),
                                 reason="KiCad 10 not installed")
needs_fr = pytest.mark.skipif(not _have(tools.freerouting_cmd), reason="Freerouting not installed")


@pytest.fixture(scope="module")
def tasks(tmp_path_factory):
    root = tmp_path_factory.mktemp("haslam")
    src = root / "src"
    src.mkdir()
    shutil.copy2(FIXTURE, src / "two_pads.kicad_pcb")
    entry = dict(id="fixture", repo="https://example.invalid/r", commit="0" * 40,
                 pcb_path="two_pads.kicad_pcb", license="GPL-3.0-or-later", tags=["2layer"])
    fetched = {"kicad_pcb": str(src / "two_pads.kicad_pcb"), "pcb_sha256": "x"}
    rec = prepare.prepare_board(entry, fetched, root / "tasks")
    return root, rec


def _run(root, ad, **kw):
    run_dir = runner.run(root / "tasks", root / "results", ad, progress=lambda *_: None, **kw)
    return report.load_rows(run_dir)


@needs_kicad
def test_prepare(tasks):
    _, rec = tasks
    assert rec["qualified"] and rec["split"] == "A"
    assert rec["reference"]["stats"]["connections"] == 2
    assert rec["tasks"]["route"]["input_stats"]["tracks"] == 0
    assert rec["tasks"]["route"]["input_drc"]["unconnected"] == 2
    assert rec["tasks"]["route"]["input_stats"]["placement_hash"] == rec["reference"]["stats"]["placement_hash"]
    assert rec["tasks"]["place"]["input_stats"]["placement_hash"] != rec["reference"]["stats"]["placement_hash"]


@needs_kicad
def test_reference_and_noop(tasks):
    root, _ = tasks
    rows = {r["kind"]: r for r in _run(root, adapters.Reference(), kinds=("route", "place"), name="ref")}
    assert rows["route"]["score"]["clean"] and rows["route"]["score"]["wl_ratio"] == 1.0
    assert rows["place"]["score"]["legal"] and rows["place"]["score"]["hpwl_ratio"] == 1.0
    noop = _run(root, adapters.Noop(), name="noop")[0]["score"]
    assert noop["valid"] and not noop["clean"] and noop["completion"] == 0.0 and noop["unconnected"] == 2


@needs_kicad
def test_moving_parts_in_a_route_task_is_invalid(tasks):
    root, _ = tasks
    cheat = adapters.Command("sed 's/(at 120 105)/(at 121 105)/' {input} > {output}", name="cheat")
    s = _run(root, cheat, name="cheat")[0]["score"]
    assert not s["valid"] and not s["integrity"]["placement"] and not s["clean"]


@needs_kicad
def test_sub_micron_pose_change_is_within_the_placement_tolerance(tasks):
    """The place side lets an anchored part differ by 1 um (_same_pose); the route side compared an
    exact hash, so a joint output that rounded a locked pose passed placement and failed routing."""
    root, _ = tasks
    for dx, ok in (("120.0004", True), ("120.002", False)):
        nudge = adapters.Command(f"sed 's/(at 120 105)/(at {dx} 105)/' {{input}} > {{output}}", name=f"nudge{ok}")
        s = _run(root, nudge, name=f"nudge-{ok}")[0]["score"]
        assert s["integrity"]["placement"] == ok and s["integrity"]["untouched"] == ok and s["valid"] == ok, s


@needs_kicad
def test_unplaced_board_is_not_legal(tasks):
    root, _ = tasks
    s = _run(root, adapters.Noop(), kinds=("place",), name="noop-place")[0]["score"]
    assert s["valid"] and not s["legal"] and s["outside"] == 2


@needs_kicad
@needs_fr
def test_freerouting_routes_fixture(tasks):
    root, _ = tasks
    s = _run(root, adapters.Freerouting(), name="fr", timeout=300)[0]["score"]
    assert s["valid"] and s["clean"], s


@needs_kicad
@needs_fr
def test_probe_routes_the_rebuilt_placement(tasks):
    root, _ = tasks
    row = _run(root, adapters.Reference(), kinds=("place",), name="ref-probe", timeout=300,
               probe=adapters.Freerouting())[0]
    assert row["score"]["legal"], row["score"]
    p = row["probe"]["score"]
    assert p["valid"] and p["clean"], p


@needs_kicad
def test_rescore_rescores_saved_outputs(tasks):
    """A scoring fix is applied to a finished run without re-running the method."""
    import json
    from haslambench.score import SCORE_VERSION
    root, _ = tasks
    _run(root, adapters.Reference(), kinds=("route", "place"), name="ref-rescore")
    run_dir = root / "results" / "ref-rescore"
    for p in run_dir.glob("*/*/*/attempt-*/attempt.json"):  # as if scored by an older, wrong scorer
        row = json.loads(p.read_text())
        row["score"] = dict(valid=False, clean=False, legal=False)
        row["score_version"] = 0
        p.write_text(json.dumps(row))
    runner.rescore(run_dir)
    rows = {r["kind"]: r for r in report.load_rows(run_dir)}
    assert rows["route"]["score"]["clean"] and rows["place"]["score"]["legal"]
    assert all(r["score_version"] == SCORE_VERSION and r["rescored"][0]["from_version"] == 0
               for r in rows.values())
    assert json.loads((run_dir / "run.json").read_text())["rescored"][0]["attempts"] == 2
    runner.rescore(run_dir)  # already current: nothing is rescored again
    assert all(len(r["rescored"]) == 1 for r in report.load_rows(run_dir))


@needs_kicad
def test_command_probe_routes_the_rebuilt_placement(tasks):
    """An external router can score placements (--probe NAME --probe-command TEMPLATE); it runs
    sandboxed as a route method. This one returns the placement unrouted."""
    root, _ = tasks
    probe = adapters.Command("cp {input} {output}", name="copy-probe", kinds=("route",))
    row = _run(root, adapters.Reference(), kinds=("place",), name="ref-cmd-probe", probe=probe)[0]
    p = row["probe"]
    assert p["router"] == "copy-probe" and p["status"] == "ok", p
    assert p["adapter_meta"]["sandboxed"] and p["score"]["valid"] and not p["score"]["clean"], p


def _zone(net, uuid_):
    return f"""	(zone
		(net "{net}")
		(layer "B.Cu")
		(uuid "{uuid_}")
		(hatch edge 0.5)
		(connect_pads (clearance 0.25))
		(min_thickness 0.2)
		(fill yes (thermal_gap 0.5) (thermal_bridge_width 0.5))
		(polygon (pts (xy 101 101) (xy 129 101) (xy 129 109) (xy 101 109)))
	)
"""


@needs_kicad
def test_convert_gives_tied_zones_unique_uuids(tmp_path):
    """KiCad 10.0.7's zone filler deadlocks (polls forever at ~0% CPU) on overlapping zones of
    different nets with equal priority and equal uuid, as KiCad 4 boards' `(tstamp 0)` load.
    convert must break the tie so that DRC with --refill-zones finishes."""
    text = FIXTURE.read_text().rstrip()
    assert text.endswith(")")
    nil = "00000000-0000-0000-0000-000000000000"
    src = tmp_path / "tied.kicad_pcb"
    src.write_text(text[:-1] + _zone("N1", nil) + _zone("N2", nil) + ")\n")
    dst = tmp_path / "out" / "board.kicad_pcb"
    dst.parent.mkdir()
    conv = tools.run_ops("convert", src, dst)
    assert conv["zone_uuids_reassigned"] == 1 and conv["footprint_uuids_reassigned"] == 0
    assert dst.read_text().count(nil) == 1
    report = tools.run_drc(dst, tmp_path / "drc.json", timeout=120)
    assert "violations" in report


@needs_kicad
def test_place_fixed_reference_and_noop(tasks):
    """Two resistors and nothing mechanical: place-fixed is the place task, and the human
    placement is legal on it."""
    root, rec = tasks
    t = rec["tasks"]["place-fixed"]
    assert t["fixed_mech"] == [] and t["movable"] == rec["tasks"]["place"]["movable"]
    assert rec["roundtrip"]["place-fixed"]["ok"], rec["roundtrip"]
    rows = {r["kind"]: r for r in _run(root, adapters.Reference(), kinds=("place-fixed", "joint-fixed"),
                                       name="ref-fixed")}
    assert rows["place-fixed"]["score"]["legal"] and rows["place-fixed"]["score"]["hpwl_ratio"] == 1.0
    assert rows["joint-fixed"]["score"]["clean"], rows["joint-fixed"]["score"]
    s = _run(root, adapters.Noop(), kinds=("place-fixed",), name="noop-place-fixed")[0]["score"]
    assert s["valid"] and not s["legal"], s


@needs_kicad
def test_joint_task_reference_and_noop(tasks):
    root, _ = tasks
    ref = _run(root, adapters.Reference(), kinds=("joint",), name="ref-joint")[0]["score"]
    assert ref["valid"] and ref["legal"] and ref["clean"] and ref["wl_ratio"] == 1.0, ref
    noop = _run(root, adapters.Noop(), kinds=("joint",), name="noop-joint")[0]["score"]
    assert noop["valid"] and not noop["legal"] and not noop["clean"], noop


@needs_kicad
@needs_fr
def test_human_freerouting_joint_baseline(tasks):
    root, _ = tasks
    s = _run(root, adapters.HumanFreerouting(), kinds=("joint",), name="hfr-joint", timeout=300)[0]["score"]
    assert s["valid"] and s["legal"] and s["clean"], s


@needs_kicad
def test_placement_rotated_off_right_angles_is_not_a_foreign_change(tmp_path):
    """KiCad turns an fp_rect into an fp_poly when it rotates a footprint to a non-right
    angle; an honest rotation must still leave nothing foreign."""
    fixture = Path(__file__).parent / "fixtures" / "redteam.kicad_pcb"
    inp = tmp_path / "input.kicad_pcb"
    tools.run_ops("convert", fixture, inp)
    out = tmp_path / "output.kicad_pcb"
    script = tmp_path / "rotate.py"
    script.write_text(
        "import sys, pcbnew\n"
        "b = pcbnew.LoadBoard(sys.argv[1])\n"
        "free = [f for f in b.GetFootprints() if not f.IsLocked()\n"
        "        and not any(g.GetLayer() == pcbnew.Edge_Cuts for g in f.GraphicalItems())]\n"
        "for f, a in zip(free, (45, -135, 30, 12.5)):\n"
        "    f.SetOrientationDegrees(a)\n"
        "b.Save(sys.argv[2])\n")
    subprocess.run([*tools.kicad_python(), str(script), str(inp), str(out)], check=True,
                   capture_output=True)
    tr = tools.run_ops("transplant-placement", out, inp, tmp_path / "dst.kicad_pcb", inp)
    assert tr["foreign"]["count"] == 0, tr["foreign"]


_FP_LINES = ['(fp_line (start 1.469999 14.17) (end 2.49 14.17) (stroke (width 0.127) (type solid)) (layer "Cmts.User") (uuid "a1"))',
             '(fp_line (start 1.47 16.17) (end 2.49 16.17) (stroke (width 0.127) (type solid)) (layer "Cmts.User") (uuid "a2"))',
             '(fp_circle (center 0 0) (end 0.5 0) (stroke (width 0.1) (type solid)) (layer "F.SilkS") (uuid "a3"))']


def _fp_board(items, at="(at 10 20 37.5)"):
    body = " ".join(items)
    return (f'(kicad_pcb (version 20241229) (footprint "L:F" (layer "F.Cu") (uuid "f0000000-0000-0000-0000-000000000001") '
            f'{at} {body} (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (uuid "p1"))))')


@needs_kicad
def test_foreign_compares_footprint_graphics_in_any_order(tmp_path):
    """KiCad saves a footprint's graphics sorted by geometry: after a rotation to an arbitrary angle and
    back, a coordinate 1 nm off reorders them. Reordered but equal (within COORD_TOL) is no change;
    a moved, added, removed or altered graphic still is."""
    moved = _FP_LINES[1].replace("16.17)", "16.27)", 1)
    width = _FP_LINES[2].replace("width 0.1", "width 0.2")
    layer = _FP_LINES[2].replace('"F.SilkS"', '"B.SilkS"')
    cases = dict(
        reordered=(_fp_board([_FP_LINES[1].replace("1.47 ", "1.470001 "), _FP_LINES[2], _FP_LINES[0]]), 0),
        moved=(_fp_board([_FP_LINES[0], moved, _FP_LINES[2]]), 1),
        moved_and_reordered=(_fp_board([moved, _FP_LINES[2], _FP_LINES[0]]), 1),
        altered=(_fp_board([_FP_LINES[2].replace("(end 0.5 0)", "(end 0.6 0)"), _FP_LINES[0], _FP_LINES[1]]), 1),
        width=(_fp_board([_FP_LINES[0], _FP_LINES[1], width]), 1),
        layer=(_fp_board([_FP_LINES[1], _FP_LINES[0], layer]), 1),
        added=(_fp_board(_FP_LINES + [_FP_LINES[0].replace("2.49", "3.49")]), 1),
        duplicated=(_fp_board(_FP_LINES + [_FP_LINES[0]]), 1),
        removed=(_fp_board(_FP_LINES[1:]), 1),
        swapped_for_copy=(_fp_board([_FP_LINES[0], _FP_LINES[0], _FP_LINES[2]]), 1),
        footprint_moved=(_fp_board([_FP_LINES[2], _FP_LINES[1], _FP_LINES[0]], at="(at 10 21 37.5)"), 1),
    )
    (tmp_path / "cases.json").write_text(json.dumps({k: v[0] for k, v in cases.items()}))
    script = tmp_path / "foreign.py"
    script.write_text(
        "import json, sys\n"
        f"sys.path.insert(0, {str(Path(tools.ops_script()).parent)!r})\n"
        "import pcbnew_ops as P\n"
        "cases = json.load(open(sys.argv[1]))\n"
        "base = sys.argv[2]\n"
        "res = {k: P._foreign(v, base)['count'] for k, v in cases.items()}\n"
        "open(sys.argv[3], 'w').write(json.dumps(res))\n")
    res = tmp_path / "res.json"
    subprocess.run([*tools.kicad_python(), str(script), str(tmp_path / "cases.json"), _fp_board(_FP_LINES), str(res)],
                   check=True, capture_output=True)
    got = json.loads(res.read_text())
    assert got == {k: v[1] for k, v in cases.items()}


def test_covered_micro_arcs(tmp_path):
    def arc(x, y, uid):
        return (f'\t(arc (start {x} {y}) (mid {x + 0.0000003} {y + 0.0000004}) (end {x + 0.0000006} {y}) '
                f'(width 0.1) (layer "F.Cu") (net 1) (uuid "{uid}"))\n')
    text = FIXTURE.read_text()
    cut = text.rindex(")")
    covered = ["55555555-5555-5555-5555-555555555551", "55555555-5555-5555-5555-555555555552"]
    text = (text[:cut] + arc(109.2, 105, covered[0]) + arc(114, 107, covered[1])  # on R1 pad 1; on a track
            + arc(115, 108.5, "55555555-5555-5555-5555-555555555553")  # alone: it is copper
            + arc(109.6, 105, "55555555-5555-5555-5555-555555555554")  # half off the pad edge
            + text[cut:])
    pcb = tmp_path / "b.kicad_pcb"
    pcb.write_text(text)
    res = tools.run_ops("covered-micro-arcs", pcb)
    assert res["candidates"] == 4 and sorted(res["covered"]) == covered


@needs_kicad
def test_prepare_is_deterministic_for_boards_without_uuids(tmp_path):
    """KiCad invents a uuid on load for every object a file stores none for (KiCad 5/6 boards,
    generated files). prepare seeds KiCad's generator from the file's sha256 (task spec 10), so
    the same source bytes give byte-identical task files, and the uuids a source does store are
    kept."""
    import re

    text = re.sub(r'\s*\(uuid "[^"]+"\)', "", FIXTURE.read_text())
    keep = "11111111-1111-1111-1111-111111111111"  # R1's own uuid stays in the source
    text = text.replace('(footprint "test:R"', f'(footprint "test:R" (uuid "{keep}")', 1)
    assert text.count("(uuid") == 1
    files = []
    for run in ("a", "b"):
        src = tmp_path / run / "src" / "old.kicad_pcb"  # different paths, same bytes
        src.parent.mkdir(parents=True)
        src.write_text(text)
        entry = dict(id="nouuid", repo="https://example.invalid/r", pcb_path="old.kicad_pcb")
        rec = prepare.prepare_board(entry, {"kicad_pcb": str(src), "pcb_sha256": "x"}, tmp_path / run / "tasks")
        assert rec["task_spec"] == prepare.TASK_SPEC
        tdir = tmp_path / run / "tasks" / "nouuid"
        files.append({str(p.relative_to(tdir)): p.read_bytes() for p in sorted(tdir.rglob("*.kicad_pcb"))})
    assert files[0].keys() == files[1].keys() and len(files[0]) >= 4
    for name in files[0]:
        assert files[0][name] == files[1][name], name
    ref = files[0]["reference/board.kicad_pcb"].decode()
    assert keep in ref and ref.count("(uuid") > 10


# Copper graphics on N1 drawn for the human placement: a path of three touching rectangles from
# R1's pad 1 (109.2, 105) to R2's pad 1 (119.2, 105), clear of the N2 pads and tracks.
_N1_PATH = [("108.9 104.6", "109.5 108", "c1000000-0000-0000-0000-000000000001"),
            ("108.9 107.4", "119.5 108", "c1000000-0000-0000-0000-000000000002"),
            ("118.9 104.6", "119.5 108", "c1000000-0000-0000-0000-000000000003")]
# copper of R1 alone (an antenna on its pad 1), apart from the path; it overlaps pad 1 (108.8..109.6 x
# 104.5..105.5) only at its corner, away from the pad's centre
_N1_ANTENNA = ("105 104.2", "108.9 104.55", "c3000000-0000-0000-0000-000000000001")
# a plate on N2 that touches no pad (an electrode a track reaches)
_N2_PLATE = ("125 101", "128 102", "c2000000-0000-0000-0000-000000000001")


def _cu_rect(a, b, u, net):
    return (f'\t(gr_rect (start {a}) (end {b}) (stroke (width 0) (type solid)) (fill yes) (layer "F.Cu") '
            f'(net {net}) (uuid "{u}"))\n')


def _with_copper(text, lock=None, plate=True):
    body = "".join(_cu_rect(a, b, u, 1) for a, b, u in _N1_PATH + [_N1_ANTENNA])
    body += _cu_rect(*_N2_PLATE, 2) if plate else ""
    if lock:
        text = text.replace(f'(property "Reference" "{lock}"', f'(locked yes) (property "Reference" "{lock}"', 1)
    text = text.rstrip()
    return text[:-1] + body + ")\n"


_PAD_OF = """import json, sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
out = {}
for f in b.GetFootprints():
    for p in f.Pads():
        if p.m_Uuid.AsString() == sys.argv[2]:
            q = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(q, pcbnew.F_Cu, 0, 1000, pcbnew.ERROR_INSIDE)
            bb = q.BBox()
            fx, fy = f.GetPosition().x, f.GetPosition().y
            f.BuildCourtyardCaches()
            cy = f.GetCourtyard(pcbnew.F_CrtYd)
            cb = cy.BBox()
            out = dict(cy_outlines=cy.OutlineCount(), cy_left=(cb.GetLeft() - f.GetPosition().x) / 1e6,
                       cy_right=(cb.GetRight() - f.GetPosition().x) / 1e6, ref=f.GetReference(), number=p.GetNumber(), net=p.GetNetname(), area=q.Area() / 1e12,
                       layers=[b.GetLayerName(l) for l in p.GetLayerSet().Seq()], rot=f.GetOrientationDegrees(),
                       box=[(bb.GetLeft() - fx) / 1e6, (bb.GetTop() - fy) / 1e6, (bb.GetRight() - fx) / 1e6,
                            (bb.GetBottom() - fy) / 1e6])
print(json.dumps(out))
"""


def _pad_of(tmp_path, board, uuid_):
    script = tmp_path / "pad_of.py"
    script.write_text(_PAD_OF)
    r = subprocess.run([*tools.kicad_python(), str(script), str(board), uuid_], check=True, capture_output=True,
                       text=True)
    return json.loads([ln for ln in r.stdout.splitlines() if ln.startswith("{")][-1])


@needs_kicad
@pytest.mark.parametrize("lock,dropped,courtyard", [(None, 3, True), ("R2", 0, True), (None, 3, False)])
def test_place_inputs_strip_copper_drawn_for_the_human_placement(tmp_path, lock, dropped, courtyard):
    """Task spec 12: net-carrying copper graphics joining pads of two or more footprints the task
    moves are routing of the human placement and leave with it (left behind, a converter's
    switch-node polygon stays where the human put the converter, unreachable from its pads).
    Copper touching one moved footprint alone (an antenna) becomes a pad of that footprint, so it
    moves with the part. A group touching a footprint that stays (locked) and a plate touching no
    pad stay on the board; strip-routing --placement-copper (the round trip's human placement)
    does the same. A part that draws no courtyard keeps none (a placer models it by its body and
    pads, with the courtyard excess it gives such a part)."""
    src = tmp_path / "src.kicad_pcb"
    text = FIXTURE.read_text()
    if not courtyard:
        text = "".join(ln for ln in text.splitlines(keepends=True) if '(layer "F.CrtYd")' not in ln)
    src.write_text(_with_copper(text, lock))
    path = {u for *_, u in _N1_PATH}
    ant = _N1_ANTENNA[2]
    for op, flags in (("strip-placement", ()), ("strip-routing", ("--placement-copper",))):
        dst = tmp_path / f"{op}.kicad_pcb"
        res = tools.run_ops(op, src, dst, *flags)
        text = dst.read_text()
        assert res["placement_copper"] == dropped and res["folded_copper"] == 1, (op, res)
        assert _N2_PLATE[2] in text, op
        assert sum(u in text for u in path) == 3 - dropped, op
        assert text.count(ant) == 1, op   # the antenna's uuid names the pad now, no board graphic
        pad = _pad_of(tmp_path, dst, ant)
        assert pad["ref"] == "R1" and pad["number"] == "1" and pad["net"] == "N1" and pad["layers"] == ["F.Cu"], pad
        # its copper, one polygon: the antenna (3.9 x 0.35 mm) and pad 1's own 0.8 x 1 mm copper,
        # overlapping by 0.1 x 0.05 mm (the anchor lies inside pad 1)
        assert pad["area"] == pytest.approx(3.9 * 0.35 + 0.8 * 1 - 0.1 * 0.05, abs=1e-3), pad
        # R1 at (110, 105) in the human placement, staged off-board by strip-placement: either way
        # the antenna starts 5 mm left of R1, as drawn: it moved with the part
        assert pad["box"][0] == pytest.approx(-5, abs=1e-3) and pad["rot"] == 0, pad
        if not courtyard:
            assert pad["cy_outlines"] == 0, pad
            continue
        # R1's courtyard (-1.5..1.5 mm, drawn 0.05 mm wide) grew to enclose the antenna, as one outline
        assert pad["cy_outlines"] == 1 and pad["cy_left"] == pytest.approx(-5, abs=0.05 + 1e-3), pad
        assert pad["cy_right"] == pytest.approx(1.5, abs=0.05 + 1e-3), pad
    res = tools.run_ops("strip-routing", src, tmp_path / "plain.kicad_pcb")
    text = (tmp_path / "plain.kicad_pcb").read_text()
    assert res["placement_copper"] == 0 and res["folded_copper"] == 0
    assert all(u in text for u in path | {ant})


# copper of R1 alone that runs from its pad 1 up and along the top edge past R2 to the right edge (a trace
# from a module's pad to its antenna connector): R1 with it spans 21 x 6 mm of the 30 x 10 mm board
_N1_TRACE = [("108.9 100.5", "109.2 104.6", "c4000000-0000-0000-0000-000000000001"),
             ("108.9 100.5", "129.5 100.9", "c4000000-0000-0000-0000-000000000002")]


@needs_kicad
@pytest.mark.parametrize("lock,folded", [("R2", 0), (None, 2)])
def test_place_inputs_keep_copper_that_leaves_its_part_no_spot(tmp_path, lock, folded):
    """Copper of one moved part is folded into it only if the part with it still has a spot on the board clear of
    the parts that stay. With R2 locked mid-board, R1 and its trace (21 x 6 mm) fit nowhere beside R2 (18.5 mm
    to its left, 3.5 mm above and below it), so the trace stays on the board at the human's position, as base
    keeps it; with R2 free to move, the trace folds into R1."""
    src = tmp_path / "src.kicad_pcb"
    text = FIXTURE.read_text()
    if lock:
        text = text.replace(f'(property "Reference" "{lock}"', f'(locked yes) (property "Reference" "{lock}"', 1)
    text = text.rstrip()
    src.write_text(text[:-1] + "".join(_cu_rect(a, b, u, 1) for a, b, u in _N1_TRACE) + ")\n")
    dst = tmp_path / "input.kicad_pcb"
    res = tools.run_ops("strip-placement", src, dst)
    out = dst.read_text()
    assert res["folded_copper"] == folded and res["placement_copper"] == 0, res
    if folded:
        assert _N1_TRACE[0][2] in out and _N1_TRACE[1][2] not in out   # one pad, named by the first shape
    else:
        assert all(u in out for *_, u in _N1_TRACE)
        assert out.count("gr_rect") - text.count("gr_rect") == 2   # both still board graphics


@needs_kicad
@pytest.mark.parametrize("spreads,dropped,folded", [(False, 1, 0), (True, 0, 1)])
def test_place_inputs_strip_copper_tying_terminals_of_one_part(tmp_path, spreads, dropped, folded):
    """Copper of one part that only ties two of its terminals of one net (a ground pin to the
    exposed pad) lies between them: a router can make that connection, so it is routing and
    leaves with the human placement. The same copper reaching past the terminals (a heat
    spreader) is part of the part and folds into it."""
    text = FIXTURE.read_text().replace(
        '(pad "2" smd rect (at 0.8 0) (size 0.8 1) (layers "F.Cu") (net 2 "N2") (uuid "22222222-2222-2222-2222-222222222226"))',
        '(pad "2" smd rect (at 0.8 0) (size 0.8 1) (layers "F.Cu") (net 2 "N2") (uuid "22222222-2222-2222-2222-222222222226"))\n'
        '\t\t(pad "3" smd rect (at 0 0.75) (size 0.3 0.3) (layers "F.Cu") (net 2 "N2") (uuid "22222222-2222-2222-2222-222222222227"))')
    # R2 at (120, 105): from pad 3 (120, 105.75) to pad 2 (120.8, 105), 0.1 mm wide; spreading, it
    # runs on 2 mm past pad 2
    end = "122.8 103.125" if spreads else "120.8 105"
    tie = (f'\t(gr_line (start 120 105.75) (end {end}) (stroke (width 0.1) (type solid)) (layer "F.Cu") '
           f'(net 2) (uuid "c4000000-0000-0000-0000-000000000001"))\n')
    src = tmp_path / "src.kicad_pcb"
    src.write_text(text.rstrip()[:-1] + tie + ")\n")
    res = tools.run_ops("strip-placement", src, tmp_path / "out.kicad_pcb")
    assert res["placement_copper"] == dropped and res["folded_copper"] == folded, res


@needs_kicad
@pytest.mark.parametrize("path", [True, False])
def test_place_tasks_with_placement_copper_qualify(tmp_path, path):
    """The stripped and folded shapes are stripped and folded in the human placements too, so the
    human layout still scores as a valid, legal placement of the place and place-fixed inputs, and
    the human references the runner gives (Reference adapter) match the inputs. A joint task's
    human layout folds the antenna; the path between R1 and R2 is human routing drawn as board
    graphics, which a joint task's scorer does not take as routing (a foreign change)."""
    src = tmp_path / "src" / "cu.kicad_pcb"
    src.parent.mkdir()
    text = _with_copper(FIXTURE.read_text(), plate=False)
    if not path:
        text = "\n".join(ln for ln in text.splitlines() if not any(u in ln for *_, u in _N1_PATH)) + "\n"
    src.write_text(text)
    entry = dict(id="cu", repo="https://example.invalid/r", pcb_path="cu.kicad_pcb")
    rec = prepare.prepare_board(entry, {"kicad_pcb": str(src), "pcb_sha256": "x"}, tmp_path / "tasks")
    assert rec["human_clean"], rec["reference"]["drc"]
    for kind in ("place", "place-fixed"):
        assert rec["tasks"][kind].get("placement_copper", 0) == (3 if path else 0), rec["tasks"][kind]
        assert rec["tasks"][kind]["folded_copper"] == 1, rec["tasks"][kind]
    assert "placement_copper" not in rec["tasks"]["route"] and "folded_copper" not in rec["tasks"]["route"]
    tdir = tmp_path / "tasks" / "cu"
    for kind in ("place", "place-fixed"):
        text = (tdir / kind / "input" / "board.kicad_pcb").read_text()
        assert not any(u in text for *_, u in _N1_PATH) and "smd custom" in text
        # KiCad takes the folded pad as a valid custom pad (one polygon)
        assert "padstack_invalid" not in rec["tasks"][kind]["input_drc"]["errors_by_type"], rec["tasks"][kind]
    route = (tdir / "route" / "input" / "board.kicad_pcb").read_text()
    assert all(u in route for *_, u in [_N1_ANTENNA] + (_N1_PATH if path else []))
    assert rec["qualified"] and rec["roundtrip"]["place"]["ok"] and rec["roundtrip"]["place-fixed"]["ok"], rec["roundtrip"]
    rd = runner.run(tmp_path / "tasks", tmp_path / "results", adapters.Reference(),
                    kinds=("place", "place-fixed", "joint", "joint-fixed"), progress=lambda *_: None)
    rows = {r["kind"]: r["score"] for r in report.load_rows(rd)}
    for kind in ("place", "place-fixed"):
        assert rows[kind]["valid"] and rows[kind]["legal"], (kind, rows[kind])
    for kind in ("joint", "joint-fixed"):
        s = rows[kind]
        if path:
            assert not s["valid"] and s["place_foreign"]["by_kind"] == {"gr_rect": 3}, (kind, s["place_foreign"])
        else:
            assert s["valid"] and s["legal"] and s["clean"], (kind, s)
