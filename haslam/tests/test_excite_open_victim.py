# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An observer whose own net is unrouted: the pickup is not computed, never the number that potentials of two copper
pieces without a common reference happen to give."""
from types import SimpleNamespace as NS

import hotloop_fixtures as HF
from haslam.em import solve as ES
from haslam.em.mesh import Layer, Mesh
from haslam.excite.evaluate import _circuit_closes, evaluate
from haslam.intent import objective as OB

X1, X2 = "Net-(U2-XTAL1)", "Net-(U2-XTAL2)"
XTAL1 = [((121.525, 121.365), (116.0, 120.75), 0.2, X1), ((116.0, 120.75), (112.52, 120.5), 0.2, X1)]
XTAL2 = [((121.525, 122.635), (116.0, 123.25), 0.2, X2), ((116.0, 123.25), (112.52, 123.5), 0.2, X2)]


CAP_GND = [(113.48, 120.5), (113.48, 123.5)]      # the crystal's load capacitors' grounds, down to the plane


def _ev(d, segs):
    p = HF.write_dc_board(d)          # the load and its decap routed
    t, tail = p.read_text(), "\t(embedded_fonts no)\n)\n"
    p.write_text(t[:-len(tail)] + "".join(HF._seg(a, b, w, n, k=800 + k) for k, (a, b, w, n) in enumerate(segs))
                 + "".join(HF._via(x, y, "GND", 800 + k) for k, (x, y) in enumerate(CAP_GND)) + tail)
    return evaluate(str(p), pitch=0.25, fills=HF.dc_fills(), log=lambda *a: None, dc=False, cells=False, drc=False)


def test_a_pattern_is_open_where_an_island_has_no_way_out():
    m = Mesh.over(-1, -1, 11, 3, 0.25, [Layer("F", 0.0, 0.035, 1)])
    for x in (0.0, 8.0):
        m.rect(0, "V", x, 0, x + 1, 1)
    for t, x in (("a", 0.2), ("b", 0.8), ("c", 8.2)):
        m.terminal(t, 0, xy=(x, 0.5), net="V")
    net = ES.Network(m)
    assert ES.open_pattern(net, {"a": 1.0, "b": -1.0})["unbalanced"] == 0
    got = ES.open_pattern(net, {"a": 1.0, "c": -1.0})
    assert got["unbalanced"] == 2 and sorted(got["open_terms"]) == ["a", "c"]


def test_a_pattern_no_layout_can_close_is_not_the_coppers():
    # J1 and J8 on grounds an isolation barrier parts: open in every layout; joined by a part, the copper decides
    nets = {"J1.1": "GND", "J8.1": "GND_ISO", "C9.1": "GND", "C9.2": "GND_ISO"}
    cm = {"J1.1": 1.0, "J8.1": -1.0}
    parts = [NS(pa="C9.1", pb="C9.2")]
    assert not _circuit_closes(NS(net_of=nets, circuit=NS(elems=[])), True)(cm)
    assert _circuit_closes(NS(net_of=nets, circuit=NS(elems=parts)), True)(cm)


def test_an_unrouted_victims_pickup_is_not_computed(tmp_path):
    routed, half = _ev(tmp_path / "routed", XTAL1 + XTAL2), _ev(tmp_path / "half", XTAL2)

    def victims(ev):
        return {h["observer"]: h["u"] for h in ev["harms"] if h["kind"] == "victim"}
    a, b = victims(routed), victims(half)
    gone = set(a) - set(b)
    assert gone and not set(b) - set(a)                            # the open victim has no value at all
    assert "not_computed" not in routed["total"]
    assert {f"observer:{o}" for o in gone} == {s for s in half["total"]["not_computed"] if s.startswith("observer:")}
    assert all(any(n.startswith(f"{o}: its copper is open") for n in half["notes"]) for o in gone)
    assert not {ob["scope"].get("observer") for ob in half["observations"]} & gone


def test_an_open_victim_leaves_only_the_terms_that_see_it_unpriced():
    miss = ["observer:FB of U1"]
    t = lambda obs, **w: dict(id="T", tier="cost", obs=obs, where=w)      # noqa: E731
    assert OB._gap(t("pickup.peak"), miss) == miss
    assert OB._gap(t("pickup.peak", observer="FB*"), miss) == miss
    for other in (t("pickup.peak", observer="RST*"), t("loss.copper"), t("loss.loop"), t("overshoot.peak")):
        assert OB._gap(other, miss) == []
