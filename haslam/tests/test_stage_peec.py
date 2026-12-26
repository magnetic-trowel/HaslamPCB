# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path
import numpy as np
import pytest
from haslam.stage import convergence as cv


def samples(values):
    return [dict(span=h,rows={"a":dict(risk_V=v,hz=500000,I=1,V=3,D=.5)})
            for h,v in zip(cv.SPANS,values)]


def test_only_confirmed_comparisons():
    a=samples([1,1.1,1.05,1.06])
    b=samples([3,3.2,3,3])
    screen={"a":1,"b":2}
    assert cv.compare(dict(a=a,b=b),screen)["preferred"]=="a"
    assert not cv.compare(dict(a=b,b=a),screen)["preferred"]
    assert not cv.compare(dict(a=a,b=a),screen)["preferred"]
    assert not cv.compare(dict(a=a,b=samples([3,3,3,4])),screen)["preferred"]
    with pytest.raises(ValueError):
        cv.interval(a[:-1])
    b[0]["rows"]["a"]["hz"]=10
    with pytest.raises(ValueError):
        cv.compare(dict(a=a,b=b),screen)


def test_finalists(monkeypatch,tmp_path):
    from haslam.stage import dispatch,polygon,evidence
    from haslam.excite import beliefs
    monkeypatch.setattr(dispatch,"load",lambda p:p.parent.name)
    monkeypatch.setattr(beliefs,"board_facts",lambda *a:None)
    monkeypatch.setattr(evidence,"inputs",lambda *a:None)
    calls=[]
    def run(b,f,h,**kw):
        calls.append((b,h))
        return samples([weights[b]]*4)[cv.SPANS.index(h)]
    monkeypatch.setattr(polygon,"extract",run)
    weights=dict(a=3,b=2,c=1)
    selected=dict(balanced="a",quiet="c",scores={k:{"fundamental_V":v,"loss.copper":4-v}
                                               for k,v in weights.items()})
    for name in weights:
        (tmp_path/name).mkdir()
        (tmp_path/name/"out.kicad_pcb").write_text(name)
    for _ in range(2):
        assert cv.verify(tmp_path,selected,{k:{} for k in weights},"b")["preferred"]=="c"
    assert len(calls)==12
    assert cv.verify(tmp_path,selected,{},"b")["status"]=="unverified"


def test_reference(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import compare19n13 as ref
    coarse=ref.check(.0008)
    fine=ref.check(.0002)
    assert abs(fine["R"])<1e-8
    for k in ("L","C"):
        assert abs(fine[k])<min(.005,abs(coarse[k]))
    m=ref.coupon("slot",.0004)
    with pytest.raises(MemoryError):
        ref.peec.Green(m,.0001,1.,100)
    g=ref.peec.Green(m,.0001,1.,1<<28)
    model=ref.peec.Coupled(m,g,{})
    with pytest.raises(ValueError):
        model.solve(1e4,[{"p+":1}])
    with pytest.raises(ValueError):
        model.solve(1e4,[{"p+":np.nan}])
    z,r=model.solve(5e5,[{"p+":1,"p-":-1,"q+":-1,"q-":1}])
    expected,branch=ref.reference(m,5e5)
    assert abs(z[0,0]/expected-1)<.002
    assert np.linalg.norm(r[0][1]-branch)<.002*np.linalg.norm(branch)
    h=ref.peec.Green(m,.0001,4.,1<<28)
    a,_=ref.peec.capacitance(m,h,"p")
    b,_=ref.peec.capacitance(m,h,"q")
    assert a["p"]>-a["q"]>0
    assert np.isclose(a["q"],b["p"],atol=1e-20,rtol=1e-6)


def test_slab_against_spectral_interface_solution():
    # Solve Laplace continuity for each spatial frequency, then invert
    # the radial transform. Unit gap. Subtract the singular free-space
    # term before quadrature on the driven face.
    from scipy.integrate import quad
    from scipy.special import j0
    from haslam.physics.peec import images
    er=4.35
    scale=2/(1+er)
    for radius in (.1,1.,5.):
        for cross in (False,True):
            def kernel(k):
                a=1+er/np.tanh(k)
                b=er/np.sinh(k)
                response=2*(b if cross else a)/((a-b)*(a+b))
                return (response-(0 if cross else scale))*j0(k*radius)
            expected=quad(kernel,0,50,epsabs=1e-11)[0]
            primary=(2-scale)/np.hypot(radius,1.) if cross else 0
            actual=scale*(primary+images(np.array([radius**2]),1.,er,cross)[0])
            assert abs(actual-expected)<1e-10


def test_incremental_after_remesh_and_grid_shift(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import compare19n13 as ref
    from dataclasses import replace
    from haslam.physics import peec
    cache=peec.NearCache()
    m=ref.coupon("plane",.0004)
    first=peec.Green(m,.0001,4.,1<<28,cache)
    assert not first.reused
    for board,h,er in [(m,.0001,4.),(m.refine([1,5]),.0001,4.),
                       (m,.00012,3.8),(replace(m,thickness=m.thickness*1.1),.00012,3.8)]:
        g=peec.Green(board,h,er,1<<28,cache)
        assert bool(g.reused)==(board.thickness[0]==m.thickness[0])
        cold=peec.Green(board,h,er,1<<28)
        q=np.random.default_rng(11).normal(size=len(board.xyz))
        np.testing.assert_allclose(g.magnetic(q),cold.magnetic(q),rtol=1e-11,atol=1e-9)
        np.testing.assert_allclose(g.electric(q),cold.electric(q),rtol=1e-11,atol=1e-9)


def test_field_search_retains_archive(monkeypatch,tmp_path):
    from haslam.stage import population,field_search as fs
    search=fs.Search(tmp_path)
    def record(tag,x,y):
        return dict(tag=tag,selected={"cell":"module"},axes={"loss.copper":x,"pickup.peak":y},
                    mechanical={"clear":True},errors=0,opens=0,retained=True)
    a,b=record("a",1,2),record("b",2,1)
    records=[a,b]
    def data(r):
        return dict(estimate=r["axes"]["pickup.peak"],
                    field=dict(pads={"U1.1":1},coarse=samples([2])[0],rows=samples([2])[0]["rows"]))
    monkeypatch.setattr(search,"evaluate",data)
    parent=dict(a,mutate="cell")
    assert search.choose(records,parent,True)["tag"]=="b"
    assert search.choose(records,parent,False)["tag"]=="a"
    monkeypatch.setattr(search,"evaluate",lambda r:{} if r==b else data(r))
    assert search.choose(records,parent,True)==parent
    assert population.archive(records)==[a,b]
    candidate=dict(a,output="fresh",field_search=dict(status="screened",estimate=1.,output="old"))
    assert fs.nominate(["a"],{"a":candidate}) is None
    candidate["field_search"]["output"]="fresh"
    assert fs.nominate(["a"],{"a":candidate})=="a"


def test_field_steers_pads_and_copper():
    from types import SimpleNamespace as Obj
    from haslam.stage import field_search as fs
    parts=[Obj(ref=r,pads=[Obj(number="1",net="n")]) for r in "ABC"]
    tracks=[Obj(start=(i,0),end=(i+.5,0),net="n") for i in (0,2)]
    board=Obj(footprints=parts,tracks=tracks)
    field=dict(span=1.,pads={"A.1":3,"C.1":1},hotspots=[["n",0,0,3],["n",2,0,1]])
    hint=dict(paths=[dict(a=r,b="B",net="n",weight=1.) for r in "AC"])
    fs.pressure(board,hint,field)
    assert hint["paths"][0]["weight"]>hint["paths"][1]["weight"]
    a,b=fs.widths(board,field)
    assert a>b
