# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review.dc import Snapshot
from haslam.review.returns import analyze


def sample(tmp_path, objects):
    p = tmp_path/"returns.kicad_pcb"
    p.write_text(f'''(kicad_pcb (version 20260101)
        (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (4 "In1.Cu" signal) (6 "In2.Cu" signal))
        {objects})''')
    return Snapshot(p)


def stroke(layer="F.Cu", start=0, end=10, net="S", y=0):
    return f'(segment (start {start} {y})(end {end} {y})(width 0.3)(layer "{layer}")(net "{net}"))'


def pad(ref, x):
    return f'''(footprint "Test" (layer "B.Cu")(at {x} 0)(property "Reference" "{ref}")
        (pad "1" smd rect (at 0 0)(size 1 1)(layers "B.Cu")(net "G")))'''


def screen(board, **kwargs):
    return analyze(board, {"S": dict(reference="G", layers={"F.Cu": "B.Cu"}, **kwargs)})["S"]


def test_angled_slot_and_stale_fill(tmp_path):
    # A diagonal channel runs from the bottom edge up to y=1. Both
    # banks are connected around its top. At y=0 the gap spans x=4..6.
    poly = '''(pts (xy -1 -2)(xy 2 -2)(xy 5 1)(xy 7 1)
                   (xy 4 -2)(xy 11 -2)(xy 11 2)(xy -1 2))'''
    zone = f'(zone (net "G")(layer "B.Cu")(polygon {poly})(filled_polygon {poly}))'
    board = sample(tmp_path, stroke()+pad("J", 1)+zone)
    r = screen(board)
    assert r["projected_mm"] == 10 and r["uncovered_mm"] == pytest.approx(2)
    assert r["gaps"][0]["start_mm"] == [4, 0]
    assert r["warnings"] and r["fills"] == {"G": ["saved_unverified"]}
    json.dumps(r, allow_nan=False)
    new = sample(tmp_path, stroke()+pad("J", 2)+zone)
    assert "error" in screen(Snapshot(tmp_path/"returns.kicad_pcb", previous=board.saved))
    assert screen(new)["uncovered_mm"] == pytest.approx(2)
    assert "error" in screen(sample(tmp_path, stroke()+'(zone (net "G")(layer "B.Cu"))'))


def test_exclude_floating_metal_and_select_reference_component(tmp_path):
    obj = stroke()+pad("J", 1)+stroke("B.Cu", 0, 4, "G")+stroke("B.Cu", 5, 10, "G")
    board = sample(tmp_path, obj)
    assert screen(board)["uncovered_mm"] == pytest.approx(5.85)
    split = sample(tmp_path, obj+pad("K", 9))
    assert "error" in screen(split)
    assert screen(split, anchor="J.1")["uncovered_mm"] == pytest.approx(5.85)
    assert screen(split, anchor="K.1")["uncovered_mm"] == pytest.approx(4.85)
    assert "error" in screen(split, anchor="X.1")


def test_direct_stitch_requires_positive_contact_on_both_layers(tmp_path):
    signal = (stroke(end=5)+stroke("B.Cu", 5)+
              '(via (at 5 0)(size 0.8)(drill 0.3)(layers "F.Cu" "B.Cu")(net "S"))')
    ground = stroke("In1.Cu", net="G", y=1)+stroke("In2.Cu", net="G", y=1)
    blind = '(via blind (at 5 1)(size 0.6)(drill 0.2)(layers "F.Cu" "In1.Cu")(net "G"))'
    unused = '(via (at 5 -1)(size 0.6)(drill 0.2)(layers "F.Cu" "B.Cu")(net "G"))'
    stitch = '(via (at 7 1)(size 0.6)(drill 0.2)(layers "F.Cu" "B.Cu")(net "G"))'
    req = {"S": {"reference": "G", "layers": {"F.Cu": "In1.Cu", "B.Cu": "In2.Cu"}}}
    base = signal+ground+blind+unused
    board = sample(tmp_path, base)
    assert "error" in screen(board)
    assert analyze(board, req)["S"]["transitions"][0]["status"] == "no_direct_contact"
    r = analyze(sample(tmp_path, base+stitch), req)["S"]
    assert len(r["transitions"]) == 1
    assert r["transitions"][0]["nearest_mm"] == pytest.approx(5**.5)
    assert r["warnings"]  # No pad anchors.
    req["S"]["layers"]["B.Cu"] = "In1.Cu"
    assert analyze(board, req)["S"]["transitions"][0]["status"] == "same_reference_layer"


def test_no_implicit_mapping(tmp_path):
    board = sample(tmp_path, stroke())
    for bad in [None, {}, {"S": {}}, {"S": {"reference": "G", "layers": {"F.Cu": 1}}}]:
        with pytest.raises(ValueError):
            analyze(board, bad)
    assert "error" in screen(board)
