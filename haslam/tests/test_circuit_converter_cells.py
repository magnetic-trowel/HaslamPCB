# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Converter ownership is distinct from physical commutation-loop identity."""
from copy import deepcopy

import pytest

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.circuit.structures import converter_cells
from hotloop_fixtures import write_extbb_board


def _leg(kind, **kwargs):
    side = 1 if kind == "buck" else 2
    leg = {"kind": "commutation_cell", "topology": "buck_boost_4switch", "class": kind,
           "id": f"cell:{kind}:U7", "controller": "u", "inductor": "l", "integrated_switches": True,
           "rail": "BAT" if side == 1 else "BUS", "gnd": "G", "sw": f"SW{side}",
           "caps": [f"C{side}"], "bootstrap_cap": f"B{side}"}
    return {**leg, **kwargs}


def _brief(*cells):
    return {"parts": {"u": {"ref": "U7"}, "l": {"ref": "L4"}}, "structures": list(cells)}


def test_four_switch_pair_has_one_owner_but_keeps_two_physical_loops():
    a, b = _leg("buck"), _leg("boost")
    brief = _brief({"kind": "victim"}, b, a)
    old = deepcopy(brief)
    converter, = converter_cells(brief)
    assert brief == old
    assert converter["class"] == "buck_boost_4switch"
    assert converter["id"] == "cell:buck_boost_4switch:U7"
    assert converter["leg_ids"] == [a["id"], b["id"]]
    assert [converter[x] for x in ("vin", "sw", "sw_out", "vout", "gnd")] == ["BAT", "SW1", "SW2", "BUS", "G"]
    assert converter["input_caps"] == ["C1"] and converter["output_caps"] == ["C2"]
    assert converter["bootstrap_caps"] == ["B1", "B2"]


@ pytest.mark.parametrize("other", [[], [_leg("buck")], [_leg("boost", sw="SW1")],
                                  [_leg("boost", gnd="other")], [_leg("boost", vin="BUS")],
                                  [_leg("boost", integrated_switches=False)], [_leg("boost"), _leg("boost")]])
def test_incomplete_or_contradictory_legs_do_not_fall_through_to_single_switch(other):
    row, = converter_cells(_brief(_leg("buck"), *other))
    assert row["class"] == "buck_boost_4switch" and row["reason"]
    assert "sw" not in row


@ pytest.mark.parametrize("field", ["controller", "inductor"])
def test_no_pair_without_shared_winding_and_controller(field):
    cells = converter_cells(_brief(_leg("buck"), _leg("boost", **{field: "other"})))
    assert len({c["id"] for c in cells}) == 2
    assert all(c.get("reason") for c in cells)


def test_ordinary_cells_are_unmodified_even_when_adjacent():
    a, b = _leg("buck", topology="buck"), _leg("boost", topology="boost")
    assert converter_cells(_brief(a, b)) == [a, b]


def test_integrated_reversed_winding_and_numbered_pin_functions(tmp_path, monkeypatch):
    import critical_fixtures as cf
    wiring = {("U1", "1"): ("+3V3", "PVOUT_1", "power_out"),
              ("U1", "5"): ("B", "SW2_5", "output"), ("U1", "6"): ("A", "SW1_6", "output"),
              ("L1", "1"): ("B", "", "passive"), ("L1", "2"): ("A", "", "passive")}
    parts = []
    for ref, val, lib, x, y, angle, pads, size in cf.PARTS:
        changed = []
        for pin, net, *shape, fn, typ in pads:
            net, fn, typ = wiring.get((ref, pin), (net, fn, typ))
            changed.append((pin, net, *shape, fn, typ))
        parts.append((ref, "BB4SW0" if ref == "U1" else val, lib, x, y, angle, changed, size))
    monkeypatch.setattr(cf, "PARTS", parts)
    board = load(str(cf.write_board(tmp_path)))
    brief = build(board, facts=False)
    row, = converter_cells(brief)
    assert row["integrated_switches"] and row["leg_ids"] == ["cell:buck:U1", "cell:boost:U1"]
    assert (row["vin"], row["sw"], row["sw_out"], row["vout"]) == ("VIN", "A", "B", "+3V3")
    from haslam.stage import commutation, dispatch, rail_search, switching
    import numpy as np
    cell,=dispatch.recognize(board)
    assert cell["reason"] is None and cell["leg_ids"]==row["leg_ids"]
    assert commutation.switch_nodes(cell)==("A","B")
    assert rail_search.domains([cell])["GND"]=={"VIN","+3V3","A","B"}
    assert {path[0][1] for path in commutation.cycles(board,cell)}=={"VIN","+3V3"}
    drive,_=switching.terminals(board,cell)
    assert set(drive)==set(cell["nets"].values())
    for terms in drive.values():
        np.testing.assert_allclose(sum(terms.values()),[0,0],atol=1e-12)
    np.testing.assert_allclose(drive["A"]["L1.2"],[-1,-1])
    np.testing.assert_allclose(drive["B"]["L1.1"],[1,1])
    assert any(i[0]*i[1]<0 for i in drive["GND"].values())


def test_stencil_apertures_are_not_electrical_pins():
    from types import SimpleNamespace as NS
    from haslam.stage.converter import layout_pads
    stencil=NS(number="",net="",layers=["F.Paste"])
    copper=NS(number="",net="",layers=["F.Cu","F.Paste"])
    hole=NS(number="",net="",layers=["F.Paste"],drill=.5)
    mask=NS(number="",net="",layers=["F.Mask"])          # over a power transistor's drain tab, with the stencil
    both=NS(number="",net="",layers=["F.Mask","F.Paste"])
    tab=NS(number="5",net="SW",layers=["F.Cu"])
    f=NS(pads=[stencil,copper,hole,mask,both,tab])
    assert layout_pads(f)==[copper,hole,tab] and len(f.pads)==6


def test_external_switch_pair_retains_both_fet_banks(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_CELLS_EXTBB", "1")
    board = load(str(write_extbb_board(tmp_path, pin_names=True)))
    brief = build(board, facts=False)
    row, = converter_cells(brief)
    assert not row["integrated_switches"]
    assert {k: brief["parts"][v]["ref"] for k, v in row["switches"].items()} == {
        "in_high": "Q1", "in_low": "Q2", "out_high": "Q4", "out_low": "Q3"}
    assert (row["vin"], row["vout"]) == ("+12V", "+15V")
    from haslam.stage import dispatch, switching
    cell,=dispatch.recognize(board)
    assert cell["devices"]==dict(in_high="Q1",in_low="Q2",out_low="Q3",out_high="Q4")
    drive,_=switching.terminals(board,cell)
    for state,carrying in enumerate(({"Q1","Q3"},{"Q2","Q4"})):
        active={token.split(".")[0] for net in drive.values() for token,values in net.items() if values[state]}
        assert active.intersection(cell["roles"]["switches"])==carrying
        assert not active.intersection(cell["roles"]["controller"])
        assert "R1" in active and "CS" in drive


def test_linked_four_switch_does_not_bypass_series_devices(tmp_path,monkeypatch):
    from haslam.stage import commutation,dispatch,switching
    monkeypatch.setenv("HASLAM_CELLS_EXTBB","1")
    board=load(str(write_extbb_board(tmp_path,series="efuse")))
    cell,=dispatch.recognize(board)
    drive,_=switching.terminals(board,cell)
    assert {"+15V_F","+15V","CS"}<=drive.keys()
    paths=commutation.cycles(board,cell)
    assert any({"+15V_F","+15V","CS"}<={n for _,n in path} for path in paths)
