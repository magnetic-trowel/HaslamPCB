# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise SPICE inputs and holds without starting an editor or online service."""
from types import SimpleNamespace

import pytest
from sim10 import audit_measurements, copper, supported_point, pin_point
from switch_probe10 import once


def test_balanced_probe_preserves_sign_and_rejects_other_nets():
    design=SimpleNamespace(pin_net={"pin:A.1":"v","pin:B.1":"v","pin:C.2":"v"},
                           parts=[SimpleNamespace(ref="C")])
    t=copper({"v":{"A.1":2,"B.1":-.6,"C.2":-1.4}},design)
    assert t.exclude==["C"]
    assert "Iport0_1 <A.1> <B.1> DC -0.6" in t.lines
    assert t.meas_names()==["cu0"]
    with pytest.raises(ValueError,match="wrong rail"):
        copper({"v":{"A.1":1,"B.2":-1}},design)
    with pytest.raises(ValueError,match="unbalanced"):
        copper({"v":{"A.1":1,"B.1":-.99}},design)


def test_no_verdict_from_partial_waveform_or_assumed_inputs():
    record=dict(kind="prescribed_dc",requirements=[],nets=["v"],unknown=[],problems=[],
                info={"p":dict(ideal={"typ":0.},routed={"typ":.012})})
    assert audit_measurements(record)["values"]["total_W"]==.012
    for issues in (dict(unknown=["no load"]),dict(problems=["failed"]),
                   dict(incomplete=["split"]),dict(info={}),dict(info={"p":{"ideal":{"typ":0}}})):
        result=audit_measurements(dict(record,**issues))
        assert result["hold"] and not result["values"]


def test_no_invented_operating_points_or_swapped_boost_inputs():
    op=dict(vin="a",vout="b",switch="s",ground="g",V_in_V=4,V_out_V=12,
            topology="boost",controller="U1")
    point=dict(name="nominal",duty=.3,frequency_Hz=2e6,rise_s=3e-9,fall_s=3e-9,
               current_A=.5,swing_V=12.)
    wave={"nodes":{"s":{"corners":[point]}}}
    cell=dict(id="cell:boost:U1",sw="s",gnd="g",rail="b",excite={})
    brief=dict(nets={k:dict(volts_assumed={"fact":"unavailable"}) for k in "ab"},structures=[cell])
    assert supported_point(brief,op,wave,"nominal")==("cell:boost:U1",.3)
    assert brief["nets"]["b"]=={"volts":12}
    assert cell["excite"]["I"]==.5
    with pytest.raises(ValueError):
        supported_point(brief,op,wave,"absent")
    point["swing_V"]=4
    with pytest.raises(ValueError,match="roles"):
        supported_point(brief,op,wave,"nominal")


def test_one_run_preserves_measurement_set_and_duration():
    from haslam.sim.testbench import Test as Case
    t=Case(id="pulse",kind="cell",lines=[".param D=0.5",".tran {min(T_SW/20,2.5e-10)} {12/F_SIM}"]+[
        ".meas tran "+v+" from={8/F_SIM} to={12/F_SIM}"
        for v in ("vsw_max MAX v(sw)","vsw_min MIN v(sw)","v_far AVG v(far)")]+[
        ".control","run","let haslam_t0 = haslam_t1*8/12","print p_loss",".endc"])
    q=once(pin_point(t,.37),2)
    assert q.lines.count("run")==1 and ".param D=0.37" in q.lines
    assert ".tran {min(T_SW/20,2.5e-10)/2} {12/F_SIM}" in q.lines
    assert sorted(t.meas_names())==sorted(q.meas_names())
    assert ".option klu" not in t.lines and ".option klu" in q.lines
    from haslam.sim.ngspice import CELL_TRANSIENT
    converted=once(t,klu=False)
    converted.lines.insert(0,CELL_TRANSIENT)
    converted.lines.insert(converted.lines.index("quit"),"echo haslam_cell_complete")
    assert once(converted,klu=False).lines==converted.lines
    converted.lines.remove("quit")
    with pytest.raises(ValueError):
        once(converted)
    t.lines[2]=t.lines[2].replace("8/F_SIM","6/F_SIM")
    with pytest.raises(ValueError):
        once(t)
