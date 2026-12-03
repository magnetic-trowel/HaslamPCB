# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A cell whose bus has no voltage is priced at the class prior, capped at V_abs / 1.25 when the switch's rating is
known (haslam.physics.priors.cell_v_in's rule): no corner runs a part past its own rating."""
from types import SimpleNamespace

import pytest

from haslam.excite import params as PA
from haslam.excite.beliefs import Ledger
from haslam.physics import criteria as CR


def _bus(intent=None, text=""):
    brief = {"structures": [{"id": "cell:buck:U1", "class": "buck", "rail": "VIN"}], "nets": {}}
    s = SimpleNamespace(meta={"cell": "cell:buck:U1", "cls": "buck", "bus": "VIN"}, name="cell:buck:U1")
    return PA.cell(Ledger(), s, brief, None, intent, text)


@pytest.mark.parametrize("text,va", [("ADP2384", 22.0), ("TPS56C230", 20.0)])
def test_an_unknown_bus_stays_under_a_part_tables_rating(text, va):
    P = _bus(text=text)
    V, vm = P["V"], P["V_max"]
    assert vm.typ == va and V.source == "prior"
    assert V.hi == pytest.approx(va / CR.RATING_MARGIN) and V.lo <= V.typ <= V.hi
    # the derated line keeps a positive headroom at every corner
    assert CR.overshoot_limits(V.hi, vm.typ)[0] > 0.5


def test_an_unknown_bus_stays_under_a_stated_rating():
    P = _bus(intent={"cells": {"cell:buck:U1": {"v_sw_max_V": 6.0}}})
    assert P["V"].hi == pytest.approx(4.8) and P["V"].typ == pytest.approx(4.8) and P["V"].lo == pytest.approx(3.3)


def test_an_unknown_bus_without_a_rating_keeps_the_class_prior():
    V = _bus()["V"]
    assert (V.typ, V.lo, V.hi) == (12.0, 3.3, 48.0)
