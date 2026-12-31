# SPDX-License-Identifier: GPL-3.0-or-later
"""Power sharing checks use independent single-hypothesis controls."""
import pytest

from haslam.review import heat, heat_sharing as sharing, trade
from haslam.review.dc import Snapshot
from test_review_r10heat_contacts import saved, LOADS, SPEC
from test_review_r12_thermal_support import board


def study(s, spec, loads=None):
    results = {k:dict(injection_A=r) for k,r in (loads or {}).items()}
    return heat.analyze(s,spec,results,{},1.,True)


def check_equal(pair, area, fixed):
    for a,b,c in [(pair,area,fixed),tuple(v["refinement"] for v in (pair,area,fixed))]:
        run = a["pin_sharing"]
        assert run["status"]=="ok" and run["parts"]==["H1"]
        for r,ref in [(a,b),(run["equal"],c)]:
            assert ref["mesh_sha256"]==r["mesh_sha256"]
            assert r["peak_rise_K"]==pytest.approx(ref["peak_rise_K"], rel=1.e-9)
            assert r["contact_rise_K"]==pytest.approx(ref["contact_rise_K"], rel=1.e-9)
            assert r["board_W"]==pytest.approx(a["board_W"], rel=1.e-10)
            assert max(r["residual"],r["balance"])<=1.e-6


def test_land_hypotheses_reuse_lu_and_group_repeated_pins(tmp_path,monkeypatch):
    pads = "".join(f'(pad "{k}" smd rect (at {x} 0) (size {w} 1) (layers "F.Cu"))'
                   for k,x,w in ((1,0,2.7),(2,4,.6),(2,6,.8)))
    s = board(tmp_path,pads=pads)
    calls = []
    factor = sharing.splu

    def capture(matrix):
        calls.append(matrix.shape)
        return factor(matrix)
    monkeypatch.setattr(sharing,"splu",capture)
    mixed = study(s,dict(SPEC,pin_sharing="area_and_equal"))
    assert len(calls)==2
    area = study(s,SPEC)
    fixed = study(s,dict(SPEC,contacts={"H1":{"1":.5,"2":.5}}))
    assert abs(fixed["peak_rise_K"]-area["peak_rise_K"]) > 1.e-5
    check_equal(mixed,area,fixed)
    record = heat.notice(mixed)["pin_sharing"]
    assert record["parts"]==["H1"] and len(record["equal_pin_rise_K"])==2
    issues, enclosure = [],{}
    sharing.enclose([mixed,mixed["refinement"]],enclosure,issues)
    assert not issues and set(enclosure)=={"board_rise_K","contact_rise_K/H1"}
    assert enclosure["board_rise_K"]==pytest.approx(
        [fixed["peak_rise_K"],fixed["refinement"]["peak_rise_K"]])
    mixed["pin_sharing"]["equal"]["mesh_sha256"]="other"
    sharing.enclose([mixed],{},issues)
    assert issues and "unmatched" in issues[-1]


def test_explicit_override_and_uncertain_contacts(tmp_path):
    s = board(tmp_path)
    opts = dict(SPEC,pin_sharing="area_and_equal",contacts={"H1":{"1":1.}})
    fixed = study(s,opts)
    assert heat.notice(fixed)["pin_sharing"]["status"]=="fixed"
    with pytest.raises(ValueError,match="pin_sharing"):
        heat.validate(dict(opts,pin_sharing=True))
    with pytest.raises(ValueError,match="identifiable"):
        sharing.equal_fractions(SPEC,{"H1":{"lands":[{"pin":""},{"pin":"2"}]}})
    problems = []
    sharing.enclose([fixed,{}],{},problems)
    assert len(problems)==1


through_cases = pytest.mark.parametrize


@through_cases("through", [None,"lands","lands_and_pin"])
def test_bore_and_copper_power_are_preserved(tmp_path,through):
    path = saved(tmp_path)
    path.write_text(path.read_text().replace('  (pad "1" thru_hole',
        '  (pad "2" smd rect (at 0 2) (size .6 1) (layers "F.Cu"))\n  (pad "1" thru_hole'))
    s=Snapshot(path)
    spec=dict(SPEC,**({"through_contacts":through} if through else {}))
    opts=dict(spec,pin_sharing="area_and_equal")
    primary=study(s,spec,LOADS)
    alternate=study(s,dict(spec,contacts={"H1":{"1":.5,"2":.5}}),LOADS)
    combined=study(s,opts,LOADS)
    assert combined["dc_W"]>0
    assert combined["board_W"]==pytest.approx(combined["dc_W"]+SPEC["part_W"]["H1"])
    check_equal(combined,primary,alternate)
    if through:
        assert combined["pin_sharing"]["equal"]["through_contacts"]["status"] == "ok"
    checks=dict(heat=opts,compact_nets=["VIN"],preserve_nets=[])
    row = trade.record(trade.measure(s,LOADS,checks,1.))
    assert "board_rise_K" in row["samples"]
    assert len(row["samples"]["board_rise_K"]) == 2
    values=row["grid_samples"]["board_rise_K"]
    # Per mesh the nominal and alternate through-land hypotheses each
    # include mount, half and fillet. The pin model adds a second trio.
    count = {None:0,"lands":3,"lands_and_pin":6}[through]
    stride = 1+2*count
    assert len(values)==2*stride
    assert values[::stride]==pytest.approx(
        [alternate["peak_rise_K"],alternate["refinement"]["peak_rise_K"]])
    assert trade.interval(row,"board_rise_K")==[min(row["samples"]["board_rise_K"]+values),
                                                 max(row["samples"]["board_rise_K"]+values)]
