# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

import critical_fixtures as F
from haslam.route import host_close, critical_write


def test_existing_escape_first_then_fanout():
    from types import SimpleNamespace as NS
    board = NS(footprints=[NS(pads=[NS(net=n) for n in ("A","A","Z","Z","B","B","B")])],
               tracks=[NS(net="Z"),NS(net="B")])
    assert host_close.priority(board, {"B","A","Z"}) == ["Z","A","B"]


def test_only_constrained_locked_signal_exits_get_a_reservation():
    from types import SimpleNamespace as NS
    board = NS(footprints=[NS(pads=[NS(net=n) for n in "AABBCCDDDEEFF0G"]
                             + [NS(net="G",pintype="power_in")])],
               zones=[NS(net="C")], vias=[NS(net=n, locked=n!="B") for n in "ABCDEF0G"])
    escape = dict(first=dict(ports=[dict(net=n, status="via") for n in "ABCD0G"]
                             + [dict(net="E", status="planar")]),
                  second=dict(unknown=["missing layers"], ports=[dict(net="F", status="via")]))
    assert host_close.constrained_branches(board, escape) == ["A", "D"]
    assert not host_close.constrained_branches(board, {})


def test_stage_reservation_needs_independent_connectivity(tmp_path,monkeypatch):
    from types import SimpleNamespace as NS
    source=tmp_path/"source.kicad_pcb"
    source.write_text("untouched")
    board=NS(footprints=[NS(pads=[NS(net="A"),NS(net="A")])], zones=[], tracks=[],
             vias=[NS(net="A",locked=True,uuid="existing")])
    monkeypatch.setattr(host_close,"load",lambda _: board)
    monkeypatch.setattr(host_close.pcbnew_io,"zone_fills",lambda _:dict(zones=[]))
    def join(*args,**kw):
        assert kw["fixed"]=={"existing"} and not kw["rip"] and not kw["pad_retry"]
        args[4].write_text("trial")
        return dict(joined=1,nets={},ripped=[],pruned=[])
    monkeypatch.setattr(host_close.lastmile,"close",join)
    monkeypatch.setattr(host_close.drc,"run",lambda path,*a,**k:
                        report("A") if path.read_text()=="untouched" else report(*after))
    for after,accepted in [([],True), (["A"],False), (["B"],False)]:
        path,result=host_close.reserve_branches(source,tmp_path,dict(x=dict(ports=[dict(net="A",status="via")])),
                                               {},None,{},float("inf"),print)
        assert result["accepted"]==accepted and bool(path)==accepted
        assert source.read_text()=="untouched"


def test_reservation_retry_prioritizes_opens_without_trading_away_joins(tmp_path,monkeypatch):
    from types import SimpleNamespace as NS
    monkeypatch.setattr(host_close,"load",lambda _: NS())
    monkeypatch.setattr(host_close,"constrained_branches",lambda *_:["A","B"])
    monkeypatch.setattr(host_close.pcbnew_io,"zone_fills",lambda _:dict(zones=[]))
    def attempt(path,folder,board,nets,*args):
        assert path == source
        if folder == tmp_path:
            return "original",dict(nets=nets),report("B")
        assert nets == ["B","A"]
        return "retry",dict(nets=nets),checked
    monkeypatch.setattr(host_close,"_reserve_order",attempt)
    source = tmp_path/"source.kicad_pcb"
    for checked,want in [(report(),"retry"),(report("A"),"original"),
                         (report(fault="new"),"original")]:
        path,result=host_close.reserve_branches(source,tmp_path,{},None,None,{},float("inf"),print)
        assert path == want
        assert ("first_order" in result) == (want == "retry")


def report(*nets, fault=""):
    return dict(unconnected_items=[dict(items=[dict(description=f"Pad 1 [{net}] of R1 on F.Cu")])
                                  for net in nets],
                violations=[dict(type="clearance", severity="error", description=fault)] if fault else [])


def test_strict_per_net_and_per_finding_improvement():
    start = report("A", "A", "B", fault="A too close to B")
    assert host_close.improves(start, report("A", "B", fault="A too close to B"))
    assert not host_close.improves(start, report("A", "C"))
    assert not host_close.improves(start, report("B", "B"))
    assert not host_close.improves(start, report("A", fault="C too close to B"))
    assert not host_close.improves(start, start)
    with pytest.raises(ValueError):
        host_close.open_counts(dict(start, unconnected_count=4))
    with pytest.raises(ValueError, match="incomplete"):
        host_close.open_counts(report(*(["A"]*host_close.drc.DRC_UNCONNECTED_CAP)))


def test_a_shift_is_a_loss_even_when_area_is_unchanged():
    def fills(x, suffix=""):
        ring = [(x, 0), (x+2, 0), (x+2, 2), (x, 2)]
        return [dict(name="haslam-pst:x:vin"+suffix, uuid="u", net="P", layers={"F.Cu": [[ring]]})]
    assert not host_close.lost_core(fills(0), fills(.000001))
    assert host_close.lost_core(fills(0), fills(.1))
    assert not host_close.lost_core(fills(0, ":spread"), fills(.1, ":spread"))
    with pytest.raises(ValueError):
        host_close.lost_core(fills(0), [])


def test_preserve_placement_locks_and_closed_copper(tmp_path):
    p = F.write_board(tmp_path)
    candidate = tmp_path/"candidate.kicad_pcb"
    for net, locked, allowed in [("VIN", True, False), ("VIN", False, True), ("GND", False, False)]:
        critical_write.append_items(p, candidate, tracks=[(net, "F.Cu", .2, (107, 104), (108, 104),
                                                            critical_write.new_uuid(), locked)])
        assert host_close.preserved(p, candidate, {"VIN"}) == allowed
    candidate.write_text(p.read_text().replace('(at 104 112)', '(at 105 112)'))
    assert not host_close.preserved(p, candidate, {"VIN"})
