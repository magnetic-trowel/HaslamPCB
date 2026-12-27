# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Analytic three-contact sheet with two shared current paths."""
import numpy as np
import pytest
import shapely as sh
from haslam import materials
from haslam.optimization import CoverageError
from haslam.physics import copper_sheet
from haslam.stage import host_ports as hp, interfaces


def test_dc_sheet_terminals_signed_transfer_and_power():
    pads=[(name,sh.box(x,0,x+1,2),["F.Cu"]) for name,x in zip("abc",(0,5,14))]
    # Copper between ideal pads is 4 and 8 mm long, 2 mm wide.
    def unit(net,inj,mode="ports"):
        return copper_sheet.evaluate(net,[],[],pads,{"F.Cu":[sh.box(0,0,15,2)]},inj,
            {"F.Cu":.035},1.6,{"F.Cu":0.},pitch=.4,electrical_only=True,loss_map=mode)
    columns={"supply":{"a":np.array([1.,-1.]),"b":np.array([-1.,0.]),"c":np.array([0.,1.])}}
    r=hp.extract(columns,2,unit)["supply"]
    rho=materials.RHO_CU_OHM_MM/.035
    np.testing.assert_allclose(r,rho*np.array([[2.,-2.],[-2.,6.]]),rtol=1e-7)
    # Opposing 1 A excitations leave the left branch idle.
    direct=unit("supply",{"b":-1.,"c":1.},True)
    assert np.ones(2) @ r @ np.ones(2)==pytest.approx(direct["power"])
    cached=unit("supply",{"a":1.,"b":-1.})
    assert "loss_map" not in cached
    cached["pad_V"].clear()
    assert len(unit("supply",{"a":1.,"b":-1.})["pad_V"])==3


def test_terminal_orientation_and_explicit_binding():
    terms={"x":{"feed":["a","b"],"return":["d","c"]}}
    nets=dict(a="V",b="V",c="G",d="G")
    by_net=hp.terminal_matrix(["x"],terms,nets)
    assert by_net["V"]["a"][0]==by_net["G"]["d"][0]==1.
    for invalid in (dict(nets,a="G"),dict(nets,d=""),dict.fromkeys(nets,"V")):
        with pytest.raises(CoverageError):
            hp.terminal_matrix(["x"],terms,invalid)
    with pytest.raises(ValueError,match="routed board"):
        interfaces.evaluate(dict(schema=interfaces.SCHEMA,source="x",ports=["x"],copper_dc={}))


def test_reject_nonreciprocal_or_unobserved_contact():
    basis={"rail":{"a":np.array([1.,0.]),"b":np.array([0.,1.]),"c":np.array([-1.,-1.])}}
    for bad in (dict(a=1.,b=1.),dict(a=1.,b=1.,c=0.)):
        def wrong(net,inj):
            return dict(power=1.,pad_V=bad if inj.get("a") else dict(a=0.,b=1.,c=0.))
        with pytest.raises(CoverageError):
            hp.extract(basis,2,wrong)


def test_failed_port_limit_cannot_hide_a_feasible_challenger():
    from haslam.stage.selection import projections
    assert projections({"converter.host_drop_V","drop.rail","loss.copper"})["supply"]==("converter.host_drop_V",)
    from haslam.stage.promotion import apply_limits
    pop=dict(front=["a"],bounds={k:{"loss.copper":(i,i)} for i,k in enumerate("abc")},
             eliminated_by={"b":["a"],"c":["a","b"]})
    apply_limits(pop,{"a":["0.14"]})
    assert pop["front"]==["b"] and pop["unconstrained_front"]==["a"]
    assert pop["eliminated_by"]=={"c":["b"]}
    with pytest.raises(ValueError,match="no finalist"):
        apply_limits(pop,dict.fromkeys("abc",["0.14"]))
