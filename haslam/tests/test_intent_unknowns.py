# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which unidentified part matters (haslam.excite.unknowns, haslam.intent.unknowns), and the question that settles it."""
from types import SimpleNamespace

import re
import numpy as np
import pytest

from haslam.excite import evaluate as EV
from haslam.excite import models as M
from haslam.excite import unknowns as UN
from haslam.intent import objective as OB
from haslam.intent import unknowns as UP
from test_evaluator_ground_truth import HDR, _board, _fp, _pad, _seg

L_LIB, C_LIB = "Inductor_SMD:L_4.0x4.0mm_H1.8mm", "Capacitor_SMD:C_0805_2012Metric"

def _choke(tmp_path, values=("10uH",)):
    """5 V in at J1, a series choke (or several one after the other), out at J2."""
    nets = ["VIN", "GND"] + [f"N{k}" for k in range(len(values))]
    two = lambda ref, x, a, b, k, val, lib: _fp(ref, val, lib, x, 10, [_pad("1", -1.5, 0, nets.index(a) + 1, a, pt="passive"),      # noqa: E731
                                                                      _pad("2", 1.5, 0, nets.index(b) + 1, b, pt="passive")], k)
    fps = [_fp("J1", "Conn_01x02", HDR, 5, 10, [_pad("1", 0, 0, 1, "VIN", pt="passive"), _pad("2", 0, 4, 2, "GND", pt="passive")], 1)]
    segs, last, x = [_seg((5, 14), (55, 14), 2.0, 2)], "VIN", 5
    for k, v in enumerate(values):
        at = 15 + 10 * k
        fps.append(two(f"L{k + 1}", at, last, f"N{k}", 10 + k, v, L_LIB))
        segs.append(_seg((x, 10), (at - 1.5, 10), 1.0, nets.index(last) + 1))
        last, x = f"N{k}", at + 1.5
    fps.append(_fp("J2", "Conn_01x02", HDR, 55, 10, [_pad("1", 0, 0, nets.index(last) + 1, last, pt="passive"), _pad("2", 0, 4, 2, "GND", pt="passive")], 3))
    segs.append(_seg((x, 10), (55, 10), 1.0, nets.index(last) + 1))
    return _board(tmp_path, nets, fps, segs)


def test_a_winding_at_both_ends_of_its_range_heats_as_a_new_evaluation_says(tmp_path):
    """A buck's inductor: its loss and the junction temperatures it moves, from two solves a part, against the board evaluated again with that
    resistance stated: within 4 % of the change. A board that states it has nothing unknown and carries no record of any."""
    from hotloop_fixtures import dc_fills, write_dc_board
    p = write_dc_board(tmp_path)
    facts = {"nets": {"VIN": {"V_V": 12.0, "source": "J1", "kind": "external"}}, "parts": {"U2": {"I_A": 0.3}}}

    def run(**inductor):
        return EV.evaluate(str(p), b=_load(p), pitch=0.5, n_corners=4, fills=dc_fills(), drc=False, cells=False, scope="losses", log=lambda m: None,
                           intent=dict(facts, parts=dict(facts["parts"], L1=inductor)))
    r = run()
    u, = r["unknowns"]
    assert u["quantity"] == "DCR" and {(m["id"], m["part"]) for m in u["moves"]} >= {("loss.part", "L1"), ("temp.junction", "L1"), ("temp.junction", "U1")}
    b = _load(p)
    row = next(x for x in UN.rows(M.build(b), b) if x["kind"] == "inductor")
    now = {(o["id"], o["scope"].get("part")): np.array(o["values"]) for o in r["observations"]}
    for end in ("lo", "hi"):
        dcr = row["quantities"]["DCR"][end]
        new = run(DCR_ohm=dcr)
        assert "unknowns" not in new and new["named_parts"] == {"L1": {"DCR_ohm": dcr}}
        then = {(o["id"], o["scope"].get("part")): np.array(o["values"]) for o in new["observations"]}
        for m in u["moves"]:
            true = then[m["id"], m["part"]] - now[m["id"], m["part"]]
            assert np.abs(np.array(m[end]) - true).max() < .04 * np.abs(true).max(), (end, m["id"], m["part"])


def _load(p):
    from haslam.board import kicad_file
    return kicad_file.load(p, rules=False)


def test_parts_of_one_value_and_footprint_are_one_unknown(tmp_path):
    b = _load(_choke(tmp_path, ("10uH", "10uH", "22uH")))
    rows = UN.rows(M.build(b), b)
    assert [(r["value"], r["refs"]) for r in rows] == [("10uH", ["L1", "L2"]), ("22uH", ["L3"])]


ROW = dict(text="10uH L_4x4", value="10uH", footprint="L_4x4", kind="inductor", refs=["L3", "L4"], isat=None,
           quantities=dict(DCR=dict(typ=.06, lo=.03, hi=.12, unit="ohm")),
           ask=dict(kind="inductor", same=None, quantities=dict(DCR=("dcr_mohm", 1e-3), Isat=("isat_A", 1.0)),
                    facts=dict(inductance_uH=10.0, side_mm=4.0, height_mm=None, rated_A=None)))
ROW["of"] = {r: ROW["quantities"] for r in ROW["refs"]}


def _price(limit):
    """A term that holds up to a winding resistance `limit`, and a total that rises with the resistance."""
    def price(d):
        met = d["DCR"] <= limit
        st = dict(terms=[dict(id="T1", obs="temp.junction", limit="max 100 C", met=met, value=f"{1000 * d['DCR']:.0f} C", dominant="L3")])
        return st, (0.0, 100 * d["DCR"])
    return price


def test_the_requirement_is_the_value_at_which_the_limit_stops_holding():
    cands = [dict(DCR=x) for x in (.03, .05, .08, .12)]
    got = UP.judge(ROW, _price(.0713), cands, True)
    d, = got["decides"]
    assert d["holds"] == .5 and d["need"] == dict(quantity="DCR", side="max", value=pytest.approx(.071))
    assert got["total"] == pytest.approx((3.0, 12.0))
    assert UP.judge(ROW, _price(1.0), cands, True)["decides"] == []             # it holds whichever part it is
    assert UP.judge(ROW, _price(.001), cands, True)["decides"] == []            # it fails whichever part it is


def _land(l, w, x, pw, ph, lib="L_x", clear=.25, drill=0.0):
    """A two-pad footprint for an l x w mm body: pads pw x ph at -x and x, the courtyard `clear` round body and pads."""
    from shapely.geometry import box
    from haslam.board.model import Footprint, Pad
    a, b = max(l / 2, x + pw / 2) + clear, max(w, ph) / 2 + clear
    pads = [Pad(number=n, net="", kind="smd", shape="rect", size=(pw, ph), lx=s * x, ly=0.0, lrot=0.0, x=s * x, y=0.0, drill=drill)
            for n, s in (("1", -1), ("2", 1))]
    return Footprint(ref="L3", value="10uH", lib_id=lib, uuid="", x=0.0, y=0.0, rot=0.0, side="F", locked=False, pads=pads, courtyard=[box(-a, -b, a, b)])


def test_a_real_part_is_offered_only_where_its_body_and_its_lands_fit():
    big = dict(package=dict(name="4030", body_mm=[4.0, 4.0, 3.1], lands_mm=[[1, -1.185, 0, .98, 3.4], [2, 1.185, 0, .98, 3.4]]))
    turned = dict(package=dict(name="4030", body_mm=[4.0, 4.0, 3.1], lands_mm=[[1, 0, -1.185, 3.4, .98], [2, 0, 1.185, 3.4, .98]]))
    own, small = _land(4.0, 4.0, 1.2, 1.0, 3.6), _land(3.2, 2.5, 1.4, 1.15, 2.7, "Inductor_SMD:L_1210_3225Metric")
    assert UP.fits(own, big) and UP.fits(own, turned)
    assert not UP.fits(small, big)                                              # 4 mm wide on the place of a 3.2 x 2.5 mm part
    assert not UP.fits(_land(4.0, 4.0, 1.2, 1.0, 3.6, drill=.8), big)            # leads, not lands
    assert not UP.fits(_land(12.0, 12.0, 4.95, 2.9, 5.4), big)                   # its body has room, its terminals reach no pad
    assert not UP.fits(own, dict(package=dict(name="4030", body_mm=[4.0, 4.0, 3.1])))                 # nothing shows its lands
    chip = dict(package=dict(name="0805 (2012 metric)", body_mm=[2.0, 1.25, 1.25]))
    assert UP.fits(_land(2, 1.25, .95, 1, 1.45, "C_0805_2012Metric"), chip) and not UP.fits(_land(2, 1.25, .95, 1, 1.45, "C_0603_1608Metric"), chip)
    cands = [dict(DCR=x) for x in (.03, .05, .08, .12)]
    e = UP._entry(ROW, cands, True, UP.judge(ROW, _price(.0713), cands, True), None, "mW_eq", 6.0, [small])
    assert e["meets"] == [] and "require DCR <= 71 mOhm" in e["lines"][-1] and "none is known to fit the footprint" in e["lines"][-1]


def test_the_question_names_the_parts_the_decision_the_fact_and_real_parts():
    cands = [dict(DCR=x) for x in (.03, .05, .08, .12)]
    got = UP.judge(ROW, _price(.0713), cands, True)
    e = UP._entry(ROW, cands, True, got, dict(I=1.234, source="cell:cell:buck:U1", holds=.7, assumed=True), "mW_eq", 6.0, [_land(4.9, 4.9, 1.8, 1.5, 4.0)])
    said = " ".join([e["remedy"], *e["lines"]])
    assert e["remedy"].startswith("which part are L3, L4 (10uH, L_4x4)?")
    for words in ("ASSUMED", "DCR 60 mOhm taken, 30 mOhm .. 120 mOhm possible", "holds for 50% of the possible parts", "DCR up to 71 mOhm",
                  "facts.parts.L3.mpn, facts.parts.L4.mpn", "facts.parts.L3.DCR_ohm", "at a load haslam assumed",
                  "require DCR <= 71 mOhm and saturation current (30 % drop) >= 1.3 A"):
        assert words in said, words
    from haslam.parts import generic as G
    assert e["meets"]
    for mpn in e["meets"]:
        r = next(x for x in G.rows("inductor") if x["mpn"] == mpn)
        assert r["inductance_uH"] == 10 and r["dcr_mohm"] <= 71 and r["isat_A"] >= 1.3
        assert r["side_mm"] <= 5.4


def test_a_capacitors_values_can_be_put_in_by_an_edit(tmp_path):
    nets = ["VIN", "GND"]
    fps = [_fp("C1", "10uF", C_LIB, 10, 10, [_pad("1", -1, 0, 1, "VIN"), _pad("2", 1, 0, 2, "GND")], 1)]
    b = _load(_board(tmp_path, nets, fps, []))
    bd = M.build(b)
    row, = UN.rows(bd, b)
    assert row["refs"] == ["C1"] and row["quantities"]["ESR"]["lo"] < row["quantities"]["ESR"]["typ"]
    e = next(x for x in bd.circuit.elems if x.name == "C1")
    C = e.par["C"]
    EV.apply_edit(bd, b, "model:C1:ESR=0.05:ESL=2e-9")
    f = 1e6
    assert e.z(2 * np.pi * f) == pytest.approx(.05 + 1j * (2 * np.pi * f * 2e-9 - 1 / (2 * np.pi * f * C)))
    EV.apply_edit(bd, b, "model:C1:k=0.5")
    assert e.par["C"] == pytest.approx(.5 * e.par["C_nominal"]) and e.par["ESR"] == .05
    with pytest.raises(ValueError):
        EV.apply_edit(bd, b, "model:C1:Q=3")


def test_class_values_of_one_subject_are_one_question_that_says_what_states_them():
    long = "a basis longer than eighty characters is given whole, for a word cut in its middle may read as another fact"
    qs = [dict(subject="cell:buck:U3", name="t_i_s", lo=1e-9, hi=1e-8, unit="s", basis=long),
          dict(subject="cell:buck:U3", name="C_sw_F", lo=1e-10, hi=3e-10, unit="F", basis="class range"),
          dict(subject="core:U2:+3V3", name="I_A", lo=.01, hi=.1, unit="A", basis="class value"),
          dict(subject="victim:crystal:U2.2", name="rx_budget_V", lo=.01, hi=.01, unit="V", basis="class value")]
    near = dict(id="pickup.peak", unit="V", values=[.9], reference=dict(value=1.0), scope=dict(source="core:U2:+3V3"))
    out = OB._questions(dict(questions=qs), {}, [near], [])
    assert [q["id"] for q in out] == ["Q-core:U2:+3V3", "Q-cell:buck:U3", "Q-more"]          # nearest to its limit first
    assert long in out[1]["ask"] and "ASSUMED" in out[1]["ask"] and "is it known" not in out[1]["ask"]
    assert out[1]["fields"] == ["facts.cells.cell:buck:U3.t_i_s"] and "No fact states C_sw_F" in out[1]["ask"]
    assert out[0]["fields"] == ["facts.parts.U2.core_I_A"] and "victim:crystal:U2.2" in out[2]["ask"]


def test_a_limit_the_corners_found_to_hang_on_a_part_is_asked_with_its_refs():
    """possible_parts: what haslam.excite.beliefs.Parts wrote on an observation of the share of the possible parts that keep its limit."""
    from types import SimpleNamespace as NS
    ob = dict(id="temp.junction", label="junction temperature of D1", possible_parts=dict(text="SS34 Diode_SMD:D_SMA", holds=.6))
    board = NS(footprints=[NS(ref=r, value="SS34", lib_id="Diode_SMD:D_SMA") for r in ("D2", "D1")] + [NS(ref="D3", value="SS14", lib_id="Diode_SMD:D_SMA")])
    e, = UP._drawn(dict(observations=[ob]), board)
    assert e["parts"] == ["D1", "D2"] and "holds for 60% of the possible parts" in e["lines"][1] and "facts.parts.D1.mpn" in e["lines"][2]


CAN = "Capacitor_SMD:CP_Elec_8x10"


def _can(tmp_path, value="100uF"):
    return _board(tmp_path, ["VIN", "GND"], [_fp("C1", value, CAN, 10, 10, [_pad("1", -3, 0, 1, "VIN"), _pad("2", 3, 0, 2, "GND")], 1)], [])


def test_a_can_known_by_its_footprint_is_asked_whether_it_is_a_polymer_one_and_the_answer_takes_effect(tmp_path):
    from haslam.intent import facts as F
    p = _can(tmp_path)

    def model(**said):
        b = F.board_of({"board": str(p), "named_parts": {"C1": said} if said else {}})
        bd = M.build(b)
        return b, bd, next(e for e in bd.circuit.elems if e.name == "C1")
    b, bd, was = model()
    row, = UN.rows(bd, b)
    each = row["ask"]["technology"]
    assert set(each) == {"polymer", "electrolytic"} and each["polymer"][1] < each["electrolytic"][1]
    q = row["quantities"]["ESR"]
    assert q["lo"] <= each["polymer"][0] and q["hi"] >= each["electrolytic"][1]
    cands, known = UP.candidates(row)
    got = dict(total=(1.0, 2.0), decides=[])
    e = UP._entry(row, cands, known, got, None, "mW_eq", 1.5, b.footprints)
    assert "polymer or aluminium electrolytic?" in e["remedy"] and any("facts.parts.C1.technology" in x for x in e["lines"])
    assert "facts.parts.C1.technology" in [n["field"] for n in e["decide"]["needs"]]
    for said in ("polymer", "electrolytic"):
        b, bd, now = model(technology=said)
        lo, hi = now.par["ranges"].get("ESR", (now.par["ESR"],) * 2)
        assert (lo, hi) == pytest.approx(each[said])                              # what the question promised
        assert not any(r["ask"].get("technology") for r in UN.rows(bd, b))        # and it is not asked again
    assert model(technology="polymer")[2].par["ESR"] < was.par["ESR"]


def _said(b, ref, **facts):
    from haslam.intent import facts as F
    F.name_parts(b, {"parts": {ref: facts}})
    return M.build(b)


def test_a_stated_technology_holds_over_the_boards_text_and_the_contradiction_is_told(tmp_path):
    ESR = lambda value, **f: next(e for e in _said(_load(_can(tmp_path, value)), "C1", **f).circuit.elems if e.name == "C1").par["ESR"]       # noqa: E731
    assert ESR("100uF polymer", technology="electrolytic") == ESR("100uF", technology="electrolytic") > 2 * ESR("100uF polymer")
    told = [a for a in _said(_load(_can(tmp_path, "100uF polymer")), "C1", technology="electrolytic").assumptions if a.startswith("C1: facts.parts.C1.technology")]
    assert len(told) == 1 and "own text says aluminium polymer" in told[0] and "the fact is taken" in told[0]
    assert not any("the fact is taken" in a for a in _said(_load(_can(tmp_path, "100uF polymer")), "C1", technology="polymer").assumptions)
    for text, told in (("100nH RF", False), ("100nH air core", True)):
        bd = _said(_load(_choke(tmp_path, (text,))), "L1", technology="magnetic core")
        assert bd.inductors["L1"].get("Isat") and any("own text says no magnetic core" in a for a in bd.assumptions) == told
    bd = _said(_load(_can(tmp_path, "10SVPC270M")), "C1", technology="electrolytic")                       # a record's own values stand
    assert any("(record 10SVPC270M): the record is taken" in a for a in bd.assumptions)
    assert next(e for e in bd.circuit.elems if e.name == "C1").par["ESR"] == ESR("10SVPC270M")


def test_a_technology_that_parts_of_the_kind_do_not_have_is_an_error(tmp_path):
    from haslam.intent import facts as F
    with pytest.raises(F.FactsError, match="does not fit"):
        F.name_parts(_load(_can(tmp_path, "100uF X7R")), {"parts": {"C1": {"technology": "polymer"}}})
    for board, ref, tech in ((_can, "C1", "magnetic core"), (_choke, "L1", "polymer")):
        with pytest.raises(F.FactsError, match=f"parts.{ref}.technology is '{tech}'"):
            _said(_load(board(tmp_path)), ref, technology=tech)


@pytest.mark.parametrize("value, facts, record, says", (("XAL4020-222MEC", {}, "XAL4020-222MEC", "magnetic core"), ("SDWL2012C2R2JSTF", {}, "SDWL2012C2R2JSTF", "no magnetic core"),
                                                        ("2.2uH", {"mpn": "XAL4020-222MEC"}, "XAL4020-222MEC", "magnetic core"),
                                                        ("XAL4020-222MEC", {"mpn": "SDWL2012C2R2JSTF"}, "SDWL2012C2R2JSTF", "no magnetic core")))
def test_a_technology_against_an_inductors_record_is_told_and_the_record_taken(tmp_path, value, facts, record, says):
    other = {"magnetic core": "no magnetic core", "no magnetic core": "magnetic core"}[says]
    bd = _said(_load(_choke(tmp_path, (value,))), "L1", technology=other, **facts)
    told = [a for a in bd.assumptions if "technology is" in a]
    assert len(told) == 1 and f"says {says} (record {record}): the record is taken" in told[0] and "the fact is taken" not in told[0]
    assert f"record {record}" in bd.inductors["L1"]["basis"]
    assert not any("technology is" in a for a in _said(_load(_choke(tmp_path, (value,))), "L1", technology=says, **facts).assumptions)


def test_a_semiconductor_that_a_p_channel_mosfet_does_not_have_is_an_error():
    from types import SimpleNamespace as NS
    from haslam.intent import facts as F
    say = lambda value, tech: F.part_words(NS(ref="Q1", value=value, lib_id="Package_TO_SOT_SMD:SOT-23", fields={}), {"technology": tech})    # noqa: E731
    for value in ("Q_PMOS_GSD", "AO3401A"):
        for tech in ("GaN", "SiC"):
            with pytest.raises(F.FactsError, match="P-channel MOSFET.*does not fit"):
                say(value, tech)
        assert say(value, "silicon") == ("silicon", "")
    assert say("Q_NMOS_GSD", "GaN") == ("GaN", "")
    assert "silicon (record AO3400A): the record is taken" in say("AO3400A", "SiC")[1]


def test_a_stated_rating_that_the_board_contradicts_is_an_error(tmp_path):
    from haslam.intent import facts as F
    b = _load(_can(tmp_path, "100uF polymer"))
    with pytest.raises(F.FactsError, match="none of"):
        F.name_parts(b, {"parts": {"C1": {"technology": "wet"}}})
    b = _load(_choke(tmp_path, ("10uH 3A",)))
    with pytest.raises(F.FactsError, match="own text says 3 A"):
        F.name_parts(b, {"parts": {"L1": {"rated_A": 2.0}}})
    assert F.name_parts(b, {"parts": {"L1": {"rated_A": 3.0}}}) == {"L1": {"rated_A": 3.0}}


def test_a_small_mosfet_is_asked_for_its_rated_current_and_the_answer_takes_effect():
    """A switch known by its package alone: its rated current (haslam.excite.generics: r_on and C_oss of parts of that rating) is the fact
    beside the part number; with it stated the ledger holds other values and asks for the part number only."""
    from haslam.excite import params as PA
    from haslam.excite.beliefs import Ledger
    from types import SimpleNamespace as NS
    st = {"id": "cell:buck:Q1", "kind": "commutation_cell", "class": "buck", "rail": "VIN", "vout": "OUT", "controller": "q1", "loop": [],
          "excite": {"V": 12.0, "I": 0.3, "f_sw_Hz": 5e5, "t_sw_ns": 5.0}}
    brief = {"structures": [st], "nets": {"VIN": {"volts": 12.0}, "OUT": {"volts": 3.3}},
             "parts": {"q1": {"ref": "Q1", "value": "NMOS", "lib_id": "Package_TO_SOT_SMD:SOT-23", "kind": "transistor"}}}
    src = NS(meta={"cell": st["id"], "cls": "buck", "bus": "VIN"}, name=f"cell:{st['id']}", kind="cell")

    def ask(intent):
        L = Ledger()
        P = PA.cell(L, src, brief, None, intent, EV.part_texts(brief, intent)["Q1"])
        qs = [q for q in EV._questions(L, None, None, brief, intent) if q["name"] in ("C_sw_F", "R_on_ohm")]
        return P, OB._questions(dict(questions=qs), {}, [], [])[0]
    was, q = ask(None)
    assert q["fields"] == ["facts.parts.Q1.mpn", "facts.parts.Q1.rated_A"] and "rated current" in q["ask"]
    now, q2 = ask({"parts": {"Q1": {"rated_A": 0.3}}})
    assert now["C_sw"].typ < was["C_sw"].typ / 2 and "R_on" in now and "R_on" not in was      # a 0.3 A part is small, and its R_on is known now
    assert q2["fields"] == ["facts.parts.Q1.mpn"]
    e, = UP._drawn(dict(observations=[dict(id="temp.junction", label="junction temperature of Q1",
                                           possible_parts=dict(text="NMOS Package_TO_SOT_SMD:SOT-23", holds=.4))]),
                   NS(footprints=[NS(ref="Q1", value="NMOS", lib_id="Package_TO_SOT_SMD:SOT-23")]))
    assert "facts.parts.Q1.rated_A" in [n["field"] for n in e["decide"]["needs"]] and "rated current" in e["lines"][-1]


def test_a_second_call_starts_from_the_boards_own_fields():
    """A part number or a rating of an earlier call must not stay on the part when the facts no longer state it."""
    from haslam.intent import facts as F
    own = {"MPN": "OLD-1", "Comment": "as drawn"}
    fp = SimpleNamespace(ref="L1", value="10u", lib_id="L_0805", fields=dict(own), pads=[])
    b = SimpleNamespace(footprints=[fp])
    F.name_parts(b, {"parts": {"L1": {"mpn": "NEW-2", "rated_A": 3.0}}})
    assert fp.fields["MPN"] == "NEW-2" and fp.fields["Comment"] != own["Comment"]
    F.name_parts(b, {"parts": {"L1": {"rated_A": 2.0}}})
    assert fp.fields["MPN"] == "OLD-1" and fp.fields["Comment"].count("A") == 1
    F.name_parts(b, {})
    assert fp.fields == own


def test_an_inductors_open_core_is_asked_and_the_answer_takes_effect(tmp_path):
    """100 nH in 0603 is a power inductor or an RF coil: the question names both with what the circuit takes for each. 10 uH is not asked."""
    from haslam.intent import facts as F
    from haslam.parts import generic as G
    if not G.estimate("inductor", "dcr_mohm", dict(inductance_uH=.1, side_mm=1.13), G.COIL):
        pytest.skip("the library has no coils without a magnetic core")
    p = _choke(tmp_path, ("100nH",))
    p.write_text(p.read_text().replace(L_LIB, "Inductor_SMD:L_0603_1608Metric"))

    def model(**said):
        b = F.board_of({"board": str(p), "named_parts": {"L1": said} if said else {}})
        bd = M.build(b)
        return b, bd, bd.inductors["L1"]
    b, bd, was = model()
    row, = UN.rows(bd, b)
    each = row["ask"]["technology"]
    assert each["no magnetic core"][0] > each["magnetic core"][0] and was["lo"] < each["no magnetic core"][0]
    cands, known = UP.candidates(row)
    e = UP._entry(row, cands, known, dict(total=(1.0, 2.0), decides=[]), None, "mW_eq", 1.5, b.footprints)
    assert "with a magnetic core or without?" in e["remedy"] and "facts.parts.L1.technology" in [n["field"] for n in e["decide"]["needs"]]
    for said in G.KINDS["inductor"]:
        b, bd, now = model(technology=said)
        assert (now["lo"], now["hi"]) == pytest.approx(each[said]) and not any(r["ask"].get("technology") for r in UN.rows(bd, b))
    b = _load(_choke(tmp_path))
    assert not UN.rows(M.build(b), b)[0]["ask"].get("technology")


def test_a_mosfets_semiconductor_is_asked_where_its_voltage_leaves_it_open():
    low, high = (UN.settled_by("Q1", f"{v} N-MOSFET Package_TO_SOT_SMD:SOIC-8_3.9x4.9mm_P1.27mm") for v in ("30V", "650V"))
    if not high:
        pytest.skip("the library has no comparable 650 V parts")
    assert "facts.parts.Q1.technology" in high and "facts.parts.Q1.technology" not in low
    brief = {"parts": {"q": {"ref": "Q1", "value": "650V N-MOSFET", "lib_id": "Package_TO_SOT_SMD:SOIC-8_3.9x4.9mm_P1.27mm"}}}
    said = EV.part_texts(brief, {"parts": {"Q1": {"technology": "GaN"}}})["Q1"]
    assert "facts.parts.Q1.technology" not in UN.settled_by("Q1", said) and UN.generics._asked(said, UN.G.library.ROOT)[1] == "N-channel GaN"


def test_a_part_whose_record_leaves_its_esr_out_is_not_asked_for_its_number(tmp_path):
    """The number is known; the question names the record and what it lacks."""
    from haslam.parts import generic as G
    r = next((r for r in G.rows("capacitor") if r["same"] == "class 2" and not r.get("esr_mohm") and re.match(r"0402B", r["mpn"])), None)
    if r is None:
        pytest.skip("every record states its ESR")
    b = _load(_board(tmp_path, ["VIN", "GND"], [_fp("C1", r["mpn"], "Capacitor_SMD:C_0402_1005Metric", 10, 10, [_pad("1", -.5, 0, 1, "VIN"), _pad("2", .5, 0, 2, "GND")], 1)], []))
    row, = UN.rows(M.build(b), b)
    assert row["ask"]["record"] == r["mpn"] and set(row["ask"]["quantities"]) == set(row["quantities"]) and "ESR" in row["quantities"]
    cands, known = UP.candidates(row)
    e = UP._entry(row, cands, known, dict(total=(1.0, 2.0), decides=[]), None, "mW_eq", 1.5, b.footprints)
    assert r["mpn"] in e["remedy"] and "whose record states no" in e["remedy"] and "The board does not say" not in e["remedy"]


def test_a_question_tells_a_basis_once_and_without_addresses_and_counts():
    from haslam.intent import objective as O
    sheet = "C_oss 24-88 pF (Acme datasheet https://acme.example/x.pdf (coss_pF p. 5)); generic diode: from area_mm2 12.6 by 401 records of 199 series, 22 near (acme 6, 14 more); its part number, or `x` in its value, settles it"
    qs = [dict(subject="cell:buck:Q1", name=n, lo=1.0, hi=2.0, unit="F", basis=sheet, settled_by=["facts.parts.Q1.mpn"]) for n in ("C_sw_F", "R_on_ohm")]
    ask = O._prior_question("cell:buck:Q1", qs)["ask"]
    assert "http" not in ask and "records" not in ask and "in its value" not in ask and ask.count("from area_mm2 12.6") == 1
    assert "(coss_pF p. 5)" in ask and "R_on_ohm 1 .. 2 F (as C_sw_F)" in ask and "facts.parts.Q1.mpn" in ask and qs[0]["basis"] == sheet
