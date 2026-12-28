# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check normalized pulse physics, disclosed assumptions and the installed path."""
from copy import deepcopy
import json
import math

import numpy as np
import pytest
import shapely as sh

from haslam.review import actions, assist, eddy, electric, switching, trade
from haslam.review.dc import Snapshot
from haslam.review.stage import stage
from test_review_dc import pad, pcb
from test_review_loops import rect
from test_review_r8assist import command
from test_review_r8reinforce import wire


def stimulus():
    case = dict(name="run", frequency_Hz=1.e6, rise_s=5.e-9, fall_s=11.e-9,
                swing_V=12., current_A=2., duty=.31)
    drive = rect("P","G")
    loop = dict(drive=drive,external_links=[["Pb.1","Gb.1"],["Ga.1","Pa.1"]])
    node = dict(source="Declared operating point",assumptions=["Hard PWM, assumed edges"],
                drive="bypass",corners=[case,dict(case,name="light",current_A=.1)])
    return dict(compact_nets=["S"],loops=dict(bypass=loop),
                switching=dict(schema=switching.SCHEMA,nodes={"S":node},loads="mean",
                               operating="run",hard_edges=2))


def specimen(tmp_path):
    obj = '(gr_rect(start -2 -2)(end 13 9)(stroke(width 0.1)(type solid))(fill no)(layer "Edge.Cuts"))'
    loads = {}
    for i,name in enumerate(["P","G","S"]):
        y = i*3
        route = wire(0,11,i+1,y=y,net=name)
        if name in ("P","G"):
            route = route.replace("(width 0.2)","(width 0.85)")
        obj += pad(name+"a",0,y,net=name)+pad(name+"b",11,y,net=name)+route
        current = [.62,-1.38,2.][i]
        loads[name] = {name+"a.1":current,name+"b.1":-current}
    return pcb(tmp_path,obj), loads


def test_trapezoid_parseval_and_dc_limit():
    spec = stimulus()["switching"]
    case = spec["nodes"]["S"]["corners"][0]
    d,f = case["duty"],case["frequency_Hz"]
    # Independent time-domain integration. Linear flat-top pulse with two
    # different edge times and the declared width measured at half height.
    t = (np.arange(200000)+.5)/200000.
    u,v = f*case["rise_s"],f*case["fall_s"]
    amps = 2.*np.interp(t,[0,u,d+(u-v)/2,d+(u+v)/2],[0,1,1,0])
    var,weighted,energy,factors = switching.spectrum(f,d,case["rise_s"],case["fall_s"],.035)
    assert amps.mean() == pytest.approx(2*d)
    assert np.var(amps) == pytest.approx(4*var)
    assert np.cumsum(energy)[-1] == pytest.approx(var,rel=1.e-7)
    assert weighted > var
    assert np.all(factors.real>=1.) and np.all(factors.imag>0.)
    assert 2*np.abs(np.fft.rfft(amps)[1:61]/len(t))**2 == pytest.approx(
        4*energy[:60],abs=1e-8)
    leg = dict(net="X",source="1",sink="2",sheet_ohm={},resistance_ohm=.002)
    p = switching.pulse([leg],case,{})
    assert p["pulse_W"] == pytest.approx(amps.var()*.002)
    assert p["pulse_W"] + (2*d)**2*.002 == pytest.approx(np.mean(amps**2)*.002)


def test_reject_mixed_or_unverified_excitations():
    spec = stimulus()["switching"]
    check = switching.validate
    check(spec,{"S"},{"bypass":{}})
    for bad in [dict(loads="rms"), dict(operating="missing"), dict(hard_edges=True),
                dict(dvdt=9), dict(hard_edges=0),dict(schema="unknown")]:
        with pytest.raises(ValueError):
            check(dict(spec,**bad),{"S"},{"bypass":{}})
    for bad in [dict(frequency_Hz=-1),dict(rise_s=1.e-6),dict(fall_s=math.nan),
                dict(current_A=False),dict(name="light"),dict(swing=20)]:
        trial = deepcopy(spec)
        trial["nodes"]["S"]["corners"][0].update(bad)
        with pytest.raises(ValueError):
            check(trial,{"S"},{"bypass":{}})
    with pytest.raises(ValueError):
        check(spec,set(),{"bypass":{}})
    with pytest.raises(ValueError):
        check(spec,{"S"},{})


def test_isolated_disk_and_dissimilar_plate_meshes():
    disk = sh.Point(0,0).buffer(1,quad_segs=64)
    exact = 8*electric.EPS_PF_MM
    for fine in (False,True):
        p,h = electric._mesh([(True,0.,disk)],fine)
        c,res,_ = electric._solve(p,1.,1.)
        assert c == pytest.approx(exact,rel=.05)
        assert res < 1.e-8
        bigger = p.copy()
        bigger[:,:3] *= 5
        bigger[:,3] *= 25
        assert electric._solve(bigger,5.,1.)[0] == pytest.approx(5*c,rel=1e-9)
        # Opposite plates with fringing. Closer reference must raise C.
        plate = sh.box(-2,-2,2,2)
        v = []
        for gap in (.8,.25):
            tiles,_ = electric._mesh([(True,0.,disk),(False,gap,plate)],fine)
            v.append(electric._solve(tiles,gap,4.)[0])
        assert v[1] > v[0] > c


def test_passivity_of_one_eddy_mode():
    energy = np.array([.25])
    f = 1e6
    omega = 2*math.pi*f*1e-9
    model = dict(order=1,eigen_ns=[100.],coupling=[.1],dc_nH=2.,
                 legs=[[[.75]],[[.25]]])
    extra,carrier = eddy.redistribution(model,f,energy,np.ones(1))
    # Eliminate one independent shorted loop from its 2x2 impedance matrix.
    impedance = 1j*omega*2. - (1j*omega*.1)**2/(1+1j*omega*100.)
    assert sum(extra) == pytest.approx(.25*impedance.real)
    assert extra[0] == pytest.approx(3*extra[1])
    assert carrier == pytest.approx(impedance.imag/omega)
    # Include internal reactance in the eliminated mode, where it limits
    # the induced current. Do not count reactive power as loss.
    z = 1.8+2.1j
    extra2,carrier2 = eddy.redistribution(model,f,energy,np.array([z]))
    zport = 1j*omega*2. - (1j*omega*.1)**2/(z+1j*omega*100.)
    assert sum(extra2) == pytest.approx(.25*zport.real)
    assert carrier2 == pytest.approx(zport.imag/omega)


def test_review_to_staging_and_ranking(tmp_path,capsys):
    path,loads = specimen(tmp_path)
    checks = stimulus()
    for k,obj in [("l",loads),("c",checks)]:
        (tmp_path/k).write_text(json.dumps(obj))
    req = [str(path),"--loads",str(tmp_path/"l"),"--checks",str(tmp_path/"c"),
           "--pitch",".5","--assist","--refine"]
    report = command(capsys,req)
    quick = actions.next_step(report)
    node = quick["switching"]["S"]
    assert node["charge_uW"] > 0
    assert node["costliest_pulse_leg"][0] in ("G","P")
    loop = report["checks"]["loops"]["bypass"]["drive"]
    assert loop["ac"]["order"] and loop["ac"]["kcl_residual"] < 1e-5
    assert loop["ac"]["dc_overlap"]<1.e-7
    assert loop["ac"]["passive_nets"]==["S"]
    assert loop["ac"]["dc_nH"] >= loop["ac"]["high_frequency_nH"] >= -1e-10
    sample = report["checks"]["switching"]["S"]["refinement"]
    assert sample["charge_W"] == pytest.approx(sample["node_pF"]*1.e-12*144*1.e6)
    assert sample["corners"]["light"]["pulse_W"] == pytest.approx(sample["pulse_W"]/400.)
    assert sample["corners"]["light"]["charge_W"] == sample["charge_W"]
    run = sample["corners"]["run"]
    assert set(run["induced_W"])=={"S"}
    assert run["pulse_W"] == pytest.approx(sum(v["ac_W"] for v in run["legs"])+sum(run["induced_W"].values()))
    assert sample["pulse_W"] >= sum(leg["dc_shape_W"] for leg in sample["corners"]["run"]["legs"])
    card = assist.options(report)
    assert card["trials"][0]["kind"].startswith("pulse-")
    assert "estimated_layout_uW" in card["trials"][0]
    original = path.read_bytes()
    stage(Snapshot(path),report,card["trials"][0]["id"],tmp_path/"staged")
    assert path.read_bytes() == original
    spec = dict(boards=dict(parent=str(path),same=str(path)),baseline="parent",
                loads=loads,checks=checks,pitch_mm=.5)
    (tmp_path/"portfolio").write_text(json.dumps(spec))
    result = command(capsys,["--portfolio",str(tmp_path/"portfolio"),"--refine"])
    assert result["prefer"]=="layout_W" and result["recommended"]=="parent"
    axes = result["records"]["parent"]["samples"]
    assert len(axes["layout_W"]) == 3
    for i,cost in enumerate(axes["layout_W"]):
        assert cost == pytest.approx(axes["probe_W"][i]+axes["switching_W/S"][i])
    assert not result["dominated_by"]
    assert result["records"]["same"]["samples"] == axes
    assert trade.decision(result)["primary"]["layout_saved_uW"] == 0
    assert trade.readout(result)["layout_saved_uW"] == 0
    evidence = trade.decision(result)["switching"]
    assert evidence["board_sha256"] == report["board_sha256"] and evidence["choice"]=="parent"
    for name,value in evidence["saved"]["S"]["corner_switching_uW"].items():
        assert value == pytest.approx(axes["corner_switching_W/S/"+name][-1]*1e6,rel=.00005)
    assert trade.table(result)["rows"]["parent"]["switching"]["S"]["operating"] == "run"


def test_request_and_automatic_switching_options_coexist(tmp_path,capsys):
    board, loads = specimen(tmp_path)
    for key, data in (("checks",stimulus()),("loads",loads),("edit",{"width":{"P":1.04}})):
        (tmp_path/key).write_text(json.dumps(data))
    req = [str(board),"--loads",str(tmp_path/"loads"),"--checks",str(tmp_path/"checks"),
           "--pitch",".5","--refine","--assist"]
    plain = command(capsys,req)
    combined = command(capsys,[*req,"--edit",str(tmp_path/"edit")])
    choices = combined["assist"]["variants"]
    assert choices[0]["kind"]=="projected"
    automatic = [r["id"] for r in plain["assist"]["variants"] if r["kind"].startswith("pulse-")]
    assert automatic and all(x in {r["id"] for r in choices} for x in automatic)
    assert actions.next_step(combined)["trial"]["kind"] == "projected"
    stage(Snapshot(board),combined,automatic[0],tmp_path/"menu")


def test_independent_mesh_errors_cannot_cancel_or_prune():
    samples = {"probe_W":[.1,.11],"pulse_W/S":[.03,.02],"charge_W/S":[.01,.01],
               "switching_W/S":[.04,.03],"layout_W":[.14,.14]}
    row = dict(samples=samples,issues=[],signed={},signature="a",missing=[])
    assert trade.interval(row,"layout_W")==pytest.approx([.13,.15])
    other = deepcopy(row)
    for k in ("probe_W","layout_W"):
        other["samples"][k] = [v-.005 for v in other["samples"][k]]
    result = trade.rank(dict(input=row,other=other),"input",prefer="layout_W")
    assert result["recommended"]=="input" and sorted(result["frontier"])==["input","other"]
