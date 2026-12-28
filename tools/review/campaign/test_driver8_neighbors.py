# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry audit tests without KiCad or an installed reviewer."""
import pytest

import driver8_neighbors as audit


def test_compact_sources_have_a_dedicated_channel_only_on_host_comparisons():
    checks = dict(compact_nets=["SW"],preserve_nets=["CS"],
                  loops=dict(path=dict(drive=[["V","C.1","U.1"],["G","U.2","C.2"]],
                                       receiver=[["FB","R.1","U.3"],["G","U.2","R.2"]])))
    assert audit.roles({"V":1.},checks,False)==({"V","G"},{"V","G","SW"},{"FB","CS"})
    assert audit.roles({"V":1.},checks,True)[0]=={"V","G","SW"}


def test_pair_direction_preserves_new_and_lost_endpoints():
    a = "FB","F.Cu","V","B.Cu"
    b = "FB","F.Cu","G","B.Cu"
    old = {b:(3.,0.)}
    new = {a:(.5,0.)}
    got = audit.movement([old]*3,[new,new,{}])
    assert got[0]["directions"]==["lost"]*3
    assert got[1]["directions"]==["new","new","same"]
    record = dict(cases={"t":dict(changes=got,shown=[list(a)],has_card=True)},boards={})
    info = audit.summary({"board":record})
    assert info["movement"]["both"]==1
    assert info["shown"]["fine"]==0


def test_displayed_area_is_signed_and_truncated_coverage_is_explicit():
    key = ["FB","F.Cu","V","B.Cu"]
    rows = [dict(pair=key,directions=["decrease"],delta_mm2=[-.1234567]),
            dict(pair=["FB","F.Cu","G","B.Cu"],directions=["new"],delta_mm2=[.45])]
    change = dict(net="V",layer="B.Cu",delta_mm2=-.123457,change="decrease")
    item = dict(net="FB",layer="F.Cu",pads=["U.1"],changes=[change],pad_count=2,change_count=2)
    pins = {"FB":["U.1","U.2"]}
    assert audit.visible(rows,dict(check_neighbors=[item]),pins)==[key]
    change["delta_mm2"] *= -1.
    with pytest.raises(ValueError,match="signed area"):
        audit.visible(rows,dict(check_neighbors=[item]),pins)
    item.pop("change_count")
    with pytest.raises(ValueError,match="lost neighbor change"):
        audit.visible(rows,dict(check_neighbors=[item]),pins)
