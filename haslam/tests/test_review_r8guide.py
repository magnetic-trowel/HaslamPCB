# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review.dc import Snapshot
from haslam.review.guide import analyze, brief, centered
from haslam.review.refine import grow, project
from haslam.review.__main__ import main, inspect
from test_review_dc import pad, pcb, track


def flow(amps):
    return {"V":{"A.1":amps,"B.1":-amps}}


def fixture(tmp_path, objects=None):
    p=pcb(tmp_path,pad("A",0)+pad("B",11)+(objects or track(0,11,.25)))
    return Snapshot(p)


def test_current_sensitive_report(tmp_path):
    s=fixture(tmp_path)
    for amps in (1., .001, 1e-6, -2.):
        loads=flow(amps)
        r=inspect(s,loads,pitch=.2,sections=True,refine=True)
        g=analyze(s,r,experiments=3)
        a=g["nets"]["V"]
        assert a["distribution_mohm"]==pytest.approx(1e3*1.72e-5*10/(.25*.035))
        item,=a["tracks"]
        assert item["signed_A_range"]==pytest.approx([amps]*2)
        assert item["loss_fraction"]==pytest.approx(1)
        change=item["trial"]["measured"]
        assert change["loss_direction"]=="lower_on_both_meshes"
        for row in (change,change["refined"]):
            assert row["delta_W"]==pytest.approx(-.5*a["loss_W"],rel=1e-8,abs=0)
            assert row["delta_V"]==pytest.approx(-.5*a["drop_V"])
        one,=brief(g)["traces"]
        assert one["signed_A"]==[amps]*2
        assert one["exclusive_uW"]>0


def test_samples_parallel_not_net_current(tmp_path):
    s=fixture(tmp_path,track(0,11,.4,-.25)+track(11,0,.2,.25))
    r=inspect(s,flow(3.),pitch=.1,sections=True)
    first,second=analyze(s,r)["nets"]["V"]["tracks"]
    assert first["signed_A_range"]==pytest.approx([2.,2.])
    assert second["signed_A_range"]==pytest.approx([-1.,-1.])
    assert first["exclusive_loss_W"]/second["exclusive_loss_W"]==pytest.approx(2.)


def test_currents_change_between_taps(tmp_path):
    s=fixture(tmp_path,track(0,11,.2)+pad("C",5.5))
    r=inspect(s,{"V":{"A.1":.5,"C.1":-.4,"B.1":-.1}},pitch=.125,sections=True)
    t,=analyze(s,r)["nets"]["V"]["tracks"]
    assert t["section_status"]=="partial"
    assert t["signed_A_range"]==pytest.approx([.1,.5])


def test_diagonal_current_and_parallel_plane(tmp_path):
    diag=track(0,8,.25).replace("(end 8 0)","(end 8 8)")
    s=Snapshot(pcb(tmp_path,pad("A",0)+pad("B",8,8)+diag))
    r=inspect(s,flow(.1),pitch=.125,sections=True)
    t,=analyze(s,r)["nets"]["V"]["tracks"]
    assert t["signed_A_range"]==pytest.approx([.1,.1],rel=.003)
    plane="""(zone (net "V")(layer "F.Cu")
      (filled_polygon (layer "F.Cu")(pts (xy -1 -2)(xy 12 -2)(xy 12 2)(xy -1 2))))"""
    s=fixture(tmp_path,track(0,11,.25)+plane)
    r=analyze(s,inspect(s,flow(.5),pitch=.25,sections=True),experiments=3)
    a=r["nets"]["V"]
    assert r["experiments"]==0
    assert a["shared_or_pour_W"]==pytest.approx(a["loss_W"])
    assert a["tracks"][0]["signed_A_range"] is None


def test_cli_actions_report_and_limits(tmp_path,capsys):
    p=pcb(tmp_path,pad("A",0)+pad("B",11)+track(0,11,.25))
    load=tmp_path/"load.json"
    load.write_text(json.dumps(flow(.002)))
    args=[str(p),"--loads",str(load),"--guide","experiments"]
    assert main(args)==0
    f=tmp_path/"evidence.json"
    f.write_text(capsys.readouterr().out)
    assert main(["--report",str(f),"--actions"])==0
    result=json.loads(capsys.readouterr().out)
    assert result["guide"]["traces"][0]["signed_A"]==[.002,.002]
    assert main(["--report",str(f),"--evidence",result["findings"][0]["id"]])==0
    assert "guide" in json.loads(capsys.readouterr().out)["evidence"]
    controls=tmp_path/"checks.json"
    for kind in ("preserve_nets","compact_nets"):
        controls.write_text(json.dumps({kind:["V"]}))
        assert main([*args,"--checks",str(controls)])==0
        assert json.loads(capsys.readouterr().out)["guide"]["experiments"]==0
    with pytest.raises(SystemExit):
        main([str(p),"--guide","traces"])


def test_legal_widths_and_order_invariance(tmp_path):
    def seg(uid,y,net):
        return track(0,11,.25,y,net=net).replace("(segment",f'(segment (uuid "{uid}")')
    a="12345678-1234-1234-1234-123456789abc"
    b="abcdef01-1234-1234-1234-123456789abc"
    s=fixture(tmp_path,seg(a,0,"V")+seg(b,1.5,"G")+pad("C",0,1.5,net="G")+pad("D",11,1.5,net="G"))
    loads=dict(flow(2.),G={"C.1":1,"D.1":-1})
    r=json.loads(json.dumps(inspect(s,loads,pitch=.25,sections=True)))
    r0=s.board.tracks[0].width
    g=grow(s,r,scale=12)
    widths=g["alternative"]["tracks"]
    edited=project(s,r,dict(tracks={b[:8]:3,a:3}))
    assert widths==edited["alternative"]["tracks"]
    assert widths[a]>widths[b]>.25
    assert widths[a]+widths[b] <= 2*(1.5-.2)+1e-6
    assert centered(s,r,scale=8)[a]>.25
    assert s.board.tracks[0].width==r0
    for kw in (dict(compact=["G"]),dict(fixed=["G"])):
        assert b not in grow(s,r,**kw)["alternative"]["tracks"]
    with pytest.raises(ValueError):
        grow(s,dict(r,fill_inputs_sha256="other"))
    with pytest.raises(ValueError):
        project(s,r,{"width":{"V":float("nan")}})


def test_restricted_geometry(tmp_path):
    s=fixture(tmp_path)
    r=inspect(s,flow(1.),sections=True)
    req={"geometry":{"tracks":[dict(net=n,layer="F.Cu",start=[0,0],end=[4,y],width=.3)
                               for n,y in (("V",1),("NO",2))],
                     "pours":[dict(net="V",layer="F.Cu",ring=[[0,0],[2,0],[2,1],[0,0]])]}}
    keep=project(s,r,req)
    assert len(keep["alternative"]["geometry"]["tracks"])==1
    assert len(keep["alternative"]["geometry"]["pours"][0]["ring"])==3
    assert len(keep["changes"])==2
    assert project(s,r,req,fixed=["V"])["alternative"]=={}
    assert project(s,r,req,compact=["V"])["alternative"]=={}
    assert project(s,r,dict(tracks={"missing":1.}))["alternative"]=={}
    assert not s.board.zones
    with pytest.raises(ValueError):
        project(s,r,{"other":True})
    with pytest.raises(ValueError):
        grow(s,r,compact=["missing"])
