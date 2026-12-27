# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import math

import pytest
from scipy.integrate import quad

from haslam.review.dc import Snapshot
from haslam.review.loops import analyze
from test_review_dc import pad, pcb, track


def branch(net, y, connect=True):
    return (pad(net+"a", 0, y, net=net)+pad(net+"b", 11, y, net=net)
            + (track(0, 11, y=y, net=net) if connect else ""))


def rect(a, b):
    return [[a, a+"a.1", a+"b.1"], [b, b+"b.1", b+"a.1"]]


def test_two_rectangular_loops(tmp_path):
    board = Snapshot(pcb(tmp_path, branch("P", 0)+branch("G", 3)+branch("S", 8)+branch("T", 11)))
    a, b = rect("P", "G"), rect("S", "T")
    rev = [[n, j, i] for n, i, j in reversed(b)]
    rows = analyze(board, dict(forward=dict(drive=a, receiver=b, di_dt_A_per_s=2e6),
                               reciprocal=dict(drive=b, receiver=a),
                               reverse=dict(drive=a, receiver=rev)), refine=True)
    json.dumps(rows, allow_nan=False)
    r = rows["forward"]
    assert r["drive_area_mm2"] == pytest.approx(33, rel=1e-6)
    assert r["drive_resistance_ohm"] == pytest.approx(2*1.72e-5*10/(.5*.035))
    assert r["shared_ohm"] == 0
    # Independent filament reference. Reduce the Neumann double integral
    # to a triangular convolution over the difference of the two abscissas.
    def pair(length, offset, gap):
        return .1*quad(lambda x: (length-abs(x))/math.hypot(offset+x, gap),
                       -length, length, points=[0])[0]
    expected = (2*pair(11, 0, 8)-pair(11, 0, 5)-pair(11, 0, 11)
                + 2*(pair(3, 8, 0)-pair(3, 8, 11)))
    assert r["mutual_nH"] == pytest.approx(expected, rel=.01)
    assert r["refinement"]["mutual_nH"] == pytest.approx(expected, rel=.01)
    assert r["magnetic_V"] == pytest.approx(r["mutual_nH"]*.002)
    assert rows["reciprocal"]["mutual_nH"] == pytest.approx(r["mutual_nH"])
    assert rows["reverse"]["mutual_nH"] == pytest.approx(-r["mutual_nH"])
    assert "magnetic_V" not in rows["reverse"]


def test_common_copper_and_failures(tmp_path):
    board = Snapshot(pcb(tmp_path, branch("P", 0)+branch("G", 3)+branch("S", 6)+branch("X", 8, False)))
    a = rect("P", "G")
    rows = analyze(board, {"shared": dict(drive=a, receiver=rect("S", "G"), current_A=-2),
                           "open": dict(drive=rect("P", "X")),
                           "missing": dict(drive=rect("P", "missing")),
                           "invalid": dict(drive=a, receiver=[], di_dt_A_per_s=True),
                           "bad": dict(drive=a, bandwidth=5),
                           "empty": dict(drive=[])})
    assert rows.pop("shared")["shared_V"] == pytest.approx(-2*1.72e-5*10/(.5*.035))
    assert all("error" in row for row in rows.values())


def test_loop_direction_requires_physical_closure(tmp_path):
    from haslam.review.actions import compact, next_step
    from haslam.review.guarded import propose
    from haslam.review.trade import measure, record, rank, decision
    def plug(ref,x):
        return f'''(footprint "X" (layer "F.Cu")(at {x} 0)(property "Reference" "{ref}")
           (pad "1" smd rect (at 0 0)(size 1 1)(layers "F.Cu")(net "V"))
           (pad "G.2" smd rect (at 0 4)(size 1 1)(layers "F.Cu")(net "G")))'''
    board=Snapshot(pcb(tmp_path,plug("J1",0)+plug("U.1",11)+track(0,11)+track(0,11,y=4,net="G")))
    feed=["V","J1.1","U.1.1"]
    back=["G","U.1.G.2","J1.G.2"]
    bad=dict(drive=[feed,["G",back[2],back[1]]])
    loads={"V":{"J1.1":1,"U.1.1":-1}}
    ok=analyze(board,dict(correct=dict(drive=[feed,back])),pitch=.5,refine=True)["correct"]
    assert ok["drive_area_mm2"]==pytest.approx(44.) and "unverified_links" not in ok
    checks={"loops":{"input":bad}}
    report=measure(board,loads,checks,.5)
    assert "leg direction" in compact(report)["findings"][0]["error"]
    assert "leg direction" in next_step(report)["blocked_measurements"][0]["error"]
    result=decision(rank({"input":record(report)},"input"))
    assert result["recommended"] is None and "leg direction" in result["blocked"]["reasons"][0]
    guarded=propose(board,loads,loops=checks["loops"],trials=[])
    assert "leg direction" in guarded["projections"]["input"]["error"] and not guarded["trials"]
    receiver=analyze(board,dict(r=dict(drive=[feed,back],receiver=bad["drive"])),pitch=.5)
    assert "receiver" in receiver["r"]["error"]
    # Dedicated external jumpers are possible. Require exact pin order, and
    # illustrate why a vanishing residual alone could not validate this input.
    crossed=[["U.1.1","J1.G.2"],["U.1.G.2","J1.1"]]
    rows=analyze(board,{str(i):dict(bad,external_links=links) for i,links in enumerate((
        crossed, crossed[:1], crossed+crossed, [p[::-1] for p in crossed], True))},pitch=.5)
    assert rows["0"]["drive_area_mm2"]<1.e-7 and rows["0"]["external_links"]==crossed
    assert all("error" in rows[str(i)] for i in range(1,5))


def test_unverified_external_links_cannot_drive_a_ranking(tmp_path):
    from haslam.review.actions import compact, next_step
    from haslam.review.frontier import compare
    from haslam.review.trade import measure, record, rank, decision
    board=Snapshot(pcb(tmp_path,branch("P",0)+branch("G",4)))
    checks=dict(loops={"x":dict(drive=rect("P","G"))})
    report=measure(board,{"P":{"Pa.1":1,"Pb.1":-1}},checks,.5)
    links=[["Pb.1","Gb.1"],["Ga.1","Pa.1"]]
    assert compact(report)["findings"][0]["unverified_links"]["drive"]==links
    assert next_step(report)["witness"]["unverified_links"]["drive"]==links
    r=record(report)
    assert "drive_area_mm2/x" not in r["samples"] and "external_links/x" in r["missing"]
    assert decision(rank({"input":r},"input"))["unverified_links"]["x"]["drive"]==links
    front=compare({"a":report,"b":report},[["loops","x","drive_area_mm2"]])
    assert set(front["unresolved"])=={"a","b"}
