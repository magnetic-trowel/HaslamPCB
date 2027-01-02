# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest
from haslam.review.__main__ import main, inspect
from haslam.review.coach import feedback
from haslam.review.summary import digest
from test_review_dc import pcb, pad, track


def test_revision(tmp_path, capsys):
    path = pcb(tmp_path,pad("A",0)+pad("B",11)+track(0,11))
    loads = {"V":{"A.1":1,"B.1":-1}}
    checks = {"loops":{"edge":{"drive":[["V","A.1","B.1"]]}}}
    report = inspect(path,loads,tracks=True,sections=True)
    report["checks_sha256"] = digest(checks)
    drc = dict(coordinate_units="mm", violations=[], unconnected_items=[],
               included_severities=["error"], ignored_checks=[], schematic_parity=[])
    args = [str(path),"--coach"]
    for k,value in (("loads",loads),("checks",checks),("report",report),("drc-report",drc)):
        p = tmp_path/(k+".json")
        p.write_text(json.dumps(value))
        args += ["--"+k,str(p)]
    assert main(args)==0
    result = json.loads(capsys.readouterr().out)
    r = result["loaded"][0]
    assert r["span"] == result["loops"][0]["drive"][0] == ["V","A.1","B.1",[11,0]]
    assert r["exclusive_track"][3]==.5
    assert not result["verified"]
    for key in ("checks","board","loads","fill_inputs"):
        with pytest.raises(ValueError,match=key):
            feedback(path,checks,loads,drc,dict(report,**{key+"_sha256":"bad"}))
    assert "loaded" not in feedback(path,checks,loads,dict(drc,included_severities=[]),report)
    drc["unconnected_items"] = [dict(severity="error",items=[
        dict(pos=dict(x=x,y=0),description="ignored text") for x in (0,11)])]
    issue = feedback(path,checks,loads,drc,report)
    assert "loaded" not in issue and issue["opens"]==1
    assert "ignored text" not in str(issue)
    assert issue["conflicts"][0]["nearest"] == [["V","A.1"],["V","B.1"]]
    assert issue["possible_paths"] == [r["span"]]
