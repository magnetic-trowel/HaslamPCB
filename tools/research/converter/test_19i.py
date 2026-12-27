# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import numpy as np
from dataclasses import replace
from haslam.stage.feedback import Response,Allocation
from supervisor19i import Control,Telemetry,Pack,tick
from field19i import DRIVE
from haslam.stage.feedback import front


def test_interlocks():
    policy=Pack(11,12,4)
    t=Telemetry(13,3,13,-5,20,5,True)
    start=Control(9)
    dark=tick(policy,start,replace(t,available_a=0),3600)
    assert dark.load and dark.stored_ah==4 and not dark.enable
    for temp in [-1,0,25,50,51,float('nan')]:
        state=tick(policy,start,replace(t,temperature_c=temp),1)
        assert state.enable==state.mppt==(0<=temp<=50)
    assert not tick(policy,start,replace(t,healthy=False),1).load
    assert not tick(policy,dark,replace(t,battery_v=11),1).load
    assert tick(policy,dark,replace(t,battery_v=11.5),1).load
    assert not tick(policy,start,replace(t,battery_v=11.5),1).load
    assert not tick(policy,start,replace(t,load_a=5.1),1).load
    for row in DRIVE.values():
        np.testing.assert_allclose(sum(row.values()),0,atol=1e-12)


def test_sensitivities():
    xy=np.array([[0.,0.],[1.,2.],[4.,5.]])
    def wire(i):
        return xy[i],np.array([[1.,0.],[-.6,1.]]),np.array([.24,.24])
    response=Response(xy,np.arange(3),np.array([.6,.1,.4]),xy,np.ones(3),
                      lambda p:np.array([np.argmin(np.linalg.norm(xy-q,axis=1)) for q in p]),
                      [wire([0,1])],wire([1,2]),18.)
    for val in (response.noise,response.thermal):
        x=np.zeros_like(xy)
        g=val(x)[1]
        for i in np.ndindex(x.shape):
            h=np.zeros_like(x)
            h[i]=1e-5
            np.testing.assert_allclose(g[i],(val(h)[0]-val(-h)[0])/2e-5,rtol=1e-5,atol=1e-8)
        np.testing.assert_allclose(g.sum(axis=0),0,atol=1e-12)


def test_allocation():
    model=Allocation()
    model.record(0,0,1)
    assert model.choose()==1
    model.record(1,1,1)
    assert model.choose()==1
    assert front([[1,2],[2,1],[3,4]])==[0,1]


def test_inner_layer_escape():
    from haslam.stage.gridhost import pathfind
    g=np.zeros((3,9,9),np.int32)
    g[:2,4,:]=-1
    holes=np.zeros((9,9),np.int32)
    d=np.full(g.size,100000000,np.int32)
    path=pathfind(g,holes,d,d.copy(),d.copy(),(2,4),(6,4),1,False,False)
    assert len(path) and 2 in path[:,2] and np.all(d==100000000)
    assert path[0,2]==path[-1,2]==0
    assert not g[tuple(path[:,[2,0,1]].T)].any()
