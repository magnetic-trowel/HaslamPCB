# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.build: one StageSet, two writers (the elastic spec and the bridge's role-based module)."""
import json
from pathlib import Path

import pytest

from haslam import module as M
from haslam.board import transform as T
from haslam.board.kicad_file import load
from haslam.stage import build as SB

REPO = Path(__file__).resolve().parents[2]
BUCK = REPO / "tools/research/routing/power_width_bench/boards/obd_u301/obd_u301.kicad_pcb"   # a bench board with a commutation cell


def _cell(b):
    from haslam.circuit.brief import build
    return next(s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell")


def _spec(stage_board, shift=0.0, quote_W=0.5):
    """An elastic spec of the board's first stage drawn from its board: every member at its board pose in the anchor's frame,
    a square of switch-node copper and one via."""
    from haslam.stage.copper import stage_info
    from haslam.stage.macro import stage_anchor
    b = load(str(stage_board))
    cell = _cell(b)
    info = stage_info(b, cell)
    anchor = next(fp for fp in b.footprints if fp.uuid == stage_anchor(cell))
    parts = {}
    for fp in info["fps"]:
        x, y = T.to_local(fp.x, fp.y, anchor.x, anchor.y, anchor.rot, anchor.side)
        parts[fp.ref] = [x + shift, y, (fp.rot - anchor.rot) % 360.0, "F" if fp.side == anchor.side else "B"]
    sq = [[1.0, 1.0], [3.0, 1.0], [3.0, 3.0], [1.0, 3.0]]
    return dict(schema=SB.SCHEMA, ext=SB.EXT, name=f"stage:{anchor.ref}", anchor=dict(ref=anchor.ref, lib_id=anchor.lib_id),
                cells=[cell["id"]], parts=parts, roles={info["sw"]: "sw", info["gnd"]: "gnd"},
                copper=[dict(net=info["sw"], layers=["F.Cu"], outline=sq, holes=[], kind="fill", priority=0)],
                vias=[dict(net=info["gnd"], x=2.0, y=-2.0, size=0.6, drill=0.3)], ports=[],
                quotes={cell["id"]: dict(quote_W=quote_W)},
                thermal=dict(state="estimated", excess_K=-3.0),
                source=dict(board=str(stage_board), stage_board=str(stage_board)))


def _output(tmp_path, module):
    out = tmp_path / "board.k.json"
    out.write_text(json.dumps(dict(board=str(BUCK), modules=[module], failed=[], seconds=1.0)))
    (tmp_path / "board.k.work").mkdir()
    (tmp_path / "board.k.work" / "operating.json").write_text(json.dumps(dict(facts={"cells": {}})))
    return out


def test_elastic_writer_returns_what_the_synthesis_wrote(tmp_path):
    m = _spec(BUCK)
    portfolio = dict(_spec(BUCK, quote_W=0.4), portfolio_record=True)
    m["alternatives"] = [dict(parts=_spec(BUCK, shift=0.1)["parts"], quotes={"c": dict(quote_W=0.7)},
                              source=dict(stage_board=str(BUCK))), portfolio]
    S = SB.stage_set(_output(tmp_path, m))
    st, = S.stages
    assert len(st.variants) == 3 and S.facts == {"cells": {}}
    assert SB.to_elastic(st) == m
    # an ordinary alternative replaces only what it carries; a portfolio record is whole
    assert st.variants[1].spec["copper"] == m["copper"] and st.variants[1].vector["W.stage"] == 0.7
    assert st.variants[2].vector["W.stage"] == 0.4


def test_vector_holds_only_what_was_measured():
    v = SB.vector(dict(quotes={"a": dict(quote_W=0.2), "b": dict(quote_W=0.3)},
                       thermal=dict(state="estimated", excess_K=2.5),
                       dc_screen=dict(results=[dict(state="nominal", rise_K=5.0, max_via_util=0.2),
                                               dict(state="unresolved", rise_K=99.0)])))
    from haslam.route.critical_modules import DT_MAX_K
    assert v == {"W.stage": pytest.approx(0.5), "exceed.thermal_K": 2.5,
                 "u.dc": pytest.approx(max(5.0 / DT_MAX_K, 0.2))}
    assert SB.vector(dict(quotes={"a": dict(quote_W=None)}, thermal=dict(state="unresolved"))) == {}


def test_module_writer_holds_the_same_layout_on_the_board(tmp_path):
    S = SB.stage_set(_output(tmp_path, _spec(BUCK)))
    st, = S.stages
    m = SB.to_module(st, 0)
    f = tmp_path / "v0.module.json"
    f.write_text(json.dumps(m))
    M.load(f)
    assert m["source"]["cell"] == st.cells[0] and m["objectives"] == ["watts"] and m["values"] == [0.5]
    assert m["judged"]["stage_W"] == 0.5 and m["judged"]["vector"]["exceed.thermal_K"] == 0.0
    assert {s["ref"] for s in m["slots"]} == set(st.members) - {st.anchor}
    assert m["copper"][0]["net"] == "sw" and m["vias"][0]["net"] == "gnd"
    plan = M.plan(load(str(BUCK)), m, st.anchor)
    assert not plan["unmatched"] and len(plan["slots"]) == len(m["slots"])


def test_menu_modules_pass_through_unchanged(tmp_path):
    S = SB.stage_set(_output(tmp_path, _spec(BUCK)))
    m = SB.to_module(S.stages[0], 0)
    menu = tmp_path / "menu"
    menu.mkdir()
    (menu / "a.module.json").write_text(json.dumps(m))
    S2 = SB.from_menu(menu, BUCK)
    st, = S2.stages
    assert st.cells == [m["source"]["cell"]] and SB.to_module(st, 0) == m
    files, skipped = SB.write_modules(S2, tmp_path / "out", log=lambda *_: None)
    assert not skipped and [json.loads(Path(f).read_text()) for f in files] == [m]


def test_a_variant_without_its_board_is_reported_not_written(tmp_path):
    spec = _spec(BUCK)
    spec["source"]["stage_board"] = str(tmp_path / "gone.kicad_pcb")
    S = SB.stage_set(_output(tmp_path, spec))
    files, skipped = SB.write_modules(S, tmp_path / "out", log=lambda *_: None)
    assert files == [] and "no stage board" in skipped[0][1]


def test_the_written_set_is_not_the_placers_folder(tmp_path):
    """joint.cli writes the StageSet into the run's work folder, and the placer copies the variants it places into a
    folder of its own there (integrate.placer_dir): the two must differ, or the copy is onto itself."""
    from haslam.stage import integrate as SI
    S = SB.stage_set(_output(tmp_path, _spec(BUCK)))
    files, _ = SB.write_modules(S, tmp_path / "wd" / SB.SET_DIR, log=lambda *_: None)
    d = SI.placer_dir(files[:1], tmp_path / "wd")
    assert [p.name for p in d.iterdir()] == [Path(files[0]).name]


def test_held_copper_is_named_as_the_stage_copper_the_hold_lifts(tmp_path):
    """Every zone of a written module carries haslam.stage.copper.STAGE_ZONE_PREFIX: the hold raises only such zones
    above the board's own (a tie in priority with an overlapping board zone makes the result invalid)."""
    from haslam.stage.copper import STAGE_ZONE_PREFIX
    S = SB.stage_set(_output(tmp_path, _spec(BUCK)))
    m = SB.to_module(S.stages[0], 0)
    assert m["copper"] and all(z["name"].startswith(STAGE_ZONE_PREFIX) for z in m["copper"])
