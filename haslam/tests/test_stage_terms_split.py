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
