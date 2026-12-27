# SPDX-License-Identifier: GPL-3.0-or-later
import json
from copy import deepcopy

import pytest

from haslam.review.__main__ import main, inspect
from haslam.review.frontier import compare
from test_review_dc import pad, pcb, track


def test_frontier_against_analytic_loops(tmp_path, capsys):
    axes = [["results", "V", "loss_W"], ["loops", "input", "drive_area_mm2"]]
    checks = tmp_path/"checks.json"
    checks.write_text(json.dumps({"loops":{"input":{"drive":[["V","A.1","B.1"],["G","D.1","C.1"]]}}}))
    loads = tmp_path/"loads.json"
    loads.write_text('{"V":{"A.1":1,"B.1":-1}}')
    reports = {}
    truth = {}
    for i in range(16):
        width, gap = .2+i*.04, 2+(7*i)%16
        layout = pad("A",0)+pad("B",11)+track(0,11,width)
        layout += pad("C",0,gap,net="G")+pad("D",11,gap,net="G")+track(0,11,y=gap,net="G")
        path = pcb(tmp_path, layout)
        before = path.read_bytes()
        assert not main([str(path),"--checks",str(checks),"--loads",str(loads),"--refine"])
        assert before == path.read_bytes()
        name = str(i)
        reports[name] = name+".json"
        (tmp_path/reports[name]).write_text(capsys.readouterr().out)
        truth[name] = (1.72e-5*10/(width*.035), 11*gap)
    manifest = tmp_path/"manifest.json"
    manifest.write_text(json.dumps(dict(axes=axes,reports=reports)))
    assert not main(["--frontier",str(manifest)])
    group, = json.loads(capsys.readouterr().out)["groups"].values()
    assert group.keys() == truth.keys()
    for name, (loss, area) in truth.items():
        assert group[name]["ranges"][0] == pytest.approx([loss]*2, rel=1e-6)
        assert group[name]["ranges"][1] == pytest.approx([area]*2, rel=1e-6)
        assert set(group[name]["dominated_by"]) == {k for k,(l,a) in truth.items() if l<loss and a<area}


def test_conservative_groups(tmp_path):
    path = pcb(tmp_path,pad("A",0)+pad("B",11)+track(0,11))
    a = inspect(path, {"V":{"A.1":1,"B.1":-1}}, refine=True)
    reports = {k:deepcopy(a) for k in ("a","b","other","broken","missing")}
    reports["b"]["results"]["V"]["refinement"]["loss_W"] *= 2
    reports["other"]["loads_sha256"] = "different"
    reports["broken"]["connectivity"]["split_nets"] = ["G"]
    del reports["missing"]["results"]["V"]["refinement"]
    ranking = compare(reports,[["results","V","loss_W"]])
    assert set(ranking["unresolved"]) == {"broken","missing"}
    assert len(ranking["groups"]) == 2
    assert not any(v["dominated_by"] for g in ranking["groups"].values() for v in g.values())
