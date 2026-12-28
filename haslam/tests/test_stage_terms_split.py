# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.terms: cost_W split into stage, own-net copper and the rest; stored terms re-priced under another
K_DEV; the view of a stage judged alone."""
import pytest

from haslam.stage import terms as T

def _ev():
    ob = lambda i, v, u=0.0, **sc: dict(id=i, values=[v], u=[u], scope=sc, reference=dict(value=None))  # noqa: E731
    own = dict(source="cell:cell:buck:U1", from_struct="cell:buck:U1")
    return dict(cells=[dict(source="cell:buck:U1", state="ok", L_loop_nH=1.0)], observations=[
        ob("loss.loop", 0.010, **own), ob("loss.loop_ac", 0.002, **own), ob("loss.swnode", 0.001, **own),
        ob("loss.copper", 0.060, 0.5, kind="dc_loss", by_net={"VIN": 0.004, "VOUT": 0.006, "SW": 0.002, "GND": 0.010,
                                                               "+3V3": 0.005}, dc_other_W=0.001, ac_W=0.002),
        dict(id="loss.part", values=[0.30], u=[0.0], reference=dict(value=None),
             scope=dict(kind="part_loss", part="U1", loss_at_ambient=[0.25])),
        ob("overshoot.peak", 2.0, 0.7, **own), ob("temp.junction", 150.0, 1.4, kind="heat", part="U1"),
        ob("supply.peak", 0.1, 2.5, **own)])


NETS = dict(vin="VIN", vout="VOUT", sw="SW")


def test_cost_split_is_stage_own_net_copper_and_the_rest():
    v = T.full_view(_ev(), "cell:buck:U1", parts={"U1"}, nets=NETS)
    s = T.cost_split(v)
    s = T.cost_split(v, k_dev=1.0)
    assert s["total_W"] == pytest.approx(T.cost_W(v, k_dev=1.0)) == pytest.approx(0.010 + 0.002 + 0.001 + 0.05 + 0.060)
    assert s["stage_W"] == pytest.approx(0.013 + 0.05)                       # the cell's terms + its parts' temperature loss
    # the observed copper loss (0.060, after the temperature correction) split by the evaluator's shares (sum 0.030)
    assert s["feed_by_net"] == pytest.approx(dict(vin=0.008, vout=0.012, sw=0.004))
    assert s["feed_W"] == pytest.approx(0.024) and s["rest_W"] == pytest.approx(0.036)
    assert s["stage_W"] + s["feed_W"] + s["rest_W"] == pytest.approx(s["total_W"])
    # an evaluation that gave no breakdown by net: the parts it cannot tell are None, not zero
    ev = _ev()
    ev["observations"][3]["scope"] = dict(kind="dc_loss")
    s = T.cost_split(T.full_view(ev, "cell:buck:U1", parts={"U1"}, nets=NETS), k_dev=1.0)
    assert s["feed_W"] is None and s["rest_W"] is None and s["stage_W"] == pytest.approx(0.063)
    # an open cell has no cost and no split
    ev["cells"][0]["state"] = "open"
    assert T.cost_split(T.full_view(ev, "cell:buck:U1", parts={"U1"}, nets=NETS))["total_W"] is None


def test_k_dev_is_the_sourced_prior_and_its_range_is_carried():
    """Layout switching loss = K_DEV x loss.loop with the design's sourced prior, 2.0 [1.0, 2.5] (EPC WP009/WP010), not
    the low end of its interval. cost_range gives the watts at both ends, and a compact row stored under another
    K_DEV is priced from its terms like everything else, so a yardstick is never read at a different K_DEV."""
    assert (T.K_DEV, T.K_DEV_RANGE) == (2.0, (1.0, 2.5))
    v = T.full_view(_ev(), "cell:buck:U1", parts={"U1"}, nets=NETS)
    assert T.cost_W(v) == pytest.approx(2 * 0.010 + 0.002 + 0.001 + 0.05 + 0.060)
    r = T.cost_range(v)
    assert r["typ"] == T.cost_W(v) and r["hi"] - r["lo"] == pytest.approx(1.5 * 0.010)
    stored_at_1 = dict(cost_W=0.071, limit_u={"overshoot": 0.5}, cost_terms={"loss.loop": [0.010], "loss.swnode": [0.001]},
                       board_terms={"loss.copper": [dict(typ=0.060, u=0.5)]})
    assert T.cost_W(stored_at_1) == pytest.approx(0.081) and T.cost_W(stored_at_1, k_dev=1.0) == pytest.approx(0.071)
    assert T.cost_W(dict(stored_at_1, cost_W=None)) is None                 # an open cell stays open


def test_stored_terms_reprice_under_another_k_dev_exactly():
    v = T.full_view(_ev(), "cell:buck:U1", parts={"U1"}, nets=NETS)
    terms = T.term_sums(v)
    for k in (1.0, 2.0, 2.5):
        assert T.cost_from_terms(terms, k) == pytest.approx(T.cost_W(v, k_dev=k))
        assert T.cost_split(v, k_dev=k)["total_W"] == pytest.approx(T.cost_W(v, k_dev=k))
    assert T.cost_W(v, k_dev=2.0) - T.cost_W(v, k_dev=1.0) == pytest.approx(0.010)       # only loss.loop scales
    compact = dict(cost_terms={"loss.loop": [0.010], "loss.swnode": [0.001], "loss.part_temp": [0.02, 0.03]},
                   board_terms={"loss.copper": [dict(typ=0.06, u=0.5)]})
    assert T.cost_from_terms(T.compact_terms(compact), 2.0) == pytest.approx(0.020 + 0.001 + 0.05 + 0.06)


def test_a_stage_alone_is_not_judged_on_what_only_a_board_decides():
    v = T.full_view(_ev(), "cell:buck:U1", parts={"U1"}, nets=NETS)
    a = T.alone_view(v)
    assert "temp.junction" in T.limit_u(v) and "temp.junction" not in T.limit_u(a)
    assert T.limit_u(a)["overshoot"] == 0.7
    # watts: the cell's terms + the stage's DC copper loss at ambient (0.030: the split's sum), no part temperature loss
    assert T.cost_W(a, k_dev=1.0) == pytest.approx(0.013 + 0.030)
    assert {"temp.junction", "loss.part_temp"} <= set(a["not_evaluated"])
    assert T.cost_W(v, k_dev=1.0) == pytest.approx(0.123)                    # the board's view is untouched
    assert T.exceeded(a) == [dict(limit="supply", u=2.5, by=1.5)]
    assert [e["limit"] for e in T.exceeded(v)] == ["supply", "temp.junction"]


def test_two_judgements_are_comparable_only_at_one_bus_voltage():
    """The overshoot bound and the losses scale with the cell's switched voltage, which the evaluator reads from the
    board: a net drawn as a pour can read as a rail where the same net in tracks reads as a signal with no voltage
    (the prior). Each view says the voltage it was judged at so a yardstick and a candidate that differ are caught."""
    led = lambda typ, lo, hi, src: dict(ledger=[dict(subject="cell:cell:buck:U1", name="V_V", typ=typ, lo=lo, hi=hi,  # noqa: E731
                                                     source=src),
                                                dict(subject="cell:cell:buck:U9", name="V_V", typ=1.0, lo=1.0, hi=1.0,
                                                     source="board")], cells=[], observations=[])
    human = T.full_view(led(12.0, 3.3, 48.0, "prior"), "cell:buck:U1", parts=set(), nets={})
    trial = T.full_view(led(4.6, 4.14, 5.5, "board"), "cell:buck:U1", parts=set(), nets={})
    assert human["bus_V"] == dict(typ=12.0, lo=3.3, hi=48.0, source="prior")
    assert T.same_bus_volts(human, trial) is False and T.same_bus_volts(trial, dict(bus_V=dict(trial["bus_V"]))) is True
    assert T.same_bus_volts(trial, dict(cost_W=1.0)) is None                 # a row from before the field: unknown
    assert T.bus_volts(dict(observations=[]), "cell:buck:U1") is None


def test_limits_are_graded_by_the_evaluators_own_price_over_the_corners():
    """phi(u) = u to the bound, u + 4 (u - 1)^2 beyond, the mean of the worst fifth of the corners: a stage just over a
    limit at one corner costs a little, one far over at every corner a lot; nothing is a cliff at 1. An overshoot costs
    nothing up to the switch's rating (u = 1) and the same excess beyond."""
    def ev(us_ov, us_tj):
        own = dict(source="cell:cell:buck:U1", from_struct="cell:buck:U1")
        return dict(cells=[], observations=[
            dict(id="overshoot.peak", values=[1.0] * len(us_ov), u=us_ov, u_scale="rating", scope=own, reference=dict(value=1.0)),
            dict(id="temp.junction", values=[1.0] * len(us_tj), u=us_tj, scope=dict(part="U1"), reference=dict(value=1.0))])
    g = T.graded(T.full_view(ev([0.5, 0.6, 0.7, 0.8, 0.9], [0.2] * 5), "cell:buck:U1", parts={"U1"}, nets={}))
    assert g["overshoot.rating"] == dict(u_typ=0.5, u_worst=0.9, u_cvar20=pytest.approx(0.9), price=0.0, over=0.0, excess=0.0,
                                  basis="CVaR 20 % of phi(u) over the corners")
    assert g["_total"]["price"] == pytest.approx(0.2)                        # the junction alone
    a = T.limit_price(T.full_view(ev([0.95] * 5, [0.2] * 5), "cell:buck:U1", parts={"U1"}, nets={}))
    b = T.limit_price(T.full_view(ev([1.05] * 5, [0.2] * 5), "cell:buck:U1", parts={"U1"}, nets={}))
    assert b - a == pytest.approx(0.05 + 4 * 0.05 ** 2)                      # a little worse, not a category
    over = T.graded(T.full_view(ev([0.5, 0.5, 0.5, 0.5, 2.0], [0.2] * 5), "cell:buck:U1", parts={"U1"}, nets={}))
    assert over["overshoot.rating"]["over"] == 0.2 and over["overshoot.rating"]["excess"] == pytest.approx(0.2)
    assert over["overshoot.rating"]["price"] == pytest.approx(1.0 + 4.0)            # the one corner above the rating, its excess
    # only some limits (the search grades overshoot, pickup and junction temperature; emission is its own objective)
    assert set(T.graded(T.full_view(ev([0.5], [0.2]), "cell:buck:U1", parts={"U1"}, nets={}), ("overshoot.rating",))) == \
        {"overshoot.rating", "_total"}
    # a compact row keeps one worst u per limit: graded there, and said so
    c = T.graded(dict(limit_u={"overshoot.rating": 1.39, "pickup": 0.38}))
    assert c["overshoot.rating"]["price"] == pytest.approx(0.39 + 4 * 0.39 ** 2) and c["pickup"]["price"] == pytest.approx(0.38)
    assert c["_total"]["basis"] == "worst corner"


def test_an_overshoot_stored_on_the_old_scale_is_not_set_against_the_new_one():
    """Before, u was the ring over the headroom to 0.85 of the rating. Without the observation's mark it keeps its price and a limit name of its own."""
    from haslam.stage import front as F
    ob = dict(id="overshoot.peak", values=[1.0] * 5, u=[0.9] * 5, scope=dict(source="cell:c", from_struct="c"), reference=dict(value=1.0))
    old, new = (T.full_view(dict(cells=[], observations=[o]), "c", parts=set(), nets={}) for o in (ob, dict(ob, u_scale="rating")))
    assert T.limit_price(old) == pytest.approx(0.9) and T.limit_price(new) == 0.0
    assert set(T.limit_u(old)) == {"overshoot"} and set(T.limit_u(new)) == {"overshoot.rating"}
    va, vb = (F.vector(dict(limit_u=T.limit_u(v))) for v in (old, new))
    assert not {k for k in va if not k.startswith("_")} & {k for k in vb if not k.startswith("_")}


def test_the_board_rank_counts_a_switch_past_its_rating_and_an_open_loop_as_hard(monkeypatch):
    from haslam.board import kicad_file
    from haslam.circuit import brief
    from haslam.excite import evaluate as EV
    from haslam.stage import rankstage as RS
    monkeypatch.setattr(kicad_file, "load", lambda p: p)
    monkeypatch.setattr(brief, "build", lambda b, **k: dict(structures=[dict(id="cell:buck:U1", kind="commutation_cell")]))

    def hard(u, state):
        ob = dict(id="overshoot.peak", values=[1.0], u=[u], u_scale="rating", reference=dict(value=1.0), scope=dict(source="cell:cell:buck:U1", from_struct="cell:buck:U1"))
        monkeypatch.setattr(EV, "evaluate", lambda *a, **k: dict(cells=[dict(source="cell:cell:buck:U1", cell="cell:buck:U1", state=state)], observations=[ob]))
        return RS.score("b")["score"][0]
    assert (hard(0.99, "ok"), hard(1.0, "ok"), hard(1.01, "ok"), hard(1.0, "open")) == (0, 0, 1, 1)


def test_overshoot_has_a_physical_price_only_beyond_its_bound():
    """Slowing the edge is the mitigation the evaluator's own overshoot model has (L I / t_i): twice the bound needs
    twice the edge time, one more 1/2 V I t f of overlap loss. Inside the bound the price is 0: margin is its own axis."""
    kw = dict(V=12.0, I_off=2.0, f_sw=1e6, t_i=3e-9)
    assert T.overshoot_exchange_W(2.0, 1.0, **kw) == pytest.approx(0.5 * 12 * 2 * 1e6 * 3e-9)
    assert T.overshoot_exchange_W(1.5, 1.0, **kw) == pytest.approx(0.5 * T.overshoot_exchange_W(2.0, 1.0, **kw))
    assert T.overshoot_exchange_W(0.9, 1.0, **kw) == 0.0 and T.overshoot_exchange_W(None, 1.0, **kw) == 0.0
