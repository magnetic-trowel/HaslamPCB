# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two converters on common supply and cooling paths."""
import json
import numpy as np
import pytest
from haslam.stage import interfaces as I


def example():
    return dict(schema=I.SCHEMA,source="analytic network fixture",ports=["motor","logic"],
        electrical=dict(band_Hz=1e6,R_ohm=[[.04,.01],[.01,.03]],
                        L_H=[[4e-9,1e-9],[1e-9,3e-9]],
                        tau_s=[2e-7,5e-8,1e-6],g_sqrt_ohm=[[.04,.02],[.01,0],[0,.02]],
                        samples=[dict(frequency_Hz=0,injection_A=[2,1],max_V=[.1,.1]),
                                 dict(frequency_Hz=2e5,injection_A=dict(real=[1,0],imag=[0,1]),
                                      load_S=[[-.1,0],[0,.2]],max_V=[.1,.1])],
                        reduction=dict(order=1,max_error_V=.001)),
        thermal=dict(band_Hz=2,G_W_K=[[1,0,-1],[0,2,-2],[-1,-2,3.5]],
                     C_J_K=[[.2,0,0],[0,.1,0],[0,0,1]],contacts=[[1,0],[0,1],[0,0]],
                     samples=[dict(frequency_Hz=0,heat_W=[2,1],max_rise_K=[9,7]),
                              dict(frequency_Hz=.5,heat_W=[1,0],max_rise_K=[1,1])],
                     reduction=dict(order=1,max_error_K=1)))


def test_shared_returns_and_ambient_are_not_independent_supplies():
    spec = example()
    r = I.evaluate(spec)
    assert r["complete"] and r["closed_loop_stability"]=="unverified"
    assert r["limits_ok"] is True
    # 10 mOhm shared feed carrying both currents, 30 and 20 mOhm branches.
    e = r["electrical"]
    assert e["samples"][0]["full"]["real"]==pytest.approx([.09,.05])
    assert e["samples"][1]["active_incremental"]
    # 2 K/W ambient path carrying 3 W, plus 1 and .5 K/W contacts.
    t = r["thermal"]
    assert t["samples"][0]["full"]["real"]==pytest.approx([8.,6.5])
    for domain in (e,t):
        assert domain["passive_host"]
        assert domain["used"]=="reduced"
        assert domain["full_states"]==3 and domain["reduced_states"]==2
        assert all(s["qualified"] and s["max_abs_error"]<=domain["tolerance"] for s in domain["samples"])
    json.dumps(r,allow_nan=False)


def test_independent_ac_branch_and_nodal_solution():
    spec = example()
    r = I.evaluate(spec)
    ac = r["electrical"]["samples"][1]["full"]
    # Explicit equations for the two branch currents i, three low-pass
    # circulating modes u and two loaded port voltages v.
    e = spec["electrical"]
    s = 2j*np.pi*2e5
    g = np.array(e["g_sqrt_ohm"])
    z = np.array(e["R_ohm"])+s*np.array(e["L_H"])
    system = np.block([
        [np.eye(2),np.zeros((2,3)),np.diag([-.1,.2])],
        [-g,np.eye(3)+s*np.diag(e["tau_s"]),np.zeros((3,2))],
        [-(z+g.T @ g),g.T,np.eye(2)]])
    v = np.linalg.solve(system,[1,1j,0,0,0,0,0])[-2:]
    assert np.asarray(ac["real"])+1j*np.asarray(ac["imag"])==pytest.approx(v)
    # Eliminate the common ambient node by hand for the thermal transfer.
    s = 1j*np.pi
    shared = 1/(3.5+s)
    a,b,d = 1+.2*s-shared,-2*shared,2+.1*s-4*shared
    direct = np.array([d,-b])/(a*d-b*b)
    heat = r["thermal"]["samples"][1]["full"]
    assert np.asarray(heat["real"])+1j*np.asarray(heat["imag"])==pytest.approx(direct)


def test_limits_must_survive_reduction_even_within_declared_error():
    spec = example()
    t = I.evaluate(spec)["thermal"]["samples"][1]
    def amplitude(values):
        return abs(complex(values["real"][0],values["imag"][0]))
    bound = (amplitude(t["full"])+amplitude(t["reduced"]))/2
    spec["thermal"]["samples"][1]["max_rise_K"][0]=bound
    spec["electrical"]["reduction"]["max_error_V"]=0.
    spec["electrical"]["samples"][0]["max_V"][0]=.02
    r = I.evaluate(spec)
    assert r["limits_ok"] is False
    for name in ("thermal","electrical"):
        assert r[name]["used"]=="full" and not r[name]["samples"][1]["qualified"]


def test_partial_limits_unknown_and_no_dynamics_without_modes():
    spec=example()
    del spec["thermal"]
    e = spec["electrical"]
    e.update(tau_s=[],g_sqrt_ohm=[])
    del e["samples"][0]["max_V"]
    result = I.evaluate(spec)
    assert result["limits_ok"] is None and result["electrical"]["used"]=="full"
    assert "thermal" not in result
    e["samples"][0]["load_S"]=[[-25,0],[0,0]]
    with pytest.raises(ValueError,match="singular"):
        I.evaluate(spec)


def test_boundary_proof_is_attached_to_the_routed_member_without_a_duplicate_objective(tmp_path,monkeypatch):
    from types import SimpleNamespace as NS
    from haslam.stage import host_models
    from haslam.board import kicad_file
    monkeypatch.setattr(kicad_file,"load",lambda _:NS(footprints=[]))
    monkeypatch.setattr(host_models,"solve",lambda *_:({"converter.loss_W":1.},{"complete":True}))
    model = tmp_path/"power-model.json"
    layout = tmp_path/"candidate"/"out.kicad_pcb"
    layout.parent.mkdir()
    layout.write_text("board")
    spec = example()
    model.write_text(json.dumps({"interface":spec}))
    assert host_models.measure(tmp_path,layout,{})=={"converter.loss_W":1.}
    receipt = layout.parent/"coupled.json"
    assert json.loads(receipt.read_text())["proof"]["interface"]["limits_ok"]
    spec["thermal"]["samples"][0]["max_rise_K"][0]=1
    model.write_text(json.dumps({"interface":spec}))
    host_models.measure(tmp_path,layout,{})
    assert json.loads(receipt.read_text())["proof"]["interface"]["limits_ok"] is False


@ pytest.mark.parametrize("bad",[
    lambda s:s.update(ports=["a","a"]),
    lambda s:s.update(source=" "),
    lambda s:s["electrical"].update(R_ohm=[[1,2],[2,1]]),
    lambda s:s["electrical"].update(L_H=[[1,1],[0,1]]),
    lambda s:s["electrical"].update(tau_s=[1,-1,2]),
    lambda s:s["thermal"].update(contacts=[[1,0],[0,1],[.1,0]]),
    lambda s:s["thermal"].update(G_W_K=[[2,1,0],[1,2,0],[0,0,1]]),
    lambda s:s["thermal"].update(C_J_K=np.diag([.1,.1,-.01]).tolist()),
    lambda s:s["thermal"]["samples"][0].update(heat_W=[-2,1]),
    lambda s:s["thermal"]["samples"][0].update(frequency_Hz=2.1),
    lambda s:s["electrical"]["samples"][0].update(frequency_Hz=1e6+1),
    lambda s:s["electrical"]["samples"][0].update(injection_A=[1,float("nan")]),
    lambda s:s["electrical"]["samples"][0].update(injection_A=dict(real=[1,1],imag=[0,1])),
    lambda s:s["electrical"]["samples"][0].update(max_volts=[1,1]),
    lambda s:s["electrical"].update(reduction=dict(order=1)),
])
def test_invalid_models_do_not_generate_successful_receipts(bad):
    spec=example()
    bad(spec)
    with pytest.raises((ValueError,np.linalg.LinAlgError)):
        I.evaluate(spec)
