# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Frozen acceptance controls, intentionally independent of the implementation lists."""
from types import SimpleNamespace as NS
import numpy as np
import pytest
import shapely as sh

from haslam.optimization import CoverageError, Operator, Registry, evolve, intervals, frontier
from haslam.stage import opportunities as op
from haslam.stage.angles import straighten
from haslam.stage.operating import operating


def test_absent_failed_and_opted_out_are_distinct():
    registry = Registry().register(Operator('test',lambda _:dict(count=0),('process',)))
    trace = {}
    with pytest.raises(CoverageError):
        registry.execute(None,required=['deleted'],trace=trace)
    assert not trace['complete']
    registry.execute(None,required=['test'],unavailable={'process':'forbidden'},trace=trace)
    assert trace['operators']['test']['status']=='unavailable'
    with pytest.raises(CoverageError):
        registry.execute(None,required=['test'],unavailable={'process':'forbidden'},insist=['test'])
    with pytest.raises(CoverageError):
        registry.register(Operator('test',lambda _:None))
    registry.register(Operator('forgotten',lambda _:None))
    with pytest.raises(CoverageError):
        registry.execute(None,required=[],trace=trace)
    assert not trace['complete'] and trace['operators']['forgotten']['status']=='failed'


def test_multi_start_recovers_dominated_basin_and_detects_axis_loss():
    def point(key,w,k):
        return key,None,[dict(w=w,k=k)]
    starts = [point('a',1.,2.),point('b',2.,3.)]
    def expand(key,board,donors):
        assert 'a' in donors
        if key=='b':
            yield point('c',.5,3.)
        elif key=='c':
            yield point('d',.25,1.)
    r = evolve(starts,expand,generations=2,axes=['w','k'])
    assert r['history']==[['a'],['a','c'],['d']]
    with pytest.raises(CoverageError):
        evolve(starts,expand,generations=2,axes=['w','k','emi'])
    with pytest.raises(ValueError):
        intervals([{'x':1.},{'x':np.nan}])
    assert frontier({'first':{'x':(0.,2.)},'second':{'x':(1.,3.)},'third':{'x':(4.,5.)}})==['first','second']


def fixture(monkeypatch):
    def pad(f,p):
        return sh.box(f.x-.45,3.55,f.x+.45,4.45)
    import haslam.stage.operating as physics
    monkeypatch.setattr(physics,'pad_poly',pad)
    monkeypatch.setattr(op,'pad_poly',pad)
    monkeypatch.setattr('haslam.stage.spread.pad_poly',pad)
    layers = ['F.Cu','B.Cu']
    stack = NS(copper=layers,cu_thickness=[.035]*2,gaps=[1.53],thickness=1.6)
    fs = [NS(ref=ref,x=x,pads=[NS(number='1',layers=[layer],net='bus')])
          for x,ref,layer in zip([2.,10.],['J','IC'],layers)]
    via = NS(net='bus',x=6.,y=4.,size=.5,drill=.25,layers=layers,type='through')
    b = NS(rules=None,outline=[sh.box(0,0,12,8)],stackup=stack,footprints=fs,vias=[via],tracks=[])
    metal = {'bus':{l:[sh.box(1,2,11,6)] for l in layers}}
    drive = {'bus':{'J.1':[1.,-3.],'IC.1':[-1.,3.]}}
    field = operating(b,metal,drive,[.75,.25],pitch=.3)
    return op.Routing(b,metal,drive,field,(),(),(),(),False,(.5,.25,.18))


def test_switch_pour_needs_real_switch_metal_and_no_via_pair(monkeypatch):
    c = fixture(monkeypatch)
    c.switches = ("bus",)
    c.board.vias = []
    c.board.tracks = [NS(net="bus", layer="F.Cu", width=.22, start=(2.,4.), end=(10.,4.), mid=None)]
    c.profile = lambda t,line:(1.,1.)
    monkeypatch.setattr(op, "overlays", lambda *a, **kw: [dict(net="unrelated")])
    zones = op.switch_pours(c)
    assert zones and {z["net"] for z in zones}=={"bus"}
    c.voids = tuple(c.board.outline)
    assert op.switch_pours(c)==[]
    c.voids = ()
    c.protected = ("bus",)
    assert op.switch_pours(c)==[]


def test_real_loaded_barrel_on_renamed_board(monkeypatch):
    c = fixture(monkeypatch)
    lo,hi = c.field['cases']['bus']
    assert hi == pytest.approx(9*lo)
    assert c.field['watts']==pytest.approx(3*lo)
    assert c.field['barrels']['bus',6.,4.]>0
    hot = operating(c.board,c.fills,c.drive,[.75,.25],pitch=.3,temperature_delta=40)
    assert hot['watts']==pytest.approx(3*lo*(1+.00393*40))
    with pytest.raises(ValueError):
        operating(c.board,c.fills,c.drive,[.1,.1],pitch=.3)
    seen = []
    def direct(name,spec):
        seen.append(name)
        vs = [NS(**v,layers=c.board.stackup.copper,type='through') for v in spec['vias']]
        board = NS(**dict(vars(c.board),vias=c.board.vias+vs))
        response = operating(board,c.fills,c.drive,[.75,.25],pitch=.3)
        return dict(objectives=dict(watts=response['watts']))
    trace = op.explore(c,direct,insist=['loaded_pairs'])
    assert set(trace['operators']) == {'loaded_pairs','paired_landings','terminal_pair','terminal_bank',
        'return_stitches','switch_pour','parallel_pour','one_sided','oblique_bypass'}
    assert 'loaded_pairs' in seen
    e = trace['operators']['loaded_pairs']['evidence']
    assert e['evaluated']==1 and e['result']['objectives']['watts']<c.field['watts']
    c.voids = tuple(c.board.outline)
    assert not op.barrels(c)
    assert not op.paired_landings(c)['vias']
    c.via = ()
    with pytest.raises(CoverageError):
        op.explore(c,direct,insist=['loaded_pairs'])


def test_omitted_operator_fails_before_work(monkeypatch):
    c = fixture(monkeypatch)
    ops = op.portfolio()
    del ops['return_stitches']
    monkeypatch.setattr(op,'portfolio',lambda:ops)
    with pytest.raises(CoverageError,match='return_stitches'):
        op.explore(c,lambda *_:pytest.fail())


def test_free_angle_preserves_obstacle_and_branch():
    b = NS(outline=[sh.box(0,0,20,12)],footprints=[])
    lines = [('p',0,(2.,3.),(8.,3.)),('p',0,(8.,3.),(10.,5.))]
    def run(extra=(),voids=()):
        return straighten(b,lines+list(extra),[],{'p'},wire=.16,gap=.18,voids=voids)
    assert run()==[('p',0,(2.,3.),(10.,5.))]
    assert len(run([('p',0,(8.,3.),(8.,1.))]))==3
    assert run(voids=[sh.box(5,3.6,7,4.4)])==lines
    assert len(run([('x',0,(6.,3.8),(6.,6.))]))==3


def test_general_study_preserves_full_models_and_catches_dropped_geometry(monkeypatch):
    from haslam.stage.study import Study
    c = fixture(monkeypatch)
    c.board.zones = []
    spec = Study(c.drive,(.75,.25),(),(),(),via=c.via,pitches=(.5,.3),
                 temperatures=(0.,30.),harmonics=((500000,c.drive,c.drive),))
    trace = {}
    seeds = {'renamed':(c.board,c.fills)}
    def realize(key,op,spec):
        if op!='loaded_pairs':
            return 'only standard vias supported in this fixture'
        vs = [NS(**v,layers=c.board.stackup.copper,type='through') for v in spec['vias']]
        return NS(**dict(vars(c.board),vias=c.board.vias+vs)),c.fills
    def model(b,f,state,pitch,temp):
        return dict(cost=len(b.vias)*.01)
    report = spec.run(seeds,realize,generations=1,trace=trace,physical=model,
                      require_axes=['ac_reference_w','cost'],require_evaluated=['loaded_pairs'])
    assert report['front']==['renamed','renamed/loaded_pairs']
    assert trace['rounds']['renamed']['operators']['loaded_pairs']['retained']
    lo,hi = report['intervals']['renamed']['dc_w']
    assert hi>lo and trace['complete']
    with pytest.raises(CoverageError,match='No evaluated'):
        spec.run(seeds,lambda *_:'blocked',generations=1,trace=trace,require_evaluated=['loaded_pairs'])
    assert not trace['complete']
    with pytest.raises(CoverageError,match='Missing required'):
        spec.run(seeds,realize,generations=1,trace=trace,require_axes=['cost'])
    with pytest.raises(CoverageError,match='mismatch after refill'):
        spec.run(seeds,lambda *_:seeds['renamed'],generations=1,trace=trace)
    assert not trace['complete']


def test_module_transfer_non_ground_pour_parallel_vias_and_cutout():
    from haslam.stage.converter import template
    pad = NS(number='1',net='link',x=1.,y=2.,lx=0.,ly=0.,size=(1.,1.),shape='rect')
    chip = NS(ref='Control',value='controller',pads=[pad],x=1.,y=2.,rot=0.,side='F')
    stack = NS(copper=['F.Cu','B.Cu'],to_dict=lambda:{})
    plane = sh.box(0,0,8,6).difference(sh.box(5,2,7,4))
    zone = NS(net='link',layers=stack.copper,outline=plane,priority=1,clearance=.22,
              min_thickness=.2,connect='solid')
    vias = [NS(x=x,y=3.,size=.5,drill=.25,net='link') for x in (2.,3.,6.)]
    b = NS(footprints=[chip],vias=vias,tracks=[],zones=[zone],stackup=stack)
    recipe = template(b,1,controller='Control',fixtures=(),ports=(),roles={'link':'vout'},
                      refs={'Control':'IC18'})
    assert len(recipe['vias'])==2 and len(recipe['copper'])==2
    assert recipe['coverage']['fixture_vias']==1
    assert all(len(p['holes'])==1 for p in recipe['copper'])


def test_physics_receipts_follow_evolved_geometry(monkeypatch):
    from haslam.physics.pipeline import Model, Observation, Physics
    from haslam.stage.study import Study
    c = fixture(monkeypatch)
    c.board.zones = []
    def observe(board,fills):
        count = len(board.vias)
        yield Observation(dict(drill_cost=count),dict(holes=count))
    def realize(key,op,spec):
        if op!='loaded_pairs':
            return 'fixture supports through pairs'
        vs = [NS(**v,layers=c.board.stackup.copper,type='through') for v in spec['vias']]
        return NS(**dict(vars(c.board),vias=c.board.vias+vs)),c.fills
    model = Model('drilling',observe,('drill_cost',),('holes',))
    study = Study(c.drive,(.75,.25),(),(),(),via=c.via,pitches=(.5,.3),
                  physics=Physics((model,),('drilling',)))
    trace = {}
    result = study.run({'bus':(c.board,c.fills)},realize,generations=1,trace=trace,
                       require_models=('drilling',),require_evaluated=('loaded_pairs',))
    assert result['front']==['bus','bus/loaded_pairs']
    n = len(c.board.vias)
    for key,expected in zip(result['front'],(n,n+1)):
        event = trace['physics'][key]['operators']['drilling']
        assert event['status']=='ran'
        assert event['evidence']['observations']==[dict(holes=expected)]
        assert result['intervals'][key]['drill_cost']==(expected,expected)
