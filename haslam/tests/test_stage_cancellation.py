# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import math
from types import SimpleNamespace as NS
import pytest
from haslam.stage import cancellation,evidence,promotion as p


def test_signed_neumann_against_closed_form_parallel_squares():
    # Parallel sides have integral 2*(L asinh(L/d)-hypot(L,d)+d).
    # Perpendicular pairs vanish. Four near and four reversed far pairs.
    def square(z):
        return [[0,0,z],[2,0,z],[2,2,z],[0,2,z]]
    def integral(d):
        return 2*(2*math.asinh(2/d)-math.hypot(2,d)+d)
    expected=.4*(integral(.6)-integral(math.hypot(2,.6)))
    a,b=square(0),square(.6)
    errors=[abs(cancellation.mutual(a,b,n)[0]-expected) for n in (4,8,16,32)]
    assert all(x>y for x,y in zip(errors,errors[1:]))
    assert errors[-1]<1e-12
    assert cancellation.mutual(b[::-1],a,32)[0]==pytest.approx(-expected)


def test_false_null_survives_as_uncertainty_not_as_winner():
    def row(x,y):
        return {p.PICKUP:x,"loss.copper":y}
    data={"lucky":[row(9,1),row(.1,1)],"stable":[row(2,2),row(2,2)]}
    out=p.reliable(data,lambda k:row(.8,1) if k=="lucky" else row(2,2),
                   lambda k:row(6,1) if k=="lucky" else row(2,2))
    assert out["bounds"]["lucky"][p.PICKUP][1]>=9
    assert out["directions"][p.PICKUP]=="stable"
    assert set(out["front"])==set(data)
    assert out["pickup_trend"]["lucky"]=="noncontracting"
    with pytest.raises(ValueError):
        p.reliable(data,lambda k:{"missing":3},lambda k:None)


def test_evidence_bound_and_consumed(monkeypatch):
    from haslam.stage import dispatch
    monkeypatch.setattr(dispatch,"recognize",lambda b:[dict(cell="cell:a",roles={"controller":["U"]})])
    b=NS(footprints=[NS(value="part",lib_id="pkg",ref="U")])
    fact=dict(typ=2.,lo=1.,hi=3.,unit="Hz",source="bench",conditions="at load")
    doc={"cell:a":dict(value="part",footprint="pkg",ref="U",facts={"f_sw_Hz":fact})}
    intent=evidence.bind(b,doc)
    with pytest.raises(ValueError):
        evidence.receipt({"ledger":[]},intent)
    row=dict(fact,name="f_sw_Hz",subject="cell:a",basis="bound f_sw_Hz bench | at load")
    assert evidence.receipt({"ledger":[row]},intent)["controllers"]
    fact["unit"]="MHz"
    with pytest.raises(ValueError):
        evidence.bind(b,doc)
    fact["unit"]="Hz"
    doc["cell:a"]["footprint"]="other"
    with pytest.raises(ValueError):
        evidence.bind(b,doc)


def test_compromise_refined_when_full_vector_already_nondominated():
    def row(x,y):
        return {p.PICKUP:x,"loss.copper":y,"loop_nH":y}
    data={k:[v,v] for k,v in (("quiet",row(1,10)),("middle",row(5,5)),("cold",row(10,1)))}
    out=p.reliable(data,lambda k:data[k][0],lambda k:data[k][0])
    assert set(out["confirmed"])=={"quiet","middle"}
    assert set(out["front"])==set(data)


def test_close_filaments_reciprocity():
    a=[[0,0,0],[5,0,0],[5,1,0],[0,1,0]]
    b=[[.3,.01,.035],[2,.02,.035],[2,3,.035],[.3,3,.035]]
    forward=cancellation.mutual(a,b,48)[0]
    reverse=cancellation.mutual(b,a,48)[0]
    assert forward==pytest.approx(reverse,abs=1e-10)
