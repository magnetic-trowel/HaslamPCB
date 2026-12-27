# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One id, one cell (haslam.circuit.cellid): the two channels of a dual buck whose switch pins carry one name shared the id
cell:buck:U1, and each reader took the first or the last channel's parts, rails and currents for both."""
import pytest

import critical_fixtures as CF
from haslam.board.kicad_file import load
from haslam.circuit import cellid
from haslam.circuit.brief import build
from haslam.excite import dc as DC, evaluate as E, models as M, params as PA, ripple as RP, sources as S
from haslam.intent import facts as F, objective as OBJ, sections as SE

SMD = lambda n, net, x, y, w, h, fn, pt: (n, net, x, y, w, h, "smd", 0.0, fn, pt)      # noqa: E731
U1 = ("U1", "DUALBUCK", "Package_SO:MSOP-10_3x3mm_P0.5mm", 121.0, 110.0, 0.0,
      [SMD("1", "+3V3", -2.1, -1.0, 1.4, 0.3, "FB1", "input"), SMD("2", "VIN", -2.1, 0.0, 1.4, 0.3, "VIN", "power_in"),
       SMD("3", "+1V2", -2.1, 1.0, 1.4, 0.3, "FB2", "input"), SMD("4", "GND", 2.1, 0.0, 1.4, 0.3, "GND", "power_in"),
       SMD("5", "/SWA", 2.1, -1.0, 1.4, 0.3, "SW", "output"), SMD("6", "/SWB", 2.1, 1.0, 1.4, 0.3, "SW", "output")], (3.1, 1.8))


def _two(ref, val, lib, x, y, a, b):
    return (ref, val, lib, x, y, 0.0, [SMD("1", a, -1.5, 0.0, 1.2, 2.7, "", "passive"), SMD("2", b, 1.5, 0.0, 1.2, 2.7, "", "passive")], (2.4, 1.8))


DUAL = [U1, _two("L1", "4.7uH 3A", "Inductor_SMD:L_1210_3225Metric", 127.5, 107.0, "/SWA", "+3V3"),
        _two("L2", "2.2uH 1A", "Inductor_SMD:L_1210_3225Metric", 127.5, 113.0, "/SWB", "+1V2"),
        _two("C6", "22uF", "Capacitor_SMD:C_1210_3225Metric", 134.0, 114.0, "+1V2", "GND")]
A, B, BOTH = "cell:buck:U1@L1", "cell:buck:U1@L2", "cell:buck:U1"


def _board(tmp_path, monkeypatch, order=1):
    parts = [p for p in CF.PARTS if p[0] not in ("U1", "L1")] + DUAL
    monkeypatch.setattr(CF, "PARTS", parts[::order])
    return load(str(CF.write_board(tmp_path)))


def _cells(br):
    return {s["id"]: s for s in br["structures"] if s["kind"] == "commutation_cell"}


@pytest.mark.parametrize("order", (1, -1))
def test_each_channel_has_an_id_of_its_own_whatever_the_order_of_the_parts(order, tmp_path, monkeypatch):
    br = build(_board(tmp_path, monkeypatch, order))
    assert {i: s["vout"] for i, s in _cells(br).items()} == {A: "+3V3", B: "+1V2"}
    assert len([s for s in br["structures"] if s["kind"] == "commutation_cell"]) == 2


def _read(b, facts=None):
    br = build(b, facts=facts)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br, intent=facts or {})
    P, _ = E.ledger_for(bd, br, srcs, facts or {})
    return br, bd, [s for s in srcs if s.kind == "cell"], P, DC.plan(b, br, bd, P, srcs, facts or {})


def test_each_channel_gets_its_own_inductor_output_and_duty(tmp_path, monkeypatch):
    br, bd, srcs, P, pl = _read(_board(tmp_path, monkeypatch))
    by = {s.pb: s for s in srcs}
    assert [s.name for s in by.values()] == [f"cell:{A}", f"cell:{B}"]
    assert [RP.inductor_elem(bd, br, by[p])[0].name for p in ("U1.5", "U1.6")] == ["L1", "L2"]
    V = P[f"cell:{A}"]["V"].typ
    assert [P[by[p].name]["D"].typ for p in ("U1.5", "U1.6")] == pytest.approx([3.3 / V, 1.2 / V], rel=0.02)
    assert {r: pl.feeds[r]["cell"]["ind"] for r in ("+3V3", "+1V2")} == {"+3V3": "L1", "+1V2": "L2"}


def test_a_fact_on_the_shared_id_speaks_for_every_channel_and_a_channels_own_wins(tmp_path, monkeypatch):
    b = _board(tmp_path, monkeypatch)
    br, _, _, P, _ = _read(b, {"cells": {BOTH: {"I_A": 0.8, "V_V": 12.0}}})
    assert [P[f"cell:{i}"]["I"].typ for i in (A, B)] == [0.8, 0.8] and [_cells(br)[i]["excite"]["I"] for i in (A, B)] == [0.8, 0.8]
    assert br["facts"]["shared"] == [dict(what=f"cells.{BOTH}", cells=[A, B])] and not br["facts"]["unmatched"]
    br, _, _, P, _ = _read(b, {"cells": {BOTH: {"I_A": 0.8, "V_V": 12.0}, B: {"I_out_A": 0.3}}})
    assert [P[f"cell:{i}"]["I"].typ for i in (A, B)] == pytest.approx([0.8, 0.3]) == [_cells(br)[i]["excite"]["I"] for i in (A, B)]
    assert [P[f"cell:{i}"]["V"].typ for i in (A, B)] == [12.0, 12.0]
    br = build(b, facts={"cells": {B: {"I_A": 0.3}, "cell:buck:U9": {"I_A": 1.0}}})
    assert "shared" not in br["facts"] and ["U9" in x for x in br["facts"]["unmatched"]] == [True]


def test_a_rating_and_an_efficiency_on_the_shared_id_reach_each_channel():
    f = {"cells": {BOTH: {"v_sw_max_V": 20.0, "eta": 0.9}, B: {"eta": 0.8}}, "parts": {"U1": {"f_sw_Hz": 1e6, "v_sw_max_V": 30.0}}}
    assert [PA.switch_rating(f, i, "U1")[0] for i in (A, B, BOTH)] == [20.0] * 3
    got = PA.cell_facts(f, B, "U1")["cells"][B]
    assert got == {"f_sw_Hz": 1e6, "v_sw_max_V": 20.0, "eta": 0.8}
    assert f["cells"][B] == {"eta": 0.8}                                         # the user's facts are not written to


def test_intent_terms_and_sections_on_the_shared_id_take_in_every_channel(tmp_path, monkeypatch):
    secs = SE.from_brief(build(_board(tmp_path, monkeypatch)))
    assert {"L1", "L2"} <= secs[BOTH].parts and "L2" not in secs[A].parts and secs[BOTH].structures == {A, B}
    left = SE.apply(secs, {"drop": [BOTH]})
    assert not {A, B, BOTH} & set(left)
    ob = lambda i: dict(id="overshoot.peak", scope=dict(source=f"cell:{i}", observer=f"overshoot:{i}", from_struct=i))      # noqa: E731
    hit = lambda where, i: OBJ._match(dict(id="t", obs="*", where=where), ob(i), secs)                                       # noqa: E731
    for where in (dict(source=f"cell:{BOTH}"), dict(observer=f"overshoot:{BOTH}"), {"from": BOTH}):
        assert hit(where, A) and hit(where, B)
    assert hit(dict(source=f"cell:{B}"), B) and not hit(dict(source=f"cell:{B}"), A)


def test_an_id_no_other_cell_has_stays_as_it_is():
    one = [dict(id="cell:buck:U1", inductor="L1"), dict(id="cell:boost:U1", inductor="L2"), dict(id="cell:buck:U2:1", inductor="L3")]
    cellid.distinguish(one)
    assert [c["id"] for c in one] == ["cell:buck:U1", "cell:boost:U1", "cell:buck:U2:1"]
    assert [cellid.shared(c["id"]) for c in one] == [None] * 3 and cellid.shared(None) is None and cellid.shared("rail:+5V@J1") is None
    facts = {"cells": {"cell:buck:U1": {"I_A": 1.0}}}
    assert cellid.with_entry(facts, "cell:buck:U1") is facts and cellid.entry(facts, "cell:buck:U2:1") == {}


def test_channels_the_inductor_does_not_tell_apart():
    def ids(*cells):
        cs = [dict(id="cell:buck:U1", controller="U1", **c) for c in cells]
        cellid.distinguish(cs)
        return [c["id"].split("@")[1] for c in cs]
    assert ids(dict(inductor="L1", switches=dict(high="Q1", low="Q2")), dict(inductor="L1", switches=dict(high="Q3", low="Q4"))) == ["Q1+Q2", "Q3+Q4"]
    assert ids(dict(sw="/A", switches=dict(high="U1")), dict(sw="/B")) == ["/A", "/B"]
    assert ids({}, {}) == ["1", "2"]


def test_two_buck_boosts_of_one_controller_keep_to_their_own_other_leg():
    leg = lambda L, cls, rail: dict(id=f"cell:{cls}:U1@{L}", topology="buck_boost_4switch", controller="u1", inductor=L,      # noqa: E731
                                    **{"class": cls}, rail=rail, excite={})
    legs = [leg("L1", "buck", "A"), leg("L1", "boost", "B"), leg("L2", "buck", "C"), leg("L2", "boost", "D")]
    nets = {n: dict(volts=v) for n, v in dict(A=12.0, B=24.0, C=12.0, D=18.0).items()}
    rec = dict(applied=[], unmatched=[])
    for s in (legs[1], legs[3]):
        F._cell_current(s, {"I_out_A": 1.0, "eta": 1.0}, nets, {}, legs, rec, "test")
    assert [s["excite"]["I"] for s in (legs[1], legs[3])] == pytest.approx([2.0, 1.5])


def test_a_channel_without_a_price_is_named_by_its_own_id(tmp_path, monkeypatch):
    b = _board(tmp_path, monkeypatch)
    b.footprints = [f for f in b.footprints if not (f.ref.startswith("C") and {p.net for p in f.pads} == {"VIN", "GND"})]
    assert [r["cell"] for r in build(b)["summary"]["cells_not_priced"]] == [A, B]
