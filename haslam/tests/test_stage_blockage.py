# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local launch diagnostics and independent stress assumptions."""

from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box


@pytest.fixture(autouse=True)
def research(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))


def test_free_space_does_not_jump_between_pockets():
    from stage_blockage import probe

    layer = "F.Cu"
    pad = box(0.0, 0.0, 0.4, 0.4)
    tracks = {layer: (0.2, [box(0.1, 0.1, 0.5, 0.5), box(0.6, 0.6, 2.0, 2.0)], box(-1.0, -1.0, 1.0, 1.0))}
    domains = tracks, box(0.8, 0.8, 0.9, 0.9)
    assert probe(domains, layer, pad)[0] == "pocket"
    assert probe((tracks, box(0.3, 0.3, 0.4, 0.4)), layer, pad)[0] == "via_candidate"
    assert probe(domains, layer, box(0.7, 0.7, 0.8, 0.8))[0] == "outside"
    assert probe(domains, layer, box(0.52, 0.25, 0.56, 0.35))[0] == "no_start"
    assert probe(domains, layer, box(0.52, 0.25, 0.56, 0.35), edge=True)[0] == "pocket"


def test_single_rip_up_discards_only_witness(monkeypatch):
    import stage_blockage as sb

    constant = lambda *_: 0.1
    monkeypatch.setattr(sb, "net_clearance", constant)
    layer = "F.Cu"
    pad = box(0.2, 0.2, 0.3, 0.3)
    fixed = {layer: (0.2, [box(0.1, 0.1, 0.5, 0.5)], box(-1, -1, 1, 1))}, box(2, 2, 3, 3)
    released = {layer: (0.2, [box(0.1, 0.1, 1.5, 0.5)], box(-1, -1, 1, 1))}, fixed[1]
    calls = []

    def domains(*args, omit):
        calls.append(omit)
        return released if omit == "blocker" else fixed

    monkeypatch.setattr(sb, "domains", domains)
    e = dict(net="a", clearance_mm=0.1)
    proposal = dict(
        nets=[e, dict(net="blocker"), dict(net="other")],
        vias=[],
        tracks=[("blocker", layer, 0.2, (0.8, 0.0), (0.8, 1.0)), ("other", layer, 0.2, (2.0, 0.0), (2.0, 1.0))],
    )
    assert list(sb.single_removals(None, proposal, e, layer, pad, fixed, {})) == [2]
    assert calls == ["blocker"]


def test_full_output_is_a_separate_conserved_load_case(monkeypatch):
    from haslam.excite import dc
    from stage_negotiate import cell_case

    def part(name, nets):
        return NS(ref=name, uuid=name, pads=[NS(net=n, number=i) for i, n in enumerate(nets)])

    board = NS(footprints=[part("ctrl", ["in", "ret", "sw", "sw"]), part("ind", ["sw", "out"])])
    c = dict(
        id="buck",
        integrated_switches=True,
        switches={},
        vin="in",
        vout="out",
        sw="sw",
        gnd="ret",
        controller="ctrl",
        inductor="ind",
    )
    c["class"] = "buck"
    plan = NS(feeds={"out": {"cell": dict(id="buck", eta=0.8)}})
    monkeypatch.setattr(dc, "_nominal_plan", lambda *_: (None, plan, None))
    facts = dict(cells={"buck": dict(I_out_A=2.0, V_in_V=10.0, V_out_V=4.0)})
    ports = [dict(net=net, port=dict(current_A=None)) for net in ("in", "out", "ret", "unrelated")]
    case = cell_case(None, board, facts, c, ports)
    assert case["injection"] == {
        "ctrl.0": -1.0,
        "ctrl.1": -1.0,
        "ctrl.2": 1.0,
        "ctrl.3": 1.0,
        "ind.0": -2.0,
        "ind.1": 2.0,
    }
    assert [e["port"]["current_A"] for e in ports] == [1.0, 2.0, 1.0, None]
    assert not case["capacity_verified"]
    with pytest.raises(ValueError, match="authoritative"):
        cell_case(None, board, facts, c, ports)
