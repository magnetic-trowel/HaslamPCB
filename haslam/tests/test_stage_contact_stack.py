# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.contact_sheet import ContactSheet
from haslam.stage.contact_stack import Barrel, ContactStack
from shapely.geometry import box

from haslam import materials


def via(key="v", y=1, span=1.5, start="A", end="B"):
    return Barrel(key, (2, y), 0.3, 0.02, span, start, end)


def stack(vias, extra=None):
    return ContactStack(
        {"A": (box(0, 0, 4, 2), 0.035), "B": (box(0, 0, 4, 2), 0.035), **(extra or {})},
        {"source": ("A", box(0, 0.5, 1, 1.5)), "load": ("B", box(3, 0.5, 4, 1.5))},
        vias,
        pitch_mm=0.125,
    )


def test_series_barrel_and_tags():
    amps = np.array([[3, -3], [-1, 1], [0, 0]])
    events = []
    a = stack([via()]).solve(amps, 5e-5, tagged=lambda *x: events.append(x))
    b = stack([via(span=3)]).solve(amps, 5e-5)
    r = materials.RHO_CU_OHM_MM * 1.5 / (np.pi * 0.32 * 0.02)
    np.testing.assert_allclose(a.barrel_A[:, 0], amps[:, 0])
    np.testing.assert_allclose(a.barrel_W[:, 0], r * amps[:, 0] ** 2)
    np.testing.assert_allclose(b.total_W - a.total_W, a.barrel_W[:, 0])
    assert {(kind, l, k) for kind, l, k, _, _ in events} == {
        ("foil", "A", None),
        ("foil", "B", None),
        ("interface", "A", "source"),
        ("interface", "B", "load"),
        ("barrel", "A", ("v", "A", "B")),
        ("barrel", "B", ("v", "A", "B")),
    }
    np.testing.assert_allclose(sum(w.sum(0) for *_, w in events), a.board_W)
    assert all(w.shape == (len(xy), 3) for *_, xy, w in events)


def test_parallel_reversed():
    m = stack([via("a", 0.5), via("b", 1.5, start="B", end="A")])
    z = m.solve([[3, -3]], 5e-5, lead_ohm=0.001)
    np.testing.assert_allclose(z.barrel_A, [[1.5, -1.5]], atol=1e-6)
    np.testing.assert_allclose(z.total_W - z.board_W, 0.018)


def test_intermediate_sheet():
    m = stack(
        [via(end="C"), Barrel("v2", (2.75, 1), 0.3, 0.02, 0.8, "C", "B")],
        {"C": (box(1, 0, 3, 2), 0.018)},
    )
    z = m.solve([[2, -2]], 1e-5)
    np.testing.assert_allclose(z.barrel_A, [[2, 2]])


@pytest.mark.parametrize(
    "vias",
    [
        [],
        [via(span=0)],
        [via(y=0)],
        [via(end="E")],
        [via(), via("b")],
        [via(), via(y=0.5)],
    ],
)
def test_bad_vias(vias):
    with pytest.raises(ValueError):
        stack(vias)


def test_disconnected():
    with pytest.raises(ValueError, match="disconnected"):
        stack([via()], {"C": (box(0, 0, 1, 1), 0.035)})


def test_grid_aligned_launch():
    # Both edges of the trace land strictly inside one coarse pad edge.
    metal = box(0, 0, 1, 1).union(box(0.38, 1, 0.44, 2))
    pads = [box(0.1, 0.1, 0.9, 0.8), box(0.39, 1.8, 0.43, 1.99)]

    def power(h):
        return (
            ContactSheet(metal, pads, pitch_mm=h, thickness_mm=0.035)
            .solve([[1, -1]], 5e-5)
            .total_W[0]
        )

    assert power(0.25) == pytest.approx(power(0.0625), rel=0.05)


def test_shared_uuid_and_reversed_load():
    m = stack([via(end="C"), via(start="C", span=0.5)], {"C": (box(0, 0, 4, 2), 0.035)})
    z = m.solve([[1, -1], [-2, 2]], 5e-5)
    a, w = z.spans["v", "A", "C"]
    b, q = z.spans["v", "C", "B"]
    np.testing.assert_allclose(a, [1, -2])
    np.testing.assert_allclose(b, a)
    np.testing.assert_allclose(w, 3 * q)
    with pytest.raises(ValueError):
        stack([via(end="C"), via(start="C", y=1.1)], {"C": (box(0, 0, 4, 2), 0.035)})


def test_single_layer_tags_keep_state_order():
    m = ContactSheet(
        box(0, 0, 4, 1),
        [box(0, 0, 1, 1), box(3, 0, 4, 1)],
        pitch_mm=0.25,
        thickness_mm=0.035,
        layer="top",
        contact_ids=["a", "b"],
    )
    packets = {}
    weights = np.array([0.1, 0.9])
    z = m.solve(
        [[1, -1], [2, -2]],
        1e-5,
        lead_ohm=0.001,
        tagged=lambda kind, l, k, xy, w: packets.update(
            {(kind, l, k): w.sum(0) @ weights}
        ),
    )
    assert packets["interface", "top", "b"] == pytest.approx(
        weights @ z.interface_W[:, 1]
    )
    assert sum(packets.values()) == pytest.approx(weights @ z.board_W)


def test_refill_uses_physical_pad_ids_and_two_islands():
    from haslam.board.model import Board, Footprint, Pad, Stackup, Via
    from haslam.stage.stack_refill import from_refill

    pads = [
        Pad("1", "rail", "smd", "rect", (1, 1), x, 1, 0, x, 1, ["F.Cu"], uuid=uid)
        for uid, x in [("p", 1), ("q", 7)]
    ]
    b = Board(
        "",
        0,
        footprints=[Footprint("X", "", "", "part", 0, 0, 0, "F", False, pads=pads)],
        stackup=Stackup(["F.Cu", "B.Cu"], [0.035, 0.035], [1.5], [4.2]),
        vias=[
            Via(key, "rail", x, 1, 0.6, 0.3, ["F.Cu", "B.Cu"])
            for key, x in [("v1", 2), ("v2", 6)]
        ],
    )
    fills = {
        "rail": {
            "F.Cu": [box(0, 0, 3, 2), box(5, 0, 8, 2)],
            "B.Cu": [box(1.5, 0, 6.5, 2)],
        }
    }

    def build():
        return from_refill(
            b, fills, "rail", pitch_mm=0.2, plating_mm=0.02, inset_mm=0.01
        )

    m = build()
    assert [key for _, key in m.tags] == ["p", "q"]
    np.testing.assert_allclose(m.solve([[1, -1]], 1e-5).barrel_A, [[1, -1]])
    pads[1].uuid = "p"
    with pytest.raises(ValueError):
        build()


def test_refined_stack_keeps_contact_and_rim_identity():
    a = stack([via()])
    b = a.refined()
    assert a.tags == b.tags and a.barrels == b.barrels and b.n > a.n
    x, y = [m.solve([[1, -1]], 5e-5) for m in (a, b)]
    assert y.total_W[0] >= x.total_W[0]
    np.testing.assert_allclose(y.barrel_A, x.barrel_A)


def test_signed_heating_matches_direct_correlated_loads():
    from haslam.stage.contact_envelope import heat

    model = ContactStack(
        {"A": (box(0, 0, 4, 2), 0.035), "B": (box(0, 0, 4, 2), 0.035)},
        {
            "p": ("A", box(0, 0.25, 0.75, 1.75)),
            "q": ("A", box(3, 0.25, 4, 1.75)),
            "r": ("B", box(3, 0.25, 4, 1.75)),
        },
        [via()],
        pitch_mm=0.32,
    )
    drives = np.array([[1, -1, 0], [1, 0, -1]])
    states = np.array([[2, -1], [-0.2, 0.6]])
    moment = states.T @ states
    packets = []
    model.solve(
        drives, 5e-5, lead_ohm=0.001, signed=lambda *event: packets.append(event)
    )
    direct = []
    result = model.solve(
        states @ drives,
        5e-5,
        lead_ohm=0.001,
        tagged=lambda *event: direct.append(event),
    )
    actual = {(kind, l, k): heat(f, moment) for kind, l, k, xy, f in packets}
    for kind, l, k, xy, w in direct:
        np.testing.assert_allclose(actual[kind, l, k], w.sum(1), atol=1e-13)
    for j, (l, k) in enumerate(model.tags):
        assert actual["lead", l, k][0] == pytest.approx(result.lead_W[:, j].sum())
    assert sum(w.sum() for w in actual.values()) == pytest.approx(result.total_W.sum())
    with pytest.raises(ValueError):
        heat(packets[0][-1], [[1, 2], [2, 1]])


def test_local_half_barrel_power_and_order():
    from dataclasses import replace

    m = stack([replace(via(), half_mean_C=(20.0, 120.0))])
    equal = stack([replace(via(), half_mean_C=(70.0, 70.0))])
    for a, b in [(m, equal), (m.refined(), equal.refined())]:
        states = [[2, -2], [-3, 3]]
        tags, signed = [], []
        z = a.solve(
            states,
            5e-5,
            tagged=lambda *x, tags=tags: tags.append(x),
            signed=lambda *x, signed=signed: signed.append(x),
        )
        np.testing.assert_allclose(z.total_W, b.solve(states, 5e-5).total_W)
        packets = [x for x in tags if x[0] == "barrel"]
        factors = [x for x in signed if x[0] == "barrel"]
        assert (
            [x[:3] for x in packets]
            == [x[:3] for x in factors]
            == [("barrel", layer, ("v", "A", "B")) for layer in "AB"]
        )
        ratio = 1 + 100 * materials.ALPHA_CU
        np.testing.assert_allclose(packets[1][-1], packets[0][-1] * ratio)
        np.testing.assert_allclose(sum(x[-1] for x in packets), z.barrel_W.T)
        for x, y in zip(packets, factors):
            np.testing.assert_allclose(y[-1][0] ** 2, x[-1])
            np.testing.assert_array_equal(np.sign(y[-1][0]), [[1, -1]])


@pytest.mark.parametrize("temps", [(0,), (0, np.nan), (-300, 20)])
def test_bad_half_temps(temps):
    from dataclasses import replace

    with pytest.raises(ValueError):
        stack([replace(via(), half_mean_C=temps)])
