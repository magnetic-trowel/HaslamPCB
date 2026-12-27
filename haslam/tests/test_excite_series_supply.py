# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A series-fed regulator's headroom is conditional evidence."""
from copy import deepcopy

import pytest

from haslam.excite import dc, series_supply
from haslam.excite.beliefs import Param


def fixture():
    pl = dc.Plan()
    pl.grounds = {"RETURN"}
    pl.pads = {
        "REG": [("1", "SENSE", "power_in", "IN_1"), ("2", "RETURN", "power_in", "GND"),
                ("3", "IO", "power_out", "OUT"), ("4", "EN", "input", "EN")],
        "RA": [("1", "SENSE", "", ""), ("2", "MID", "", "")],
        "RB": [("1", "MID", "", ""), ("2", "BAT", "", "")],
        "C": [("1", "SENSE", "", ""), ("2", "RETURN", "", "")],
        "Z": [("1", "SENSE", "", ""), ("2", "RETURN", "", "")],
    }
    pl.feeds = {"IO": dict(kind="external", ref="REG", out=["REG.3"], gnd=["REG.2"]),
                "BAT": dict(kind="external", ref="J", out=["J.1"], gnd=["J.2"])}
    pl.volts = {"IO": 3., "BAT": 12.}
    key = ("dc:unit", "I_A")
    pl.params = [Param(*key, .02, .001, .1, "A", "prior", "test")]
    pl.loads = [dict(ref="CPU", rail="IO", sup=["CPU.1"], gnd=["CPU.2"], key=key)]
    parts = {p: dict(ref=p, kind=k) for p, k in
             [("REG","ic"), ("RA","resistor"), ("RB","resistor"), ("C","capacitor"), ("Z","diode")]}
    parts["REG"]["subtype"] = "regulator_linear"
    parts["RA"]["attrs"] = dict(ohms=400.)
    parts["RB"]["attrs"] = dict(ohms=600.)
    facts = {"IO": dict(V_V=3., source="REG", kind="linear"), "BAT": dict(V_V=12.)}
    return pl, parts, facts, {key: .02}


def test_unmodelled_input_limit_is_advisory_and_does_not_change_dc():
    pl, parts, facts, cv = fixture()
    original = deepcopy(pl.feeds)
    inj = dc.injections(pl, cv)
    row, = series_supply.inspect(pl, parts, facts, cv)
    assert row["resistors"] == ["RA", "RB"]
    assert row["ideal_limit_A"] == pytest.approx(.009)
    assert row["planned_A"] == pytest.approx(.02)
    assert row["load_sources"] == ["prior"]
    assert row["exceeds_ideal_limit"] and "zero dropout" in row["note"]
    assert pl.feeds == original and dc.injections(pl, cv) == inj


@ pytest.mark.parametrize("missing", ["resistance", "upstream", "output", "polarity"])
def test_no_limit_from_guessed_voltages_or_unknown_component(missing):
    pl, parts, facts, cv = fixture()
    if missing == "resistance":
        del parts["RA"]["attrs"]
    elif missing == "polarity":
        facts["BAT"]["V_V"] = -12.
    else:
        del facts["BAT" if missing == "upstream" else "IO"]["V_V"]
    row, = series_supply.inspect(pl, parts, facts, cv)
    assert "ideal_limit_A" not in row and "unavailable" in row["note"]


@ pytest.mark.parametrize("reason", ["parallel", "switching", "control", "modelled", "dnp", "zero"])
def test_unsupported_topology_or_existing_feed_has_no_limit(reason):
    pl, parts, facts, cv = fixture()
    if reason == "parallel":
        pl.pads["ALT"] = pl.pads["RA"]
        parts["ALT"] = dict(ref="ALT", kind="resistor", attrs={"ohms":1})
    elif reason == "switching":
        facts["IO"]["kind"] = "switching"
    elif reason == "control":
        pl.pads["REG"][0] = ("1", "SENSE", "input", "FB")
    elif reason == "modelled":
        pl.feeds["IO"]["kind"] = "linear"
    elif reason == "dnp":
        del pl.pads["RB"]
    else:
        for ref in ("RA", "RB"):
            parts[ref]["attrs"]["ohms"] = 0
    assert series_supply.inspect(pl, parts, facts, cv) == []


def test_equal_headroom_does_not_certify_an_operating_point():
    pl, parts, facts, cv = fixture()
    row, = series_supply.inspect(pl, parts, facts, {("dc:unit", "I_A"): .009})
    assert not row["exceeds_ideal_limit"]
    assert "Verify" in row["note"]
