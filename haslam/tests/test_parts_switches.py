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
