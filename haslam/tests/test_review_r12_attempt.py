# SPDX-License-Identifier: GPL-3.0-or-later
"""Missing reports, solver status and actual CAD findings must remain distinct."""
from copy import deepcopy
import json

import pytest

from haslam.review import attempt
from haslam.review.__main__ import main


def clean():
    return dict(included_severities=["error","warning"],unconnected_items=[],
                coordinate_units="mm",violations=[],schematic_parity=[],ignored_checks=[])


def item(kind="clearance",level="error",x=0):
    return dict(severity=level,type=kind,description="must not echo",
                items=[dict(pos=dict(x=x,y=2),description="must not echo")])


def interrupted():
    return dict(status="routed",budget_s=210,router=dict(rc=0,timed_out=False,report=dict(
        slot_gave_up=True,job_timeout_s=5.,slot_wait_s=95.,incomplete=3,final_state="TIMED_OUT")))


def test_inner_timeout_and_saved_route_are_independent(tmp_path,capsys):
    d=tmp_path/"drc.json"
    log=tmp_path/"route.json"
    native=clean()
    log.write_text(json.dumps(interrupted()))
    args=["--router-report",str(log)]
    assert main(args)==1
    status=json.loads(capsys.readouterr().out)
    assert status["holds"]==["missing_native_report"] and not status["verified"]
    args.extend(["--drc-report",str(d)])
    d.write_text(json.dumps(native))
    assert main(args)==0
    data=json.loads(capsys.readouterr().out)
    assert not data["verified"] and data["route"]["interrupted"] and not data["holds"]
    assert data["route"]["slot_wait_s"]==95 and "physics" in data["next"]
    native["unconnected_items"].append(item("unconnected_items"))
    d.write_text(json.dumps(native))
    assert main(args)==1
    data=json.loads(capsys.readouterr().out)
    assert data["native"]["opens"]==1 and "Retry routing" in data["next"]
    with pytest.raises(SystemExit):
        main(args+["--pitch","0.1"])


def test_reported_completion_with_five_errors_and_no_opens():
    native=clean()
    native["violations"]=[item("clearance",x=i) for i in range(4)]+[item("hole_clearance")]
    native["violations"].append(item("text_height","warning"))
    native["source"]="must not echo"
    native["ignored_checks"]=[dict(key="non_text",description="must not echo")]
    output=attempt.inspect(native,dict(status="routed",router=dict(report=dict(final_state="COMPLETED"))),limit=2)
    assert "must not echo" not in json.dumps(output)
    checks=output["native"]
    assert checks["warnings"]=={"text_height":1}
    assert output["holds"]==["native_errors"] and not output["route"]["interrupted"]
    assert checks["error_count"]==5 and checks["opens"]==0 and checks["without_location_here"]==3
    assert [m["kind"] for m in checks["locations"]]==["clearance","hole_clearance"]
    assert len(attempt.inspect(native,limit=0)["native"]["locations"])==5
    native["coordinate_units"]="in"
    assert not attempt.inspect(native)["native"]["locations"]


def test_absent_error_coverage_parity_and_exclusions():
    original=clean()
    d=deepcopy(original)
    d.pop("included_severities")
    assert "native_error_coverage_unknown" in attempt.inspect(d)["holds"]
    d["unconnected_items"].append(item("unconnected_items","exclusion"))
    d["schematic_parity"].append(item("x"))
    answer=attempt.inspect(d)
    assert "inspect_suppressed_connections" in answer["holds"]
    assert answer["native"]["errors"]=={"schematic":1}
    assert answer["native"]["excluded"]=={"opens":1}
    for v in (dict(violations=[]),dict(original,violations=[item("x","untrusted")]),
              dict(original,unconnected_items=False)):
        with pytest.raises(ValueError):
            attempt.inspect(v)
    for limit in (None,"1",True,-1):
        with pytest.raises(ValueError):
            attempt.inspect(original,limit=limit)
    for v in ("1",True,-1,10**400):
        report=interrupted()
        report["router"]["report"]["slot_wait_s"]=v
        with pytest.raises(ValueError):
            attempt.inspect(original,report)


def test_unused_infinite_cost_never_enters_an_observation(tmp_path):
    path=tmp_path/"host.json"
    attempt_data=interrupted()
    attempt_data["other"]={"unchosen":[float("inf")]}
    path.write_text(json.dumps(attempt_data))
    result=attempt.read_attempt(route_path=path)
    assert result["route"]["interrupted"]
    assert result["route"]["nonfinite_outside_telemetry"]==1
    assert "Infinity" not in json.dumps(result,allow_nan=False)
    attempt_data["router"]["report"]["job_timeout_s"]=float("inf")
    path.write_text(json.dumps(attempt_data))
    with pytest.raises(ValueError):
        attempt.read_attempt(route_path=path)
    path.write_text('{"router":{},"router":{}}')
    with pytest.raises(ValueError,match="duplicate"):
        attempt.read_attempt(route_path=path)
