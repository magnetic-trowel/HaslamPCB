# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe reference shifts on the actual load field without changing the source."""
import json

import pytest

from haslam.review.__main__ import main
from haslam.review.actions import compact, next_step
from haslam.review.checks import sense_ports
from haslam.review.dc import Snapshot
from haslam.review.summary import present
from haslam.review.trade import decision
from test_review_dc import pad, pcb, track


TAP = dict(net="V",positive="H.1",negative="L.1")
CHECKS = dict(sense=dict(reference=TAP))
LOAD = {"V":{"A.1":.01,"B.1":-.01}}
RHO = 1.72e-5/.035


def path(root,label,outside,center):
    # The ideal contact pads leave 4.5 + 1 + 4.5 mm of active copper.
    return pcb(root,pad("A",0)+pad("H",5.5)+pad("L",7.5)+pad("B",13)
               +track(0,5.5,outside)+track(5.5,7.5,center)+track(7.5,13,outside),label)


def campaign(root, **setup):
    src = path(root,"input",.4,.4)
    alt = path(root,"lower_loss",.9,.2)
    manifest = root/"portfolio.json"
    spec = dict(boards={"old":src.name,"new":alt.name},pitch_mm=.25,loads=LOAD,checks=CHECKS)
    spec.update(setup)
    manifest.write_text(json.dumps(spec))
    return ["--portfolio",str(manifest)]


def read(capsys,args,status=0):
    assert main(args)==status
    return json.loads(capsys.readouterr().out)


def board_args(root,checks=CHECKS,loads=LOAD):
    b = path(root,"base",.4,.4)
    c,l = root/"checks.json",root/"loads.json"
    c.write_text(json.dumps(checks))
    l.write_text(json.dumps(loads))
    return [str(b),"--loads",str(l),"--checks",str(c),"--pitch",".25","--refine"]


def test_sense_reads_the_existing_load_once_per_mesh(tmp_path,monkeypatch,capsys):
    calls = []
    original = Snapshot.solve
    def observe(self,net,injection,**kwargs):
        calls.append((net,injection))
        return original(self,net,injection,**kwargs)
    monkeypatch.setattr(Snapshot,"solve",observe)
    taps = dict(reference=TAP,reverse=dict(TAP,positive="L.1",negative="H.1"),
                supply=dict(TAP,positive="A.1"))
    report = read(capsys,board_args(tmp_path,dict(sense=taps)))
    assert calls==[("V",LOAD["V"])]*2
    assert report["results"]["V"]["injection_A"]==LOAD["V"]
    assert set(report["results"]["V"]["refinement"]["pad_V"])=={"H.1","L.1","A.1"}
    for k,d in (("reference",1.),("reverse",-1.),("supply",5.5)):
        result = report["checks"]["sense"][k]
        for sample in (result,result["refinement"]):
            assert sample["sense_V"]==pytest.approx(.01*RHO*d/.4,rel=1e-6)
    assert next_step(report)["sense"]==report["checks"]["sense"]
    assert "sense_V" in json.dumps(compact(report))
    assert "sense_V" in json.dumps(present(report))


def test_comparison_keeps_tradeoff_and_signed_measurements(tmp_path,capsys):
    args = campaign(tmp_path,baseline="old")
    measured = read(capsys,args+["--refine"])
    assert measured["recommended"]=="new"
    assert set(measured["frontier"])=={"old","new"}
    axis = "sense_V/reference"
    assert measured["compared_to_parent"][axis]["direction"]=="higher"
    assert measured["compared_to_parent"]["probe_W"]["direction"]=="lower"
    assert measured["records"]["new"]["signed"][axis]==pytest.approx([.01*RHO/.2]*3,rel=1e-6)
    card = decision(measured)["primary"]
    assert card["higher_delta"][axis]>0 and card["sense"][0]["magnitude"]=="higher"
    assert card["sense"][0]["after_uV"]==pytest.approx(.01*RHO/.2*1e6,rel=1e-5)
    args = campaign(tmp_path,baseline="old",prefer=axis,loads={"V":{"B.1":.01,"A.1":-.01}})
    r = read(capsys,args)
    assert r["recommended"]=="old" and decision(r)["primary"]["sense"][0]["after_uV"]<0
    assert all(v>0 for v in r["records"]["old"]["samples"][axis])
    assert all(v<0 for v in r["records"]["old"]["signed"][axis])
    assert max(decision(r)["primary"]["sense"][0]["signed_range_uV"])<0


def test_sense_cost_and_direct_sibling_comparison(tmp_path, capsys):
    from copy import deepcopy
    from haslam.review.trade import rank
    measured = read(capsys,campaign(tmp_path,baseline="old")+["--refine"])
    rows = measured["records"]
    rows["mid"] = deepcopy(rows["new"])
    axis = "sense_V/reference"
    def set_offset(k, amounts):
        rows[k]["samples"][axis] = [u*1e-6 for u in amounts]
        rows[k]["signed"][axis] = [-u*1e-6 for u in amounts]
    for m in ("probe_W","max_drop_V","loss_W/V","drop_V/V"):
        rows["mid"]["samples"][m]=[(a+b)/2 for a,b in
                zip(rows["old"]["samples"][m],rows["new"]["samples"][m],strict=True)]
    set_offset("old",[4,4,4])
    set_offset("new",[7,8,9])
    set_offset("mid",[1,2,3])
    result = rank(rows,"old")
    assert result["recommended"]=="new"
    card=decision(result)
    other=card["alternative"]
    assert other["choice"]=="mid" and other["avoids"]==[axis]
    assert other["sense"][0]["signed_range_uV"]==[-3,-1]
    assert other["sense"][0]["magnitude_vs_primary"]=="lower"
    set_offset("mid",[3,4,5])
    assert "alternative" not in decision(rank(rows,"old"))
    # The finest offsets differ. The entire observed range still overlaps.
    for k,row in rows.items():
        row.update(land_warnings=["L1"] if k=="new" else [],lands_checked=1)
        row["samples"]["land_warnings"]=[len(row["land_warnings"])]
    set_offset("old",[20,22,21])
    set_offset("mid",[8.5,10,11])
    card=decision(rank(rows,"old"))
    assert card["alternative"]["sense"][0]["magnitude_vs_primary"]=="overlap"


def test_explicit_frontier_and_before(tmp_path,capsys):
    args = campaign(tmp_path,axes=[["sense","reference","sense_V"]],attempts=1)
    result = read(capsys,args)
    assert next(iter(result["choices"].values()))["retained"]==["old"]
    args = board_args(tmp_path)
    args[0] = str(tmp_path/"lower_loss.kicad_pcb")
    report = read(capsys,args+["--before",str(tmp_path/"input.kicad_pcb")])
    row = next(r for r in present(report,limit=0)["findings"] if r["kind"]=="sense")
    assert row["change"]["refined"]["sense_V"]>0


def test_missing_taps_and_loads_do_not_impute_zero(tmp_path,capsys):
    for t in (dict(TAP,positive="Z.1"),dict(TAP,net="other")):
        req = {"sense":{"test":t}}
        report = read(capsys,board_args(tmp_path,req),1)
        assert "error" in report["checks"]["sense"]["test"]
        assert next_step(report)["blocked_measurements"][0]["section"]=="sense"
        result = read(capsys,campaign(tmp_path,baseline="old",checks=req),1)
        assert result["recommended"] is None and len(result["unresolved"])==2
    for specs in ({},[],{"a":dict(TAP,positive="L.1")},{"bad":dict(TAP,negative=None)},
                  {"x":dict(TAP,other="junk")}):
        with pytest.raises(ValueError,match="sense"):
            sense_ports({"sense":specs})


def test_crossing_zero_on_a_finer_mesh_withholds_the_choice(tmp_path,capsys,monkeypatch):
    original = Snapshot.solve
    def corrupt(self,*args,**kwargs):
        result = original(self,*args,**kwargs)
        if kwargs["pitch"]<.1:
            result["pad_V"]["H.1"],result["pad_V"]["L.1"] = result["pad_V"]["L.1"],result["pad_V"]["H.1"]
        return result
    monkeypatch.setattr(Snapshot,"solve",corrupt)
    args = campaign(tmp_path,baseline="old")
    assert read(capsys,args)["recommended"]=="new"
    r = read(capsys,args+["--refine"],1)
    assert r["recommended"] is None
    assert "polarity" in str(r["unresolved"])


def test_annular_land_bridging_pads_cannot_win_as_an_ideal_wire(tmp_path,capsys):
    # P to N has a .6 mm gap. The drill clears both pads. The outer
    # ring touches both and conducts laterally through the copper sheet.
    pads = (pad("A",0)+pad("B",10)+
            (pad("P",3)+pad("N",6.6)).replace("(size 1 1)","(size 3 3)"))
    ends = track(0,3,.3)+track(6.6,10,.3)
    via = '(via (at 4.8 0)(size 1)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'
    before = pcb(tmp_path,pads+ends+track(3,6.6,3),"wide")
    after = pcb(tmp_path,pads+ends+track(3,6.6,.3)+via,"via")
    request = dict(net="V",positive="P.1",negative="N.1")
    spec = dict(boards={"input":before.name,"new":after.name},pitch_mm=.25,baseline="input",
                loads={"V":{"A.1":1,"B.1":-1}}, checks={"sense":{"divider":request}})
    manifest = tmp_path/"measure.json"
    for metric in ("probe_W","max_drop_V","sense_V/divider"):
        manifest.write_text(json.dumps(dict(spec,prefer=metric)))
        result = read(capsys,["--portfolio",str(manifest),"--refine"])
        assert result["recommended"]=="input"
        x,y = (result["records"][k]["samples"] for k in ("input","new"))
        assert min(y[metric])>max(x[metric])
        assert x["sense_V/divider"]==pytest.approx([.6*RHO/3]*3,rel=1e-6)
        seq = y["sense_V/divider"]
        assert len(seq)==3 and min(seq)>.6*RHO/3
        assert abs(seq[2]-seq[1])<abs(seq[1]-seq[0])
    assert ("(size 1)(drill .3)" in after.read_text())


def test_transitive_ideal_pad_contact_is_not_a_measured_zero(tmp_path,capsys):
    from haslam.review.checks import offset
    body = pad("A",0)+pad("H",4)+pad("X",5)+pad("L",6)+pad("B",10)+track(0,10,.5)
    src = pcb(tmp_path,body,"tied")
    s = Snapshot(src)
    r = s.solve("V",LOAD["V"],pitch=.25)
    assert set(r["ideal_pad_groups"][0])=={"H.1","X.1","L.1"}
    with pytest.raises(ValueError,match="ideal electrode"):
        offset(r,TAP)
    assert offset(dict(pad_V={"H.1":.01,"L.1":.01}),TAP)==0
    assert "ideal electrode" in s.solve("V",{"A.1":1,"H.1":-1,"L.1":1,"B.1":-1})["error"]
    args = board_args(tmp_path)
    args[0] = str(src)
    step = read(capsys,args+["--next"],1)
    assert "ideal electrode" in step["blocked_measurements"][0]["error"]
