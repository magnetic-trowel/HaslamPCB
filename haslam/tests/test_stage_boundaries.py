# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS
import pytest
from haslam.stage import boundaries, study, operating


def test_port_hints_preserve_parallel_parts_and_exclude_feedback():
    brief={"parts":{}}
    pads={}
    def part(ref,kind,a,b):
        brief["parts"][ref]=dict(ref=ref,kind=kind)
        pads[ref]=[("1",a,"",""),("2",b,"","")]
    part("J","connector","SRC","G")
    part("J2","connector","CTRL","G")
    part("F","fuse","SRC","SUPPLY")
    part("R","resistor","SUPPLY","BUS")
    part("S","resistor","BUS","SUPPLY")
    part("R1","resistor","BUS","FB")
    part("R2","resistor","FB","CTRL")
    part("C","capacitor","BUS","CTRL")
    found=boundaries.candidates(brief,pads,{"G"},"BUS",set(),["FB"])
    assert found==[dict(net="SRC",contacts=["J.1"],steps=[
        dict(net="SUPPLY",parts=["R","S"]),dict(net="SRC",parts=["F"])])]
    assert not boundaries.candidates(brief,pads,{"G"},"BUS",{"F"},["FB"])


def test_incomplete_board_plan_keeps_a_uniform_question_schema(monkeypatch):
    from haslam.stage import dispatch
    def missing(*args):
        raise ValueError("need a differential voltage")
    monkeypatch.setattr(boundaries,"requests",missing)
    assert dispatch.model_inputs(None,None,[{}])=={
        "board":{"unavailable":"need a differential voltage"}}


def test_shared_output_does_not_imply_a_second_active_converter():
    cell=dict(nets=dict(vin="VIN",vout="OUT"),roles=dict(controller=["U2"]))
    assert boundaries.feed_gap(cell,{})
    assert boundaries.feed_gap(cell,dict(kind="connector",ref="J1"))
    assert boundaries.feed_gap(cell,dict(kind="cell",ref="U1"))
    assert boundaries.feed_gap(cell,dict(kind="cell",ref="U2")) is None
    del cell["nets"]["vin"]
    assert boundaries.feed_gap(cell,dict(kind="cell",ref="U2"))


def test_lead_envelope_keeps_each_case_and_mesh(monkeypatch):
    pins=[NS(net="OUT",number="1",kind="thru_hole",drill=.8,lx=x,ly=1.,lrot=0.,
             size=(1.,1.),shape="rect",offset=None,rratio=0.,slot=None) for x in (1.,2.)]
    board=NS(footprints=[NS(ref="J",pads=pins)],tracks=[],outline=[1])
    drive={"OUT":{"J.1":[1.]}}
    cases=operating.lead_cases(board,drive)
    assert cases==[{"J.1":0},{"J.1":1}]
    def solve(*args,pitch,lead_indices,**kwargs):
        w=lead_indices["J.1"]+pitch
        return dict(watts=w,loss={"OUT":w})
    monkeypatch.setattr(study,"operating",solve)
    solver=study.Study(drive,(1.,),(),(),(),pitches=(.3,.2),sheet_only=True,lead_cases=cases)
    context,rows=solver.assess(board,{})
    assert [row["dc_w"] for row in rows]==pytest.approx([.3,.2,1.3,1.2])
    assert context.field["watts"]==pytest.approx(1.2)
    pins[1].lx=1.9
    assert operating.lead_cases(board,drive)==[{}]
    with pytest.raises(ValueError,match="populated lands"):
        operating.assignments({"P":range(65)})
