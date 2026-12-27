# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The exposed terminal graph of up3, independent of KiCad files and internet."""
from copy import deepcopy
import math
from types import SimpleNamespace as NS

import pytest

from haslam.stage import dispatch
from haslam.stage.switched_flow import states


POINT = dict(vin=3., vout=5., load_a=.534, frequency_hz=1.2e6, inductance_h=22e-6)


def up3():
    v, out, sw, g, fb = "BAT+", "VBUS", "SWITCH", "GND", "FB"
    parts = []

    def part(ref, value, pins, names=()):
        pads = [NS(number=str(i+1), net=n, pinfunction=names[i] if names else "",
                   pintype="passive", kind="smd") for i,n in enumerate(pins)]
        parts.append(NS(ref=ref, value=value, uuid="id-"+ref, lib_id="", pads=pads))

    part("C2", "22uF", (out,g))
    part("R1", "110K", (out,fb))
    part("C1", "22uF", (v,g))
    part("R2", "15K", (fb,g))
    part("J1", "INPUT", (v,g))
    part("D1", "1N5817", (out,sw), ("K","A"))
    part("J2", "OUTPUT 5V", (out,g))
    part("L1", "22uH", (v,sw))
    part("U1", "MT3608", (sw,g,fb,v,v,""), ("SW","GND","FB","EN","IN","NC"))
    return NS(footprints=parts)


def test_pairwise_kcl_and_closed_form_ccm_moments():
    board = up3()
    cell, = dispatch.recognize(board)
    rows = states(board, cell, **POINT)
    assert len(rows)==4 and sum(w for w,_ in rows)==pytest.approx(1.)
    assert all(w>0 for w,_ in rows)
    by_net = {}
    for f in board.footprints:
        for p in f.pads:
            by_net.setdefault(p.net, []).append(f.ref+"."+p.number)
    for _, flow in rows:
        assert len(flow)==14
        for keys in by_net.values():
            assert math.fsum(flow.get(k,0) for k in keys)==pytest.approx(0.)
        assert flow["J1.2"]<0<flow["J2.2"]
        assert flow["U1.2"]*flow["D1.1"]==0

    dc = .534*5/3
    variance = (3*.4/22e-6/1.2e6)**2/12
    expected = {
        "J1.1": (dc, dc**2),
        "J2.1": (-.534, .534**2),
        "L1.1": (-dc, dc**2+variance),
        "U1.2": (.4*dc, .4*(dc**2+variance)),
        "D1.1": (.534, .6*(dc**2+variance)),
        "C1.2": (0., variance),
        "C2.2": (0., .534**2*.4/.6+.6*variance),
    }
    for token, (mean, second) in expected.items():
        assert math.fsum(w*f[token] for w,f in rows)==pytest.approx(mean)
        assert math.fsum(w*f[token]**2 for w,f in rows)==pytest.approx(second)


def test_renumbered_and_reordered():
    original = up3()
    renamed = deepcopy(original)
    names = {}
    for fp in renamed.footprints:
        old = fp.ref
        fp.ref += "37"
        for p in fp.pads:
            n = p.number
            p.number = str(int(n)+20)
            names[old+"."+n] = fp.ref+"."+p.number
            p.net = {"BAT+":"VIN", "VBUS":"VOUT", "SWITCH":"LX"}.get(p.net,p.net)
        fp.pads.reverse()
    renamed.footprints.reverse()
    def run(board):
        cell, = dispatch.recognize(board)
        return states(board,cell,**POINT)
    assert run(renamed)==[(w,{names[p]:i for p,i in f.items()}) for w,f in run(original)]


@ pytest.mark.parametrize("fault",["missing_cap", "extra_cap", "duplicate_connector", "shared_ground",
                                  "duplicate_return", "wrong_polarity", "synchronous", "wrong_cell"])
def test_ambiguous_circuits_rejected(fault):
    board = up3()
    cell, = dispatch.recognize(board)
    refs = {p.ref:p for p in board.footprints}
    if fault=="missing_cap":
        del cell["roles"]["input_caps"]
    elif fault in ("extra_cap","duplicate_connector"):
        extra = deepcopy(refs["C1" if fault=="extra_cap" else "J2"])
        extra.ref += "1"
        board.footprints.append(extra)
    elif fault=="shared_ground":
        refs["J2"].pads[1].net = "isolated"
    elif fault=="duplicate_return":
        refs["U1"].pads[-1].net = "GND"
    elif fault=="wrong_polarity":
        refs["D1"].pads[0].pinfunction = "A"
    elif fault=="synchronous":
        cell["roles"]["switches"] = ["U1"]
    elif fault=="wrong_cell":
        cell["topology"] = "buck"
    with pytest.raises(ValueError):
        states(board,cell,**POINT)


@ pytest.mark.parametrize("point",[dict(load_a=.001),dict(vin=5.),dict(frequency_hz=math.nan),
                                  dict(inductance_h=0.),dict(load_a=True),dict(vout=math.inf)])
def test_invalid_operating_points(point):
    board = up3()
    cell, = dispatch.recognize(board)
    with pytest.raises(ValueError):
        states(board,cell,**(POINT | point))
