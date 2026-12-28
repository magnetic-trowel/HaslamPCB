# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Switching loss of a half bridge from two parts records: which charges are added, which are not added twice, and what is said about them."""
import copy

import pytest

from haslam.parts import library, switches


def _loss(record, volts=400., drive=18., **known):
    card = dict(switches=[dict(position=p, mpn=record["mpn"], vgs_on_V=drive, record=record) for p in ("in_high", "in_low")])
    return switches.switching_loss(card, "buck", volts, volts / 2, 1e5, **known)


def _record(mpn):
    return copy.deepcopy(next(r for r in library.records().values() if r["mpn"] == mpn))


@pytest.fixture
def marked():
    return _record("IMW65R107M1H")          # Qfr 76 nC at 400 V "includes Qoss", Qoss 35 nC at 400 V


@pytest.fixture
def slopes():
    return _record("IMBG65R040M2H")         # Qfr 56 nC at 1000 A/us, 82 nC at 4000 A/us, Qoss 53 nC, all at 400 V


@pytest.fixture
def hot():
    return _record("IMBG120R030M1H")        # Qrr 300 nC at 25 C, 375 nC at 175 C, Qoss 147 nC, all at 800 V


def test_output_charge_inside_the_recovery_charge_counts_once(marked):
    plain = copy.deepcopy(marked)
    del plain["params"]["qrr_includes_qoss_ratio"]
    assert switches.recovery_charge(plain, 400.)[0] == 76e-9
    assert switches.recovery_charge(marked, 400.)[0] == pytest.approx(41e-9)
    assert _loss(plain)[0] - _loss(marked)[0] == pytest.approx(35e-9 * 400 * 1e5)


def test_the_charge_taken_off_is_that_at_the_voltage_of_the_measurement(marked):
    assert switches.recovery_charge(marked, 100.)[0] == pytest.approx(41e-9)


def test_a_negative_difference_counts_as_zero_and_says_so(marked):
    assert not any("counted as 0" in n for n in _loss(marked)[3])
    marked["params"]["qrr_nC"]["typ"] = 20.
    watts, _, _, notes = _loss(marked)
    assert switches.recovery_charge(marked, 400.)[0] == 0
    assert any("Qrr 20 nC is less than the Qoss 35 nC that it includes: counted as 0" in n for n in notes)
    marked["params"]["qrr_nC"]["typ"] = 35.
    assert _loss(marked)[0] == pytest.approx(watts)


def test_in_full_without_an_output_charge(marked):
    marked["curves"] = {}
    assert switches.recovery_charge(marked, 400.)[0] == 76e-9


def test_a_known_slope_lies_between_the_printed_ones(slopes):
    charge = lambda a: switches.recovery_charge(slopes, 400., a, 25.)
    assert charge(1000.) == (pytest.approx(3e-9), [])
    assert charge(4000.) == (pytest.approx(29e-9), [])
    assert charge(2500.) == (pytest.approx(16e-9), [])


@pytest.mark.parametrize("slope, nearest, nC", [(200., 1000, 3.), (9000., 4000, 29.)])
def test_never_beyond_the_printed_slopes(slopes, slope, nearest, nC):
    q, notes = switches.recovery_charge(slopes, 400., slope, 25.)
    assert q == pytest.approx(nC * 1e-9)
    assert notes == [f"no printed charge at {slope:g} A/us: the nearest, at {nearest} A/us, is used"]


def test_an_unknown_slope_takes_the_highest_charge_and_names_the_other(slopes):
    q, notes = switches.recovery_charge(slopes, 400., tj_C=25.)
    assert q == pytest.approx(29e-9)
    assert len(notes) == 1 and "82 nC at 4000 A/us" in notes[0] and "56 nC at 1000 A/us" in notes[0]
    assert any("56 nC at 1000 A/us" in n and "IMBG65R040M2H" in n for n in _loss(slopes)[3])


def test_the_hot_charge_only_when_the_junction_is_known_to_be_hot(hot):
    q, notes = switches.recovery_charge(hot, 800.)
    assert q == pytest.approx(153e-9)
    assert notes == ["junction temperature not known: the charge is that at 25 C; the sheet also prints 375 nC at 1000 A/us and 175 C"]
    assert switches.recovery_charge(hot, 800., tj_C=175.) == (pytest.approx(228e-9), [])
    assert switches.recovery_charge(hot, 800., tj_C=100.) == (pytest.approx(190.5e-9), [])
    q, notes = switches.recovery_charge(hot, 800., tj_C=200.)
    assert q == pytest.approx(228e-9) and notes == ["no printed charge at 200 C: the nearest, at 175 C, is used"]


def test_the_overlap_is_listed_as_not_priced(marked):
    assert _loss(marked)[1] == ["IMW65R107M1H overlap of voltage and current"]


def test_a_record_with_one_charge_and_no_mark_counts_it_as_printed():
    seen = 0
    for r in library.records().values():
        p = r["params"].get("qrr_nC", {}) if r["class"] == "mosfet" else {}
        if ("typ" in p or "max" in p) and "qrr_includes_qoss_ratio" not in r["params"] and len(switches.recovery_points(r)) == 1:
            assert switches.recovery_charge(r, 48.)[0] == p.get("typ", p.get("max")) * 1e-9
            seen += 1
    assert seen > 100


def test_every_printed_slope_and_temperature_is_read():
    """A second charge whose slope or temperature is not read from its condition could not be told from the first."""
    for r in library.records().values():
        points = switches.recovery_points(r) if r["class"] == "mosfet" else []
        assert len({p[:2] for p in points}) == len(points), r["mpn"]
