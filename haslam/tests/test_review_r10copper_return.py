# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired conductor trials use only the declared paths and contact layers."""
from copy import deepcopy
import json

import numpy as np
import pytest
import shapely as sh

from haslam.review import assist, checks, copper_overlay, copper_return, loops
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, command


def _pair(tmp_path):
    def obj(text,i):
        return text[:-1]+f'(uuid "cdef{i:04d}-abcd-1234-bcde-0123456789ab"))'
    parts = EDGE
    for i,(n,a,b,y) in enumerate((("V","A","B",-1),("G","C","D",1),("P","E","F",3))):
        parts += pad(a,0,y,net=n)+pad(b,11,y,net=n)
        parts += obj(track(0,11,.24,y=y,net=n),i)
    for i in (1,10):
        parts += obj(f'(via (at {i} 1)(size .7)(drill .3)(layers "F.Cu" "B.Cu")(net "G"))',20+i)
    ring = '(pts (xy -1 -2)(xy 13 -2)(xy 13 5)(xy -1 5))'
    parts += obj('(zone (net "G")(layer "B.Cu")(connect_pads yes (clearance .16))'
                 f'(min_thickness .25)(polygon {ring})(filled_polygon (layer "B.Cu") {ring}))',50)
    board = pcb(tmp_path,parts)
    rules = dict(min_track_width=.13,min_clearance=.16,min_copper_edge_clearance=.3)
    board.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    drive = [["V","A.1","B.1"],["G","D.1","C.1"]]
    recv = [["P","E.1","F.1"],["G","D.1","C.1"]]
    links = [["B.1","D.1"],["C.1","A.1"],["F.1","D.1"],["C.1","E.1"]]
    spec = dict(drive=drive,receiver=recv,external_links=links)
    loads = {"V":{"A.1":2.,"B.1":-2.},"G":{"D.1":2.,"C.1":-2.}}
    cfg = dict(loops={"pair":spec},preserve_nets=["P"],compact_nets=["V"],
               return_trials=dict(loops=["pair"]))
    return board,loads,cfg


def _build(board,loads,cfg):
    s = Snapshot(board)
    r = inspect(s,loads,pitch=.5,sections=True)
    policy = assist.intent(s,loads,cfg)
    r["checks_sha256"] = policy["checks_sha256"]
    r["checks"] = checks.analyze(s,cfg,.5,False,results=r["results"])
    r["assist"] = assist.build(s,r,loads,policy,pitch=.5)
    return r


def _trials(report):
    return [q for q in report["assist"]["variants"] if q.get("source")=="contact-return"]


def _direct(view,spec,h):
    # Independent direct sum over the actual compressed closed quadrature.
    _,_,a = loops._loop(view,spec["drive"],h)
    _,_,b = loops._loop(view,spec["receiver"],h)
    origin = np.minimum(a[0].min(axis=0),b[0].min(axis=0))
    x,u = loops.compress(*a,h,origin)
    y,v = loops.compress(*b,h,origin)
    r = np.sqrt(((x[:,None]-y[None,:])**2).sum(axis=2)+(.45*h)**2)
    return .1*np.sum((u@v.T).real/r)


def test_closed_transfer_and_reversal_on_the_staged_geometry(tmp_path,capsys):
    path,loads,cfg = _pair(tmp_path)
    report = _build(path,loads,cfg)
    items = _trials(report)
    assert items,report["assist"]["skipped"]
    handle = assist.options(report)["copper_choices"]["return_plane"]
    assert handle["id"]==items[0]["id"] and handle["available"]
    spec = cfg["loops"]["pair"]
    for q in items:
        assert q["return_forecast"]["compact_envelopes"]=={}
        assert q["nets"]==["G"]
        v,_ = copper_overlay.build(Snapshot(path),q["edit"],set(loads))
        forecast = q["return_forecast"]
        assert forecast["common_net"]=="G" and forecast["layer"]=="F.Cu"
        assert forecast["added_mm2"]>0
        for h in (.5,.25):
            m = _direct(v,spec,h)
            reverse = dict(spec,receiver=[[n,b,a] for n,a,b in reversed(spec["receiver"])])
            assert _direct(v,reverse,h)==pytest.approx(-m)
            loaded = v.solve("G",loads["G"],pitch=h)
            z = (loaded["pad_V"]["D.1"]-loaded["pad_V"]["C.1"])/2
            if h==.5:
                assert m==pytest.approx(forecast["trial_mutual_nH"])
                assert z==pytest.approx(forecast["trial_shared_ohm"])
    saved = tmp_path/"report.json"
    saved.write_text(json.dumps(report))
    receipt = command(capsys,[str(path),"--report",str(saved),"--variant",items[0]["id"],
                              "--stage",str(tmp_path/"copy")])
    assert receipt["counts"]["pours"] and not receipt["refilled"]


def test_compact_hull_requires_explicit_permission(tmp_path):
    path,loads,cfg = _pair(tmp_path)
    cfg["return_trials"]["compact_envelopes"] = ["V"]
    report = _build(path,loads,cfg)
    items = _trials(report)
    assert items,report["assist"]["skipped"]
    copper = [p for n,p,_ in Snapshot(path)._shapes["F.Cu"] if n=="V"]
    hull = sh.union_all(copper).convex_hull.buffer(1e-6)
    assert any("V" in q["return_forecast"]["compact_envelopes"] for q in items)
    assert any("V" not in q["nets"] for q in items)
    for q in items:
        for p in q["edit"]["geometry"]["pours"]:
            if p["net"]=="V":
                assert p["layer"]=="F.Cu" and hull.covers(sh.Polygon(p["ring"]))
                assert q["estimated_compact_added_mm2"]["V"]>0


def test_not_run_without_opt_in(tmp_path,monkeypatch):
    board,loads,cfg = _pair(tmp_path)
    del cfg["return_trials"]
    monkeypatch.setattr(copper_return,"propose",lambda *a,**kw:pytest.fail("unexpected pair search"))
    report = _build(board,loads,cfg)
    assert not _trials(report)


parametrize = pytest.mark.parametrize


@parametrize("bad",[{},{"loops":["unknown"]},{"loops":["pair","pair"]},
                                 {"loops":["pair"],"compact_envelopes":["G"]},
                                 {"loops":["pair"],"extend":True}])
def test_invalid_return_declarations_are_rejected(tmp_path,bad):
    _,_,cfg = _pair(tmp_path)
    with pytest.raises(ValueError,match="return_trials"):
        checks.roles(dict(cfg,return_trials=bad))


def test_no_implicit_permission_on_protected_or_ambiguous_copper(tmp_path):
    board,loads,cfg = _pair(tmp_path)
    blocked = _build(board,loads,dict(cfg,preserve_nets=["P","G"]))
    assert not _trials(blocked)
    assert not assist.options(blocked)["copper_choices"]["return_plane"]["available"]
    cfg = deepcopy(cfg)
    cfg["loops"]["pair"].pop("external_links")
    unverified = _build(board,loads,cfg)
    assert not _trials(unverified)
    assert any("link" in why for why in unverified["assist"]["skipped"].values())


def test_all_named_receivers_retain_orientation_on_the_same_trial(tmp_path):
    path,loads,cfg = _pair(tmp_path)
    opposite = deepcopy(cfg["loops"]["pair"])
    opposite["receiver"] = [["G","C.1","D.1"],["P","F.1","E.1"]]
    opposite["external_links"][2:] = [["D.1","F.1"],["E.1","C.1"]]
    cfg["loops"]["reverse"] = opposite
    cfg["return_trials"]["loops"].append("reverse")
    report = _build(path,loads,cfg)
    rows = _trials(report)
    assert rows
    for q in rows:
        f = q["return_forecast"]
        other = next(iter(f["other_loops"].values()))
        for key in ("input_shared_ohm","trial_shared_ohm","input_mutual_nH","trial_mutual_nH"):
            assert other[key]==pytest.approx(-f[key])


def test_permission_digest_and_staged_identity_are_both_checked(tmp_path):
    board,loads,cfg = _pair(tmp_path)
    report = _build(board,loads,cfg)
    trial, *_ = _trials(report)
    trial["return_forecast"]["trial_mutual_nH"] = 42.
    with pytest.raises(ValueError,match="changed trial"):
        assist.options(report)
    report["checks"]["return_trials"]["permissions"]["request"]["loops"] = []
    policy = report["assist"]["policy"]
    with pytest.raises(ValueError,match="permission"):
        list(copper_return.propose(Snapshot(board),report,loads,policy,.5,variants=(),skipped={}))


def test_reciprocal_redistribution_preserves_widths_and_via_access(tmp_path):
    from haslam.review.summary import digest
    path,loads,cfg = _pair(tmp_path)
    # The receiver samples a short subinterval of the return conductor.
    text = path.read_text().rstrip()
    pads = pad("X",3,1,net="G")+pad("Y",8,1,net="G")
    path.write_text(text[:-1]+pads+")")
    spec = cfg["loops"]["pair"]
    spec["receiver"][1] = ["G","Y.1","X.1"]
    spec["external_links"][2:] = [["F.1","Y.1"],["X.1","E.1"]]
    report = _build(path,loads,cfg)
    items = _trials(report)
    child = [q for q in items if q["return_forecast"]["profile"]=="reciprocal"]
    assert child,report["assist"]["skipped"]
    row, = child
    parent = next(q for q in items if digest(q["edit"])==row["parent_edit_sha256"])
    assert row["edit"].get("tracks")==parent["edit"].get("tracks")
    for key in ("tracks","vias"):
        assert row["edit"]["geometry"].get(key)==parent["edit"]["geometry"].get(key)
    def plate(trial):
        return sh.union_all([sh.Polygon(p["ring"]) for p in trial["edit"]["geometry"]["pours"]
                             if p["net"]=="G" and p["layer"]=="F.Cu"])
    assert plate(parent).area>plate(row).area
    assert plate(parent).buffer(1e-6).covers(plate(row))
    view,_ = copper_overlay.build(Snapshot(path),row["edit"],set(loads))
    transfer = view.solve("G",{"D.1":1.,"C.1":-1.},pitch=.5)["pad_V"]
    forecast = row["return_forecast"]
    assert forecast["trial_shared_ohm"]==pytest.approx(transfer["Y.1"]-transfer["X.1"])
    assert forecast["trial_mutual_nH"]==pytest.approx(_direct(view,spec,.5))
