# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from copy import deepcopy
from types import SimpleNamespace as NS
import json
import math

import pytest
import shapely as sh
from haslam.board.model import Track, Via
from haslam.stage import dispatch, local_search as L, shortcuts


CELL = dict(cell="stage",current_A=2.,nets=dict(vin="IN",vout="OUT",gnd="G",sw="SW"))


def board():
    stack = NS(copper=["F.Cu","B.Cu"],cu_thickness=[.035,.035])
    via = Via("v","IN",5.,5.,.6,.3,stack.copper)
    legs = [Track("a","IN","F.Cu",.2,(1.,5.),(5.,5.)),
            Track("b","IN","B.Cu",1.,(5.,5.),(5.,9.))]
    return NS(outline=[sh.box(0,0,10,10)],rules=None,stackup=stack,
              footprints=[],vias=[via],tracks=legs)


def test_descent_follows_i_squared_r_and_rewrites_both_layers():
    b = board()
    edits,move = L.proposals(b,[CELL])[0]
    p = edits["v"]
    assert edits["a"][1]==("F.Cu",*p) and edits["b"][0]==("B.Cu",*p)
    assert p[0]<5 and p[1]>5 and abs(p[0]-5)>abs(p[1]-5)
    def resistance(x):
        return math.dist(x,(1,5))/.2+math.dist(x,(5,9))
    assert resistance(p)<resistance((5,5))
    assert move["score_gain"]==pytest.approx(4*(resistance((5,5))-resistance(p))/.035)
    text = ('(kicad_pcb (via (at 5 5) (uuid "v")) (segment (start 1 5) (end 5 5) (layer "F.Cu") (uuid "a"))'
            ' (segment (start 5 5) (end 5 9) (layer "B.Cu") (uuid "b")) (via (at 1 1) (uuid "fixed")))')
    out=shortcuts.rewrite(text.replace(" (segment ","\n  (segment ").replace(" (via ","\n  (via "),edits)
    assert out.count(f"{p[0]:.6f} {p[1]:.6f}")==3
    assert '(via (at 1 1) (uuid "fixed"))' in out


def test_foreign_trace_and_same_net_taps_block_motion():
    b=board()
    best=L.proposals(b,[CELL])[0][0]["v"]
    b.tracks.append(Track("s","S","B.Cu",.1,(best[0],0.),(best[0],10.)))
    alternative=L.proposals(b,[CELL])[0][0]["v"]
    assert alternative[0]-best[0]>=.35
    b.tracks[-1]=Track("sense","IN","F.Cu",.1,(3,5),(3,3))
    next_point=L.proposals(b,[CELL])[0][0]["v"]
    assert sh.LineString([(1,5),next_point]).distance(sh.Point(3,5))<=.15


def test_unmodified_specialist_and_locked_or_sensitive_branches():
    b=board()
    b.vias.append(Via("held","IN",8.,1.,.6,.3,b.stackup.copper))
    b.tracks.append(Track("held-track","IN","B.Cu",.3,(8.,1.),(8.,4.)))
    fixed=[("IN",(8,1))]
    assert all(not {"held","held-track"}.intersection(edits) for edits,_ in L.proposals(b,[CELL],fixed=fixed))
    assert not L.proposals(b,[dict(CELL,sensitive=["IN"])])
    b.tracks[0].locked=True
    assert not L.proposals(b,[CELL],fixed=fixed)
    b.tracks[0].locked=False
    b.vias[0].locked=True
    assert not L.proposals(b,[CELL],fixed=fixed)


@ pytest.mark.parametrize("failure",["drc","specialist","plane",None])
def test_local_child_only_after_checks(tmp_path,monkeypatch,failure):
    from haslam import module
    from haslam.route import drc,critical_recheck
    from haslam.stage import mechanics
    b=board()
    next_b=deepcopy(b)
    next_b.vias[0].x,next_b.vias[0].y=L.proposals(b,[CELL])[0][0]["v"]
    base=tmp_path/"parent"
    (base/"offers").mkdir(parents=True)
    (base/"offers"/"stage.json").write_text(json.dumps(dict(anchor=dict(ref="U1"))))
    src=base/"out.kicad_pcb"
    src.write_text("unchanged")
    (tmp_path/"in.kicad_pcb").write_text("host")
    parent=dict(tag="parent",selected={"stage":"stage.json"},axes={"loss.copper":1.},retained=True,
                mechanical={"clear":True},plane=False,output=dispatch.digest(src))
    monkeypatch.setattr(dispatch,"load",lambda path:next_b if path.parent.name=="trial" else b)
    monkeypatch.setattr(dispatch,"recognize",lambda b:[CELL])
    monkeypatch.setattr(module,"plan",lambda *a,**kw:{"vias":[]})
    monkeypatch.setattr(shortcuts,"rewrite",lambda *a:"modified")
    monkeypatch.setattr(dispatch,"measure",lambda *a:{"retained":failure!="specialist"})
    monkeypatch.setattr(mechanics,"inspect",lambda *a:{"clear":True})
    monkeypatch.setattr(critical_recheck,"fills_of",lambda path:
                       {"IN":{"B.Cu":[sh.box(4,4,6,6)]}} if failure=="plane" and path==src else {})
    def check(path,receipt,cache):
        assert cache is False
        from pathlib import Path
        answer=dict(violations=[dict(severity="error")] if failure=="drc" else [],unconnected_items=[])
        Path(receipt).write_text(json.dumps(answer))
        return answer
    monkeypatch.setattr(drc,"run",check)
    result=L.local(tmp_path,"trial",parent,9,90)
    assert src.read_text()=="unchanged"
    assert bool(result)==(failure is None)
    assert (tmp_path/"trial"/"member.json").exists()==bool(result)
    assert (tmp_path/"trial"/"out.kicad_pcb").exists()==bool(result)
    if result:
        monkeypatch.setattr(drc,"run",lambda *a,**kw:pytest.fail("repeated DRC"))
        assert L.local(tmp_path,"duplicate",parent,10,90,exclude={result["output"]}) is None
        reasons=json.loads((tmp_path/"duplicate"/"via-rejections.json").read_text())
        assert reasons and all(m["rejected"]=="already evaluated" for m in reasons)
