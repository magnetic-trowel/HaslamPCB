# SPDX-License-Identifier: GPL-3.0-or-later
"""Off-line handoff invariant tests. Never use source poses to seed the agent."""
import json

import pytest

from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.sketch import brief
from test_review_dc import pad, pcb, track
from test_review_r8settle import FRAME, LOAD


def test_offsets_survive_pose_changes_and_back_mirror(tmp_path):
    p = pad("A",-5)
    def moving(x,angle):
        return f'''(footprint "Shunt" (layer "B.Cu") (at {x} 3 {angle})
          (property "Reference" "B") (property "Value" "sense")
          (pad "1" smd rect (at 1 2 {angle}) (size 1 2) (layers "B.Cu") (net "V")))'''
    a,b = [brief(Snapshot(pcb(tmp_path,FRAME+p+moving(*pose))),["A"])
           for pose in ((9,90),(2,-90))]
    assert a==b
    assert a["parts"]["A"]["fixed"]==[-5,0,0]
    assert a["parts"]["B"]["fixed"] is None
    assert a["parts"]["B"]["pads"][0][2]==[1,2]
    assert a["parts"]["B"]["pads"][0][4]==[.5,1,1.5,3]
    assert "uuid" not in json.dumps(a)


def test_stage_layout_offline(tmp_path,capsys):
    source=pcb(tmp_path,FRAME+pad("A",-5)+pad("B",5))
    original=source.read_bytes()
    def put(name,obj):
        name=tmp_path/(name+".json")
        name.write_text(json.dumps(obj))
        return str(name)
    def call(*argv):
        assert main([str(s) for s in argv])==0
        return json.loads(capsys.readouterr().out)

    loads=put("loads",LOAD)
    recipe=dict(fixed=["A"])
    net=call(source,"--sketch",put("blank",recipe),"--loads",loads)
    assert net["loads_A"]==LOAD and net["geometry"]["parts"]["B"]["fixed"] is None
    req=put("req",dict(recipe,requested={"B":[1.25,1,90]}))
    report=call(source,"--layout",req,"--loads",loads)
    path=put("menu",report)
    aid=call("--report",path,"--next")["id"]
    place=call("--report",path,"--variant",aid)["place"]
    assert "A" not in place and "B" in place
    dest=tmp_path/"out"
    result=call(source,"--report",path,"--variant",aid,"--stage",dest)
    assert result["moved"]==1 and result["refilled"] is False
    after=Snapshot(dest/result["board"])
    assert after.saved.board_sha256==result["board_sha256"]
    a,b=after.board.footprints
    assert [a.x,a.y,a.rot]==[-5,0,0]
    assert [b.x,b.y,b.rot%360]==pytest.approx(place["B"],abs=1.e-6)
    with pytest.raises(SystemExit):
        call(source,"--report",path,"--variant",aid,"--stage",dest)
    assert source.read_bytes()==original
    bad=tmp_path/"invalid"
    report["placement"]["alternatives"][0]["place"]["A"]=[0,0,0]
    with pytest.raises(SystemExit):
        call(source,"--report",put("forged",report),"--variant",aid,"--stage",bad)
    assert not bad.exists()
    source.write_text(source.read_text()+"\n")
    with pytest.raises(SystemExit):
        call(source,"--report",path,"--variant",aid,"--stage",bad)
    assert not bad.exists()


def test_routed_and_unknown_fixed_are_not_blank(tmp_path):
    request=tmp_path/"fixed.json"
    request.write_text("{}")
    objects=FRAME+pad("A",-5)+pad("B",5)
    source=pcb(tmp_path,objects+track(-5,5))
    for flag in ("--sketch","--layout"):
        with pytest.raises(SystemExit):
            main([str(source),flag,str(request)])
    source=pcb(tmp_path,objects)
    request.write_text('{"fixed":["missing"]}')
    with pytest.raises(SystemExit):
        main([str(source),"--sketch",str(request)])
