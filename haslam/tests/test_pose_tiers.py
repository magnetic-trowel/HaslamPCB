# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The pose-transplant diagnostic: which parts a tier holds, and that the stages hand them to the placer as fixed."""
import json
from types import SimpleNamespace as NS

import pytest
from haslam.joint import stages as S
from haslam.place import pose_tiers as T


def part(uuid, n, locked=False, lib="Package:X", kind="smd"):
    return NS(uuid=uuid, ref=uuid.upper(), lib_id=lib, value="", fields={}, locked=locked, edge_cuts=False, on_board=False,
              x=100., y=100., rot=0., side="F", pads=[NS(number=str(i + 1), kind=kind, net=f"n{i}") for i in range(n)])


PARTS = {"j1": ("connector", None, []), "j2": ("connector", None, []), "u1": ("ic", "mcu", []), "u2": ("ic", "switching_regulator", ["cell:buck:U2"]),
         "q1": ("transistor", None, []), "c1": ("capacitor", "decoupling", ["decap:U1"]), "c2": ("capacitor", "input_cap", ["cell:buck:U2"]),
         "r1": ("resistor", None, []), "g1": ("graphic", "graphic", [])}
PINS = dict(j1=4, j2=2, u1=48, u2=20, q1=3, c1=2, c2=2, r1=2, g1=0)
BOARD = NS(footprints=[part(u, n, locked=u == "j1") for u, n in PINS.items()])
BRIEF = {"parts": {u: dict(kind=k, role=r, structures=s) for u, (k, r, s) in PARTS.items()}}


def test_free_parts_are_split_into_classes_and_locked_ones_left_out():
    c = T.classes(BOARD, BRIEF)
    assert c == dict(j2="interface", u1="ic", u2="power", q1="active", c1="decap", c2="power", r1="passive", g1="mark")


def test_tiers():
    c = T.classes(BOARD, BRIEF)
    assert T.tier_uuids(c, "none") == set()
    assert T.tier_uuids(c, "all") == set(c)
    assert T.tier_uuids(c, "power") == {"u2", "c2"}
    assert T.tier_uuids(c, "decap+passive") == {"c1", "r1"}
    assert T.tier_uuids(c, "not-decap+passive") == set(c) - {"c1", "r1"}
    with pytest.raises(ValueError):
        T.tier_uuids(c, "big")


def _source(tmp_path):
    (tmp_path / f"{T.board_key(BOARD)}.json").write_text(json.dumps(dict(schema=T.SCHEMA, poses={u: [1., 2., 90., "B"] for u in PINS})))
    return str(tmp_path)


def test_no_tier_reads_nothing_and_a_missing_or_empty_one_stops_the_run(monkeypatch, tmp_path):
    monkeypatch.setattr("haslam.circuit.brief.build", lambda b: BRIEF)
    assert T.held_poses(BOARD, {}) == {}
    with pytest.raises(T.PoseOracleError, match="pose_source"):
        T.held_poses(BOARD, {"pose_tier": "ic"})
    with pytest.raises(T.PoseOracleError, match="no poses"):
        T.held_poses(BOARD, {"pose_tier": "ic", "pose_source": str(tmp_path)})
    only = NS(footprints=[p for p in BOARD.footprints if p.uuid in ("j1", "r1")])
    (tmp_path / f"{T.board_key(only)}.json").write_text(json.dumps(dict(schema=T.SCHEMA, poses={})))
    with pytest.raises(T.PoseOracleError, match="empty"):
        T.held_poses(only, {"pose_tier": "ic", "pose_source": str(tmp_path)})


def test_the_stages_move_the_held_parts_and_pass_them_as_fixed(monkeypatch, tmp_path):
    monkeypatch.setattr("haslam.circuit.brief.build", lambda b: BRIEF)
    st = S.HaslamStages(tmp_path / "in.kicad_pcb", tmp_path / "wd", opts={"pose_tier": "ic", "pose_source": _source(tmp_path)}, log=lambda m: None)
    wrote = []
    monkeypatch.setattr(st, "_load", lambda p: BOARD)
    monkeypatch.setattr(st, "_write_poses", lambda src, dst, poses: wrote.append((str(src), str(dst), poses)) or dst)

    def place(board, **kw):
        raise KeyError(sorted(kw["fixed"]), kw["board_path"])
    monkeypatch.setattr("haslam.place.pipeline.place", place)
    with pytest.raises(KeyError) as e:
        st.place(0, 1.0)
    assert e.value.args == (["u1"], str(st.input)) and st.input.name == "pose-input.kicad_pcb"
    assert wrote[0][2] == {"u1": (1., 2., 90., "B")}
    assert "u1" in st.locked
