# SPDX-License-Identifier: GPL-3.0-or-later
"""Detailed Fab evidence explains an overlap without altering its classification."""
from pathlib import Path
import json

import pytest

from haslam.review.dc import Snapshot
from haslam.review.intent import inspect
from haslam.review.placement import project
from test_review_dc import pcb
from test_review_r10layout import FRAME


def pair(tmp_path, *, face="F", other=None, missing=False, broken=False, explicit=False,
         position=(0.,1.), centre=-3.):
    def rect(layer,x,y,u,v):
        return (f'(fp_rect (start {x} {y})(end {u} {v})(layer "{layer}")'
                '(stroke(width 0.05)(type default))(fill none))')
    def letter(n,side,x,y,graphics,pad_x):
        return f"""(footprint "Housing" (layer "{side}.Cu") (at {x} {y})
              (property "Reference" "{n}") {graphics}
              (pad "1" smd rect (at {pad_x} 0) (size 1 1)
                  (layers "{side}.Cu") (net "V")))"""
    other = other or face
    graphics = rect(face+".Fab",-4,-1,-2,1)+rect(face+".Fab",2,-1,4,1)
    if explicit:
        graphics += rect(face+".CrtYd",-4,-1,4,1)
    if broken:
        graphics += f'(fp_line(start -2 -1)(end -1 -1)(layer "{face}.Fab")(stroke(width .05)(type default)))'
    marks = rect(other+".CrtYd",-.8,-.8,.8,.8)
    if not missing:
        marks += rect(other+".Fab",-.35,-.35,.35,.35)
    return Snapshot(pcb(tmp_path,FRAME+letter("A",face,0,0,graphics,centre)
                        +letter("B",other,*position,marks,0)))


parametrize = pytest.mark.parametrize


@parametrize("side",["F","B"])
def test_estimated_rectangle_only_retains_strict_gate(tmp_path,side):
    s = pair(tmp_path,face=side)
    p = inspect(s)["preflight"]
    hit, = [r for r in p["conflicts"] if "pair" in r]
    assert hit["pair"]==["A","B"] and hit["side"]==side
    assert hit["mm2"]==pytest.approx(1.28)
    witness = hit["assembly_gap"]
    assert witness["estimated"]==["A"]
    assert witness["basis"]=="overlap depends on estimate"
    assert witness["fab_gap_mm"]==pytest.approx(1.65)
    evidence = p["assembly_gaps"]["pairs"][witness["detail"]]
    assert [r["fab"]["closed_contours"] for r in evidence["sources"]]==[2,1]
    assert evidence["measurements"]["substituted"]["gap_mm"]==pytest.approx(1.2)
    assert evidence["measurements"]["occupied"]["gap_mm"]==pytest.approx(1.5)
    assert evidence["measurements"]["envelope"]["intersection_mm2"]==pytest.approx(hit["mm2"])
    assert project(s,{"B":[0.,1.,0.]},fixed=["A"],radius_mm=0.)["projection"]["status"]=="rollback"
    assert json.dumps(p,allow_nan=False)


@parametrize(("kwargs","basis"),[
    ({"missing":True},"incomplete Fab"),({"broken":True},"incomplete Fab"),
    ({"position":(2.35,.4)},"Fab overlap"),({"position":(-3.,0.)},"pad overlap"),
    ({"position":(1.35,1.)},"courtyard conflict remains")])
def test_real_and_unknown_conflicts_cannot_be_called_estimate_only(tmp_path,kwargs,basis):
    p = inspect(pair(tmp_path,**kwargs))["preflight"]
    row, = p["assembly_gaps"]["pairs"]
    assert row["basis"]==basis
    assert p["conflicts"]


def test_no_cross_side_or_explicit_override(tmp_path):
    p = inspect(pair(tmp_path,other="B"))["preflight"]
    assert not p["conflicts"] and "assembly_gaps" not in p
    p = inspect(pair(tmp_path,explicit=True))["preflight"]
    assert p["conflicts"] and "assembly_gaps" not in p


def test_changed_source_cannot_supply_fabrication_geometry(tmp_path):
    s = pair(tmp_path)
    file = Path(s.board.path)
    with file.open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError,match="changed before assembly"):
        inspect(s)
