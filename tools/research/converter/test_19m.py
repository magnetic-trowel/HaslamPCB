# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Analytic checks for moment closure, return planes, cache keys and matched fronts."""
import numpy as np
from types import SimpleNamespace as NS
import shapely as sh
from haslam.stage.loopfields import mutual,segments,ReturnSheet
from haslam.stage.boundary import Store,evolve
from haslam.physics.copper_sheet import evaluate
from results19m import compare


def test_closed_contact_and_barrel():
    tracks=[NS(net='P',layer=z,mid=None,width=1.,start=(x,1.),end=(y,1.))
            for x,y,z in [(1.,5.,'F'),(5.,9.,'B')]]
    pads=[(name,sh.box(x-.5,.5,x+.5,1.5),[layer]) for name,x,layer in [('a',1.,'F'),('b',9.,'B')]]
    vias=[NS(x=5.,y=1.,size=.6,drill=.3,layers=['F','B'],type='through',net='P')]
    def solve(sign):
        return evaluate('P',tracks,vias,pads,{},dict(a=sign,b=-sign),{'F':.035,'B':.035},1.6,
                        {'F':.001,'B':.001},pitch=.35,z={'F':0.,'B':1.54},
                        electrical_only=True,loss_map='closed')
    plus=solve(1)
    minus=solve(-1)
    np.testing.assert_allclose(plus['moments'][:,3:].sum(0),[8.,0.,1.54],atol=1e-8)
    np.testing.assert_allclose(plus['moments'][:,3:],-minus['moments'][:,3:],atol=1e-9)
    assert abs(plus['power']-minus['power'])<1e-10


def test_return_plane_no_cut_crossing_and_reciprocity():
    region=sh.box(0,0,20,20).difference(sh.box(8,4,12,16))
    plane=ReturnSheet(region,.2,.035,1.)
    pts=np.array([[2.5,9.5,0.],[17.5,9.5,0.],[4.5,16.5,0.]])
    a,v=plane.port(pts,np.array([1,-1,0]))
    b,w=plane.port(pts,np.array([0,-1,1]))
    k=plane.tree.query(pts[:,:2])[1]
    np.testing.assert_allclose(a[:,3:].sum(0),pts[1]-pts[0],atol=1e-9)
    assert v[k[0]]>v[k[1]]
    assert abs((v[k[2]]-v[k[1]])-(w[k[0]]-w[k[1]]))<1e-10
    assert np.isclose(mutual(a,b),mutual(b,a))
    assert mutual(a,a)*mutual(b,b)>=mutual(a,b)**2


def test_discrete_current_direction():
    a=segments([1,2,0],[1,2,1.5],[1.])
    b=segments([2,2,1.5],[2,2,0],[1.])
    assert mutual(a,b)<0
    np.testing.assert_allclose(a[:,3:].sum(0),[0,0,1.5])


def test_persistent_polygon_invalidation(tmp_path):
    path=tmp_path/'geometry.db'
    board=NS(outline=[sh.box(0,0,30,20)],footprints=[],stackup=NS(copper=['F','G','I','B']))
    plan=NS(board=board,aggressors={'switch'},physical={},voids=[sh.box(1,1,2,2)])
    state=plan,[('switch',0,(5.,10.),(15.,10.))],np.array([.4]),[]
    def extract(amps):
        s=Store(path)
        zones,w,area=evolve(state,['switch'],np.array([amps]),5,s)
        s.flush()
        s.db.close()
        return zones,w,area,s.counts['polygon'][0]
    a=extract(.04)
    b=extract(.04)
    c=extract(.09)
    assert a[0]==b[0] and (a[-1],b[-1],c[-1])==(0,1,0)
    assert c[2]>b[2]
    assert sh.Polygon(c[0][0]['outline']).area>sh.Polygon(b[0][0]['outline']).area


def test_oracle_retains_ties():
    def row(w):
        return dict(seed=1,prediction=[w,1.,1.],verified=dict(watts=w,rise=1.,mutual=1.))
    r=compare([(row(1),row(1)),(row(1),row(2))])
    assert r['front']==r['screen']==3


def test_passive_plated_pin_joins_layers():
    from field19i import network
    tr=[('net',0,(1.,0.),(2.,0.)),('net',1,(2.,0.),(4.,0.)),
        ('net',0,(4.,0.),(5.,0.))]
    pins={'a':(1.,0.,False),'b':(5.,0.,False),'c':(2.,0.,True)}
    drive={'a':np.ones(4),'b':-np.ones(4)}
    amps,r,a,c,volt=network(tr,np.ones(3),[(2.,0.,1.),(4.,0.,.23)],pins,drive,
                            basis='moments',contacts=list(pins))
    np.testing.assert_allclose(amps[:,0]@(c-a),[4.,0.,0.],atol=1e-10)
    np.testing.assert_allclose((amps[:,0]**2)@r,volt[(8,0,0)]-volt[(40,0,0)])


def test_parallel_branch_needs_two_vias_and_preserves_foreign_copper():
    from haslam.stage.boundary import overlays
    via=lambda x:NS(x=x,y=2.,net='p')
    board=NS(vias=[via(3.)],tracks=[],outline=[sh.box(0,0,12,8)],stackup=NS(copper=['front','back']))
    other=sh.box(4,3,6,6)
    fill={'p':{'front':[sh.box(2,1,10,3)]},'q':{'back':[other]}}
    assert not overlays(board,fill,{'p':[1.]})
    board.vias.append(via(9.))
    assert not overlays(board,fill,{'p':[1.]},exclude=['p'])
    zone,=overlays(board,fill,{'p':[1.]})
    assert sh.Polygon(zone['outline'],zone['holes']).distance(other)>.16


def test_parallel_vias_avoid_same_net_sense(monkeypatch):
    from haslam.stage.barrelbank import banks
    monkeypatch.setattr('haslam.stage.barrelbank.pad_poly',lambda f,p:sh.box(2,2,6,6))
    f=NS(ref='R',pads=[NS(net='P',number='1')])
    v=NS(x=4.,y=4.,size=.46,drill=.23,net='P')
    b=NS(footprints=[f],tracks=[],vias=[v],outline=[sh.box(0,0,9,9)])
    drive={'P':{'R.1':np.ones(4)}}
    first=banks(b,drive)[0]
    y=first['y']
    b.tracks=[NS(start=(1,y),end=(7,y),net='P',width=.16)]
    added=banks(b,drive,additional=2)
    assert added and all(abs(a['y']-y)>.47 for a in added)


def test_finalist_pipeline_preserves_array_opportunity_and_records_failure(tmp_path,monkeypatch):
    import json,pytest,report19m,parallel19m,contacts19m
    (tmp_path/'summary.json').write_text(json.dumps({'winners':{'watts':3}}))
    absent=dict(attempts=2,eligible=0,exported=False)
    monkeypatch.setattr(parallel19m,'extend_best',lambda out:absent)
    calls=[]
    def arrays(out,*,overlay):
        calls.append(overlay)
        return absent
    monkeypatch.setattr(contacts19m,'run',arrays)
    report19m.finish(tmp_path)
    record=tmp_path/'coverage.json'
    data=json.loads(record.read_text())
    assert calls==[False] and data['complete']
    assert set(data['completed'])=={'parallel_copper','terminal_arrays'}
    monkeypatch.setattr(contacts19m,'run',lambda *args,**kwargs:None)
    with pytest.raises(RuntimeError,match='terminal_arrays'):
        report19m.finish(tmp_path)
    assert not json.loads(record.read_text())['complete']
