# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the final DC observation scopes independently of mesh discretization."""
from types import SimpleNamespace as NS

import pytest

from haslam.em import solve
from haslam.excite import dc,evaluate
from haslam.excite.beliefs import n_points
from test_excite_floating_buck import fixture


def test_floating_track_heat_and_differential_drop_reporting(monkeypatch):
    b,brief,intent=fixture()
    _,plan,cv=dc._nominal_plan(b,intent,brief)
    cell,=[key for key in cv if isinstance(key,str)]
    n=n_points(1)
    cps={cell:[{(cell,"I_A"):.8,(cell,"D"):.375} for _ in range(n)]}
    bm=NS(m=NS(terminals=plan.dc_pads))
    def potentials(mesh,injections,*args,**kwargs):
        # Ground and sense reference are unrelated to the 3 mV + 2 mV
        # copper drops along the two conductors at the load.
        volts={"J9.1":.097,"J9.2":.032,"R9.1":.100,"L9.2":.030,"U9.2":1.}
        info=dict(net=NS(off={"l":0},n_br=0),x=[],sys=NS())
        return [(volts,info) for _ in injections]
    def tracks(*args,nets):
        assert nets=={"bright","dim","mid","bus","GND"}
        return None
    monkeypatch.setattr(solve,"potentials_many",potentials)
    monkeypatch.setattr(evaluate,"unpowered_loads",lambda *args:[])
    monkeypatch.setattr(dc,"track_currents",tracks)
    monkeypatch.setattr(dc,"copper_loss_by_net",lambda *args:{})
    obs=[]
    harms=evaluate._dc_harms(plan,bm,b,None,None,cps,[NS(name=cell,kind="cell")],1,0,
                             [0.]*n,[],lambda *_:None,obs_out=obs)
    loss,drop=obs
    assert set(loss["scope"]["nets"])=={"bright","dim","mid","bus","GND"}
    assert drop["scope"]["nets"]==["bright","dim"]
    assert drop["values"][0]==pytest.approx(.005)
    assert drop["reference"]["value"]==pytest.approx(9.*plan.drop_share)
    assert harms[1]["_tcr"]["nets"]==["bright","dim"]
