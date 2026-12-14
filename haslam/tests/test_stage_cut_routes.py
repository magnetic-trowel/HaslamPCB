# SPDX-License-Identifier: GPL-3.0-or-later
import json
from types import SimpleNamespace as Obj

import pytest
from shapely.geometry import LineString, box

from haslam.stage import cut_routes as cr


def fixture():
    vias = [Obj(net="N", x=i, y=0, uuid=u, drill=.3, size=.6, locked=False, type="through")
            for i, u in enumerate("ab")]
    board = Obj(vias=vias, rules=Obj(via_min=.5, via_drill_min=.2, annular_min=.125),
                tracks=[Obj(net="N", start=(0, 0), end=(1, 0), uuid="t", locked=False, mid=None)])
    rows = [dict(spans=[(v.uuid, "F.Cu", "B.Cu")], transfer_A=[1.2, 1.2],
                 weight=i, capacity_A=.8) for i, v in enumerate(vias)]
    return board, dict(net="N", reject=True, rise_K=10., groups=rows)


def test_serial_tie(monkeypatch):
    board, report = fixture()
    monkeypatch.setattr(cr, "bypasses", lambda *a, **k: [])
    options = list(cr.alternatives(board, {}, report, sizes=[(.7, .55), (.8, .55)], step=.1))
    assert [o["kind"] for o in options] == ["drill", "drill", "coordinated"]
    assert {v[5] for v in options[-1]["vias"]} == {"a", "b"}
    assert all(v[3] == .8 for v in options[-1]["vias"])
    board.vias[1].locked = True
    assert len(list(cr.alternatives(board, {}, report, sizes=[(.8, .55)], step=.1))) == 1
    report["reject"] = False
    assert not list(cr.alternatives(board, {}, report, sizes=[], step=.1))


def test_cover_even_when_split_fits():
    board, report = fixture()
    report["reject"] = False
    report["groups"][0]["transfer_A"] = [-1.2, .2]

    def solve(screen, opts, **kw):
        assert screen["transfer_A"][0] == [-1.2, .2]
        assert kw == dict(mode="all", limit=2, rise=10.)
        assert set(opts) == {"a"}
        assert len(opts["a"][1]) == 1
        yield dict(drills={"a": .55}, cost=.5)

    o, = cr.covers(board, report, editable={"a"}, sizes=[(.8, .55), (.7, .55), (.9, .55)],
                   plans=solve, limit=2)
    assert o["vias"] == [("N", 0, 0, .8, .55, "a", False)]
    assert not o["verified"]


def test_both_ends():
    b, _ = fixture()
    edits = {"a": {}, "b": {}}
    cr._drag(b, {"a": (0, 1), "b": (1, 1)}, edits)
    assert edits["t"] == {"start": (0, 1), "end": (1, 1)}
    for t in [dict(locked=True), dict(mid=(0, 1)), dict(uuid=None)]:
        b, _ = fixture()
        vars(b.tracks[0]).update(t)
        with pytest.raises(ValueError):
            cr._drag(b, {"a": (0, 1)}, {"a": {}})
    with pytest.raises(ValueError):
        cr._drag(fixture()[0], {"a": (1, 0)}, {"a": {}})


def test_connection():
    src, dst = [(1, 2)], [(5, 2)]
    region = box(0, 0, 6, 4)
    assert cr._path(region, src, dst, .1) == src+dst
    free = region - box(2, 0, 3, 3)
    path = cr._path(free, src, dst, .1)
    assert len(path) > 2 and free.covers(LineString(path))
    assert not cr._path(region-box(2, -1, 3, 5), src, dst, .1)


def test_membership():
    a, b, c = [("via", k, "B.Cu") for k in "abc"]
    old = dict(corners=({"p": 1, "q": -1},), net="N", rise_K=10., reject=True, islands=[[a], [b]])
    new = json.loads(json.dumps(dict(old, islands=[[b, c], [a]])))
    assert not cr.island_delta(old, new)["changed"]
    assert cr.island_delta(old, dict(new, islands=[[a, b]]))["changed"]
    with pytest.raises(ValueError):
        cr.island_delta(old, dict(new, rise_K=20))


def test_sampling(monkeypatch):
    from haslam.stage import escape
    b, r = fixture()
    b.outline = [box(-2, -2, 3, 2)]
    b.stackup = Obj(copper=["F.Cu", "B.Cu"])
    b.rules.hole_to_hole = .25
    b.tracks = []
    monkeypatch.setattr(escape, "inside", lambda b, g: g)
    monkeypatch.setattr(escape, "obstacles", lambda *args: {l: [] for l in b.stackup.copper})
    monkeypatch.setattr(escape, "layer_floors", lambda *args: ({("N", l): .2 for l in b.stackup.copper}, {}))
    monkeypatch.setattr(escape, "lane_width", lambda *args: .15)
    opts = dict(editable={"a", "b"}, pitch=.63, samples=8)
    o, = cr.twins(b, {}, r, **opts)
    assert len(o["added"]) == 2 and len(o["tracks"]) == 4
    assert not list(cr.twins(b, {}, r, **dict(opts, pitch=.56)))
    with pytest.raises(ValueError):
        list(cr.twins(b, {}, r, **dict(opts, pitch=float("nan"))))


def test_retry_sites():
    choices = [(0, 0, (1, 0)), (1, 0, (0, 1)), (2, 0, (-1, 0))]
    assert cr._diverse(choices, 0) == (1, 0)
    assert cr._diverse(choices, 1) == (-1, 0)
    assert cr._diverse(choices, 2) == (0, 1)
    assert cr._diverse(choices, 3) is None
