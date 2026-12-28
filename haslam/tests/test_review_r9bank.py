# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise both terminals of a bypass, with and without an alternate AC drive."""
from copy import deepcopy
import json

import pytest

from haslam.review import switching, trade
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track
from test_review_r8assist import command
from test_review_r9switching import stimulus


def bank(tmp_path):
    def part(ref,x,rev=False):
        text = "".join(f'(pad "{number}" smd rect (at 0 {y}) (size .8 .8) (layers "F.Cu") (net "{net}"))'
            for number,(net,y) in zip((2,1) if rev else (1,2),[("P",0),("G",3)]))
        return f'(footprint "part" (at {x} 0) (layer "F.Cu") (property "Reference" "{ref}") {text})'
    data = part("J1",0)+part("C1",3)+part("C2",8,True)+part("U1",11)
    data += pad("A",0,6,net="S")+pad("B",11,6,net="S")
    for n,y in (("P",0),("G",3),("S",6)):
        data += track(0,11,.45,y=y,net=n)
    board = pcb(tmp_path,data)
    loads = {"P":{"J1.1":.62,"U1.1":-.62},"G":{"J1.2":-.62,"U1.2":.62},
             "S":{"A.1":2.,"B.1":-2.}}
    spec = stimulus()
    spec["loops"] = {"bypass":{"drive":[["P","C1.1","U1.1"],["G","U1.2","C1.2"]]}}
    return board,loads,spec


def test_two_terminal_perturbation_and_alternate_drive(tmp_path,capsys):
    path,loads,spec = bank(tmp_path)
    snapshot = Snapshot(path)
    baseline = trade.measure(snapshot,loads,spec,.5)
    fine = baseline["checks"]["loops"]["bypass"]["refinement"]
    first, = fine["drive"]["possible_bypasses"]
    assert first["assumed"]=="C1" and first["also"]=="C2"
    assert first["drive"]==[["P","C2.2","U1.1"],["G","U1.2","C2.1"]]
    assert "parallel_bypass" in switching.brief(baseline)["S"]
    for f in (.1,.43,.8,1.):
        exact = 0.
        for net,a,b in (("P","1","2"),("G","2","1")):
            # Either current orientation has the same dissipation.
            amps = {"C1."+a:1.-f,"C2."+b:f,"U1."+a:-1.}
            exact += snapshot.solve(net,{k:v for k,v in amps.items() if v},pitch=.25)["loss_W"]
        expected = fine["drive_resistance_ohm"]+f*(first["slope_ohm"]+f*first["quadratic_ohm"])
        assert expected == pytest.approx(exact,rel=1.e-9)
    alt = deepcopy(spec)
    alt["loops"]["bypass"]["drive"] = first["drive"]
    expected = trade.record(trade.measure(snapshot,loads,alt,.5))["samples"]
    spec["loops"]["alt/~"] = alt["loops"]["bypass"]
    node = spec["switching"]["nodes"]["S"]
    node["alternate_drives"] = ["alt/~"]
    req = dict(boards=dict(parent=str(path),same=str(path)),baseline="parent",loads=loads,checks=spec,pitch_mm=.5)
    (tmp_path/"cases").write_text(json.dumps(req))
    report = command(capsys,["--portfolio",str(tmp_path/"cases"),"--refine"])
    result = report["records"]["parent"]
    samples = result["samples"]
    other = "alternate_layout_W/S/alt~1~0"
    assert len(samples[other])==3
    assert samples[other][:2]==pytest.approx(expected["layout_W"])
    assert samples["layout_W"][:2]==pytest.approx(trade.record(baseline)["samples"]["layout_W"])
    assert samples[other][-1]<samples["layout_W"][-1]
    assert trade.interval(result,other)[0] <= min(samples[other])
    assert trade.decision(report)["switching"]["paired"][other]["savings_uW"]==[0.,0.,0.]
    for bad in ("alt/~",["bypass"],["missing"],["alt/~","alt/~"],[{}]):
        node["alternate_drives"] = bad
        with pytest.raises(ValueError,match="alternate_drives"):
            switching.validate(spec["switching"],{"S"},spec["loops"])


def test_no_pulse_cost_for_a_broken_substitution(tmp_path):
    path,loads,spec = bank(tmp_path)
    spec["loops"]["open"] = dict(drive=[["P","C2.1","U1.1"],["G","U1.2","C2.2"]])
    spec["switching"]["nodes"]["S"]["alternate_drives"] = ["open"]
    r = trade.measure(Snapshot(path),loads,spec,.5)
    assert "error" in r["checks"]["switching"]["S"]
    assert "layout_W" not in trade.record(r)["samples"]
