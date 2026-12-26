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
