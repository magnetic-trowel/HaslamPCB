# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare shared bypass paths against physical network and field controls."""
from copy import deepcopy
import json

import numpy as np
import pytest

from haslam.review import bank, switching, trade
from haslam.review.dc import Snapshot
from test_review_dc import pcb,track

parametrize = pytest.mark.parametrize


def pair(name, x):
    return f'''(footprint "Two" (layer "F.Cu") (at {x} 0)
       (property "Reference" "{name}")
       (pad "1" smd rect (at 0 0) (size .8 .8) (layers "F.Cu") (net "V"))
       (pad "2" smd rect (at 0 3) (size .8 .8) (layers "F.Cu") (net "GND")))'''


def fixture(tmp_path):
    items = ('(gr_rect (start -2 -2)(end 11 5)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
             + pair("U1",0)+pair("C1",3)+pair("C2",9)+track(0,9)+track(0,9,y=3,net="GND"))
    return Snapshot(pcb(tmp_path,items))


def checks():
    def drive(label):
        return dict(drive=[["V",label+".1","U1.1"],["GND","U1.2",label+".2"]])
    part = dict(C_F=1.e-7,ESR_ohm=.015,ESL_H=1e-9)
    network = dict(source="illustration",assumptions=["series RLC"],max_Hz=8.e6,
                   branches=dict(near=part,far=dict(C_F=1.e-5,ESR_ohm=.1,ESL_H=5e-9)))
    corner = dict(name="nominal",current_A=1.,swing_V=3.3,frequency_Hz=500000.,
                  rise_s=2.e-8,fall_s=2.e-8,duty=.35)
    node = dict(drive="near",alternate_drives=["far"],bank=network,source="synthetic",
                assumptions=["prescribed step"],corners=[corner])
    return dict(compact_nets=["V"],loops={"near":drive("C1"),"far":drive("C2")},
                switching=dict(schema=switching.SCHEMA,nodes={"V":node},
                               loads="mean",operating="nominal",hard_edges=2))


def test_frequency_solve_retains_complex_phase_and_common_returns():
    # Common copper carries exactly one unit of total current, independent
    # of the current division, even at the parallel antiresonance.
    f = np.array([2e5,1.7e6,4e6,10.e6])
    s = 2j*np.pi*f
    first = .005+3e-9*s+1/(s*2.e-7)
    second = .020+2e-8*s+1/(s*1.e-5)
    cap = np.column_stack([first,second])
    shared = .012+2e-9*s
    unique = .003+1.4e-9*s
    R = np.full((2,2),.012)+np.eye(2)*.003
    L = np.full((2,2),2.)+np.eye(2)*1.4
    x,v,error = bank._solve({None:R},L,cap,f,{})
    a,b = first+unique,second+unique
    np.testing.assert_allclose(x[:,0],b/(a+b),rtol=1.e-12)
    np.testing.assert_allclose(x[:,1],a/(a+b),rtol=1.e-12)
    np.testing.assert_allclose(v,shared+a*b/(a+b),rtol=1.e-12)
    assert error<1e-12
    assert np.any(np.abs(x)>1.0)


def test_only_branch_differential_excites_a_circulation():
    f = np.array([.1e6,.15e6,2e6])
    cap = np.column_stack([.08-1j/f*1.e5,.25-1j/f*5.e5])
    L = np.array([[9.,1.,2.],[1.,9.,-2.],[2.,-2.,5.]])
    R = np.diag([.02,.02,1.])
    x,_,_ = bank._solve({None:R},L,cap,f,{})
    w = 2j*np.pi*1.e-9*f
    expected = -2*w*(x[:,0]-x[:,1])/(1+5*w)
    np.testing.assert_allclose(x[:,2],expected,rtol=1.e-12)


def test_frequency_table_is_passive_and_no_extrapolation():
    node = checks()["switching"]["nodes"]["V"]
    table = dict(Z_ohm=[[5.e5,.2,-4],[2.e6,.02,0.],[8.e6,.02,.9]])
    node["bank"]["branches"]["near"] = table
    bank.validate(node)
    z = bank.impedance(table,np.array([5.e5,1.e6,2.e6,8.e6]))
    np.testing.assert_allclose(z,[.2-4j,.11-2j,.02,.02+.9j])
    with pytest.raises(ValueError):
        bank.impedance(table,np.array([1.e4]))
    for index,value in ((0,8e6),(1,-.01),(2,float("nan"))):
        bad = deepcopy(node)
        bad["bank"]["branches"]["near"]["Z_ohm"][1][index] = value
        with pytest.raises(ValueError):
            bank.validate(bad)


def test_priced_shared_bank_is_separate_from_each_prescribed_loop(tmp_path):
    cfg = checks()
    load = {"V":{"C2.1":1.,"U1.1":-1.}}
    report = trade.measure(fixture(tmp_path),load,cfg,.45)
    row = report["checks"]["switching"]["V"]
    assert "error" not in row,row.get("error")
    for mesh in (row,row["refinement"]):
        mixed = mesh["bank"]["corners"]["nominal"]
        grid = mesh["bank"]["mesh"]
        assert grid["patch_mm"]<grid["basis_patch_mm"]
        assert grid["patches"]>grid["basis_patches"]
        assert set(b["peak_harmonic"] for b in mixed["branches"].values())<=set(
            p["n"] for p in mixed["probes"])
        assert mixed["harmonics"]==16 and mixed["through_Hz"]==8e6
        assert 0.<mixed["omitted_variance_fraction"]<1.
        assert mixed["power_relative_error"]<1e-9 and mixed["kcl_error"]<1e-9
        assert mixed["copper_W"]==pytest.approx(sum(mixed["by_net_W"].values()))
        assert mixed["ESR_W"]==pytest.approx(sum(r["ESR_W"] for r in mixed["branches"].values()))
        assert mixed["branches"]["near"]["part"]=="C1"
        assert mixed["branches"]["far"]["ac_rms_A"]>mixed["branches"]["near"]["ac_rms_A"]
        for h in mixed["probes"]:
            assert sum(complex(*p) for p in h["branch_A_per_A"].values())==pytest.approx(1.)
    assert switching.brief(report)["V"]["bank"]["check_path"]=="C2"
    rec = trade.record(report)
    assert len(rec["samples"]["bank_copper_band_W/V"])==2
    assert "bank_ESR_band_W/V" in rec["samples"]
    assert "bank_layout_band_W" in rec["samples"]
    expected = [sum(trade.interval(rec,k)[i] for k in ("bank_copper_band_W/V","charge_W/V","probe_W"))
                for i in (0,1)]
    assert trade.interval(rec,"bank_layout_band_W")==pytest.approx(expected)
    assert "bank_layout_band_uW" in trade._layout(rec["samples"])
    current = bank.pricing(row)
    assert current["pulse_W"] == row["bank"]["corners"]["nominal"]["copper_W"]
    assert current["legs"][0]["drive_patterns_A"]
    assert "drive_patterns_A" not in row["corners"]["nominal"]["legs"][0]
    assert "alternate_pulse_W/V/far" in rec["samples"]
    json.dumps(report,allow_nan=False)


@parametrize("invalid",["missing","negative","low","unknown"])
def test_missing_branch_or_unsupported_parameters(invalid):
    cfg = checks()
    spec = cfg["switching"]
    network = spec["nodes"]["V"]["bank"]
    if invalid=="missing":
        del network["branches"]["far"]
    elif invalid=="negative":
        network["branches"]["near"]["ESL_H"] = -1e-8
    elif invalid=="low":
        network["max_Hz"] = 1.e5
    else:
        network["branches"]["near"]["rated_V"] = 1.e-7
    with pytest.raises(ValueError):
        switching.validate(spec,{"V"},cfg["loops"])


def test_dont_call_a_half_swap_a_parallel_bypass(tmp_path):
    cfg = checks()
    def ports(legs):
        return dict(drive=dict(legs=[dict(net=n,source=a,sink=b)for n,a,b in legs]))
    a,b = [ports(p["drive"]) for p in cfg["loops"].values()]
    b["drive"]["legs"][1]["sink"]="C1.2"
    with pytest.raises(ValueError,match="both pins"):
        bank._ports(fixture(tmp_path),[a,b])


def test_modes_price_complex_currents_before_squaring_shared_tracks():
    pairs = [("A","common"),("B","common")]
    waves = np.array([[.3+2j,.7-2j],[.8-.5j,.2+.5j]])
    grams = (waves.conj().T @ waves).real
    rows = bank._drives(pairs,grams)
    assert all(sum(row.values())==pytest.approx(0.) for row in rows)
    linear = [np.array([row.get(k,0.) for k in ("A","B","common")]) for row in rows]
    physical = np.column_stack([waves,-waves.sum(axis=1)])
    np.testing.assert_allclose(sum(np.outer(v,v) for v in linear),(physical.conj().T @ physical).real)
    common = bank._drives([("A","B"),("A","B")],grams)
    assert len(common)==1 and common[0]["A"]**2==pytest.approx(2.)


def test_dont_assume_invalid_terminal_covariance_is_noise():
    with pytest.raises(ValueError,match="positive semidefinite"):
        bank._drives([("A","C"),("B","C")],[[1.,2.],[2.,1.]])


def test_blocked_energy_preserves_cross_terms_on_nonuniform_sheet():
    # Use pairwise distances and an explicit double sum on a small problem
    # with two tails past the block boundary. Check orientation and units.
    rng = np.random.default_rng(1234)
    c = rng.uniform(-12,4,(273,3))
    c[:,2] = np.sign(c[:,2])*.8
    radius2 = rng.uniform(.003,.16,len(c))
    moment = rng.normal(size=(len(c),3,7))
    delta = c[:,None,:]-c[None,:,:]
    k = .1/np.sqrt((delta*delta).sum(axis=2)+.5*(radius2[None,:]+radius2[:,None]))
    want = sum(moment[:,i].T @ k @ moment[:,i] for i in range(3))
    form = bank.eddy._projected_energy(c,radius2,moment)
    np.testing.assert_allclose(form,want,rtol=1.e-11,atol=2.e-12)
    assert np.array_equal(form,form.T) and np.linalg.eigvalsh(form)[0]>0.


def test_one_shared_rail_prices_total_current_even_when_branches_circulate():
    # Force a parallel resonance, keep a common series resistance.
    # All branch cross terms matter here.
    r0 = .02
    series = .001
    f = 1.e6
    cfg = checks()["switching"]["nodes"]["V"]
    cfg["bank"].update(max_Hz=f,branches={
        key:{"Z_ohm":[[f/2,.001,v],[f,.001,v]]}for key,v in [("a",.4),("b",-.4)]})
    waveform = dict(cfg["corners"][0],frequency_Hz=f)
    network = dict(R={("GND",None):np.full((2,2),r0),("rail",None):series*np.eye(2)},
                   L=np.zeros((2,2)))
    out = bank._price(network,cfg["bank"],["C1","C2"],["a","b"],waveform,{})
    power = out["probes"][0]["current_A2"]
    assert out["by_net_W"]["GND"]==pytest.approx(power*r0)
    assert out["by_net_W"]["rail"]==pytest.approx(power*series*2*(.25+100.**2))
    assert out["branches"]["a"]["peak_transfer"]>100
    assert out["omitted_variance_fraction"]>0.
