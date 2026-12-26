# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Host restart delivery after the placer has already held a specialist."""
from collections import Counter
from pathlib import Path
import shutil

import pytest

from critical_fixtures import write_board
from haslam.board.kicad_file import load
from haslam.joint.stages import HaslamStages
from haslam.route import critical_write as writer


def _zone(role, dx, net="GND"):
    outer = [(dx, 103), (dx + 4, 103), (dx + 4, 107), (dx, 107)]
    hole = [(dx + 1, 104), (dx + 1, 105), (dx + 2, 105), (dx + 2, 104)]
    return writer.zone_sexpr(net, "F.Cu", [outer, hole], "haslam-pst:cell:buck:U1:" + role,
                            clearance=.2, min_thickness=.2, priority=3)


def _case(tmp_path):
    src = write_board(tmp_path / "input")
    inherited = _zone("vin", 106, "VIN")
    src.write_text(writer._insert(src.read_text(), [inherited]))
    resume = tmp_path / "resume.kicad_pcb"
    # Two pieces with a shared role are distinct physical zones.
    resume.write_text(writer._insert(src.read_text(), [_zone("gnd", 113), _zone("gnd", 120)]))
    return src, resume, HaslamStages(src, tmp_path / "work")


def test_restart_windows_respect_rigid_members_only_for_held_cells(tmp_path, monkeypatch):
    from haslam.stage import integrate
    _, resume, stages = _case(tmp_path)
    stages.opts["stage_modules"] = tmp_path
    offers = [(None, dict(source=dict(cell="cell:buck:" + ref), anchor=dict(ref=ref),
                          slots=[dict(ref=slot)]))
              for ref, slot in (("U1", "L1"), ("U10", "C1"))]
    monkeypatch.setattr(integrate, "load_modules", lambda files: offers)
    lay = stages.layout_from(resume)
    assert stages.stage_report["resume"]["pinned"] == ["L1", "U1"]
    parts = {p.ref: p for p in stages.geometry(lay)[0].values()}
    assert parts["L1"].locked and parts["U1"].locked and not parts["C1"].locked
    assert not stages._stage_mods


def test_resume_carries_each_specialist_piece_once_and_ignores_unrelated_additions(tmp_path):
    src, resume, stages = _case(tmp_path)
    lay = stages.layout_from(resume)
    routed = Path(lay.board)
    routed.write_text(writer._insert(routed.read_text(), [_zone("unknown", 130)]))
    output = tmp_path / "out.kicad_pcb"
    stages.finish(lay, output)
    expected = load(resume).zones
    got = load(output).zones
    assert len(expected) == len(load(src).zones) + 2
    assert Counter(z.uuid for z in got) == Counter(z.uuid for z in expected)
    actual = {z.uuid: z for z in got}
    for zone in expected:
        other = actual[zone.uuid]
        assert (zone.name, zone.net, zone.layers) == (other.name, other.net, other.layers)
        assert zone.outline.equals(other.outline)


@ pytest.mark.parametrize("change", ["missing", "duplicate", "outline", "net"])
def test_resume_rejects_changed_zone_without_overwriting_incumbent(tmp_path, change):
    _, resume, stages = _case(tmp_path)
    lay = stages.layout_from(resume)
    routed = Path(lay.board)
    text = routed.read_text()
    _, i, j = next(block for block in writer._blocks(text, ("zone",))
                   if "haslam-pst:cell:buck:U1:gnd" in text[block[1]:block[2]])
    original = text[i:j]
    block = {"missing": "", "duplicate": original + "\n" + original,
             "outline": original.replace(" 104)", " 104.2)"),
             "net": original.replace('"GND"', '"VIN"')}[change]
    assert block != original
    routed.write_text(text[:i] + block + text[j:])
    output = tmp_path / "incumbent.kicad_pcb"
    output.write_bytes(resume.read_bytes())
    with pytest.raises(ValueError):
        stages.finish(lay, output)
    assert output.read_bytes() == resume.read_bytes()


def test_resume_checks_circuit_identity_before_accepting_specialist_zones(tmp_path):
    _, resume, stages = _case(tmp_path)
    resume.write_text(resume.read_text().replace('(net "VIN")', '(net "CHANGED")'))
    with pytest.raises(ValueError):
        stages.layout_from(resume)


def test_resume_preserves_specialist_locks_and_frees_ordinary_routes(tmp_path, monkeypatch):
    from haslam.route import bridge

    _, resume, stages = _case(tmp_path)
    track, via, ordinary = (writer.new_uuid() for _ in range(3))
    writer.append_items(resume, resume, tracks=[
        ("GND", "F.Cu", .3, (113., 103.), (114., 103.), track, True),
        ("VIN", "F.Cu", .3, (106., 103.), (107., 103.), ordinary, False)],
        vias=[("GND", 114., 103., .6, .3, via, True)])
    lay = stages.layout_from(resume)

    def preserve_bridge_input(src, dst, **kw):
        shutil.copy2(src, dst)
        return {}

    monkeypatch.setattr(bridge, "route", preserve_bridge_input)
    routed = stages.route(lay, 0, seed=1, time_s=20.)
    output = tmp_path / "out.kicad_pcb"
    stages.finish(routed, output)
    for path in (routed.board, output):
        locks = {r["uuid"]: r["locked"] for r in writer.routing(path)}
        assert locks == {track: True, via: True, ordinary: False}

    from haslam.joint.feedback import Window
    from haslam.joint.ripup import plan_ripup

    window = Window(rect=(100., 100., 125., 110.), parts=())
    plan = plan_ripup(load(routed.board), window, set(), {}, {}, also={track, via},
                      fixed=stages._stage_locks)
    assert plan.remove == [ordinary]
    before = output.read_bytes()
    writer.edit(routed.board, routed.board, remove=[track])
    with pytest.raises(ValueError, match="locked specialist"):
        stages.finish(routed, output)
    assert output.read_bytes() == before


def test_finish_temporarily_locks_native_arcs_only(tmp_path, monkeypatch):
    from haslam.route import bridge

    _, resume, stages = _case(tmp_path)
    arc, track = writer.new_uuid(), writer.new_uuid()
    writer.append_items(resume, resume, tracks=[
        ("GND", "F.Cu", .3, (113., 103.), (115., 103.), arc, False, (114., 104.)),
        ("GND", "F.Cu", .3, (115., 103.), (116., 103.), track, False)])

    def bridge_route(src, dst, **kw):
        assert {r["uuid"]: r["locked"] for r in writer.routing(src)} == {arc: True, track: False}
        shutil.copy2(src, dst)
        return {"plane_escapes": {"stage_feeders": {"pending": 2, "attempts": []}}}

    monkeypatch.setattr(bridge, "route", bridge_route)
    routed = stages.route(stages.layout_from(resume), 1, seed=2, time_s=60., finish=True)
    assert routed.info["route"]["stage_feeders"] == {"pending": 2, "attempts": []}
    assert {r["uuid"]: r["locked"] for r in writer.routing(routed.board)} == {arc: False, track: False}
    assert next(t for t in load(routed.board).tracks if t.uuid == arc).mid == (114., 104.)
