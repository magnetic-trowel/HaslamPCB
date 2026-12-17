# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Solder terminal identity and finite resistance of thermal holes."""

from types import SimpleNamespace as NS

import pytest
from shapely.geometry import Point, box

from haslam.physics import copper_sheet
from haslam.stage.compound import normalize
from haslam.stage.dc_screen import contacts
from haslam.stage.escape import compact_via


LAYERS = ("F.Cu", "B.Cu")


def smd(fp, layer, shape):
    return fp, NS(number="1", net="OUT", kind="smd", drill=0.0, layers=[layer]), shape


def plated(fp, x):
    pad = NS(
        number="1",
        net="OUT",
        kind="thru_hole",
        x=x,
        y=0.0,
        size=(0.5, 0.5),
        offset=(0.0, 0.0),
        shape="circle",
        layers=LAYERS,
        drill=0.25,
        slot=None,
        layer_shapes={},
    )
    return fp, pad, Point(x, 0.0).buffer(0.25)


@pytest.mark.parametrize("side", ["F", "B"])
@pytest.mark.parametrize("top_fill", [True, False])
def test_compound_solder_contact_carries_one_load_through_two_barrels(side, top_fill):
    fp = NS(ref="U1", side=side)
    top, back = LAYERS if side == "F" else LAYERS[::-1]
    land = box(-1, -0.5, 1, 0.5)
    pads = [smd(fp, back, land), plated(fp, -0.5), plated(fp, 0.5), smd(fp, top, land)]
    original = {back: [box(0.9, -0.25, 3.0, 0.25)]}
    if top_fill:
        original[top] = [land]
    sites, holes, sheets = normalize(pads, [], original, LAYERS)
    assert len(sites) == 1 and len(holes) == 2 and len(sheets[back]) == 2
    assert len(original[back]) == 1
    contact, flow = contacts(sites, {"U1.1": 1.0}, dict(current_A=1.0, w_mm=0.4, x=2.9, y=0.0, layer=back))
    assert len(contact) == 2 and sum(flow.values()) == 0.0
    result = copper_sheet.evaluate(
        "OUT",
        [],
        holes,
        contact,
        sheets,
        flow,
        dict.fromkeys(LAYERS, 0.035),
        1.6,
        dict.fromkeys(LAYERS, 0.0001),
        heat_grid=(-2, -1, 0.25, 8, 24),
    )
    currents = result["barrel_currents"]
    assert len(currents) == 2 and all(0 < a < 1 for x, y, layer, a in currents)
    assert sum(a for x, y, layer, a in currents) == pytest.approx(1)
    assert result["heat_W"][top].sum() > 0
    assert sum(a.sum() for a in result["heat_W"].values()) == pytest.approx(result["power"])


def test_compound_smd_requires_continuous_copper():
    fp = NS(ref="U2", side="F")
    a = smd(fp, "F.Cu", box(-1, 0, 0, 1))
    b = smd(fp, "F.Cu", box(0, 0, 1, 1))
    sites, holes, sheets = normalize([a, b], [], {}, LAYERS)
    assert len(sites) == 1 and sites[0][-1].area == 2.0
    assert not holes and not sheets
    for other in (smd(fp, "F.Cu", box(0.01, 0, 1, 1)), plated(fp, 1.25), smd(fp, "B.Cu", a[-1])):
        rows, vias, _ = normalize([a, other], [], {}, LAYERS)
        assert not vias
        with pytest.raises(copper_sheet.Unsupported, match="unspecified current split"):
            contacts(rows, {"U2.1": 1.0}, None)


def test_pilot_vias_require_explicit_minima():
    rules = NS(via_min=0.4, via_drill_min=0.25, annular_min=0.0)
    assert compact_via(rules, 0.8, 0.4) == (0.8, 0.4)
    rules.annular_min = 0.125
    assert compact_via(rules, 0.8, 0.4) == (0.5, 0.25)


def test_planar_proposal_uses_actual_pilot_drill(monkeypatch):
    from pathlib import Path
    from haslam.stage import escape
    from haslam.route.critical_physics import via_current

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_flex import planar_proposal

    monkeypatch.setattr(escape, "_spec", lambda *args: (0.2, 0.8, 0.4))
    b = NS(rules=NS(via_min=0.4, via_drill_min=0.2, annular_min=0.1))
    load = (via_current(0.2) + via_current(0.4)) / 2
    branches = dict(internal=load, external=load, signal=0.01)
    assert planar_proposal(b, branches, {"external"}, "internal", compact=True) == {"internal"}
    assert planar_proposal(b, branches, {"external"}, "all", compact=True) == {"internal", "external"}
    assert not planar_proposal(b, branches, {"external"}, "all", compact=False)
