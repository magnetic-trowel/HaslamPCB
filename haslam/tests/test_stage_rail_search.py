# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Physical-layer and numerical regression tests for the shared search."""
from types import SimpleNamespace as Obj
import numpy as np
import pytest
from shapely.geometry import box
from haslam.stage import rail_search,spread,pathways,polygon,promotion,shared


def stack():
    return Obj(copper=["F.Cu","In1.Cu","In2.Cu","B.Cu"],gaps=[.12,1.,.12],
               cu_thickness=[.035]*4,er=[4.3]*3)


def test_actual_image_spacing_and_independent_returns(monkeypatch):
    b=Obj(stackup=stack())
    assert polygon.elevations(b.stackup)==pytest.approx([0,.000155,.00119,.001345])
    monkeypatch.setattr(rail_search,"board_inside",lambda _:box(0,0,10,10))
    cells=[dict(nets={"gnd":n}) for n in ("local","host")]
    r=rail_search.references(b,{"local":{"In1.Cu":[box(0,0,10,10)]}},cells)
    assert r["local","F.Cu"][0]=="In1.Cu"
    assert r["host","F.Cu"][0]=="In2.Cu"
    assert r["local","B.Cu"][0]=="In2.Cu"


def test_arc_is_not_a_chord():
    line=spread.centerline(Obj(start=(0.,0.),mid=(1.,1.),end=(2.,0.)))
    assert 3.<line.length<3.15
    assert line.bounds[3]>.95


def test_cold_feed_price_depends_on_obstacle_location():
    origins=np.array([[10.,0.],[0.,10.]])
    result=pathways.feed_penalty(origins,(0,0),[(5,0,1.)],.2,1.)
    assert result[0]>0 and result[1]==0
    assert np.all(pathways.feed_penalty(origins,(0,0),[(15,0,1.)],.2,1.)==0)


def test_orthogonal_phase_escapes_diagonal_cancellation():
    def row(v):
        return {"pickup.peak":v}
    rows={"a":[row(.2),row(.1)],"b":[row(5),row(5)]}
    r=promotion.reliable(rows,lambda k:rows[k][0],lambda k:rows[k][1],
                         phase_probe=lambda k,p:row(8) if k=="a" and p==(.5,0) else rows[k][1])
    assert set(r["front"])=={"a","b"}
    assert r["phase_checks"]["a"]["held_out"] is False
    assert r["bounds"]["a"]["pickup.peak"][1]>=8


def test_preflight_detects_rule_change(tmp_path):
    file=tmp_path/"out.kicad_pcb"
    file.write_text("same")
    stamp=shared.signature(file)
    file.with_suffix(".kicad_dru").write_text("rule")
    assert shared.signature(file)!=stamp


def test_four_layer_barrel_connects_each_foil():
    from haslam.physics import surface_mesh as sm
    b=Obj(stackup=stack(),vias=[Obj(net="G",layers=["F.Cu","B.Cu"],x=1.,y=1.,size=.8,drill=.3)],
          footprints=[],tracks=[])
    mesh,_=polygon.geometry(b,{"G":{l:[box(0,0,2,2)] for l in b.stackup.copper}},.35)
    vertical=np.ptp(mesh.xyz[:,:,2],axis=1)>0
    # A conforming long barrel may also be subdivided between foil levels.
    levels=np.unique(mesh.xyz[vertical,:,2])
    for z in polygon.elevations(b.stackup):
        assert np.any(np.isclose(levels,z,atol=1e-12,rtol=0))
    assert isinstance(mesh,sm.Mesh)


def test_guard_preserves_a_bridge_but_permits_a_plated_bypass(monkeypatch):
    from haslam.route import critical_recheck
    monkeypatch.setattr(rail_search,"clearance",lambda b,n:.2)
    monkeypatch.setattr(critical_recheck,"pad_poly",lambda f,p,l:box(p.x-.2,.3,p.x+.2,.7))
    pads=[Obj(net="V",kind="smd",layers=["F.Cu"],drill=0,x=x) for x in (.5,9.5)]
    b=Obj(stackup=stack(),vias=[],tracks=[],footprints=[Obj(pads=pads)])
    fills={"V":{"F.Cu":[box(0,0,10,1)],"B.Cu":[box(0,0,10,1)]}}
    proposed=list(rail_search.outlines(box(4,-1,5,2),"G","F.Cu"))
    trimmed,protected=rail_search.guard_cuts(b,fills,proposed)
    assert protected==["V"] and len(trimmed)==2
    for x in (.5,9.5):
        b.vias.append(Obj(net="V",x=x,y=.5,layers=["F.Cu","B.Cu"],size=.4))
    assert rail_search.guard_cuts(b,fills,proposed)==(proposed,[])
    # A blind via which stops above the lower rail cannot close the loop.
    b.vias[1].layers=["F.Cu","In1.Cu"]
    assert rail_search.guard_cuts(b,fills,proposed)[1]==["V"]


def test_slab_green_matches_boundary_and_buried_sources():
    from scipy.integrate import quad
    from scipy.special import j0
    from haslam.physics.peec import images,slab_images
    er=4.3
    r=(er-1)/(er+1)
    rho=np.array([.07,.32,1.6])
    for cross in (False,True):
        primary=1/np.hypot(rho,float(cross))
        scale,acc=slab_images(rho**2,1.,er,0.,float(cross))
        old=2/(1+er)*((1+r*cross)*primary+images(rho**2,1.,er,cross))
        np.testing.assert_allclose((scale*primary+acc)/er,old,rtol=1e-11)
    # Independent Hankel integral of the two Robin boundary solutions.
    # The exterior decays exponentially. Match normal displacement at each
    # face and use the Wronskian for a unit jump at the buried source.
    a,b=.11,.69
    scale,acc=slab_images(rho**2,1.,er,a,b)
    def kernel(k,x):
        def u(s):
            return np.cosh(k*s)+np.sinh(k*s)/er
        den=(1+er**-2)*np.sinh(k)+2*np.cosh(k)/er
        return 2*u(a)*u(1-b)*j0(k*x)/den
    direct=[quad(kernel,0,80,args=(x,),epsabs=1e-12,epsrel=1e-12)[0] for x in rho]
    np.testing.assert_allclose(scale/np.hypot(rho,b-a)+acc,direct,rtol=1e-11)


def test_buried_foil_charge_translation_and_reuse():
    from haslam.physics import surface_mesh as sm,peec
    copper=[sm.Copper(str(i),z,box(0.,0.,.001,.001))
            for i,z in enumerate((0.,.00017,.00102,.00156))]
    mesh=sm.build(copper,span=.00045)
    cache=peec.NearCache()
    reference=peec.Green(mesh,.00013,4.3,1<<29,reduced=False)
    normal=peec.Green(mesh,.00013,4.3,1<<29,cache)
    replay=peec.Green(mesh,.00013,4.3,1<<29,cache)
    assert replay.reused==normal.pairs>0
    x,y=np.random.default_rng(291).normal(size=(2,len(reference.faces)))
    for g in (normal,replay):
        np.testing.assert_allclose(g.electric(x),reference.electric(x),rtol=1e-10,atol=1e-9)
        np.testing.assert_allclose(x @ g.electric(y), y @ g.electric(x), rtol=1e-11)
        assert x @ g.electric(x) > 0
        column,res=peec.capacitance(mesh,g,"1")
        assert res<2e-8 and column["1"]>0 and column["0"]<0


def test_cross_layer_bridge_can_be_written_to_the_stage_report(monkeypatch):
    import json
    from haslam.stage import bridges,copper
    monkeypatch.setattr(copper,"_track_spec",lambda *_:(.2,.2))
    monkeypatch.setattr(copper,"_via_spec",lambda *_:(.6,.3,.2))
    monkeypatch.setattr(copper,"ViaCheck",lambda *a,**kw:Obj(ok=lambda *_:True))
    board=Obj(tracks=[],vias=[],footprints=[],stackup=Obj(copper=["F.Cu","B.Cu"]))
    fills={"P":{"F.Cu":[box(0,0,2,2),box(3,0,5,2)]}}
    tracks,holes=next(bridges.jumpers(board,fills,"P"))
    receipt=[t[:5] for t in holes+tracks]
    saved=json.loads(json.dumps(dict(bridges=receipt),allow_nan=False))["bridges"]
    assert saved[2][1]=="B.Cu" and saved[2][3:]==[v[1:3] for v in saved[:2]]


def test_longer_resume_protects_only_unsuccessful_router_attempts(tmp_path):
    import json
    from haslam.stage.population import retry_shares,routing_evidence
    p=tmp_path/"a"
    p.mkdir()
    a=dict(tag="a",seconds=75,opens=3)
    assert retry_shares(tmp_path,[a],480) is None
    report=dict(iterations=[dict(place_s=88,stages=dict(route=dict(
        status="no_session",router_s=23.7)))])
    (p/"report.json").write_text(json.dumps(report))
    assert routing_evidence(report)["router_s"]==23.7
    assert retry_shares(tmp_path,[a],480)==(20/480,.9)
    assert retry_shares(tmp_path,[a],75) is None
    assert retry_shares(tmp_path,[dict(a,opens=0)],480) is None
    assert retry_shares(tmp_path,[a,dict(a,host_routing=dict(status="routed"))],480) is None
    assert retry_shares(tmp_path,[dict(a,host_routing=routing_evidence({}))],480) is None
    report["stage"]=dict(default_flow=dict(delivered="default flow",
        held_initial=dict(place_s=88,route=dict(status="no_session",router_s=23.7))))
    report["iterations"][0]["stages"]["route"]=dict(status="routed",router_s=120)
    evidence=routing_evidence(report)
    assert evidence["status"]=="no_session" and evidence["delivered"]=="default flow"
