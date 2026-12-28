# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.intent: the objective a board is held to comes from its intent; the evaluator only measures."""
import pytest

from haslam.excite import harm as HA
from haslam.excite import quantity as QT
from haslam.intent import objective as OB
from haslam.intent import units as U

# a converter section (cell U3 with L1, C1 on SW and VIN) and a GNSS section (U7 with its RF_IN net)
BRIEF = {"parts": {"u3": {"ref": "U3"}, "l1": {"ref": "L1"}, "c1": {"ref": "C1"}, "u7": {"ref": "U7"},
                   "j1": {"ref": "J1"}, "j2": {"ref": "J2"}},
         "structures": [{"id": "cell:buck:U3", "kind": "commutation_cell", "controller": "u3", "inductor": "l1",
                         "input_caps": ["c1"], "sw": "SW"},
                        {"id": "victim:analog:U7", "kind": "victim", "ic": "u7", "nets": ["RF_IN"]}]}


def _ob(id_, unit, values, u=None, ref=None, **scope):
    return dict(id=id_, unit=unit, values=values, u=u or [0.0] * len(values), scope=scope,
                reference=dict(value=ref, basis="old bound"), label=f"{id_} {scope.get('observer', '')}")


def _ev(loss_W, pickup_V, cm_V=1e-3):
    n = len(loss_W)
    return {"board": "synthetic", "total": {"complete": True}, "questions": [], "observations": [
        _ob("loss.copper", "W", loss_W, u=[x / 0.036 for x in loss_W], ref=0.036, kind="dc_loss", nets=["VIN"]),
        _ob("pickup.peak", "V", pickup_V, u=[x / 0.01 for x in pickup_V], ref=0.01, kind="victim",
            observer="victim:analog:U7.3", source="cell:buck:U3", from_struct="cell:buck:U3", from_parts=["U3"],
            from_nets=["SW"], to_parts=["U7"], to_nets=["RF_IN"]),
        dict(_ob("cable_cm.v", "V", [cm_V] * n, kind="cm", observer="cm:J1-J2", source="cell:buck:U3",
                 from_struct="cell:buck:U3", connectors=["J1", "J2"]), f_Hz=[1e8] * n)]}


WIDE = _ev([0.037] * 5, [0.004] * 5)        # wide traces: low loss, more pickup
THIN = _ev([0.128] * 5, [0.001] * 5)        # thin traces: 3.5x the loss, less pickup


def test_with_no_intent_only_copper_loss_is_priced():
    a, b = OB.evaluate(WIDE, None, BRIEF), OB.evaluate(THIN, None, BRIEF)
    assert a["tiers"]["cost"] == pytest.approx(37.0) and b["tiers"]["cost"] == pytest.approx(128.0)
    assert OB.key(a) < OB.key(b)
    assert {u["obs"] for u in a["unclaimed"]} == {"pickup.peak", "cable_cm.v"}       # reported, not priced
    assert any(q["id"] == "Q-cables" for q in a["questions"])


def test_a_contract_between_sections_can_reverse_the_ranking():
    it = {"terms": [{"id": "C1", "tier": "limit", "obs": "pickup.peak",
                     "where": {"from": "cell:buck:U3", "to": "victim:analog:U7"}, "max": "2 mV",
                     "rate": "100 mW_eq/mV", "why": "the GNSS front end must not see the buck"}]}
    a, b = OB.evaluate(WIDE, it, BRIEF), OB.evaluate(THIN, it, BRIEF)
    c1 = next(r for r in a["terms"] if r["id"] == "C1")
    assert c1["met"] is False and c1["contribution"] == pytest.approx(200.0)     # 2 mV over at 100 per mV
    assert next(r for r in b["terms"] if r["id"] == "C1")["met"] is True
    assert OB.key(b) < OB.key(a)


def test_a_boundary_term_does_not_match_the_wrong_direction():
    it = {"terms": [{"id": "C1", "tier": "report", "obs": "pickup.peak",
                     "where": {"from": "victim:analog:U7", "to": "cell:buck:U3"}, "why": "reverse"}]}
    assert next(r for r in OB.evaluate(WIDE, it, BRIEF)["terms"] if r["id"] == "C1")["matched"] == 0


def test_unobserved_hard_requirement_cannot_appear_complete():
    contract = {"terms": [dict(id="H", tier="hard", obs="overshoot.peak",
                               where={"part":"U9"}, max="5 V", why="absolute maximum")]}
    result = OB.evaluate(WIDE, contract, BRIEF)
    assert not result["complete"] and result["unmatched_hard"] == ["H"]
    assert "H" in result["incomplete_terms"] and "H" not in OB.common_terms([result])
    assert OB.key(result)[0] == float("inf")
    assert OB.key(result, OB.common_terms([result]))[0] == 0


def test_a_hard_violation_outranks_any_cost():
    it = {"terms": [{"id": "H1", "tier": "hard", "obs": "loss.copper", "max": "50 mW", "why": "thermal budget"}]}
    a, b = OB.evaluate(WIDE, it, BRIEF), OB.evaluate(THIN, it, BRIEF)
    assert a["tiers"]["hard"] == 0 and b["tiers"]["hard"] > 0 and OB.key(a) < OB.key(b)


def test_a_min_bound_is_judged_at_its_lowest_corner():
    """'worst' for a min bound is the smallest corner (max judged it at its best: 50/10/90 mV against
    min 40 mV read 90 mV, met)."""
    ev = {"board": "synthetic", "total": {"complete": True}, "questions": [],
          "observations": [_ob("drop.rail", "V", [0.050, 0.010, 0.090], kind="dc_drop", rail="+3V3")]}
    st = OB.evaluate(ev, {"terms": [{"id": "T1", "tier": "hard", "obs": "drop.rail", "min": "40 mV", "why": "w"}]}, BRIEF)
    t1 = next(r for r in st["terms"] if r["id"] == "T1")
    assert t1["met"] is False and st["tiers"]["hard"] > 0
    assert OB._agg([5.0, 1.0, 9.0, 3.0, 7.0], "cvar20", "min") == 1.0
    assert OB._agg([5.0, 1.0, 9.0, 3.0, 7.0], "cvar20") == 9.0


def test_an_evaluation_without_observations_has_no_score():
    """Missing data is not zero harm: an evaluation with no observations (haslam.excite.wideband's) ranked
    as perfect (0, 0)."""
    st = OB.evaluate({"board": "synthetic", "total": {"complete": True}, "harms": [{"u": 9.0}]}, None, BRIEF)
    assert st["tiers"] is None and OB.key(st) == (float("inf"), float("inf"))


def test_a_db_limit_on_a_log_unit_observation_is_not_converted_twice():
    ev = {"board": "synthetic", "total": {"complete": True}, "questions": [],
          "observations": [_ob("emission.cable_E", "dBuV/m", [30.0, 36.0], kind="cm", connectors=["J1"])]}
    st = OB.evaluate(ev, {"terms": [{"id": "E1", "tier": "hard", "obs": "emission.cable_E", "max": "40 dB",
                                     "why": "w"}]}, BRIEF)
    e1 = next(r for r in st["terms"] if r["id"] == "E1")
    assert e1["met"] is True and e1["value"].startswith("36")


def test_declared_cables_turn_common_mode_into_a_field_at_10_m():
    it = {"environment": {"cables": [{"connector": "J1", "length_m": 1.5}]},
          "terms": [{"id": "E1", "tier": "limit", "obs": "emission.cable_E", "max": "30 dBuV/m", "rate": "5 mW_eq/dB",
                     "source": "CISPR 32 class B"}]}
    st = OB.evaluate(WIDE, it, BRIEF)
    e1 = next(r for r in st["terms"] if r["id"] == "E1")
    # 1.5 m at 100 MHz is past the cable's resonance (knee 120 / (1.257e-6 x 1.5) = 64 MHz): the half-wave
    # dipole's 2 x 60 I / r, not Ott's short-cable 1.26e-6 f l I / r (which would read 42.0 dBuV/m)
    # the 1 mV is the harmonic's peak amplitude: the receiver reads its field 3 dB lower (RMS)
    E = U.to_log(2 * 60 * (1e-3 / 150) / 10 / 2 ** 0.5, "dBuV/m")
    assert e1["value"].startswith(f"{E:.4g}") and e1["met"] == (E <= 30)
    assert not any(q["id"] == "Q-cables" for q in st["questions"])


def test_legacy_profile_reproduces_the_evaluators_sum():
    st = OB.evaluate(THIN, {"defaults": "legacy/u"}, BRIEF)
    tot = [sum(HA.phi(o["u"][c]) for o in THIN["observations"]) for c in range(5)]
    assert st["tiers"]["cost"] == pytest.approx(HA.robust(tot)[0], abs=0.01)
    # a switch node within the switch's rating (u <= 1) adds nothing, beyond it only the excess
    for u, more in ((0.9, 0.0), (1.0, 0.0), (1.5, 0.5 + 4 * 0.5 ** 2)):
        ev = dict(THIN, observations=THIN["observations"] + [dict(_ob("overshoot.peak", "V", [5.0] * 5, kind="overshoot"), u=[u] * 5, u_scale="rating")])
        assert OB.evaluate(ev, {"defaults": "legacy/u"}, BRIEF)["tiers"]["cost"] == pytest.approx(HA.robust(tot)[0] + more, abs=0.01)
        # an evaluation from before that scale (no u_scale) keeps its price: u is then the ring over the headroom to 0.85 of the rating
        del ev["observations"][-1]["u_scale"]
        assert OB.evaluate(ev, {"defaults": "legacy/u"}, BRIEF)["tiers"]["cost"] == pytest.approx(HA.robust(tot)[0] + HA.phi(u), abs=0.01)


@pytest.mark.parametrize("term, says", [
    ({"id": "X", "tier": "limit", "obs": "drop.rail", "max": "27 mV", "why": "w"}, "needs a 'rate'"),
    ({"id": "X", "tier": "cost", "obs": "loss.copper", "rate": "1 mW_eq/mV", "why": "w"}, "per V"),
    ({"id": "X", "tier": "hard", "obs": "loss.copper", "max": "50 mQ", "why": "w"}, "unit 'mQ' unknown"),
    ({"id": "X", "tier": "report", "obs": "ripple", "why": "w"}, "matches no kind"),
    ({"id": "X", "tier": "report", "obs": "loss.copper"}, "say why"),
    ({"id": "X", "tier": "report", "obs": "pickup.peak", "where": {"to": "radio"}, "why": "w"}, "names no section"),
])
def test_errors_say_how_to_fix_them(term, says):
    with pytest.raises((OB.IntentError, U.UnitError)) as e:
        OB.evaluate(WIDE, {"terms": [term]}, BRIEF)
    assert says in str(e.value)


def test_the_copper_policy_widens_with_current_and_follows_the_area_knob():
    from haslam.intent import route as IR
    ladder = (0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5, 2.0, 2.5, 3.0)
    p = IR.Policy({})                                     # neutral/1: copper loss at 1 mW_eq/mW
    w = [p.width("VIN", [i] * 5, 0.035, 0.2, ladder, 0.2, None)[0] for i in (0.05, 0.3, 1.0)]
    assert w[0] == 0.2 and w[0] < w[1] < w[2]
    # w* = sqrt(k rho / (t a)): four times the area cost halves the width
    q = IR.Policy({"knobs": {"route.area_cost": 4 * IR.AREA_COST}})
    assert q.width("VIN", [0.3] * 5, 0.035, 0.2, ladder, 0.2, None)[0] < w[1]
    # a heating limit floors the width at IPC-2221's
    h = IR.Policy({"terms": [{"id": "H", "tier": "hard", "obs": "heat.track", "max": "5 K", "why": "w"}],
                   "knobs": {"route.area_cost": 100}})
    from haslam.route.critical_physics import ipc2221_width
    assert h.width("VIN", [2.0] * 5, 0.035, 0.2, ladder, 0.2, None)[0] >= ipc2221_width(2.0, 5, 0.035)


def _open(ev, missing):
    """The same evaluation with some sources not computed (open copper), their observations absent."""
    ev = dict(ev, total={"complete": False, "not_computed": list(missing)})
    drop = {"dc"} & set(missing)
    ev["observations"] = [o for o in ev["observations"]
                          if not (o["id"] in OB.DC_KINDS and drop) and o["scope"].get("source") not in missing]
    return ev


def test_an_open_source_leaves_only_the_terms_it_feeds_unpriced():
    it = {"terms": [{"id": "T1", "tier": "cost", "obs": "loss.copper", "rate": "1 mW_eq/mW", "why": "loss"},
                    {"id": "T2", "tier": "limit", "obs": "pickup.peak", "max": "2 mV", "rate": "10 mW_eq/mV", "why": "fb"}]}
    st = OB.evaluate(_open(WIDE, ["dc"]), it, BRIEF)
    rows = {r["id"]: r for r in st["terms"]}
    assert rows["T1"]["incomplete"] and rows["T1"]["not_computed"] == ["dc"]
    assert not rows["T2"].get("incomplete") and rows["T2"]["contribution"] == pytest.approx(20.0)
    assert st["tiers"]["cost"] == 0.0 and st["tiers"]["limit"] == pytest.approx(20.0)   # loss not read as zero cost:
    assert st["incomplete_terms"] == ["T1"] and "T1" in st["why_incomplete"]            # it is listed as missing


def test_a_term_scoped_to_other_sources_stays_complete():
    it = {"terms": [{"id": "T2", "tier": "cost", "obs": "pickup.peak", "where": {"source": "cell:*"},
                     "rate": "10 mW_eq/mV", "why": "fb"},
                    {"id": "T3", "tier": "cost", "obs": "pickup.peak", "rate": "10 mW_eq/mV", "why": "any"}]}
    st = OB.evaluate(_open(WIDE, ["clk:SCK"]), it, BRIEF)
    rows = {r["id"]: r for r in st["terms"]}
    assert not rows["T2"].get("incomplete")
    assert rows["T3"]["incomplete"] and rows["T3"]["not_computed"] == ["clk:SCK"]


def test_layouts_are_compared_only_on_the_terms_all_of_them_computed():
    it = {"terms": [{"id": "T1", "tier": "cost", "obs": "loss.copper", "rate": "1 mW_eq/mW", "why": "loss"},
                    {"id": "T2", "tier": "cost", "obs": "pickup.peak", "rate": "10 mW_eq/mV", "why": "fb"}]}
    a, b = OB.evaluate(WIDE, it, BRIEF), OB.evaluate(_open(THIN, ["dc"]), it, BRIEF)
    common = OB.common_terms([a, b])
    assert common == {"T2"}
    assert OB.key(b, common) < OB.key(a, common)          # THIN picks up less; its loss is not counted for either


def test_part_temperatures_in_celsius_meet_limits_in_celsius():
    ev = {"board": "synthetic", "total": {"complete": True}, "questions": [], "observations": [
        _ob("temp.junction", "C", [80.0, 130.0], kind="heat", observer="heat:U3", source="dc", parts=["U3"]),
        _ob("loss.part", "W", [0.2, 0.3], kind="part_loss", observer="loss:U3", source="dc", parts=["U3"])]}
    it = {"terms": [{"id": "T0", "tier": "hard", "obs": "temp.junction", "where": {"part": ["U3"]}, "max": "125 C",
                     "why": "rating"},
                    {"id": "M0", "tier": "limit", "obs": "temp.junction", "where": {"part": ["U3"]}, "max": "105 C",
                     "rate": "2 mW_eq/C", "why": "margin"},
                    {"id": "P2", "tier": "cost", "obs": "loss.part", "rate": "1 mW_eq/mW", "agg": "worst", "why": "loss"}]}
    st = OB.evaluate(ev, it, BRIEF)
    rows = {r["id"]: r for r in st["terms"]}
    assert rows["T0"]["met"] is False and st["tiers"]["hard"] > 0          # 130 C over 125 C: a hard violation
    assert rows["M0"]["contribution"] == pytest.approx(2 * 25.0)          # 25 K over the margin at 2 mW_eq/C
    assert rows["T0"]["value"] == "130 C"
    assert rows["P2"]["contribution"] == pytest.approx(300.0)


def test_a_dc_band_gap_also_leaves_temperatures_and_part_losses_unpriced():
    it = {"terms": [{"id": "T0", "tier": "hard", "obs": "temp.junction", "max": "125 C", "why": "rating"},
                    {"id": "P4", "tier": "cost", "obs": "loss.loop_ac", "rate": "1 mW_eq/mW", "why": "loop"}]}
    st = OB.evaluate(_open(WIDE, ["dc"]), it, BRIEF)
    rows = {r["id"]: r for r in st["terms"]}
    assert rows["T0"]["incomplete"] and not rows["P4"].get("incomplete")


def test_an_implausible_observation_is_priced_at_its_cap_for_every_layout():
    """haslam.excite flags supply noise beyond half its rail; haslam.intent prices it clipped at that cap, so two
    layouts past the cap price alike (left unpriced, the worse one escaped its term); the status lists it."""
    from haslam.excite import observe as O
    sup = O.Observer("supply:IC1:PWRSTAT", "supply", "a", "g", bound=0.165, meta=dict(ref="IC1", rail="PWRSTAT", V=3.3))
    ok = O.Observer("supply:U2:VBAT", "supply", "a", "g", bound=0.185, meta=dict(ref="U2", rail="VBAT", V=3.7))
    assert O.implausible(sup, [0.5, 15.2]) and O.implausible(ok, [0.05, 0.2]) is None
    src = O.Observer("core:IC1:PWRSTAT", "core", "a", "g")
    it = {"terms": [{"id": "S1", "tier": "limit", "obs": "supply.peak", "max": "0.1 V", "rate": "100 mW_eq/V", "why": "test"}]}
    costs = []
    for peak in (15.2, 4.0):                       # two layouts, both past the 1.65 V cap
        ev = _ev([0.037] * 2, [0.004] * 2)
        bad = O.observation(type("BD", (), {"pads_of": {}})(), sup, src, [0.5, peak], [0.0, 0.0])
        assert bad["implausible"] and bad["cap_V"] == pytest.approx(1.65)
        ev["observations"].append(bad)
        st = OB.evaluate(ev, it, BRIEF)
        s1 = next(r for r in st["terms"] if r["id"] == "S1")
        assert s1["matched"] == 1 and s1["contribution"] > 0
        assert st["implausible"][0]["label"] == bad["label"] and st["implausible"][0]["capped_at"] == pytest.approx(1.65)
        costs.append(s1["contribution"])
    assert costs[0] == pytest.approx(costs[1])
    # an evaluation from before cap_V: the cap is read from the reason (half of the 3.3 V rail)
    ev = _ev([0.037] * 2, [0.004] * 2)
    old = O.observation(type("BD", (), {"pads_of": {}})(), sup, src, [0.5, 15.2], [0.0, 0.0])
    old.pop("cap_V")
    ev["observations"].append(old)
    s1 = next(r for r in OB.evaluate(ev, it, BRIEF)["terms"] if r["id"] == "S1")
    assert s1["contribution"] == pytest.approx(costs[0])


def test_the_copper_policy_floors_inner_layers_at_the_internal_ipc_width():
    """The policy's IPC-2221 floor used the external k on every layer: an inner hop came out at
    the outer width (0.30 mm for 1 A at 10 K, where the inner layer needs 0.78 mm)."""
    from types import SimpleNamespace

    from haslam.em.pnr import PhysRouter
    from haslam.intent import route as IR
    from haslam.route.critical_physics import ipc2221_width
    ladder = (0.2, 0.3, 0.5, 0.8, 1.0, 1.5)
    h = IR.Policy({"terms": [{"id": "H", "tier": "hard", "obs": "heat.track", "max": "10 K", "why": "w"}],
                   "knobs": {"route.area_cost": 100}})
    out = h.width("VIN", [1.0] * 5, 0.035, 0.2, ladder, 0.2, None)[0]
    inn = h.width("VIN", [1.0] * 5, 0.035, 0.2, ladder, 0.2, None, internal=True)[0]
    assert out < ipc2221_width(1.0, 10, 0.035, internal=True) <= inn
    # the router passes the hop's layer: inner layers get the internal k
    r = object.__new__(PhysRouter)
    r.policy, r.WIDTHS = h, ladder
    r.layer_names = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    r.mesh = SimpleNamespace(layers=[SimpleNamespace(t=0.035)] * 4)
    r.sp = SimpleNamespace(width_limits=lambda n, l: (0.2, 0.25, None), clamp_width=lambda n, l, w: w,
                           _generic_need=lambda *a: 0.2)
    assert r._intent_width("VIN", "F.Cu", 0.2, [1.0] * 5)[0] == out
    assert r._intent_width("VIN", "In1.Cu", 0.2, [1.0] * 5)[0] == inn


DROP = {"board": "synthetic", "total": {"complete": True}, "questions": [],
        "observations": [_ob("drop.rail", "V", [0.050] * 3, kind="dc_drop", rail="+3V3", load="U5", parts=["U5"],
                             nets=["+3V3"])]}


def test_an_observation_is_priced_by_its_most_specific_term_only():
    """Specificity (intent-driven-objectives.md §5): a board-wide drop cost and a +3V3 one at the same rate
    priced the drop twice (100 instead of 50)."""
    it = {"terms": [{"id": "B", "tier": "cost", "obs": "drop.rail", "rate": "1 mW_eq/mV", "why": "w"},
                    {"id": "R", "tier": "cost", "obs": "drop.rail", "where": {"rail": "+3V3"}, "rate": "1 mW_eq/mV",
                     "why": "w"}]}
    st = OB.evaluate(DROP, it, BRIEF)
    assert st["tiers"]["cost"] == pytest.approx(50.0)
    b = next(r for r in st["terms"] if r["id"] == "B")
    assert b["matched"] == 0 and b["overridden_by"] == ["R"]


def test_terms_of_other_tiers_or_sides_do_not_compete():
    it = {"terms": [{"id": "Lo", "tier": "limit", "obs": "drop.rail", "min": "10 mV", "rate": "1 mW_eq/mV", "why": "w"},
                    {"id": "Hi", "tier": "limit", "obs": "drop.rail", "max": "40 mV", "rate": "1 mW_eq/mV", "why": "w"},
                    {"id": "H", "tier": "hard", "obs": "drop.rail", "max": "60 mV", "why": "w"}]}
    st = OB.evaluate(DROP, it, BRIEF)
    assert all(r["matched"] == 1 for r in st["terms"] if r["id"] in ("Lo", "Hi", "H"))
    assert st["tiers"]["limit"] == pytest.approx(10.0)


def test_equal_specificity_overlap_is_an_error_naming_both_terms():
    it = {"terms": [{"id": "A", "tier": "cost", "obs": "drop.rail", "where": {"rail": "+3V3"}, "rate": "1 mW_eq/mV",
                     "why": "w"},
                    {"id": "B", "tier": "cost", "obs": "drop.*", "where": {"load": "U5"}, "rate": "2 mW_eq/mV",
                     "why": "w"}]}
    with pytest.raises(OB.IntentError, match=r"\['A', 'B'\]"):
        OB.evaluate(DROP, it, BRIEF)


def test_a_drop_limit_costs_the_router_nothing_until_it_is_exceeded():
    """'Limits have epsilon-constraint semantics: once met they cost nothing' (§6). k_R charged a drop limit's
    rate on every net, whatever its bound or its where.load (2000 per V.A on an unrelated signal net)."""
    from haslam.intent import route as IR
    lim = {"id": "T2", "tier": "limit", "obs": "drop.rail", "where": {"load": "U5"}, "max": "27 mV",
           "rate": "2 mW_eq/mV", "why": "w"}
    p, base = IR.Policy({"terms": [lim]}), IR.Policy({})
    for net in ("+5V", "SOME_SIGNAL"):
        assert p.k_R(net, [1.0] * 3) == base.k_R(net, [1.0] * 3)
    # a cost on +5V's drop prices +5V's copper, not other nets'
    c = IR.Policy({"terms": [{k: v for k, v in dict(lim, id="C", tier="cost", where={"rail": "+5V"}).items() if k != "max"}]})
    assert c.k_R("+5V", [1.0] * 3)[0] > base.k_R("+5V", [1.0] * 3)[0]
    assert c.k_R("SOME_SIGNAL", [1.0] * 3) == base.k_R("SOME_SIGNAL", [1.0] * 3)
    # in physics routing the limit is priced by its excess at the load it names only
    ob = dict(loss=(0.0, 0.0, 1.0), drops=[("U5", "+5V", 0.0, 0.030, 0.0), ("U6", "+5V", 0.0, 0.040, 0.0)])
    assert p.dc_cost(ob) == pytest.approx(2000 * 0.003)
    assert p.dc_cost(dict(ob, drops=[("U5", "+5V", 0.0, 0.020, 0.0)])) == 0.0


def test_router_scopes_must_all_hold():
    from haslam.intent import route as IR
    t = {"id": "X", "where": {"rail": "+5V", "part": "U5"}}
    assert not IR._net_matches(t, "+5V", {})          # a part scope says nothing about a bare net
    assert IR._net_matches({"id": "Y", "where": {"rail": "+5*"}}, "+5V", {})
    assert IR._net_matches({"id": "Z"}, "ANY", {})


def test_section_edits_reject_unresolved_members_and_id_collisions():
    """§8: 'unresolved members come back as errors'. add accepted a typo'd part (its terms then matched
    nothing, silently), and rename onto an existing id dropped that section."""
    from haslam.intent import sections as SE
    brief = dict(BRIEF, nets={"SW": {}, "RF_IN": {}, "VIN": {}})
    secs = SE.from_brief(brief)
    with pytest.raises(SE.SectionError, match="U99_TYPO"):
        SE.apply(secs, {"add": [{"id": "x", "parts": ["U7", "U99_TYPO"]}]}, brief)
    with pytest.raises(SE.SectionError, match="NO_SUCH_NET"):
        SE.apply(secs, {"add": [{"id": "x", "nets": ["NO_SUCH_NET"]}]}, brief)
    with pytest.raises(SE.SectionError, match="already exists"):
        SE.apply(secs, {"rename": {"cell:buck:U3": "victim:analog:U7"}}, brief)
    with pytest.raises(SE.SectionError, match="already exists"):
        SE.apply(secs, {"add": [{"id": "cell:buck:U3", "parts": ["U7"]}]}, brief)
    ok = SE.apply(secs, {"rename": {"cell:buck:U3": "buck"}, "add": [{"id": "gnss", "parts": ["U7"], "nets": ["RF_IN"]}]},
                  brief)
    assert set(ok) == {"buck", "victim:analog:U7", "gnss"}
    # the evaluator passes its brief, so a typo in an intent's sections is an error there too
    it = {"sections": {"add": [{"id": "x", "parts": ["U99_TYPO"]}]}, "terms": []}
    with pytest.raises(SE.SectionError):
        OB.evaluate(WIDE, it, brief)


def test_the_unit_modules_own_examples_parse():
    """units.py's docstring and the design doc's T4 use '-180 dBm/Hz'; it raised UnitError."""
    assert U.quantity("-180 dBm/Hz") == (-180.0, "dBm/Hz")
    assert U.to_log(1e-21, "dBm/Hz") == pytest.approx(-180.0)
    assert U.quantity("27 mV") == pytest.approx((0.027, "V"))
    assert U.rate("2 mW_eq/mV", "mW_eq") == pytest.approx((2000.0, "V"))
    assert U.rate("20 mW_eq/dB", "mW_eq") == (20.0, "dB")
    assert U.rate("1 mW_eq/dBuV/m", "mW_eq") == (1.0, "dB")      # a log unit with a '/' of its own


# ---------------------------------------------------------------- hard terms are a tier, never bought (CI7)
def test_a_hard_term_takes_no_rate():
    with pytest.raises(OB.IntentError, match="never traded"):
        OB.load({"terms": [{"id": "H", "tier": "hard", "obs": "pickup.peak", "max": "50 mV", "rate": "1 mW_eq/mV",
                            "why": "w"}]})


def test_the_router_keeps_hard_terms_out_of_the_cost_and_reports_them():
    """A hard term was priced at 1e6 per V inside the router's cost sum: a large enough cost elsewhere could
    buy it. Now it steers the search only, is judged on its own, and a violation is a block hazard."""
    import numpy as np
    from haslam.intent import route as IR
    hard = {"id": "H", "tier": "hard", "obs": "pickup.peak", "max": "50 mV", "why": "ADC LSB", "source": "U7 ds"}
    lim = {"id": "L", "tier": "limit", "obs": "pickup.peak", "max": "10 mV", "rate": "1 mW_eq/mV", "why": "w"}
    p = IR.Policy({"terms": [hard, lim]})
    terms = [(hard, None, 0.05, "hard"), (lim, 1000.0, 0.01, "limit")]
    V = np.array([0.02, 0.08])
    assert p.pair_cost(terms, V) == pytest.approx([1000 * 0.01, 1000 * 0.07])      # the limit only
    assert list(p.dC_dV(terms, V)) == pytest.approx([1000.0, 1000.0 + IR.Policy.HARD_SLOPE])
    rows = p.pair_hard(terms, V)
    assert len(rows) == 1 and rows[0][3] == pytest.approx((0.08 - 0.05) / 0.05)
    hz = p.hazards([(t, "U7.3 <- cell:buck:U3", w, l, v) for t, w, l, v in rows])
    blocks = [h for h in hz if h["severity"] == "block"]
    assert [h["code"] for h in blocks] == ["hard_term_violated"] and "U7.3" in blocks[0]["message"]
    assert {"code", "severity", "category", "message", "objects", "evidence", "fix"} <= set(blocks[0])
    # met: no block
    assert not [h for h in p.hazards([(t, "x", 0.04, l, 0.0) for t, _, l, _ in rows]) if h["severity"] == "block"]


def test_the_router_caps_an_implausible_noise_prediction_as_the_evaluator_does():
    """marneo: the router predicted 3.56 V of supply noise on a 5 V rail and raised a hard_term_violated block
    the evaluator would have priced at its cap (haslam.excite.observe.implausible). The router now prices it at
    the same cap and reports it as capped (no block); a plausible violation still blocks."""
    import numpy as np
    from haslam.excite import observe as O
    from haslam.intent import route as IR
    hard = {"id": "H", "tier": "hard", "obs": "supply.peak", "max": "250 mV", "why": "core rail", "source": "ds"}
    lim = {"id": "L", "tier": "limit", "obs": "supply.peak", "max": "0.1 V", "rate": "100 mW_eq/V", "why": "w"}
    p = IR.Policy({"terms": [hard, lim]})
    terms = [(hard, None, 0.25, "hard"), (lim, 100.0, 0.1, "limit")]
    sup = O.Observer("supply:U1:+5V", "supply", "a", "g", bound=0.25, meta=dict(ref="U1", rail="+5V", V=5.0))
    inst = "supply:U1:+5V <- core:U1"
    V = np.array([0.4, 3.56])
    nc = p.noise_cap(sup, V)
    assert nc["cap_V"] == pytest.approx(O.IMPLAUSIBLE_RAIL_FRAC * 5.0) and nc["worst_V"] == pytest.approx(3.56)
    # priced as haslam.intent.objective prices it: values clipped at the cap, flat (no slope) above it
    assert p.pair_cost(terms, V, nc["cap_V"]) == pytest.approx([100 * 0.3, 100 * 2.4])
    assert list(p.dC_dV(terms, V, nc["cap_V"])) == pytest.approx([100.0 + IR.Policy.HARD_SLOPE, 0.0])
    rows = p.pair_hard(terms, V, nc["cap_V"])
    assert rows[0][1] == pytest.approx(2.5)
    hz = p.hazards([(t, inst, w, l, v) for t, w, l, v in rows], capped={inst: (nc, terms)})
    assert not [h for h in hz if h["code"] == "hard_term_violated"]
    capped = [h for h in hz if h["code"] == "noise_prediction_capped"]
    assert len(capped) == 1 and capped[0]["severity"] == "warn" and capped[0]["evidence"]["hard_terms"] == ["H"]
    assert capped[0]["evidence"]["cap_V"] == pytest.approx(2.5) and "implausible" in capped[0]["message"]
    # a capped pair under a limit only: info, not silent
    only = [(lim, 100.0, 0.1, "limit")]
    hz = p.hazards([], capped={inst: (nc, only)})
    assert [h["severity"] for h in hz if h["code"] == "noise_prediction_capped"] == ["info"]
    # a plausible violation (0.4 V on the 5 V rail) is not capped and still blocks
    V = np.array([0.1, 0.4])
    assert p.noise_cap(sup, V) is None
    rows = p.pair_hard(terms, V, None)
    hz = p.hazards([(t, inst, w, l, v) for t, w, l, v in rows], capped={})
    assert [h["code"] for h in hz if h["severity"] == "block"] == ["hard_term_violated"]


def test_hard_terms_the_router_cannot_compute_are_flagged_unchecked():
    from haslam.intent import route as IR
    tj = {"id": "TJ", "tier": "hard", "obs": "temp.junction", "max": "125 °C", "why": "rating"}
    pk = {"id": "PK", "tier": "hard", "obs": "overshoot.peak", "max": "30 V", "why": "V_ds rating"}
    dr = {"id": "DR", "tier": "hard", "obs": "drop.rail", "max": "50 mV", "why": "w"}
    p = IR.Policy({"terms": [tj, pk, dr]})
    codes = lambda hz: sorted(h["objects"][0] for h in hz if h["code"] == "hard_term_unchecked")  # noqa: E731
    assert codes(p.hazards([])) == ["TJ"]
    assert codes(p.hazards([], checked_pairs=False, checked_dc=False)) == ["DR", "PK", "TJ"]


def test_a_hard_drop_term_is_judged_at_its_worst_corner():
    from haslam.intent import route as IR
    dr = {"id": "DR", "tier": "hard", "obs": "drop.rail", "where": {"load": "U5"}, "max": "30 mV", "why": "w"}
    p = IR.Policy({"terms": [dr]})
    obs = [dict(loss=(0, 0, 0), drops=[("U5", "+5V", 0, dv, 0), ("U6", "+5V", 0, 0.1, 0)]) for dv in (0.02, 0.04)]
    rows = p.dc_hard(obs)
    assert [(r[0]["id"], r[1]) for r in rows] == [("DR", "U5@+5V")] and rows[0][4] == pytest.approx(1 / 3)
    assert p.dc_cost(obs[1]) == 0.0                     # never in the cost


def test_a_capped_heating_width_is_a_hazard():
    from haslam.intent import route as IR
    ladder = (0.2, 0.5, 1.0, 2.0)
    for tier, sev in (("hard", "block"), ("limit", "warn")):
        t = {"id": "H", "tier": tier, "obs": "heat.track", "max": "10 K", "why": "w"}
        if tier == "limit":
            t["rate"] = "1 mW_eq/K"
        p = IR.Policy({"terms": [t]})
        w, _ = p.width("+12V", [5.0] * 3, 0.035, 0.2, ladder, 0.2, 0.5)
        p.width("+12V", [2.0] * 3, 0.035, 0.2, ladder, 0.2, 0.5)          # a second hop: one hazard per net
        assert w == 0.5
        hz = [h for h in p.hazards() if h["code"] == "heating_width_capped"]
        assert len(hz) == 1 and hz[0]["severity"] == sev and hz[0]["evidence"]["hops"] == 2
        assert hz[0]["evidence"]["I_A"] == 5.0


def test_a_defaulted_area_price_is_reported():
    from haslam.intent import route as IR
    assert [h["code"] for h in IR.Policy({}).hazards()] == ["area_cost_defaulted"]
    assert IR.Policy({"knobs": {"route.area_cost": 0.2}}).hazards() == []


# ---------------------------------------------------------------- the term contract (CI11), temperatures (CI15)
def test_an_unsourced_bound_is_marked_assumed():
    st = OB.evaluate(WIDE, {"terms": [
        {"id": "A", "tier": "limit", "obs": "pickup.peak", "max": "1 mV", "rate": "1 mW_eq/mV", "why": "guess"},
        {"id": "S", "tier": "hard", "obs": "loss.copper", "max": "1 W", "why": "w", "source": "fuse rating"}]}, BRIEF)
    rows = {r["id"]: r for r in st["terms"]}
    assert rows["A"].get("assumed") is True and "assumed" not in rows["S"]
    assert st["assumed_limits"] == ["A"]


def test_celsius_is_absolute_for_junctions_and_a_rise_for_tracks():
    ev = {"board": "synthetic", "total": {"complete": True}, "questions": [], "observations": [
        _ob("temp.junction", "C", [80.0, 130.0], kind="heat", observer="heat:U3", source="dc", parts=["U3"]),
        _ob("heat.track", "K", [4.0, 12.0], kind="dc_heat", nets=["VIN"])]}
    assert U.quantity("125 °C") == (125.0, "C") and U.quantity("10 K") == (10.0, "K")
    st = OB.evaluate(ev, {"terms": [{"id": "R", "tier": "hard", "obs": "heat.track", "max": "10 °C", "why": "w"}]},
                     BRIEF)
    r = st["terms"][0]
    assert r["met"] is False and r["value"] == "12 K"           # a rise in °C is a rise
    # kelvin against an absolute temperature is refused, not read as 398 C
    with pytest.raises(OB.IntentError, match="absolute temperature"):
        OB.evaluate(ev, {"terms": [{"id": "J", "tier": "hard", "obs": "temp.junction", "max": "398 K", "why": "w"}]},
                    BRIEF)


def test_a_sensor_rise_above_ambient_is_bounded_in_millikelvin():
    """temp.rise (Tj - T_amb at the same corner) holds a thermal-isolation bound at every ambient; an absolute
    temp.junction bound could only fake it at one ambient corner (bme280-array F37)."""
    ev = {"board": "synthetic", "total": {"complete": True}, "questions": [], "observations": [
        _ob("temp.junction", "C", [25.004, 60.012], kind="heat", observer="heat:U101", source="dc", parts=["U101"]),
        _ob("temp.rise", "K", [0.004, 0.012], kind="heat", observer="heat:U101", source="dc", parts=["U101"]),
        _ob("temp.rise", "K", [0.001, 0.002], kind="heat", observer="heat:U102", source="dc", parts=["U102"])]}
    it = {"terms": [{"id": "S", "tier": "limit", "obs": "temp.rise", "where": {"part": ["U10*"]}, "max": "10 mK",
                     "rate": "1 mW_eq/K", "why": "sensor self-reading error"}]}
    st = OB.evaluate(ev, it, BRIEF)
    r = st["terms"][0]
    assert r["matched"] == 2 and r["met"] is False
    assert r["contribution"] == pytest.approx(0.002, rel=1e-6)        # 2 mK over at 1 mW_eq/K
    assert QT.type_of({"id": "temp.rise"}) is QT.Rise
    with pytest.raises(OB.IntentError, match="cost"):                  # a rise is bounded, never a cost
        OB.evaluate(ev, {"terms": [{"id": "C", "tier": "cost", "obs": "temp.rise", "rate": "1 mW_eq/K", "why": "w"}]},
                    BRIEF)


def _status_json(monkeypatch, tmp_path, argv):
    """haslam.intent status on WIDE (board in tmp_path) with the brief stubbed; returns the status dict."""
    import json
    from haslam.intent import __main__ as M
    ev = dict(WIDE, board=str(tmp_path / "b.kicad_pcb"))
    (tmp_path / "ev.json").write_text(json.dumps(ev))
    monkeypatch.setattr(M, "brief_of", lambda ev, intent=None: BRIEF)
    out = tmp_path / "st.json"
    assert M.main(["status", str(tmp_path / "ev.json"), "--no-advice", "-o", str(out)] + argv) == 0
    return json.loads(out.read_text())


def test_status_without_intent_scores_the_boards_own_intent_file(monkeypatch, tmp_path):
    import json
    it = {"schema": "haslam.intent/1", "generation": 3, "currency": "mW_eq", "terms": [
        dict(id="T-RF", tier="limit", obs="pickup.peak", where={"to_part": "U7"}, max="1 mV", rate="10 mW_eq/mV",
             why="GNSS front end")]}
    neutral = _status_json(monkeypatch, tmp_path, [])
    assert neutral["intent"] == {"path": None, "source": "none: neutral/1 defaults"}
    assert neutral["observedGeneration"] == 0
    (tmp_path / "b.haslam_intent.json").write_text(json.dumps(it))
    own = _status_json(monkeypatch, tmp_path, [])
    explicit = _status_json(monkeypatch, tmp_path, ["--intent", str(tmp_path / "b.haslam_intent.json")])
    assert own["intent"]["source"] == "the board's intent file" and explicit["intent"]["source"] == "--intent"
    assert own["observedGeneration"] == 3 and own["tiers"] == explicit["tiers"]
    assert {r["id"] for r in own["terms"]} == {r["id"] for r in explicit["terms"]} >= {"T-RF"}
    assert own["tiers"]["limit"] == pytest.approx(30.0)          # (4 mV - 1 mV) x 10 mW_eq/mV


def test_an_assumed_connector_export_is_asked_for_by_name_without_changing_the_score():
    """haslam.excite.dc assumes an unstated connector export at 1 % of its rating; status asks for each one (the
    fact to state, the value used) ahead of the other priors, and the tiers do not depend on the question."""
    exq = dict(subject="dc:J2@3V3", name="I_A", lo=1e-3, hi=0.1, unit="A", basis="connector export",
               kind="export_current", ref="J2", rail="3V3", rating_A=1.0, assumed_A=0.01, band_A=[1e-3, 0.1],
               field="parts.J2.I_A", also="parts.J2.I_sustained_A", priority="normal", might_differ=[],
               ask="J2 exports 3V3 off the board ...")
    other = [dict(subject=f"cell:c{i}", name="t_i_s", lo=1e-9, hi=1e-8, unit="s", basis="prior") for i in range(9)]
    ev = dict(WIDE, questions=other + [exq])
    st, base = OB.evaluate(ev, None, BRIEF), OB.evaluate(WIDE, None, BRIEF)
    qs = [q for q in st["questions"] if q["id"] != "Q-cables"]
    assert qs[0]["id"] == "Q-export-J2-3V3" and qs[0]["field"] == "parts.J2.I_A" and qs[0]["assumed_A"] == 0.01
    assert len(qs) == 10 and qs[-1]["id"] == "Q-more"          # the export, 8 subjects on class values, the ninth named
    assert "cell:c8" in qs[-1]["ask"]
    assert st["tiers"] == base["tiers"]
