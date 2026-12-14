# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import numpy as np
import pytest
from haslam.stage import broadband as bb, host_front as hf, loop_pose


def parallel():
    # Analytical current division across parallel series RL branches.
    r, l = np.array([.001,.02]), np.array([10e-9,1e-9])
    def current(f):
        y = 1/(r+2j*np.pi*f*l)
        return (y/y.sum())[:,None]
    m = bb.project([current(f) for f in (1e3,1e8)], r, lambda a:l[:,None]*a,
                   ((("p","a"),("b","n")),), np.eye(1), (1e3,1e8))
    return m,r,l


def test_reduced_network_is_passive_and_dispersive():
    m,r,l = parallel()
    for f in np.geomspace(1e3,1e8,51):
        x = m.at(f)
        z = x.resistance_ohm+2j*np.pi*f*x.inductance_H
        np.testing.assert_allclose(z, 1/(1/(r+2j*np.pi*f*l)).sum(), rtol=1e-10)
    assert m.at(1e8).resistance_ohm[0,0] > 2*m.at(1e3).resistance_ohm[0,0]
    with pytest.raises(ValueError):
        m.at(1e9)


def test_pulse_integral_and_delay():
    h = np.arange(1,21)
    t = (np.arange(100000)+.5)/100000
    i = np.where(t<.4, 1.8+.4*t/.4, 0.)
    truth = np.fft.rfft(i)[h]*np.sqrt(2)/len(t)*np.exp(-1j*np.pi*h/len(t))*np.sinc(h*.02)
    p = dict(current_A=2., ripple_pp_A=.4, duty=.4, edge_fraction=.02)
    np.testing.assert_allclose(bb.pwm(h,phase_turns=0.,**p),truth,atol=1e-8)
    np.testing.assert_allclose(bb.pwm(h,phase_turns=.5,**p),truth*(-1.)**h,atol=1e-8)
    with pytest.raises(ValueError):
        bb.pwm(h,phase_turns=0.,**dict(p,duty=.01))


def test_shared_physical_capacitor_cancels_only_odd_harmonics():
    patterns = tuple((("p",f"a{i}"),(f"b{i}","n")) for i in range(2))
    model = bb.Model(patterns,np.eye(2),np.eye(2)*.01,np.eye(2)*1e-9,(1.,1e8))
    pulse = dict(current_A=1., ripple_pp_A=0., duty=.3, edge_fraction=.01, phase_turns=0.)
    def run(offset,n):
        return bb.spectrum(model,[(.01,1e-9,1e-6)],[pulse,dict(pulse,phase_turns=offset)],
                           fundamental_Hz=1e6,harmonics=n)
    assert run(.5,1)["branch_rms_A"][0] < 1e-12
    assert run(.5,2)["branch_rms_A"][0] > .01
    assert run(.5,2)["copper_W"] == pytest.approx(run(0.,2)["copper_W"])
    assert run(.5,2)["external_W"] < run(0.,2)["external_W"]


def test_sine_enclosure_and_rms():
    m,*_ = parallel()
    p = dict(current_A=1.,ripple_pp_A=.2,duty=.3,edge_fraction=.02,phase_turns=.03)
    x = bb.spectrum(m,[(.001,1e-9,1e-6)],[p],fundamental_Hz=1e6,harmonics=1)
    truth = 2*np.sqrt(2)*x["sink_rms_V"][0]
    assert x["vpp_sample_V"][0] <= truth <= x["vpp_upper_V"][0]


def test_connector_keeps_internal_spans():
    b = loop_pose.Bank(("C1",),({"C1.1":1.,"A":-1.,"B":1.,"C1.2":-1.},),((1.,2.,3.),),())
    bank = bb.source_bank(b,"J1.1","J1.2")
    assert bank.drives[0] == {"J1.1":1.,"A":-1.,"B":1.,"J1.2":-1.}
    assert bank.drives[1] == b.drives[0]
    with pytest.raises(ValueError):
        bb.source_bank(b,"A","J1.2")


def test_front_and_explicit_limits():
    def row(rise, ac, gaps=()):
        return dict(scope=1,gaps=gaps,metrics=dict(rise_K=rise,ac_W=ac))
    rows = dict(a=row(40,.1),b=row(35,.2),c=row(45,.2),d=row(30,.15,["missing load"]))
    keys = ("rise_K","ac_W")
    v = hf.archive(rows,limits={},objectives=keys)
    assert v["diagnostic"] == ["a","d"] and v["frontier"] == ["a","b"]
    assert hf.archive(rows,limits={"rise_K":38},objectives=keys)["frontier"] == ["b"]
    rows["a"]["scope"] = 2
    with pytest.raises(ValueError):
        hf.archive(rows,limits={},objectives=keys)


def test_replay_rejects_stale_geometry(tmp_path):
    path = tmp_path/"x.kicad_pcb"
    path.write_text("changed")
    (tmp_path/"report.json").write_text(json.dumps(dict(operating_limits=dict(
        board_sha256=hashlib.sha256(b"parent").hexdigest()))))
    with pytest.raises(ValueError,match="stale"):
        hf.audit(path,[])


def test_mixed_clocks_reuse_matches_direct():
    m,_,_ = parallel()
    m = replace(m, patterns=((("p","a"),("b","n")),(("p","c"),("d","n"))),
                transform=np.eye(2), r=np.array([[.01,.002],[.002,.01]]),l=np.eye(2)*1e-9)
    pulse = dict(current_A=1.,ripple_pp_A=.2,duty=.4,edge_fraction=.04)
    settings = [(0.,.5),(.25,.75)]
    drives = [pulse,dict(pulse,clock_multiple=2)]
    parts = [(.002,1e-9,2e-6)]
    kw = dict(fundamental_Hz=1e6,harmonics=16)
    for offsets, row in bb.phase_trials(m,parts,drives,settings,**kw):
        ref = bb.spectrum(m,parts,[dict(p,phase_turns=x) for p,x in zip(drives,offsets)],**kw)
        for k in ("copper_W","branch_rms_A","vpp_upper_V","external_W"):
            np.testing.assert_allclose(row[k],ref[k],rtol=1e-10)
    with pytest.raises(ValueError):
        bb.excitation([dict(pulse,phase_turns=0.,clock_multiple=1.5)],16)


def test_peak_search_and_held_out_evidence():
    m,*_ = parallel()
    series = [(.003,1e-9,5e-6)]
    result = bb.impedance_peaks(m,series,[1e3,1e5,1e8])[0]
    assert result["at_Hz"] == 1e3
    assert result["peak_ohm"] == pytest.approx(1/(2*np.pi*1e3*5e-6),rel=.001)
    with pytest.raises(ValueError):
        hf.measurements((m,{1.:dict(held_out=False)},[],()),{"full":{}},.01)


def test_export_load_preserves_current_and_package_limits():
    point = dict(state="conditional",pitch_mm=.3,output_A=2.,input_A=1.1,terminals={},
                 switching_Hz=1e6,duty=.55,ripple_pp_A=.2,high_parts=[],junction_C=89.,
                 peak_rise_K=40., conversion_loss_W=.5,
                 barrels=dict(state="over_limit",unresolved_nets=[],sections=[dict(rms_A=1.2)]))
    child = dict(point,pitch_mm=.15)
    result = hf.export_summary([point,child],buck=True,edge_s=1e-8)
    assert not result["gaps"] and result["metrics"]["barrel_rms_A"] == 1.2
    assert result["pulses"][0]["duty"] == .55
    child["high_parts"] = ["U"]
    assert hf.export_summary([point,child],buck=True,edge_s=1e-8)["gaps"]
    child["terminals"] = {"other":1}
    with pytest.raises(ValueError):
        hf.export_summary([point,child],buck=True,edge_s=1e-8)


def test_hosted_front_excludes_incomplete_and_uses_worst_seed(tmp_path, monkeypatch):
    from haslam.stage import hosted
    from haslam.board import kicad_file
    from haslam.stage import assembly
    from haslam.route import drc
    monkeypatch.setattr(kicad_file,"load",lambda path:None)
    monkeypatch.setattr(assembly,"permissions",lambda *a:None)
    monkeypatch.setattr(assembly,"check_board",lambda *a:[])
    monkeypatch.setattr(drc,"run",lambda *a,**k:None)
    monkeypatch.setattr(drc,"summary",lambda *a:dict(errors=0,unconnected=0))
    monkeypatch.setattr(bb,"native",lambda path,pitch,**kw:pitch)
    def measure(pitch,cases,tol):
        assert cases["load"]["pulses"]
        return dict(basis=("fixed",),cases={"load":dict(ac_W=pitch)})
    monkeypatch.setattr(hf,"measurements",measure)
    def route(src,mods,folder,seed):
        if mods[0]["name"]=="failed" and seed==1:
            raise ValueError("failed retention")
        folder.mkdir()
        path=folder/"stage"
        path.write_bytes(b"result")
        return path,dict(board_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                         gaps=[],metrics=dict(rise_K=seed+20.))
    def audit(path,mods):
        return dict(load=dict(metrics={"loss_W":1.},gaps=[],pulses=[{}],frequency_Hz=10.))
    choices={k:[dict(name=k,cells=["x"])]for k in ("ok","failed")}
    result=hosted.hosted_front("parent",choices,[0,1],tmp_path/"bench",cases={"load":dict(frequency_Hz=10.)},
        extraction=dict(pitches=[.2,.1],cells=["x"]),objectives=["rise_K","ac_W","loss_W"],
        limits={},max_relative=.01,audit_loads=audit,route=route)
    assert result["frontier"]==["ok"]
    assert result["scores"]["ok"]==dict(rise_K=21.,ac_W=.2,loss_W=1.)
    assert "failed retention" in result["failures"]["failed"]


def test_prompt_step_is_exact_for_series_rl():
    m = bb.Model(((("p","a"),("b","n")),),np.eye(1),np.array([[.004]]),
                 np.array([[2e-9]]),(1.,1e8))
    p = dict(current_A=2.,ripple_pp_A=0.,duty=.4,edge_fraction=.002,phase_turns=.07)
    r = bb.spectrum(m,[(.006,1e-9,None)],[p],fundamental_Hz=1e6,harmonics=4,resolve_edges=True)
    exact = 2*(.01+2*3e-9/(.002/1e6))
    assert r["edge_sample_V"][0] == pytest.approx(exact,rel=1e-10)
    assert r["edge_upper_V"][0] == pytest.approx(exact,rel=1e-10)
    assert r["vpp_upper_V"][0] < exact/10


def test_edge_solver_against_independent_cycle_voltage():
    from haslam.stage.builder import operating_case
    patterns = ((("s","a"),("b","g")),(("p","a"),("b","n")))
    m = bb.Model(patterns,np.eye(2),np.diag([0.,.001]),np.diag([0.,.5e-9]),(1.,1e9))
    series = [(.02,5e-9,None),(.005,1e-9,1e-6)]
    pulse = dict(current_A=1.,ripple_pp_A=.18,duty=.4,edge_fraction=.005,phase_turns=.23)
    q = bb.spectrum(m,series,[pulse],fundamental_Hz=1e6,harmonics=256,resolve_edges=True)
    exact = operating_case(np.array([[.001]]),np.array([[.5e-9]]),series,[1e4,1e7],
        buck=True,edge_s=5e-9,winding_A=1.,port_A=.4,ripple_pp_A=.18,frequency_Hz=1e6,tolerance_V=1e-6)
    assert q["edge_upper_V"][0] == pytest.approx(exact["vpp_V"],rel=1e-4)


def test_coupled_mesh_full_chain_at_independent_frequencies():
    from haslam.em.mesh import Layer, Mesh
    m = Mesh.over(0,0,6,2,.25,[Layer("T",.235,.035),Layer("B",0,.035)])
    for i, net in enumerate(("P","G")):
        m.rect(i,net,0,0,6,2)
        for label,x in zip("abcd",(.4,2.,4.,5.6)):
            m.terminal(net+label,i,xy=(x,1.))
    def bank(t):
        flows = tuple({"P"+s:1.,"P"+t:-1.,"G"+t:1.,"G"+s:-1.} for s in "ab")
        return loop_pose.Bank(("a","b"),flows,((1e-6,.005,1e-9),)*2,())
    model, residual = bb.extract(m,[bank("c"),bank("d")],[1e5,1e6,1e7],[5e5,3e6])
    assert model.transform.shape == (4,3)
    assert max(x["relative"] for x in residual.values()) < .001
    kw = dict(fundamental_Hz=5e5,harmonics=16,resolve_edges=True)
    p = dict(current_A=1.,duty=.45,ripple_pp_A=.2,edge_fraction=.04,phase_turns=.45)
    series = [(.005,1e-9,1e-6)]*2
    _,r = next(bb.phase_trials(model,series,[p,p],[(0.,.45)],**kw))
    other = bb.spectrum(model,series,[dict(p,phase_turns=0.),p],**kw)
    np.testing.assert_allclose(r["edge_upper_V"],other["edge_upper_V"],rtol=1e-9)


def test_adaptive_frequencies_converge_on_held_out_checks():
    from haslam.em.mesh import Layer, Mesh
    m = Mesh.over(0,0,6,2,.25,[Layer("T",.235,.035),Layer("B",0,.035)])
    for i, net in enumerate(("P","G")):
        m.rect(i,net,0,0,6,2)
        for label,x in zip("abcd",(.4,2.,4.,5.6)):
            m.terminal(net+label,i,xy=(x,1.))
    flows = tuple({"P"+s:1.,"P"+t:-1.,"G"+t:1.,"G"+s:-1.} for s in "ab" for t in "c")
    bank = loop_pose.Bank(("a","b"),flows,((1e-6,.005,1e-9),)*2,())
    model, errors = bb.adaptive(m,[bank],(1e5,1e8),tol=bb.TOL)
    held = [e["relative"] for e in errors.values() if e["held_out"]]
    assert held and max(held) <= bb.TOL
    assert model.band == (1e5,1e8)
    with pytest.raises(ValueError):
        bb.adaptive(m,[bank],(1e6,1e5))


def test_native_refines_grid_to_convergence_and_reuses_levels(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from haslam.board import kicad_file
    from haslam.circuit import brief
    from haslam.em import kicad
    from haslam.excite import models, evaluate
    from haslam.route import critical_recheck
    path = tmp_path/"b.kicad_pcb"
    path.write_text("x")
    board = NS(footprints=[])
    monkeypatch.setattr(kicad_file, "load", lambda p: board)
    monkeypatch.setattr(kicad, "canonical_order", lambda b: b)
    monkeypatch.setattr(brief, "build", lambda b: dict(structures=[dict(kind="commutation_cell", id="c", caps=[])]))
    monkeypatch.setattr(models, "build", lambda *a: NS(circuit=NS(elems=[])))
    monkeypatch.setattr(loop_pose, "bank", lambda *a: loop_pose.Bank(("C1",), ({"U1.1": 1.},), (None,), ()))
    monkeypatch.setattr(evaluate, "board_window", lambda b: None)
    monkeypatch.setattr(critical_recheck, "fills_of", lambda p: None)
    built = []

    class Mesh:
        def __init__(self, path, window, pitch, **kw):
            built.append(pitch)
            self.m = pitch

        def pad(self, label):
            pass
    monkeypatch.setattr(kicad, "BoardMesh", Mesh)

    def adaptive(pitch, banks, band, tol):    # the field converges as pitch^2
        return bb.Model((), np.eye(1), np.array([[1.+pitch**2]]), np.array([[1e-9]]), band), {1.: dict(held_out=True)}
    monkeypatch.setattr(bb, "adaptive", adaptive)
    bb.RESOLUTION.clear()
    kw = dict(cells=["c"], cap_ids=[], shares={}, band=(1e5, 1e7))
    model, *_ = bb.native(path, pitch=.4, **kw)
    rec = bb.RESOLUTION[-1]
    assert rec["state"] == "converged" and rec["change"] < bb.TOL
    assert built == [.4/2**k for k in range(len(built))] and len(built) > 3
    n = len(built)
    bb.native(path, pitch=.2, **kw)            # a finer start on the same chain: every level is cached
    assert len(built) == n
    monkeypatch.setattr(bb, "_memory_kB", lambda key: dict(MemAvailable=10, VmRSS=100, VmHWM=200)[key])
    path.write_text("y")
    bb.native(path, pitch=.4, **kw)
    assert bb.RESOLUTION[-1]["state"] == "memory_bound"


def test_harmonic_count_follows_residual_energy():
    p = dict(current_A=1., duty=.4, ripple_pp_A=.3, phase_turns=0.)
    slow, fast = (bb.harmonics_for([dict(p, edge_fraction=e)]) for e in (.05, .002))
    assert slow < fast
    for n, e in ((slow, .05), (fast, .002)):
        a = (abs(bb.excitation([dict(p, edge_fraction=e)], 8*n))**2).sum(axis=1)
        assert a[n:].sum() <= bb.TOL*a.sum() < a[n//2:].sum()
