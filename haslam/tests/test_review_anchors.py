# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from haslam.review.dc import Snapshot
from haslam.review.sketch import brief
from haslam.review.anchors import mounting
from haslam.review.trade import preserved
from test_review_dc import pcb
from test_review_r8settle import FRAME


@ pytest.mark.parametrize("label,attr,net,fixed",[
    ("mounting-hole-2","", "GND",True),
    ("PCB_Mount_Hole","", "",True),
    ("unknown","(attr exclude_from_pos_files)", "",True),
    ("terminal","(attr exclude_from_pos_files)", "V",False),
    ("probe","", "V",False),
])
def test_anchor(tmp_path,label,attr,net,fixed):
    def board(x):
        return Snapshot(pcb(tmp_path,FRAME+f"""
          (footprint "local:{label}" (layer "F.Cu") (at {x} 0) {attr}
            (property "Reference" "X1")
            (pad "1" thru_hole circle (at 0 0) (size 2 2) (drill 1)
              (layers "*.Cu" "*.Mask") (net "{net}")))"""))
    a,b = board(1),board(3)
    assert mounting(a.board.footprints[0]) == fixed
    assert (brief(a)["parts"]["X1"]["fixed"] is not None) == fixed
    assert (preserved(a,[]) != preserved(b,[])) == fixed


def test_stacked_blank(tmp_path):
    rows = "".join(f"""(footprint "MountingHole" (layer "F.Cu") (at 1 0)
            (property "Reference" "{ref}")
            (pad "1" thru_hole circle (at 0 0) (size 2 2) (drill 1)
              (layers "*.Cu" "*.Mask")))""" for ref in ("A","B"))
    with pytest.raises(ValueError, match="Restore mechanical"):
        brief(Snapshot(pcb(tmp_path,FRAME+rows)))
