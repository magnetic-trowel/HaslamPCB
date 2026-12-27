# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import math
from pathlib import Path
from haslam.board.model import Track,Zone
from haslam.stage import rigid_step as step, population
from place_terms_fixtures import board,fp
import shapely as sh
import pytest


def scene():
    f=fp("U1","chip",[("1","V",0.,0.,.6,.6)],5.,5.)
    f.pads[0].x,f.pads[0].y=5.,5.
    b=board([f],layers=2,planes=())
    b.tracks=[Track("held","V","F.Cu",.3,(5.,5.),(6.,5.),locked=True),
              Track("outside","V","F.Cu",.2,(6.,5.),(9.,5.))]
    c=dict(cell="stage",nets=dict(vin="V",vout="O",sw="S",gnd="G"))
    layout=dict(moves={f.uuid:None},vias=[],zones=[],
                tracks=[dict(net="V",layer="F.Cu",a=(5.,5.),b=(6.,5.),width=.3)])
    return b,c,layout


def test_group_preserves_source_locks_and_stretches_only_incident_end():
    b,c,layout=scene()
    rigid,legs,force=step.motion(b,layout,c,set())
    assert rigid=={"held",b.footprints[0].uuid} and legs=={"outside":"start"}
    assert force[0][:2]==(3.,0.)
    assert all(step.motion(b,layout,c,{key}) is None for key in (*rigid,*legs))
    assert not step.motion(b,layout,dict(c,sensitive=["V"]),set())
    b.tracks[1].locked=True
    assert not step.motion(b,layout,c,set())


def test_coincident_feed_zone_does_not_become_rigid():
    b,c,layout=scene()
    name="haslam-pst:stage:vin"
    g=sh.box(4,4,6,6)
    layout["zones"]=[dict(name=name,net="V",layer="F.Cu",outline=list(g.exterior.coords),holes=[])]
    b.zones=[Zone("fixed",name,"V",["F.Cu"],g),
             Zone("feed","haslam-pst:stage:feed:V","V",["F.Cu"],g.buffer(1.))]
    rigid,_,_=step.motion(b,layout,c,set())
    assert "fixed" in rigid and "feed" not in rigid
    b.zones[0].outline=g.buffer(1)
    assert not step.motion(b,layout,c,set())


def test_pair_filter_keeps_taps_and_backs_off_from_foreign_tracks():
    b,c,layout=scene()
    rigid,legs,_=step.motion(b,layout,c,set())
    b.tracks.append(Track("other","foreign","F.Cu",.2,(4.,6.),(7.,6.)))
    free=step.swept_check(b,rigid,legs,1.)
    assert free(0,.2) and not free(0,.9)
    b.tracks.append(Track("tap","V","F.Cu",.1,(5.6,5.),(5.6,3.)))
    assert not step.swept_check(b,rigid,legs,1.)(0,.4)


def test_descent_uses_resistance_weights_and_never_collapses_branch():
    forces=[(1,0,1),(-1,0,4)]
    steps=list(step.steps(forces))
    assert steps and not list(step.steps([(1,0,1),(-1,0,1)]))
    for gain,x,y in steps:
        assert x<0 and gain>0
        assert sum(w*math.hypot(u-x,v-y) for u,v,w in forces)==pytest.approx(5-gain)
    assert all((x,y)!=(1.,0.) for _,x,y in step.steps([(1,0,1)]))


def test_production_dispatches_placement_without_router_seconds(tmp_path,monkeypatch):
    from haslam.stage import local_search
    def submit(root,tag,parent,seed,seconds,**kw):
        assert kw["translate_group"] and not seconds
        (root/tag).mkdir()
        return dict(local=dict(proposal=dict(mode="rigid_translation")),focus="placement")
    monkeypatch.setattr(local_search,"local",submit)
    got=population.route(tmp_path,"p",plane=False,seed=1,seconds=0,parent=dict(tag="incumbent"),
                         focus="placement",incremental=True,shared_trials=1,local_only=True)
    assert got["operator"]==got["requested_focus"]=="placement"


def test_budget_counts_only_completed_and_comparable_trials(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import motion24
    rows=dict(incumbent=dict(status="verified",axes={"loss":1.}),
              placement=dict(status="verified",cpu_s=3.,operator="placement",axes={"loss":.9}),
              vias=dict(status="no edit",cpu_s=1.),
              copper=dict(status="verified",cpu_s=2.,operator="copper",axes={"gain":1.}))
    got=motion24.paired(rows,2.)
    assert got["placement"]["status"]=="over budget"
    assert got["vias"]["status"]=="no edit"
    assert got["copper"]["status"]=="coverage changed"
    assert motion24.paired(rows,3.)["placement"]["delta"]["loss"]==pytest.approx(-.1)
