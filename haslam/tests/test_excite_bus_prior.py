# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A cell whose bus has no voltage is priced at the class prior, capped at V_abs / 1.25 when the switch's rating is
known (haslam.physics.priors.cell_v_in's rule): no corner runs a part past its own rating."""
from types import SimpleNamespace

import pytest

from haslam.excite import params as PA
from haslam.excite.beliefs import Ledger
from haslam.physics import criteria as CR

OP = {"I": 1.0, "f_sw_Hz": 1e6, "t_sw_ns": 2.0}


def _bus(intent=None, text=""):
    # a cell with every operating value but its bus voltage stated (a resolved brief always carries f_sw and I)
    brief = {"structures": [{"id": "cell:buck:U1", "class": "buck", "rail": "VIN", "excite": OP}], "nets": {}}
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


@pytest.mark.parametrize("four_switch", [False, True])
@pytest.mark.parametrize("vi, vo", [(5.0, 6.25), (5.0, 5.0), (5.0, 12.0)])
def test_a_buck_whose_output_reads_above_its_input_has_its_typical_duty_clipped(four_switch, vi, vo):
    # a 4-switch buck leg in its boost region (or rails that read V_out >= V_in): D = V_out / V_in is clipped
    # to [0.02, 0.98] at its typical as at its ends (the typical read 1.25 against lo 0.98 at 5 V -> 6.25 V)
    st = {"id": "c1", "class": "buck", "rail": "BUS", "vout": "OUT", "excite": OP}
    sts = [st]
    if four_switch:
        st.update(topology="buck_boost_4switch", controller="U1")
        sts.append({"id": "c2", "class": "boost", "rail": "OUT", "topology": "buck_boost_4switch", "controller": "U1",
                    "excite": OP})
    brief = {"structures": sts, "nets": {"BUS": {"volts": vi}, "OUT": {"volts": vo}}}
    s = SimpleNamespace(meta={"cell": "c1", "cls": "buck", "bus": "BUS"}, name="c1")
    D = PA.cell(Ledger(), s, brief, None, None, "")["D"]
    assert 0.02 <= D.lo <= D.typ <= D.hi <= 0.98
    assert D.typ == pytest.approx(0.98)


def test_a_buck_below_its_input_keeps_its_duty():
    brief = {"structures": [{"id": "c1", "class": "buck", "rail": "BUS", "vout": "OUT", "excite": OP}],
             "nets": {"BUS": {"volts": 12.0}, "OUT": {"volts": 5.0}}}
    s = SimpleNamespace(meta={"cell": "c1", "cls": "buck", "bus": "BUS"}, name="c1")
    D = PA.cell(Ledger(), s, brief, None, None, "")["D"]
    assert (D.typ, D.lo, D.hi) == pytest.approx((5 / 12,) * 3)
