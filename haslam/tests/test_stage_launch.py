# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A duplicate search target can vanish only when its copper remains covered."""

from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box

from haslam.stage import launch


@pytest.fixture
def board(monkeypatch):
    monkeypatch.setattr(launch, "pad_poly", lambda f, p, layer: p.shape)
    return NS(stackup=NS(copper=["F.Cu", "B.Cu"]))


def land(x0=0.0, size=1.0, *, number="4", net="rail", layers=("F.Cu",), drill=0.0):
    kind = "thru_hole" if drill else "smd"
    return NS(net=net, number=number, layers=layers, kind=kind, drill=drill, shape=box(x0, 0.0, x0 + size, size))


def test_keep_one_representative_and_all_physical_pads(board):
    small = land(0.2, 0.025)
    large = land()
    duplicate = land()
    fp = NS(pads=[small, large, duplicate])
    (view,) = launch.terminal_faces(board, [fp])
    assert view.pads == [large] and view.pads[0] is large
    assert fp.pads == [small, large, duplicate]


@pytest.mark.parametrize(
    "other",
    [
        land(0.2, 0.1, net="other"),
        land(0.2, 0.1, number="5"),
        land(0.2, 0.1, layers=("B.Cu",)),
        land(0.2, 0.1, drill=0.05),
        land(0.99, 0.04),
        land(1.4, 0.2),
    ],
)
def test_preserve_distinct_goals(board, other):
    fp = NS(pads=[land(), other])
    (view,) = launch.terminal_faces(board, [fp])
    assert view.pads == fp.pads and len(view.pads) == 2


def test_internal_buck_load_balances_at_controller_and_preserves_unknowns(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_negotiate import cell_case
    from haslam.excite import dc

    board = NS(
        footprints=[
            NS(
                ref="U",
                uuid="u",
                pads=[NS(number=str(i), net=n) for i, n in enumerate(("in", "ref", "sw", "out", "out"))],
            ),
            NS(ref="L", uuid="l", pads=[NS(number="1", net="sw"), NS(number="2", net="out")]),
        ]
    )
    cell = dict(
        id="buck",
        integrated_switches=True,
        switches={},
        vin="in",
        gnd="ref",
        vout="out",
        sw="sw",
        controller="u",
        inductor="l",
        **{"class": "buck"},
    )
    feeds = {"out": {"cell": dict(eta=0.8, id="buck")}}
    monkeypatch.setattr(dc, "_nominal_plan", lambda *a: (None, NS(feeds=feeds), None))
    facts = dict(cells={"buck": dict(I_out_A=1.0, V_in_V=5.0, V_out_V=2.0)})
    ports = [dict(net=n, port=dict(current_A=None)) for n in ("in", "ref", "sig")]
    row = cell_case(board, board, facts, cell, ports, internal_load=True)
    assert row["injection"] == {
        "U.0": -0.5,
        "U.1": 0.5,
        "U.2": 1.0,
        "U.3": -0.5,
        "U.4": -0.5,
        "L.1": -1.0,
        "L.2": 1.0,
    }
    assert [r["port"]["current_A"] for r in ports] == [0.5, 0.5, None]
    with pytest.raises(ValueError, match="external consumer"):
        cell_case(board, board, facts, cell, ports + [dict(net="out")], internal_load=True)
