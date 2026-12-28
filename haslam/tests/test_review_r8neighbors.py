# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check actual adjacent faces, independently of the DC ordering."""
import json
from types import SimpleNamespace

import pytest
import shapely as sh

from haslam.review import neighbors
from haslam.review.actions import next_step
from haslam.review.trade import exposure, copper_identity
from test_review_dc import pad, pcb, track
from test_review_returns import sample, screen, stroke
from test_review_r8assist import command
from test_review_r8trade import LOAD


def test_face_bores_both_sides_and_span():
    # A solid 4 x 4 fill plus a track can hide drills in the union. Only
    # the non-plated hole runs throughout. The blind cuts don't coincide.
    layers = ["F", "I1", "I2", "B"]
    board = SimpleNamespace(stackup=SimpleNamespace(copper=layers,gaps=[1.]*3,er=[2.]*3),
                            footprints=[],vias=[])
    metal = sh.box(0,0,4,4)
    name = {"F":"S","I1":"G","I2":"Q","B":"P"}
    snapshot = SimpleNamespace(board=board,_holes=[sh.box(0,0,1,1)],
        _plated={"F":[("S",sh.box(1,1,2,3))],"I1":[("G",sh.box(2,2,3,3))]},
        _shapes={l:[(name[l],metal,None)] for l in layers})
    surfaces = exposure(snapshot, set(name.values()))
    assert [surfaces[k]["area_mm2"] for k in "SGQP"] == [13,14,15,15]
    assert surfaces["S"]["overlap_mm2"] == 12
    assert surfaces["Q"]["overlap_mm2"] == 14+15
    assert surfaces["S"]["plate_pF"] == pytest.approx(12*2*.0088541878128)
    raw = copper_identity(snapshot)
    snapshot._shapes["F"] = [("S",metal.difference(sh.box(1,1,2,3)),None)]
    assert copper_identity(snapshot) == raw


def test_through_slot_and_blind_bore_in_saved_plane(tmp_path):
    poly = "(pts (xy -1 -2)(xy 11 -2)(xy 11 2)(xy -1 2))"
    plane = f'(zone (net "G")(layer "B.Cu")(polygon {poly})(filled_polygon {poly}))'
    hole = '''(footprint "Hole" (layer "F.Cu")(at 5 0)(property "Reference" "J")
              (pad "1" thru_hole oval (at 0 0)(size 2.4 1.2)(drill oval 1.4 0.6)
               (layers "*.Cu")(net "G")))'''
    board = sample(tmp_path,hole+plane)
    assert exposure(board,["G"])["G"]["by_layer_mm2"]["B.Cu"] == pytest.approx(
        48-.6*.8-.3**2*3.14159,abs=.002)
    # The signal can pass over a blind drill from B to In2. A through
    # contact directly on the signal would already fail connectivity.
    blind = '(via blind (at 5 0)(size .9)(drill .5)(layers "In2.Cu" "B.Cu")(net "G"))'
    board = sample(tmp_path,stroke()+blind+plane+pad("R",1,layer="B.Cu",net="G"))
    assert screen(board)["uncovered_mm"] == pytest.approx(.5)


def test_moved_supply_behind_feedback_cli(tmp_path,capsys):
    def board(name,width):
        other = ["B.Cu","/VSENSE"]
        fb = pad("R1",2,.65,*other)+pad("R2",8,.65,*other)+track(2,8,.2,.65,*other)
        return pcb(tmp_path,pad("A",0)+pad("B",10)+track(0,10,width)+fb,name)
    a,b = board("base",.2),board("wider",1.4)
    loads = tmp_path/"loads.json"
    loads.write_text(json.dumps(LOAD))
    args = [str(b),"--before",str(a),"--loads",str(loads),"--pitch",".25","--refine"]
    saved = tmp_path/"direct.json"
    saved.write_text(json.dumps(command(capsys,args)))
    witness = [dict(net="/VSENSE",layer="B.Cu",pads=["R1.1","R2.1"], changes=[
        dict(net="V",layer="F.Cu",delta_mm2=1.85,change="new")])]
    for mode in ("--summary","--actions","--next"):
        assert command(capsys,["--report",str(saved),mode])["check_neighbors"] == witness
    spec = tmp_path/"choice.json"
    spec.write_text(json.dumps(dict(baseline="base",boards={"base":a.name,"option":b.name},
                                    pitch_mm=.25,loads=LOAD)))
    portfolio = command(capsys,["--portfolio",str(spec)])
    assert portfolio["recommended"] == "option"
    saved.write_text(json.dumps(portfolio))
    show = ["--report",str(saved)]
    assert command(capsys,show+["--summary","--limit","0"])["rows"]["option"]["check_neighbors"] == witness
    assert command(capsys,show+["--next"])["primary"]["check_neighbors"] == witness
    assert command(capsys,show+["--actions"])["check_neighbors"] == witness
    assert not neighbors.changes(*([portfolio["records"]["option"]["neighbors"]]*2))


def test_unknown_fill_or_unobserved_drive_does_not_report_a_lost_face():
    assert not neighbors.watch(None,{},{"zone_layers":[{"status":"stale"}]},())
    old = dict(observed=["P"],contacts={},named=[],faces=[
        dict(net="A",layer="F",neighbor="P",opposite="B",mm2=.3)])
    new = dict(old,observed=[],faces=[])
    assert not neighbors.changes(old,new)
    assert neighbors.brief(old,dict(new,observed=["P"]),3)[0]["changes"][0]["change"] == "lost"


def test_receiver_declared_first_and_only_unpaired_drives_flagged(tmp_path,capsys):
    from test_review_loops import branch,rect
    p = pcb(tmp_path,branch("P",0)+branch("G",3)+branch("S",6))
    loads, checks = tmp_path/"loads.json", tmp_path/"checks.json"
    loads.write_text(json.dumps({n:{n+"a.1":1,n+"b.1":-1} for n in ("P","G")}))
    links = [["Pb.1","Gb.1"],["Ga.1","Pa.1"]]
    checks.write_text(json.dumps(dict(loops=dict(
        one=dict(drive=rect("P","G"),external_links=links),
        both=dict(drive=rect("P","G"),receiver=rect("S","G"),
                  external_links=links+[["Sb.1","Gb.1"],["Ga.1","Sa.1"]])))))
    run = command(capsys,[str(p),"--loads",str(loads),"--checks",str(checks),"--guide","traces","--refine"])
    assert next_step(run)["roles"]["drive_without_receiver"] == ["one"]
    spec = tmp_path/"choice.json"
    spec.write_text(json.dumps(dict(baseline="old",boards={"old":p.name,"new":p.name},pitch_mm=.4,
                    loads=json.loads(loads.read_text()),checks=json.loads(checks.read_text()))))
    full = command(capsys,["--portfolio",str(spec)])
    saved = tmp_path/"compared.json"
    saved.write_text(json.dumps(full))
    card = command(capsys,["--report",str(saved),"--next"])
    assert card["drive_without_receiver"] == ["one"]
    by_loop = {x["loop"]:x for x in card["primary"]["drive_mohm"]}
    summary = command(capsys,["--report",str(saved),"--summary"])
    assert set(by_loop)=={"one","both"}
    # Two isolated 10 mm x 0.5 mm rails of 35 µm copper in the drive.
    for loop,item in by_loop.items():
        actual = 2*10*1.72e-5*1e3/(.5*.035)
        assert item["before"]==item["after"]==pytest.approx(actual,rel=1e-5)
        assert summary["rows"]["old"]["drive_mohm"][loop]==pytest.approx(actual,rel=1e-5)
        assert summary["rows"]["old"]["drive_area_mm2"][loop]==pytest.approx(33)
        assert summary["rows"]["new"]["drive_area_mm2"][loop]==pytest.approx(33)
    old = dict(observed=["G","P"],contacts={"B":[f"R{i}.1" for i in range(4)]},named=["B"],faces=[])
    new = dict(old,faces=[dict(net=n,layer="F",neighbor=d,opposite="B",mm2=mm2)
                        for n,d,mm2 in (("A","P",20.),("B","P",.01),("B","G",1.))])
    card = {}
    neighbors.annotate(card,old,new,1)
    assert card["neighbor_count"] == 2
    first, = card["check_neighbors"]
    assert first["net"]=="B" and first["pad_count"]==4 and first["change_count"]==2
    assert len(neighbors.brief(old,new,0)[0]["pads"]) == 4
