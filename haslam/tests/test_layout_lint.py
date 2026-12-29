# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Each check of haslam.layout.lint on a small made-up board: it speaks up at the fault and is silent without it."""
import pytest

pytest.importorskip("scipy")
from haslam.layout import lint
from haslam.layout.lint import Finding, Sheet, report


def _box(x0, y0, x1, y1):
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]


def _pad(number, net, x, y, w=0.8, h=0.6, drill=0.0, fn=""):
    shape = _box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    return dict(num=str(number), net=net, fn=fn, x=x, y=y, shape={"F": [shape], "B": [shape]} if drill else {"F": [shape]}, drill=drill, np=False, clr=0)


def _part(ref, pads, x, y, rot=0, w=3.0, h=2.0, lib="", locked=False):
    return dict(ref=ref, value="", lib=lib, locked=locked, x=x, y=y, rot=rot, side="F", pads=pads, court=[_box(-w / 2, -h / 2, w / 2, h / 2)])


def _small(ref, a, b, x, y, rot=0):
    return _part(ref, [_pad(1, a, -0.75, 0), _pad(2, b, 0.75, 0)], x, y, rot, 2.4, 1.2, "small")


def _chip(ref, nets, x, y, fn=()):
    """Two rows of four, pin 1 top left, counter-clockwise."""
    at = [(-2.5, -1.9 + 1.27 * i) for i in range(4)] + [(2.5, 1.9 - 1.27 * i) for i in range(4)]
    return _part(ref, [_pad(i + 1, n, *p, fn=dict(fn).get(i + 1, "")) for i, (n, p) in enumerate(zip(nets, at))], x, y, 0, 6.5, 5.4)


def _text(text, x, y, ref="", w=None, h=1.0):
    w = w or 0.8 * len(text)
    return dict(text=text, ref=ref, own=bool(ref), side="F", x=x, y=y, height=h, angle=0, shape=[_box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)])


def _sheet(parts, tracks=(), vias=(), fills=(), texts=(), hidden=(), loads=None, bodies=None):
    nets = {q["net"] for p in parts for q in p["pads"]} | {"GND"}
    one = dict(width=0.2, clr=0.15, via=0.6, drill=0.3)
    s = Sheet(dict(parts=parts, outline=[_box(0, 0, 40, 30)], nets={n: one for n in nets}, keep=[], copper=2,
                   rules=dict(clr=0.15, width=0.15, via=0.5, drill=0.3, ring=0.1, edge=0.3, hole=0.2, h2h=0.25),
                   copper_=dict(tracks=[list(t) for t in tracks], vias=[list(v) for v in vias], fills=[list(f) for f in fills]),
                   print=dict(texts=list(texts), bodies=bodies or {}, hidden=list(hidden))), loads=loads or {})
    return s


def _kinds(found):
    return [f.kind for f in found]


def _via(net, x, y):
    return (net, x, y, 0.6, 0.3)


PLANE = ("GND", "B", [_box(0, 0, 40, 30)])


def _plane_without(x0, y0, x1, y1):
    return ("GND", "B", [[_box(0, 0, 40, 30)[0], _box(x0, y0, x1, y1)[0]]])


@pytest.mark.parametrize("rot, wrong", [(0, True), (180, False)])
def test_part_turned_the_wrong_way(rot, wrong):
    s = _sheet([_small("R1", "A", "B", 20, 10, rot), _small("R2", "X", "B", 12, 10), _small("R3", "A", "Y", 28, 10)])
    found = list(lint.turned(s))
    assert _kinds(found) == ["turned"] * wrong
    if wrong:
        assert found[0].refs == ["R1"] and found[0].at == (20, 10)


def test_pad_that_passes_its_net_on_is_not_turned():
    # A comes from the left and goes on to the right: turning R1 shortens nothing
    s = _sheet([_small("R1", "A", "B", 20, 10), _part("J1", [_pad(1, "A", 0, 0)], 5, 10), _small("R3", "A", "Y", 24, 10), _small("R2", "B", "X", 21.5, 12.5)])
    assert not list(lint.turned(s))


@pytest.mark.parametrize("a, b, kinds", [("A", "B", ["swap"]), ("B", "A", [])])
def test_neighbours_that_should_swap(a, b, kinds):
    ends = [_part(j, [_pad(1, "B" + n, 0, 0), _pad(2, "C", 0, 1), _pad(3, "A" + n, 0, 2)], x, 10) for j, x, n in (("J1", 15, ""), ("J2", 25, "1"))]
    found = list(lint.swap(_sheet([_small("R1", a, a + "1", 20, 10), _small("R2", b, b + "1", 20, 12), *ends])))
    assert _kinds(found) == kinds and all(set(f.refs) == {"R1", "R2"} for f in found)


@pytest.mark.parametrize("x, far", [(12, True), (17, False)])
def test_capacitor_far_from_the_supply_pin(x, far):
    chip = _chip("U1", ["VDD", "A", "B", "GND", "C", "D", "E", "F"], 22, 10, {1: "VDD_1"})
    s = _sheet([chip, _small("C1", "GND", "VDD", x, 8.1), _small("C2", "GND", "VDD", 4, 25)])
    found = list(lint.capacitors(s))
    assert _kinds(found) == ["cap far"] * far
    if far:
        assert "U1.1" in found[0].text and "C1" in found[0].text


@pytest.mark.parametrize("rot, away", [(90, False), (270, True)])
def test_capacitor_ground_away_from_the_chip_ground(rot, away):
    # pin 1 VDD at y 8.1, pin 2 GND at y 9.4, the capacitor stands beside them
    chip = _chip("U1", ["VDD", "GND", "B", "A", "C", "D", "E", "F"], 22, 10, {1: "VDD"})
    s = _sheet([chip, _small("C1", "GND", "VDD", 18.6, 8.75, rot), _small("C2", "GND", "VDD", 4, 25)])
    assert _kinds(lint.capacitors(s)) == ["cap ground"] * away


@pytest.mark.parametrize("x, kinds", [(8, ["crystal"]), (16, [])])
def test_crystal_far(x, kinds):
    s = _sheet([_chip("U1", ["XI", "GND", "B", "A", "C", "D", "E", "F"], 22, 10), _part("Y1", [_pad(1, "XI", 0, 0), _pad(2, "GND", 0, 2)], x, 8)])
    assert _kinds(lint.crystal(s)) == kinds


def test_crystal_on_the_back():
    s = _sheet([_chip("U1", ["XI", "GND", "B", "A", "C", "D", "E", "F"], 22, 10), _part("Y1", [_pad(1, "XI", 0, 0), _pad(2, "GND", 0, 2)], 16, 8)],
               [("XI", "B", 0.2, [(17, 8), (18.5, 8)])], [_via("XI", 17, 8), _via("XI", 18.5, 8)])
    found = list(lint.crystal(s))
    assert _kinds(found) == ["crystal"] and found[0].level == 3


def _row(blocker=True, n=3):
    """n nets that dive under D between x 18 and 22."""
    parts = [_part("J1", [_pad(i, f"N{i}", 0, i) for i in range(n)], 5, 10), _part("J2", [_pad(i, f"N{i}", 0, i) for i in range(n)], 35, 10),
             _part("J3", [_pad(1, "D", 0, 0), _pad(2, "D", 0, 16)], 20, 4)]
    tracks, vias = [("D", "F", 0.2, [(20, 4), (20, 20)])] if blocker else [], []
    for i in range(n):
        tracks += [(f"N{i}", "F", 0.2, [(5, 10 + i), (18, 10 + i)]), (f"N{i}", "B", 0.2, [(18, 10 + i), (22, 10 + i)]), (f"N{i}", "F", 0.2, [(22, 10 + i), (35, 10 + i)])]
        vias += [_via(f"N{i}", 18, 10 + i), _via(f"N{i}", 22, 10 + i)]
    return _sheet(parts, tracks, vias)


def test_one_track_makes_three_dive():
    found = list(lint.hops(_row()))
    assert _kinds(found) == ["barrier"] and found[0].nets[0] == "D" and "6 vias" in found[0].text
    assert not list(lint.hops(_row(n=2)))


def test_needless_hop():
    assert _kinds(lint.hops(_row(blocker=False, n=1))) == ["needless hop"]


def test_net_with_many_hops():
    parts = [_part("J1", [_pad(1, "A", 0, 0)], 2, 10), _part("J2", [_pad(1, "A", 0, 0)], 38, 10), _part("J3", [_pad(i, f"D{i}", 10 * i, -6) for i in range(3)], 8, 10),
             _part("J4", [_pad(i, f"D{i}", 10 * i, 6) for i in range(3)], 8, 10)]
    tracks, vias = [(f"D{i}", "F", 0.2, [(8 + 10 * i, 4), (8 + 10 * i, 16)]) for i in range(3)], []
    for i in range(3):
        tracks.append(("A", "B", 0.2, [(6 + 10 * i, 10), (10 + 10 * i, 10)]))
        vias += [_via("A", 6 + 10 * i, 10), _via("A", 10 + 10 * i, 10)]
    found = [f for f in lint.hops(_sheet(parts, tracks, vias)) if f.kind == "hops"]
    assert len(found) == 1 and "dives 3 times" in found[0].text and "D0, D1, D2" in found[0].text


def test_dive_under_a_track_that_wanders():
    parts = [_part("J1", [_pad(1, "A", 0, 0)], 5, 10), _part("J2", [_pad(1, "A", 0, 0)], 35, 10), _part("J3", [_pad(1, "D", 0, 0)], 20, 5), _part("J4", [_pad(1, "D", 0, 0)], 20, 9)]
    vias = [_via("A", 18, 10), _via("A", 22, 10)]
    s = _sheet(parts, [("A", "B", 0.2, [(18, 10), (22, 10)]), ("D", "F", 0.2, [(20, 5), (20, 11), (23, 11), (23, 9), (20, 9)])], vias)
    assert "avoidable hop" in _kinds(lint.hops(s))


@pytest.mark.parametrize("points, kinds", [([(5, 10), (30, 10)], []), ([(5, 10), (5, 25), (30, 25), (30, 10)], ["detour"])])
def test_detour(points, kinds):
    s = _sheet([_part("J1", [_pad(1, "A", 0, 0)], 5, 10), _part("J2", [_pad(1, "A", 0, 0)], 30, 10)], [("A", "F", 0.2, points)])
    assert _kinds(lint.detours(s)) == kinds


@pytest.mark.parametrize("points, kinds", [([(5, 10), (15, 10)], []), ([(5, 10), (5, 20), (15, 20), (15, 10)], ["supply detour"])])
def test_supply_goes_the_long_way(points, kinds):
    s = _sheet([_part("J1", [_pad(1, "VIN", 0, 0)], 5, 10), _part("U1", [_pad(1, "VIN", 0, 0)], 15, 10)], [("VIN", "F", 0.6, points)], loads={"VIN": {"J1.1": 1.0, "U1.1": -1.0}})
    assert _kinds(lint.detours(s)) == kinds


@pytest.mark.parametrize("thin, kinds", [(0.15, ["neck"]), (1.0, [])])
def test_neck(thin, kinds):
    s = _sheet([_part("J1", [_pad(1, "VIN", 0, 0, 2, 2)], 5, 10), _part("U1", [_pad(1, "VIN", 0, 0, 2, 2)], 25, 10)],
               [("VIN", "F", 1.0, [(5, 10), (13, 10)]), ("VIN", "F", thin, [(13, 10), (17, 10)]), ("VIN", "F", 1.0, [(17, 10), (25, 10)])], loads={"VIN": {"J1.1": 1.0, "U1.1": -1.0}})
    found = list(lint.necks(s))
    assert _kinds(found) == kinds
    if kinds:
        assert abs(found[0].at[0] - 15) < 0.6 and "0.1" in found[0].text


@pytest.mark.parametrize("length, kinds", [(12, ["slot"]), (4, [])])
def test_slot_names_its_maker(length, kinds):
    s = _sheet([_part("J1", [_pad(1, "A", 0, 0)], 5, 10), _part("J2", [_pad(1, "A", 0, 0)], 30, 10)], [("A", "B", 0.2, [(10, 10), (10 + length, 10)])],
               fills=[_plane_without(9.7, 9.7, 10.3 + length, 10.3)])
    found = list(lint.slots(s))
    assert _kinds(found) == kinds and all(f.nets == ["A"] for f in found)


@pytest.mark.parametrize("vias, kinds", [(0, ["starved pad"]), (4, [])])
def test_starved_ground_pad(vias, kinds):
    chip = _chip("U1", ["A", "B", "C", "D", "E", "F", "G", "H"], 20, 10)
    chip["pads"].append(_pad(9, "GND", 0, 0, 3, 3))
    s = _sheet([chip], [("A", "F", 0.2, [(1, 1), (2, 2)])], [_via("GND", 19 + 2 * (i % 2), 9 + 2 * (i // 2)) for i in range(vias)], [PLANE])
    assert _kinds(lint.starved(s)) == kinds


@pytest.mark.parametrize("y, kinds", [(10.6, ["beside switch"]), (12, [])])
def test_track_beside_a_switch_node(y, kinds):
    s = _sheet([_part("L1", [_pad(1, "SW", 0, 0), _pad(2, "OUT", 0, -5)], 10, 10), _part("U1", [_pad(1, "SW", 0, 0)], 20, 10), _part("J1", [_pad(1, "A", 0, 0)], 2, y), _part("J2", [_pad(1, "A", 0, 0)], 30, y),
                _small("C1", "OUT", "GND", 10, 2)], [("SW", "F", 0.4, [(10, 10), (20, 10)]), ("A", "F", 0.2, [(2, y), (30, y)])])
    assert _kinds(lint.beside(s)) == kinds


@pytest.mark.parametrize("tap, kinds", [((8, 10), ["tap"]), ((20, 10), [])])
def test_feedback_tap(tap, kinds):
    # coil at x 8, output capacitor at x 20; the divider hangs on either
    parts = [_part("L1", [_pad(1, "SW", -3, 0), _pad(2, "OUT", 0, 0)], 8, 10), _part("U1", [_pad(1, "SW", 0, 0), _pad(2, "FB", 0, 8)], 3, 10), _small("C1", "OUT", "GND", 20.75, 10), _small("C2", "OUT", "GND", 22.75, 7),
             _small("R1", "FB", "OUT", 13, 18), _small("R2", "FB", "GND", 9, 20)]
    s = _sheet(parts, [("OUT", "F", 0.3, [(8, 10), (20, 10)]), ("OUT", "F", 0.3, [(20, 10), (22, 7)]), ("OUT", "F", 0.2, [tap, (tap[0], 18), (13.75, 18)])], loads={"OUT": {"L1.2": 1.0}})
    assert _kinds(lint.taps(s)) == kinds


def test_via_in_a_small_pad():
    s = _sheet([_small("R1", "A", "GND", 10, 10)], [("A", "F", 0.2, [(9, 10), (5, 10)])], [_via("GND", 10.75, 10)])
    assert _kinds(lint.in_pads(s)) == ["via in pad"]


def test_print_faults():
    parts = [_chip("U1", ["A", "B", "C", "D", "E", "F", "G", "H"], 10, 10), _small("C1", "A", "GND", 25, 10), _small("C2", "B", "GND", 25, 14)]
    body = {"U1": [_box(8, 7.5, 12, 12.5)], "C1": [_box(24, 9.5, 26, 10.5)], "C2": [_box(24, 13.5, 26, 14.5)]}
    texts = [_text("BOOT", 10, 10), _text("VIN", 20, 20), _text("EN", 22.2, 20), _text("SDA", 30, 25), _text("SCL", 36, 25), _text("C1", 25, 12.4, "C1"), _text("OUT", 25.75, 14)]
    found = list(lint.prints(_sheet(parts, texts=texts, bodies=body, hidden=["C2", "U1"])))
    assert {"print hidden", "print merges", "print on pads", "print astray"} <= set(_kinds(found))
    text = " ".join(f.text for f in found)
    assert "'BOOT' is printed under U1" in text and "VIN EN" in text and "SDA" not in text and "C1 stands at C2, which has none" in text


def test_clean_print_is_silent():
    parts = [_small("C1", "A", "GND", 25, 10), _small("C2", "B", "GND", 25, 14)]
    body = {"C1": [_box(24, 9.5, 26, 10.5)], "C2": [_box(24, 13.5, 26, 14.5)]}
    assert not list(lint.prints(_sheet(parts, texts=[_text("C1", 27.5, 10, "C1"), _text("C2", 27.5, 14, "C2"), _text("SDA", 10, 25)], bodies=body)))


def test_connector_and_test_point_without_a_name():
    parts = [_part("J1", [_pad(1, "A", 0, 0, 1.6, 1.6, 0.9)], 5, 5), _part("J2", [_pad(1, "B", 0, 0, 1.6, 1.6, 0.9)], 30, 5), _part("TP1", [_pad(1, "A", 0, 0)], 10, 25),
             _part("SW1", [_pad(1, "S0", 0, 0), _pad(2, "S1", 0, 2), _pad(3, "GND", 4, 0)], 20, 20), _part("U1", [_pad(1, "S0", 0, 0), _pad(2, "S1", 2, 0)], 20, 10)]
    found = list(lint.connectors(_sheet(parts, texts=[_text("USB", 30, 7.5)])))
    refs = [r for f in found for r in f.refs]
    assert "J1" in refs and "J2" not in refs and "TP1" in refs and "SW1" in refs


@pytest.mark.parametrize("shift, kinds", [(0, []), (8, ["wrong number"])])
def test_lamps_read_with_the_neighbours_number(shift, kinds):
    parts = [_part(f"D{i + 2}", [_pad(1, f"L{i}", 0, 0), _pad(2, "GND", 1, 0)], 5 + 10 * i, 10, lib="led") for i in range(4)]
    texts = [_text(str(i + 1), 6 + shift + 10 * i, 12) for i in range(4)]
    s = _sheet(parts, texts=texts)
    assert _kinds(lint._numbers(s, s.texts)) == kinds


def test_placed_board_runs_the_checks_of_placement_only(monkeypatch):
    s = _sheet([_small("R1", "A", "B", 20, 10), _small("R2", "X", "B", 12, 10), _small("R3", "A", "Y", 28, 10), _small("R4", "A", "B", 80, 10)])
    monkeypatch.setattr(lint, "Sheet", lambda *a: s)
    assert not s.routed and s.outside == {"R4"}
    found = lint.check("board.kicad_pcb")
    assert _kinds(found) == ["turned"]


def test_worst_first_and_short(monkeypatch):
    many = [Finding("slot", 2, (i, 0), i, f"slot {i}", [], [f"N{i}"]) for i in range(9)] + [Finding("tap", 3, (0, 0), 1, "tap")]
    monkeypatch.setattr(lint, "PLACED", (lambda s: many,))
    monkeypatch.setattr(lint, "Sheet", lambda *a: type("S", (), dict(routed=False, texts=[]))())
    found = lint.check("x")
    assert found[0].kind == "tap" and [f.size for f in found[1:]] == sorted(range(9), reverse=True)
    text = report(found).split("\n")
    assert len(text) == 7 and "5 smaller" in text[-1]
    assert "nothing" in report([])


def test_gap_without_copper_in_the_back_ground():
    parts = [_part(f"J{k}", [_pad(i, f"N{i}", 0, i) for i in range(3)], x, 9) for k, x in ((1, 5), (2, 35))]
    tracks = [(f"N{i}", "F", 0.2, [(5, 9 + i), (35, 9 + i)]) for i in range(3)]
    found = list(lint.slots(_sheet(parts, tracks, fills=[_plane_without(20, 5, 21, 15)])))
    assert _kinds(found) == ["slot"] and "gap without copper" in found[0].text and "N0, N1, N2" in found[0].text
    assert not list(lint.slots(_sheet(parts, tracks, fills=[PLANE])))
