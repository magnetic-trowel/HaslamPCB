# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operating evidence must survive the actual prepare/refine/audit lifecycle."""
import json
import pytest
from haslam.stage import dispatch, evidence, switching, production


def test_controller_snapshot_rejects_add_remove_change(tmp_path):
    src=tmp_path/"test.kicad_pcb"
    file=src.with_suffix(".components.json")
    assert evidence.controller_document(src)==(None,None)
    file.write_text('{"clock":1}')
    with pytest.raises(ValueError,match="changed"):
        evidence.controller_document(src,dict(components_sha256=None))
    stamp,data=evidence.controller_document(src)
    assert stamp==dispatch.digest(file) and data=={"clock":1}
    for replacement in ('{"clock":2}',None):
        if replacement:
            file.write_text(replacement)
        else:
            file.unlink()
        with pytest.raises(ValueError,match="changed"):
            evidence.controller_document(src,dict(components_sha256=stamp))
    file.write_text("{}")
    with pytest.raises(ValueError,match="missing"):
        evidence.controller_document(src)


def test_all_used_stages_receive_the_same_document(tmp_path, monkeypatch):
    path=tmp_path/"test.kicad_pcb"
    source=path.with_suffix(".components.json")
    source.write_text('{"clock":1}')
    folder=tmp_path/"output"
    (folder/"eval").mkdir(parents=True)
    cells=[dict(cell=str(i),used=i!=1,reason=None,engine="fixture") for i in range(3)]
    monkeypatch.setattr(dispatch,"load",lambda p:object())
    monkeypatch.setattr(evidence,"bind",lambda b,d:d)
    monkeypatch.setattr(dispatch,"prepare",lambda *a:dict(
        cells=[dict(c,required=False) for c in cells],implementation="M19m+M19n",offers=str(folder/"offers")))
    monkeypatch.setattr(dispatch,"audit",lambda report,*a:dict(report,complete=True,
        via_in_pad=dict(complete=True,warnings=[])))
    seen=[]
    caches=[]
    def refine(p,c,f,*,components,host_cache):
        caches.append(host_cache)
        seen.append((c["cell"],components))
        return dict(complete=True)
    monkeypatch.setattr(switching,"refine",refine)
    assert dispatch.main(["prepare",path,folder])==0
    assert dispatch.main(["refine",path,folder,path])==0
    assert seen==[("0",{"clock":1}),("2",{"clock":1})]
    assert caches[0] is caches[1]
    file=folder/"eval/modules.json"
    report=json.loads(file.read_text())
    assert not report["complete"]
    assert report["cells"][0]["study"]["components_sha256"]==dispatch.digest(source)
    assert dispatch.main(["audit",path,folder,path])==0
    source.write_text('{"clock":2}')
    for fn in (lambda:dispatch.main(["audit",path,folder,path]),lambda:production.verified(path,folder)):
        with pytest.raises(ValueError,match="changed"):
            fn()


def test_dirty_layout_cannot_start_a_study(tmp_path,monkeypatch):
    from haslam.route import drc
    path=tmp_path/"test.kicad_pcb"
    monkeypatch.setattr(drc,"stage_board",lambda *args:path)
    monkeypatch.setattr(drc,"run",lambda *args,**kw:dict(unconnected_items=[],violations=[
        dict(type="clearance",severity="error"),dict(type="clearance",severity="warning")]))
    result=switching.refine(path,{},tmp_path)
    assert not result["complete"] and result["errors"]=={"clearance":1}
    assert result["opens"]==0


def test_routed_cache_binds_actual_refill_project_and_components(tmp_path):
    import shapely as sh
    p = tmp_path/"a.kicad_pcb"
    q = tmp_path/"b.kicad_pcb"
    for board in (p, q):
        board.write_text("A")
    def key(board, net="V", layer="F.Cu", w=1., clock=1):
        return switching._host_key(board, {net:{layer:[sh.box(0, 0, w, 1)]}}, {"clock":clock})
    original = key(p)
    assert original == key(q)
    assert all(k != original for k in (key(q, net="G"), key(q, layer="B.Cu"),
                                      key(q, w=1.000001), key(q, clock=2)))
    for f in (q.with_suffix(".kicad_pro"), q.with_suffix(".kicad_dru"),
              q.with_suffix(".haslam_intent.json"), tmp_path/"drc.json", q):
        f.write_text("B")
        assert key(q) != original
        f.unlink()


def test_refine_reuses_only_completed_host_evaluation(tmp_path, monkeypatch):
    from haslam.route import drc, critical_recheck
    from haslam.board import kicad_file
    from haslam.stage import study, operating
    from haslam.excite import evaluate
    from haslam.physics import coverage
    path = tmp_path/"board.kicad_pcb"
    path.write_text("A")
    counts = dict(checks=0, fills=0, physics=0, studies=0)
    def check(*args, **kw):
        counts["checks"] += 1
        return dict(unconnected_items=[], violations=[])
    def fill(p, *, raw_zones):
        counts["fills"] += 1
        return {}
    def solve(*args, **kw):
        counts["physics"] += 1
        return dict(total=dict(complete=True, robust=2, worst=3),
                    cells=[dict(L_loop_nH=1, R_loop_mohm=2)],
                    observations=[dict(id="loss.copper", values=[.02])])
    def run(self, seeds, realize, *, physical, trace, **kw):
        counts["studies"] += 1
        assert physical(*seeds["host"])["loss.copper"] == .02
        trace["complete"] = True
        return dict(intervals={}, front=["host"])
    monkeypatch.setattr(drc, "run", check)
    monkeypatch.setattr(critical_recheck, "fills_of", fill)
    monkeypatch.setattr(kicad_file, "load", lambda p: object())
    monkeypatch.setattr(switching, "terminals", lambda *args: ({}, {}))
    monkeypatch.setattr(switching, "state_weights", lambda d: {})
    monkeypatch.setattr(operating, "lead_cases", lambda *args: ())
    monkeypatch.setattr(study.Study, "run", run)
    monkeypatch.setattr(evaluate, "evaluate", solve)
    monkeypatch.setattr(coverage, "verified", lambda ev: True)
    monkeypatch.setattr(evidence, "receipt", lambda *args: {})
    cache = {}
    def refine(name):
        cell = dict(cell=name, nets=dict(gnd="G"))
        return switching.refine(path, cell, tmp_path/name, host_cache=cache)["coverage"]["host"]
    assert "reused_from" not in refine("one")
    assert refine("two")["reused_from"] == dict(cell="one", candidate="host")
    path.with_suffix(".kicad_dru").write_text("changed")
    assert "reused_from" not in refine("three")
    assert counts == dict(checks=3, fills=3, physics=2, studies=3)
