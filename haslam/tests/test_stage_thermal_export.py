# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
from types import SimpleNamespace

import pytest
from haslam.stage import thermal
from haslam.stage import thermal_export as ex
from test_stage_thermal import fixture


def duplicate():
    board, _ = fixture()
    fp = board.footprints[0]
    pad = deepcopy(fp.pads[0])
    pad.x += 2.0
    fp.pads.append(pad)
    return board


@pytest.mark.parametrize("weights", [[0.0, 1.0], [0.3, 0.7], [1.0, 0.0]])
def test_contact_shares(weights):
    b = duplicate()
    c, m = ex.split_contacts(b, {"a.1": weights})
    flow = ex.distribute({"a.1": -3.0, "b.1": 3.0}, m)
    ex.validate(c, flow)
    assert flow["a.1__probe1"] == pytest.approx(-3 * weights[1])
    assert [p.number for p in b.footprints[0].pads] == ["1", "1"]
    with pytest.raises(ValueError):
        ex.validate(b, {"a.1": -3.0, "b.1": 3.0})
    with pytest.raises(ValueError):
        ex.validate(c, dict(flow, **{"b.1": 0.1}))


@pytest.mark.parametrize("weights", [[0.4, 0.5], [-0.5, 1.5], [1], [float("nan"), 0.0]])
def test_bad_split(weights):
    with pytest.raises(ValueError):
        ex.split_contacts(duplicate(), {"a.1": weights})


def test_cross_net():
    b = duplicate()
    b.footprints[0].pads[0].net = "other"
    with pytest.raises(ValueError):
        ex.split_contacts(b, {"a.1": [0.5, 0.5]})


def test_export_is_separate(monkeypatch):
    from haslam.excite import dc

    facts = {"cells": {"cell": {"I_out_A": 3.0}}}
    loads = [{"ref": "jack", "rail": "rail", "sup": ["jack.1"], "gnd": ["jack.2"]}]

    def nominal(*a, **kw):
        return SimpleNamespace(part_kind={"jack": ("connector",)}), SimpleNamespace(
            loads=loads
        )

    def price(b, f):
        amp = (
            f.get("parts", {})
            .get("jack", {})
            .get("I_sustained_A_by_rail", {})
            .get("rail", 0.015)
        )
        return {
            "cells": [{"id": "cell", "vout": "rail"}],
            "shortfalls": [],
            "injection": {"jack.1": -amp, "jack.2": amp},
        }

    monkeypatch.setattr(dc, "_nominal_plan", nominal)
    monkeypatch.setattr(thermal, "package_plan", price)
    plan, info = ex.export_plan(None, facts, "cell", "jack")
    assert plan["injection"] == {"jack.1": -3.0, "jack.2": 3.0}
    assert info["initial_A"] == 0.015 and not info["verified"] and "parts" not in facts
    with pytest.raises(ValueError):
        ex.export_plan(None, dict(facts, parts={"jack": {"I_A": 1.0}}), "cell", "jack")
    loads.append(loads[0])
    with pytest.raises(ValueError):
        ex.export_plan(None, facts, "cell", "jack")


def test_overlay_keeps_original():
    board, _ = fixture()
    assert ex.overlay(board, "return", 3.0)
    assert board.tracks[0].width == 0.5
    board.tracks[0].locked = True
    assert not ex.overlay(board, "return", 3.0)
    with pytest.raises(ValueError):
        ex.overlay(board, "return", -3.0)


def test_switched_quadrature_keeps_means_and_ripple():
    a, b, c = ({"L": 1, "sink": -1}, {"source": 1, "gate": -1}, {"gate": -1, "cap": 1})
    rows = list(ex.waveform(a, b, c, 3.0, 1.0, 0.6))
    assert sum(w for w, _ in rows) == pytest.approx(1.0)
    assert all(sum(flow.values()) == pytest.approx(0.0) for _, flow in rows)
    for pin, want in {
        "L": 3.0,
        "sink": -3.0,
        "source": 1.0,
        "gate": -1.0,
        "cap": 0.0,
    }.items():
        assert sum(w * f[pin] for w, f in rows) == pytest.approx(want)
    assert sum(w * f["L"] ** 2 for w, f in rows) == pytest.approx(9.0 + 0.6**2 / 12)
    assert sum(w * f["cap"] ** 2 for w, f in rows) == pytest.approx(
        (9.0 + 0.6**2 / 12) / 3 - 1.0
    )
    with pytest.raises(ValueError):
        list(ex.waveform(a, b, c, 3.0, 1.0, 6.0))


def test_source_repricing_matches_fresh_scene():
    b, p = fixture()
    s = thermal.Scene(b, {}, p)
    network = s._network()
    p2 = deepcopy(p)
    p2["parts"]["a"]["W"] *= 2
    s.p[s.refs.index("a")] *= 2
    assert s.solve_sources(network)["junction_C"] == pytest.approx(
        thermal.Scene(b, {}, p2).solve()["junction_C"]
    )
