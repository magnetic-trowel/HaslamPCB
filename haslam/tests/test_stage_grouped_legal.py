# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from haslam.circuit import brief
from haslam.route import drc
from haslam.stage import integrate, legal


def test_stage_looks_up_grouped_owner_and_original_loops(monkeypatch, tmp_path):
    def leg(kind, rail, sw):
        return {"id": f"cell:{kind}:U2", "class": kind, "kind": "commutation_cell",
                "topology": "buck_boost_4switch", "controller": "U2", "inductor": "L2",
                "sw": sw, "rail": rail, "gnd": "GND"}
    cells = [leg("buck", "IN", "A"), leg("boost", "OUT", "B")]
    monkeypatch.setattr(brief, "build", lambda *a, **k: dict(structures=cells))
    for cell in cells:
        assert integrate._cell_struct(None, cell["id"]) is cell
    grouped = integrate._cell_struct(None, "cell:buck_boost_4switch:U2")
    assert grouped["leg_ids"] == ["cell:buck:U2", "cell:boost:U2"]
    assert integrate._cell_struct(None, "cell:buck_boost_4switch:U3") is None
    opens = [dict(items=[dict(description=f"Track [{n}]")]) for n in ("IN", "OUT", "A", "B", "GND", "SIG")]
    monkeypatch.setattr(drc, "run", lambda *args: dict(unconnected_items=opens))
    verdict = legal.check("board.kicad_pcb", grouped, {}, out_json=tmp_path / "drc.json")
    assert not verdict["ok"]
    assert set(verdict["stage_nets_open"]) == {"IN", "OUT", "A", "B", "GND"}
    assert "SIG" in verdict["unconnected_nets"]


def test_unknown_owner_is_reported_and_unheld_without_crashing(monkeypatch, tmp_path):
    from haslam.board import kicad_file
    p = tmp_path / "board.kicad_pcb"
    p.write_text("proposed")
    monkeypatch.setattr(integrate, "strip_cell", lambda src, dst, *args: dst.write_text("bare"))
    monkeypatch.setattr(integrate, "_cell_struct", lambda *_: None)
    monkeypatch.setattr(kicad_file, "load", lambda *_: object())
    monkeypatch.setattr(drc, "run", lambda *args: {})
    rep = dict(held=[dict(cell="missing")])
    verdict = integrate.legalize(p, [], rep, tmp_path)
    assert p.read_text() == "bare" and not rep["held"]
    assert "no matching" in verdict["missing"]["as_moved"]["error"]
    assert rep["skipped"][0]["cell"] == "missing"
