# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Routed-motion analysis on a minimal numerical witness."""
import json
from pathlib import Path
import sys

import pytest


@ pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import refine_motion24
    return refine_motion24


def test_ties_do_not_inflate_direction_accuracy(tool):
    def direction(x,y):
        return tool.directions(x,y,[4,6],[5,9],False)
    assert direction(0.,0.)["direction"]=="both_tied"
    assert direction(0.,1.)["direction"]=="screen_tied"
    assert direction(1.,0.)["direction"]=="fine_tied"
    assert direction(-2.,1.)["direction"]=="reversed"
    assert direction(-2.,-1.)["direction"]=="agree"
    assert direction(-2.,-1.)["interval"]=="overlap"
    assert direction(-2.,-1.)["delta_bounds"]==[-5,1]


def fixture(tool,folder):
    src=folder/"trials"/"host"
    folder=folder/"matched"
    folder.mkdir()
    baseline,trial="p2","placement"
    tags=[baseline,trial]
    coarse={baseline:{"loss.copper":2.,"risk":1.},trial:{"loss.copper":3.,"risk":1.}}
    fine={baseline:{"loss.copper":2.,"risk":1.},trial:{"loss.copper":1.,"risk":2.}}
    levels=["0.14","0.18","0.24","0.32"]
    receipt=dict(schema="haslam.physics/1",complete=True,missing=[],
                 plan=dict(required=[["hotloop","cell:c"]],diagnostic=False),
                 observed={"hotloop/cell:c":1})
    pop=dict(samples={k:[v,v] for k,v in fine.items()},refined=fine,confirmed=fine,
             bounds={k:{a:[x,x] for a,x in v.items()} for k,v in fine.items()},
             shifted={},phase_checks={},unstable=[],front=tags,eliminated_by={},
             representative=baseline,selection={"balanced":baseline,"retained":2},clean=True,
             coverage={k:dict.fromkeys(levels,receipt) for k in tags},assurance={"members":{}})
    costs={op:dict(status="no edit",cpu_s=1.) for op in tool.OPERATORS}
    for tag in tags:
        name="incumbent" if tag==baseline else tag
        d=src/tag
        (d/"independent").mkdir(parents=True)
        (d/"independent/drc.json").write_text(json.dumps(dict(violations=[],unconnected_items=[])))
        board=d/"out.kicad_pcb"
        board.write_text(name)
        (d/"independent/out.kicad_pcb").write_text(name)
        (d/"offers").mkdir()
        (d/"offers/x").write_text(json.dumps({"source":{"cell":"c"}}))
        item=costs[name]=dict(output=tool.digest(board),axes=coarse[tag],status="verified",
                              errors=0,opens=0,retained=True,cpu_s=4.,operator=name)
        row=dict(item,coverage=receipt,mechanical={"clear":True},tag=tag,
                 parent_sha=costs["incumbent"]["output"],selected={"c":"x"})
        (d/"fitness.json").write_text(json.dumps(row))
        pop["assurance"]["members"][tag]=dict(output=item["output"],retained=True,verification_levels=levels)
    (src/"costs.json").write_text(json.dumps(costs))
    return src,folder/"host",pop


def test_refinement_finds_screened_out_tradeoff_and_marginal_benefit(tool,tmp_path):
    source,target,pop=fixture(tool,tmp_path)
    tool.prepare(source,target)
    pending=tool.campaign(source.parent,target.parent)
    assert not pending["completed"] and pending["pending"]==["host"]
    (target/"promotion.json").write_text(json.dumps(pop))
    result=tool.campaign(source.parent,target.parent)
    h=result["hosts"]["host"]
    assert h["missed_by_screen"]==["placement"] and not h["lost"]
    effect=h["edits"]["placement"]["axes"]["loss.copper"]
    assert effect["marginal"]==1. and effect["direction"]=="reversed" and effect["interval"]=="lower"
    assert result["summary"]["operators"]["placement"]["axes"]["loss.copper"]["lower_stable"]==1


def test_reject_stale_board_and_sidecar(tool,tmp_path):
    source,target,_=fixture(tool,tmp_path)
    tool.prepare(source,target)
    extra=target/"p2/out.kicad_dru"
    extra.write_text("different rules")
    with pytest.raises(ValueError,match="changed trial input"):
        tool.prepare(source,target)
    (target/"placement/out.kicad_pcb").write_text("changed")
    with pytest.raises(ValueError,match="changed board"):
        tool.prepare(source,target)


def test_reject_missing_point_and_unverified_grid(tool,tmp_path):
    source,target,pop=fixture(tool,tmp_path)
    data=tool.prepare(source,target)
    pop["coverage"]["placement"].pop("0.14")
    with pytest.raises(ValueError,match="inconsistent mesh"):
        tool.analyze(*data,pop)
    pop["front"].pop()
    with pytest.raises(ValueError,match="frontier"):
        tool.analyze(*data,pop)


def test_monitored_axes_use_earlier_excursions(tool,tmp_path):
    source,target,pop=fixture(tool,tmp_path)
    data=tool.prepare(source,target)
    pop["monitored_axes"]=["loss.copper"]
    assert tool.analyze(*data,pop)["monitored_axes"]==["loss.copper"]
    pop["monitored_axes"]=[]
    with pytest.raises(ValueError,match="incomplete holdout"):
        tool.analyze(*data,pop)
    axis="loss.copper_ac"
    probe=dict(samples={"a":[{axis:5.},{axis:2.}]},refined={"a":{axis:2.}},
               confirmed={"a":{axis:2.}},shifted={"a":{"values":{axis:4.}}})
    assert tool.shifted_escapes(probe,"a")==[axis]
    probe["monitored_axes"]=[axis]
    assert tool.shifted_escapes(probe,"a")==[]


@ pytest.mark.skipif(sys.platform!="linux",reason="Linux refinement writer")
def test_single_writer_lock(tool,tmp_path):
    with tool.writer(tmp_path):
        with pytest.raises(BlockingIOError):
            with tool.writer(tmp_path):
                pytest.fail("second writer acquired lock")
