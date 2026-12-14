# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from haslam.board.model import Board, Footprint, Pad, Rules, Stackup, Track
from haslam.stage.copper_reserve import (
    audit,
    field_order,
    proposals,
    reserve,
    sheet_field,
)
from shapely import box


def coupon():
    pads = [
        Pad(str(i), "rail", "smd", "rect", (1, 1), x, 3, 0, x, 3, ["F.Cu"], uuid=str(i))
        for i, x in enumerate([1, 11], 1)
    ]
    room = box(0, 0, 12, 6)
    b = Board(
        "",
        0,
        footprints=[Footprint("X", "", "", "part", 0, 0, 0, "F", False, pads=pads)],
        stackup=Stackup(["F.Cu", "B.Cu"], [0.035, 0.035], [1.5], [4.2]),
        rules=Rules(clearance=0.2, track_min=0.15, edge_clearance=0.3),
        outline=[room],
        tracks=[Track("t", "rail", "F.Cu", 0.5, (1, 3), (11, 3))],
    )
    ground = box(3, 4, 7, 5)
    fills = {"G": {"F.Cu": [ground]}}
    r = reserve(
        b,
        fills,
        "rail",
        "F.Cu",
        room=room,
        protected=box(7, 0, 8, 2),
        minimum=0.15,
        guard_mm=0.025,
    )
    solve = sheet_field(b, fills, r, [{"X.1": 3, "X.2": -3}], cell_mm=0.075)
    return b, r, solve


def test_physical_cover():
    b, r, solve = coupon()
    options = list(proposals(b, r, solve, pitches=[0.4, 0.12], step=0.15))
    k, g = options[0]
    assert k >= 1 and options[-1][0] == 1 and g.area > 4
    assert g.distance(box(3, 4, 7, 5)) >= 0.225
    assert g.disjoint(box(7, 0, 8, 2))
    assert r.zones(g)
    assert solve(g, 0.12)[0][0] < solve(None, 0.12)[0][0]
    with pytest.raises(ValueError):
        r.zones(box(1, 1, 2, 1.5))
    with pytest.raises(ValueError, match="refine"):
        next(proposals(b, r, solve, pitches=[0.4, 0.4], step=0.2))


def test_residual_uses_all_states_once():
    polys = [box(0, 0, 2, 1), box(1, 0, 3, 1), box(4, 0, 5, 1)]
    args = (
        polys,
        box(2, 0, 3, 1),
        [(1.5, 0.5), (2.5, 0.5), (4.5, 0.5)],
        [[3, 0], [100, 0], [0, 1]],
    )
    assert field_order(*args, [0.1, 0.1]) == [0, 2]
    assert field_order(*args, [0.1, 1]) == [0]
    assert field_order(*args, [0, 0]) == [0, 2]
    with pytest.raises(ValueError):
        field_order(*args, [float("nan"), 0])


def test_all_fill_drift():
    a, b = box(0, 0, 2, 1), box(1, 0, 4, 1)
    before = {"X": {"F": [a], "B": [b]}, "G": {"B": [a]}}
    after = {"X": {"F": [b]}, "Y": {"F": [a]}}
    assert audit(before, after, "X", "F")[:2] == (2, 8)


def test_stalled_second_state_and_unknown_pins():
    b, r, _ = coupon()

    def solve(g, h):
        return [1, 1], [int(10 / h), 100], [], []

    with pytest.raises(ValueError, match="refine"):
        next(proposals(b, r, solve, pitches=[0.4, 0.2], step=0.2))
    with pytest.raises(ValueError, match="drive"):
        sheet_field(
            b, {}, r, [{"X.1": 1, "X.2": -1, "Y.1": 2, "Y.2": -2}], cell_mm=0.2
        )(None, 0.2)


def test_fronts_exhaust_authorized_region():
    from haslam.stage.copper_reserve import fronts

    b, r, _ = coupon()
    rows = list(fronts(b, r))
    assert len(rows) > 1
    assert rows[-1][1].equals(r.clean(r.allowed))
    assert all(r.allowed.covers(g) and r.zones(g) for _, g in rows)
    b.tracks[0].locked = True
    with pytest.raises(ValueError):
        list(fronts(b, r))


def test_separate_complement_attaches_without_changing_anchor():
    from haslam.stage.copper_reserve import complements, parts

    b, r, _ = coupon()
    anchor = box(1, 2.7, 3, 3.3)
    trials = list(complements(b, r, anchor, gap_mm=0.025, step=0.2))
    assert any(side == "right" for side, _, _ in trials)
    for _, _, g in trials:
        assert r.zones(g)
        assert any(anchor.equals(p) for p in parts(g))
        assert all(
            anchor.equals(p) or anchor.distance(p) >= 0.025 - 1e-9 for p in parts(g)
        )


def test_priority_translation_requires_explicit_ownership():
    from types import SimpleNamespace

    from haslam.stage.copper_reserve import _priority_shift

    b, _r, _ = coupon()
    assert not _priority_shift(b, ())
    b.zones = [
        SimpleNamespace(uuid=k, priority=i, locked=False, footprint=None)
        for i, k in enumerate(["a", "b"])
    ]
    for owned in [(), ("a",), ("b",)]:
        with pytest.raises(ValueError, match="translation"):
            _priority_shift(b, owned)
    assert _priority_shift(b, ("a", "b"))
    b.zones[1].locked = True
    with pytest.raises(ValueError):
        _priority_shift(b, ("a", "b"))


def test_tracks_follow_clearance_and_leave_source():
    from haslam.stage.copper_reserve import reinforcements
    from shapely import LineString

    b, r, _ = coupon()
    before = repr(b.tracks)
    rows = reinforcements(b, r, step=0.2, margin=0.005)
    assert rows and repr(b.tracks) == before
    for net, layer, w, a, y, key, locked in rows:
        assert (
            (net, layer) == (r.net, r.layer) and w > 0.5 and key is None and not locked
        )
        assert r.allowed.covers(LineString([a, y]).buffer(w / 2))
    b.tracks[0].locked = True
    assert not reinforcements(b, r, step=0.2, margin=0.005)


def test_remove_proposed_chain_only():
    from haslam.stage.copper_reserve import trim_tips, without_dangling

    tracks = [
        ("n", "F.Cu", 0.2, (i, 0), (i + 1, 0), str(i), False) for i in [0, 1, 2, 4]
    ]
    report = {"violations": [{"type": "track_dangling", "items": [{"uuid": "1"}]}]}
    assert trim_tips(tracks, report) == tracks[:1] + tracks[2:]
    with pytest.raises(ValueError):
        trim_tips(tracks * 2, report)
    assert without_dangling(tracks, report) == tracks[-1:]
    report["violations"][0]["items"][0]["uuid"] = "source"
    with pytest.raises(ValueError):
        without_dangling(tracks, report)
    with pytest.raises(ValueError):
        trim_tips(tracks, report)


def test_compact_rechecks_final_union():
    import shapely as sh
    from haslam.stage.copper_reserve import compact_tracks

    def row(x, y, w=1.0):
        return ("rail", "F.Cu", w, (x, 0.0), (y, 0.0), None, False)

    rows = [row(0, 2, 0.8), row(-1, 1), row(1, 3)]
    assert compact_tracks(rows) == rows[1:]
    chain = [row(i / 10, 1 + i / 10) for i in range(10)]
    result = compact_tracks(chain, inset=0.11)
    assert 1 < len(result) < len(chain)
    assert result == compact_tracks(chain, inset=0.11)

    def union(items):
        return sh.union_all(
            [sh.LineString(r[3:5]).buffer(r[2] / 2, quad_segs=64) for r in items]
        )

    assert union(result).buffer(0.11).covers(union(chain))
    assert compact_tracks(chain) == chain
    for invalid in [-1, float("inf"), float("nan")]:
        with pytest.raises(ValueError):
            compact_tracks(chain, inset=invalid)
    for bad in [
        ("other", *rows[0][1:]),
        (*rows[0][:-1], True),
        row(0, 0),
        row(0, 1, -1),
    ]:
        with pytest.raises(ValueError):
            compact_tracks([rows[0], bad])


def test_restore_only_incident_support():
    from haslam.stage.copper_reserve import restore_support

    rows = [("r", "F.Cu", 1.0, (i, 0), (i + 1, 0), str(i), False) for i in range(6)]
    report = {"violations": [{"type": "track_dangling", "items": [{"uuid": "2"}]}]}
    result = restore_support(rows, [rows[2], rows[5]], report)
    assert result == rows[1:4] + rows[5:]
    with pytest.raises(ValueError, match="no adjacent"):
        restore_support(rows, result, report)
    with pytest.raises(ValueError, match="attribute"):
        restore_support(rows, rows[:1], report)


def test_support_inside_unrelated_centerline():
    from haslam.stage.copper_reserve import restore_support

    tip = ("n", "F.Cu", 0.2, (0, 0), (1, 0), "a", False)
    cross = ("n", "F.Cu", 0.4, (0.9, -1), (0.9, 1), "b", False)
    other = ("m", *cross[1:5], "c", False)
    report = {"violations": [{"type": "track_dangling", "items": [{"uuid": "a"}]}]}
    assert restore_support([cross, other, tip], [tip], report) == [cross, tip]
