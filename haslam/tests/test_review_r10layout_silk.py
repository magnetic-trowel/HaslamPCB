# SPDX-License-Identifier: GPL-3.0-or-later
"""Project-specific label screening, never permission to discard text or relax rules."""
import json

import pytest

from haslam.review.dc import Snapshot
from haslam.review.layout_search import propose
from haslam.review.layout_silk import Legend, required
from haslam.review.settle import _Scene
from test_review_dc import pcb
from test_review_r10layout import FRAME


def fixture(tmp_path, *, rule="silk_overlap",severity="error",back=False,hidden=False,mask=False):
    def part(n,x,offset,*,side="F",label=True):
        field = ('(at '+str(offset)+' 0 0) (layer "'+side+'.SilkS")'
                 ' (effects (font (size 1 1)(thickness .15)))') if label else ''
        if hidden and n=="A":
            field += " (hide yes)"
        return f"""(footprint "T" (layer "{side}.Cu") (at {x} 0)
              (property "Reference" "{n}" {field})
              (pad "1" smd rect (at 0 0) (size 1 1)
                (layers "{side}.Cu" "{side}.Mask") (net "N")))"""
    board = pcb(tmp_path,FRAME+part("A",-3,6 if mask else 3)
                +part("B",3,-3,side="B" if back else "F",label=not mask))
    board.with_suffix(".kicad_pro").write_text(json.dumps(
        dict(board=dict(design_settings=dict(rule_severities={rule:severity})))))
    return Snapshot(board)


def request():
    return dict(fixed=["A"],requested={"B":[3,0,0]},limit=3)


parametrize = pytest.mark.parametrize


@parametrize("rule,mask",[("silk_overlap",False),("silk_over_copper",True)])
def test_project_error_offers_distinct_translation_and_keeps_exact_pose(tmp_path,rule,mask):
    s = fixture(tmp_path,rule=rule,mask=mask)
    assert required(s.board)==(rule,)
    original = s.board.to_dict()
    plan = propose(s,request())
    first,second = plan["alternatives"][:2]
    assert first["kind"]=="exact" and first["place"]=={}
    hint = first["routing"]["silkscreen"]
    assert hint["example"]==dict(rule=rule,side="F",refs=["A","B"],estimated_text=True)
    assert second["id"]==hint["alternative"] and second["id"]!=first["id"]
    assert "silkscreen" not in second["routing"]
    assert set(second["place"])=={"B"} and second["place"]["B"][2]==0
    scene = _Scene(s.board,["B"],{"A"},set())
    assert not list(Legend(scene,{"B":0}).clashes(second["place"]))
    assert not scene.check(s,second["place"])
    assert s.board.to_dict()==original and json.loads(json.dumps(plan))==plan
    single, = propose(s,dict(request(),limit=1))["alternatives"]
    assert single["id"]==first["id"]
    assert "alternative" not in single["routing"]["silkscreen"]


@parametrize("kwargs",[dict(severity="warning"),dict(severity="ignore"),
                                    dict(back=True),dict(hidden=True),dict(mask=True)])
def test_warning_back_side_hidden_or_other_rule_does_not_change_choices(tmp_path,kwargs):
    s = fixture(tmp_path,**kwargs)
    plan = propose(s,request())
    assert all("silkscreen" not in q["routing"] and q["kind"]!="legend"
               for q in plan["alternatives"])


def test_hard_constraints_apply_to_a_silkscreen_candidate(tmp_path):
    s = fixture(tmp_path)
    scene = _Scene(s.board,[],{"A","B"},set())
    legend = Legend(scene,{})
    clashes = list(legend.clashes({}))
    assert clashes
    assert legend.propose({},clashes) is None
