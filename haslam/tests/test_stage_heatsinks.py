# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import Point, box

from haslam.board import sexpr
from haslam.stage import heatsinks as hs


LAYERS = ["F.Cu", "B.Cu"]


def array(side="F"):
    face = f"{side}.Cu"
    other = next(l for l in LAYERS if l != face)

    def surface(uid, layers):
        return NS(
            number="EP",
            kind="smd",
            net="R",
            layers=layers,
            fab="",
            uuid=uid,
            drill=0.0,
            geometry=box(-1.0, -0.6, 1.0, 0.6),
        )

    def barrel(uid, x):
        return NS(
            number="EP",
            kind="thru_hole",
            net="R",
            fab="",
            layers=list(LAYERS),
            shape="circle",
            x=x,
            y=0.0,
            size=(0.5, 0.5),
            drill=0.25,
            layer_shapes={},
            slot=None,
            offset=(0.0, 0.0),
            uuid=uid,
            geometry=Point(x, 0.0).buffer(0.25),
        )

    parts = [surface("a", [face, f"{side}.Mask"]), surface("b", [other]), barrel("c", -0.5), barrel("d", 0.5)]
    return NS(uuid="chip", attrs=["smd"], pads=parts, side=side)


@pytest.fixture(autouse=True)
def rectangles(monkeypatch):
    monkeypatch.setattr(hs, "pad_poly", lambda fp, p, layer: p.geometry)


@pytest.mark.parametrize("side", ["F", "B"])
def test_recognize_only_enclosed_both_sides(side):
    f = array(side)
    assert hs._array(f, LAYERS) == {"c", "d"}
    f.pads[1].geometry = box(-1.0, -0.6, 0.5, 0.6)
    assert not hs._array(f, LAYERS)


@pytest.mark.parametrize(
    "attr,value",
    [
        ("fab", "pressfit"),
        ("kind", "np_thru_hole"),
        ("number", "2"),
        ("net", "other"),
        ("x", 1.5),
        ("x", -0.5),
        ("layers", ["F.Cu", "B.Cu", "F.Mask"]),
    ],
)
def test_never_relabel_ambiguous_holes(attr, value):
    f = array()
    setattr(f.pads[-1], attr, value)
    assert not hs._array(f, LAYERS)


def test_insert_is_lossless_and_does_not_change_other_pads():
    text = """(kicad_pcb (version 20260206)
(footprint "test" (property "Reference" "U1 (pad text)")
(pad "9" thru_hole circle (at 1 2) (drill 0.3) (uuid "d"))
(pad "9" smd rect (uuid "s"))
(pad "9" thru_hole circle (uuid "c"))))"""
    tagged = hs._insert(text, {"c", "d"})
    assert tagged.replace(" (property pad_prop_heatsink)", "") == text
    assert len(sexpr.kids(sexpr.first(sexpr.parse(tagged), "footprint"), "pad")) == 3
    with pytest.raises(ValueError, match="ambiguous"):
        hs._insert(tagged, {"d"})
    with pytest.raises(ValueError, match="ambiguous"):
        hs._insert(text, {"s"})
    with pytest.raises(ValueError, match="missing"):
        hs._insert(text, {"missing"})


def test_only_actual_footprint_type_error_triggers_adjustment(monkeypatch):
    f = array()
    b = NS(footprints=[f], stackup=NS(copper=LAYERS))
    monkeypatch.setattr(hs, "load", lambda path: b)
    monkeypatch.setattr(hs, "apply_ids", lambda path, ids, board: sorted(ids))
    v = dict(type="footprint_type_mismatch", severity="error", items=[dict(uuid="chip")])
    assert hs.tag_mismatches("stub", dict(violations=[v])) == ["c", "d"]
    for changed in (dict(type="clearance"), dict(severity="warning"), dict(items=[dict(uuid="other")])):
        assert not hs.tag_mismatches("stub", dict(violations=[dict(v, **changed)]))


def test_only_intrinsic_source_clearance_is_fixed(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_geometry import internal_clearance

    f = array()
    board = NS(footprints=[f, NS(uuid="other", pads=[NS(uuid="p")])])
    contract = NS(parts=[("chip", "U1"), ("other", "C1")])
    v = dict(type="clearance", severity="error", description="shortfall", items=[dict(uuid="a"), dict(uuid="b")])
    report = dict(
        violations=[
            v,
            dict(v, severity="warning"),
            dict(v, items=[dict(uuid="a"), dict(uuid="p")]),
            dict(v, items=[dict(uuid="a"), dict(uuid="track")]),
        ]
    )
    assert internal_clearance(board, contract, report) == [
        dict(footprint="chip", pads=["a", "b"], reason="shortfall")
    ]
