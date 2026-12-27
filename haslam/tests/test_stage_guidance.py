# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from types import SimpleNamespace as NS
import numpy as np
import pytest
from haslam.stage import bus,guidance,population as pop


def board():
    return NS(footprints=[NS(ref=r,locked=True,pads=[
        NS(net=n,x=x,y=i,number=str(i)) for i,n in enumerate(["one","other","P"])])
        for x,r in enumerate(("A","B","C"))])


def test_multidrop_by_anchors_not_net_names():
    b=board()
    groups=guidance.bundles(b,{"P"})
    assert len(groups)==3 and all({r[0] for r in g}=={"one","other"} for g in groups)
    b.footprints[1].locked=False
    assert len(guidance.bundles(b,{"P"}))==1


def test_port_work_and_return_interaction(monkeypatch):
    b=board()
    paths=[dict(net="P",a="A",b=r) for r in ("B","C")]
    def solve(b,fills,drive,w,**kwargs):
        np.testing.assert_allclose(sum(drive["P"].values()),0)
        return dict(cases={"P":[2,3]},barrels={},flows={("P",i):(np.zeros(3),np.zeros(3)) for i in range(2)},potentials={
            ("P",0):{"A.2":1,"B.2":-1,"C.2":0},
            ("P",1):{"A.2":1,"B.2":0,"C.2":-2}})
    monkeypatch.setattr(guidance.operating,"operating",solve)
    m=guidance.transfers(b,{},paths,1e6)
    np.testing.assert_allclose(m["P"]["matrix_ohm"],[[2,1],[1,3]])
    assert paths[0]["shared_ohm"]==1.5 and m["P"]["mean_ohm"]==1.75


def test_shared_cut_selects_global_saving():
    def path(n,shortcut):
        a,b,c=[(n,i,2) for i in range(3)]
        return [(a,b,4),(b,c,4),(a,c,shortcut)]
    arcs=path(0,5)+path(1,2)
    assert list(bus.choose(arcs,[(2,5)]))==[0,1,5]
    assert list(bus.choose(arcs,[]))==[2,5]


def test_port_screen_and_recovery(tmp_path):
    def entry(f,v):
        return dict(file=f,metrics=dict(port_ohm=v,interface_turns=1))
    offers=[entry("a",None),entry("z",3.),entry("c",1.)]
    assert pop.shortlist(dict(offers=offers),"port_ohm")[0]["file"]=="c"
    assert pop.recover(tmp_path,dict(retained=True,axes={"a":1}),{},0,0) is None


def test_thermal_and_capacitive_evidence_reaches_selection():
    keys=["loss.copper","heat.track","loss.swnode","cable_cm.v","temp.junction","drop.rail"]
    fields=pop.objectives(dict(cells=[dict(L_loop_nH=1,R_loop_mohm=1)],
                               observations=[dict(id=k,values=[.3]) for k in keys]))
    assert set(keys)<=fields.keys()
    with pytest.raises(ValueError):
        pop.objectives(dict(cells=[dict(L_loop_nH=1,R_loop_mohm=1)],observations=[]))


def test_only_expand_confirmed_interface_misses():
    def needs(*turns):
        menu=dict(cells=[dict(cell="C",offers=[dict(metrics=dict(interface_turns=t)) for t in turns])])
        return pop.needs_expansion(menu,"C")
    assert needs(0,0)
    assert not needs(None,None)
    assert not needs(0,1)


def test_equal_error_counts_do_not_excuse_new_faults(tmp_path):
    a,b=[dict(errors=1,tag=k) for k in ("a","b")]
    def report(r,x):
        d=tmp_path/r["tag"]
        d.mkdir(exist_ok=True)
        pop.save(d/"check.json",dict(violations=[dict(type="clearance",severity="error",
                 items=[dict(description="land",pos=dict(x=x,y=2))])]))
    report(a,2)
    report(b,3)
    assert not pop.inherited_errors(tmp_path,b,a)
    report(b,2)
    assert pop.inherited_errors(tmp_path,b,a)
