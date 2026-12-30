# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from checkcharge12 import compare,summary


def pair():
    def value(x):
        return dict(median=x,low=x,high=x)
    def row(n):
        obs=dict(probe_mm=[.3,.2],electric={"source_F/P":{"panel":value(n*1.e-12),
                "coverage":value(n*1.e-12)}},missing=["thermal"],complete=False)
        return dict(case="probe",board="sample",seed=11,strict=True,job=str(n),
                    measurements={"nominal":obs},fields={str(p):dict(shape=[1,2],window=[0,0,1,2]) for p in (.3,.2)})
    report=dict(tests={"P":dict(axes=dict(source_pF=dict(direction="lower",after=value(1),before=value(2))))})
    return row(1),row(2),report,dict(sources=[dict(net="P",victims=["S"])])


def test_thermal_gap_never_supplies_unmeasured_electric_values():
    a,b,report,spec=pair()
    v=compare(a,b,"nominal",report,spec)
    assert [r["decision"] for r in v]==["agreed","no-reference","no-reference"]
    notes=summary([dict(after="a",before="b",notes=v)])
    assert notes["decision"]["victim_pF"]=={"no-reference":1}
    assert notes["errors"]["source_pF"]["panel"]["median_abs_pF"]==0
    assert compare(a,b,"nominated",report,spec)[0]["reference"]=="missing-grid"


def test_reversal_receipt_and_support_checks():
    a,b,report,spec=pair()
    assert compare(b,a,"nominal",report,spec)[0]["decision"]=="reversed"
    a["measurements"]["nominal"]["electric"]["source_F/P"]["coverage"]["high"]=4.e-12
    assert compare(a,b,"nominal",report,spec)[0]["decision"]=="reference-unresolved"
    report["tests"]["P"]["axes"]["source_pF"]["direction"]="higher"
    with pytest.raises(ValueError,match="inconsistent"):
        compare(a,b,"nominal",report,spec)
    a["fields"]["0.3"]["shape"]=[7,4]
    with pytest.raises(ValueError,match="different"):
        compare(a,b,"nominal",report,spec)


def test_release_change_records_loss_of_evidence_and_refuses_input_drift(monkeypatch):
    import charge_delta12 as versions
    from copy import deepcopy
    _,_,screen,spec=pair()
    screen.update(dict.fromkeys(("request_sha256","board_sha256","before_sha256","design_sha256"),"ok"))
    pair_id="one-two"
    trial=dict(board="sample",group="routed",after="one",before="two",status="test",seed=1,pilot=False)
    setup=dict(inputs=dict(sources=dict(sample=spec)),pairs=[trial],script="a",wheel="b")
    timing=dict(seconds=1,records={pair_id:dict(seconds=1,cpu_s=.8,exit=0,peak_KiB=100)})
    packets=[(setup,timing,{pair_id:screen}),deepcopy((setup,timing,{pair_id:screen}))]
    monkeypatch.setattr(versions,"load_pairs",lambda i:packets[i])
    packets[1][2][pair_id]["tests"]={}
    stats=versions.delta(0,1)
    assert stats["transitions"]["source_F"]=={"lower to held":1}
    assert stats["changes"][0]["new"]=="held"
    packets[1][2][pair_id]["board_sha256"]="another"
    with pytest.raises(ValueError,match="different charge"):
        versions.delta(0,1)
    packets[1][0]["pairs"]=[]
    with pytest.raises(ValueError,match="changed inputs"):
        versions.delta(0,1)
