# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-barrel current from a reduced loop, including transport/eddy phase."""
import json
import math

import numpy as np
import pytest

from haslam.review import eddy, switching
from haslam.review.__main__ import inspect
from haslam.review.loops import _loop
from test_review_r9branch import scene
from test_review_r9switching import stimulus


def test_anticorrelated_barrel_is_dark_and_loss_terms_do_not_change():
    energy = np.array([.11, .02, .01])
    modes = np.array([[1., .6j], [1., .1j], [1., -.2j]])
    coeff = [[1., -1., 0.], [.5, .2, .5], [0., .3, -.4]]
    barrels = [(0, i, 0., "F.Cu", c) for i,c in enumerate(coeff)]
    contacts = eddy._currents(barrels,energy,modes)
    assert contacts[0][-1] < 1.e-14
    for row, (a,b,c) in zip(contacts,coeff,strict=True):
        direct = math.sqrt(sum(e*abs(a+b*x+c*y)**2
                               for e,(x,y) in zip(energy,modes,strict=True)))
        assert row[-1] == pytest.approx(direct, abs=1.e-14)


def test_carrier_and_nonuniform_edges_against_direct_harmonics():
    model = dict(order=1,eigen_ns=[18.4],coupling=[.002],legs=[[[1.]]],dc_nH=2.,
                 barrels=[(0, .1, .2, "F.Cu", [.4, 9.]),(0,.4,.2,"F.Cu",[.6, -9.])])
    f = 1.e6
    _,_,energy,factors = switching.spectrum(f,.37,2.e-9,17.e-9,.035)
    reference = eddy.redistribution(model,f,energy,factors)
    result = []
    assert eddy.redistribution(model,f,energy,factors,currents=result) == reference
    w = 2j*np.pi*f*1.e-9*np.arange(1,len(energy)+1)
    modes = -.002*w/(factors+18.4*w)
    for row, signal in zip(result,(.4+9*modes,.6-9*modes),strict=True):
        assert row[-1] == pytest.approx(np.sqrt(np.sum(energy*abs(signal)**2)),rel=2.e-12)


def test_through_path_by_charge_conservation(tmp_path):
    s,_,_ = scene(tmp_path)
    drive = [["V","A.1","B.1"],["Z","D.1","C.1"]]
    legs,_,_ = _loop(s,drive,.3,ac=True)
    corner = stimulus()["switching"]["nodes"]["S"]["corners"][0]
    case = switching.pulse(legs["legs"],corner,s.thickness,legs["ac"])
    values = case["via_ac_rms_A"]
    assert len(values) == 2
    expected = case["rms_ac_A"]*math.sqrt(1.-case["unmodeled_variance_fraction"])
    for net,x,y,layer,amps in values:
        assert (net,y,layer) == ("V",0.,"F.Cu")
        assert x in (2.,9.)
        assert amps == pytest.approx(expected,rel=1e-6)
    info = inspect(s,{"V":{"A.1":1.,"B.1":-1.}},pitch=.6,refine=True)
    witnesses = switching._transitions(info,case,True)["via_sections"]
    assert witnesses["mesh"] == "second"
    assert {v["mean_A"] for v in witnesses["examples"]} == {-1.,1.}
    assert all(r["mean_A"] is None for r in switching._transitions({},case,False)["via_sections"]["examples"])
    json.dumps(witnesses,allow_nan=False)
