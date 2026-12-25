# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.link_repair on the synthetic board: what a link rips, what a repair is judged by, and one repair end to end."""
import pytest

import critical_fixtures as F
from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.route import critical_write as W
from haslam.route import link_repair as LR

XT = "Net-(U2-XTAL1)"
WALL = [(127.85, 117.5), (127.85, 121.5)]      # between C3's rail pad and U2's supply pin
DETOUR = [(128.52, 119.0), (128.52, 116.0), (120.0, 116.0), (120.0, 118.0), (126.475, 118.0), (126.475, 120.095)]


GND = [((129.48, 119.0), (130.4, 119.0)), ((121.525, 123.905), (120.0, 123.905))]      # C3's and U2's ground pads, to vias


def _board(d, locked=False):
    """The fixture with C3 joined to U2.8 the long way round, both grounds in the plane, and another net's track across the
    short way."""
    p = F.write_board(d)
    w = W.new_uuid()
    W.append_items(p, p, tracks=[("+3V3", "F.Cu", 0.25, a, b, W.new_uuid(), False) for a, b in zip(DETOUR, DETOUR[1:])]
                   + [("GND", "F.Cu", 0.25, a, b, W.new_uuid(), False) for a, b in GND]
                   + [(XT, "F.Cu", 0.25, *WALL, w, locked)],
                   vias=[("GND", *b, 0.6, 0.3, W.new_uuid(), False) for _, b in GND])
    return p, w


def _session(p):
    from haslam.route.critical import Session
    from haslam.route.lastmile import _SoftRouter
    s = Session(p, info=F.synth_info(load(p)), opts=dict(rails="none"), log=lambda m: None)
    s.router.__class__ = _SoftRouter
    s.router.soft, s.router.soft_grow = [], 0.0
    s.ctx.rail_I = {}
    return s


def _link(s):
    from haslam.route.critical_recheck import board_physics
    phys = board_physics(s.board, brief=s.brief, terms=s.terms, fills=None, rails=False)
    got = [ln for ln in LR.links(s.board, s.brief, s.terms, phys, [], ("decap",)) if
           s.ctx.fp[ln.parts[1]].ref == "C3"]
    assert got and got[0].gap > 0
    return got[0], phys


def test_a_link_takes_out_only_the_copper_in_its_way(tmp_path):
    p, wall = _board(tmp_path)
    s = _session(p)
    before = {it.uuid for it in s.space.existing}
    new, ripped, m = LR.lay(s, _link(s)[0], 0.0)
    assert [it.uuid for it in ripped] == [wall]
    assert {it.uuid for it in s.space.existing} == before and not s.space.routed      # the space as it was
    assert sum(it.geom.length for it in new if it.kind == "track" and it.net == "+3V3") < 4.0


def test_locked_and_already_repaired_copper_stays(tmp_path):
    p, _ = _board(tmp_path, locked=True)
    s = _session(p)
    got = LR.lay(s, _link(s)[0], 0.0)
    assert got is None or not got[1]
    (tmp_path / "b").mkdir()
    p, wall = _board(tmp_path / "b")
    s = _session(p)
    got = LR.lay(s, _link(s)[0], 0.0, fixed={wall})
    assert got is None or not got[1]


def _state(u, unconnected=0, errors=None, opened=()):
    e = errors or {}
    ph = {k: dict(kind="decap", value=v, u=v, open_hops=int(k in opened)) for k, v in u.items()}
    return LR.State(None, {}, dict(unconnected=unconnected, errors=sum(e.values()), by_type=e), ph)


def test_a_repair_is_judged_on_opens_errors_by_type_and_the_modules_closed_on_both_boards():
    a = _state(dict(x=2.0, y=1.0), errors=dict(clearance=1))
    assert LR.better(a, _state(dict(x=1.0, y=1.0), errors=dict(clearance=1)))[0]
    assert not LR.better(a, _state(dict(x=1.0, y=1.0), unconnected=1))[0]
    assert not LR.better(a, _state(dict(x=1.0, y=1.0), errors=dict(silk_overlap=1)))[0]      # one error for another
    assert not LR.better(a, _state(dict(x=1.0, y=1.0), opened=("y",)))[0]          # missing copper is no gain
    assert not LR.better(a, _state(dict(x=2.0, y=1.0)))[0]
    # a module open before and closed now is not counted against the repair
    b = _state(dict(x=2.0, y=1.0), opened=("y",))
    assert LR.better(b, _state(dict(x=1.5, y=4.0)))[0]


@pytest.mark.kicad
@pytest.mark.skipif(not pcbnew_io.available(), reason="no Python with pcbnew")
def test_a_repair_shortens_the_loop_and_never_costs_a_connection(tmp_path):
    p, _ = _board(tmp_path / "in")
    out = tmp_path / "out.kicad_pcb"
    rep = LR.run(p, p, out, log=lambda m: None)
    assert rep["kept"] >= 1 and rep["final"]["physics"] < rep["start"]["physics"]
    assert rep["final"]["unconnected"] <= rep["start"]["unconnected"]
    assert all(n <= rep["start"]["errors_by_type"].get(t, 0) for t, n in rep["final"]["errors_by_type"].items())


def test_the_pass_has_a_budget_need_that_grows_with_the_board(tmp_path):
    from haslam.route import link_repair as LR
    a, b = tmp_path / "a.kicad_pcb", tmp_path / "b.kicad_pcb"
    a.write_text("(pad 1)" * 50)
    b.write_text("(pad 1)" * 500)
    assert 0 < LR.need(a) < LR.need(b)
