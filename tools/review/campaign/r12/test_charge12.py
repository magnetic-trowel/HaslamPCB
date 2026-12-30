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
