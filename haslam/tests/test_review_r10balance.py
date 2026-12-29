# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-route feasibility follows specified heat flow, without a temperature cutoff."""
import pytest

from haslam.review import heat
from test_review_r10heat import saved, HEAT
from haslam.review.dc import Snapshot


def test_asymmetric_films_and_area():
    load=dict(HEAT,h_W_m2K={"F.Cu":5,"B.Cu":15},part_W={"R":.99})
    info=heat.heat_balance(load,540.)
    assert info["film_W_per_K"]==pytest.approx(.0108)
    assert info["part_only_min_rise_K"]==pytest.approx(.99/.0108)
    assert info["part_only_min_board_C"]==pytest.approx(25+.99/.0108)
    assert "pass" not in info


def test_pre_route_heat_floor_is_not_a_hotspot_or_a_limit(tmp_path):
    early=heat.preliminary(Snapshot(saved(tmp_path,tracks="")), HEAT)
    assert early["gross_area_mm2"]==pytest.approx(170.)
    assert "peak_board_C" not in early
    snap=Snapshot(saved(tmp_path))
    row=heat.analyze(snap,HEAT,{}, {},.5,True)
    floor=early["part_only_min_board_C"]
    assert floor < min(r["peak_board_C"] for r in (row,row["refinement"]))
    assert heat.notice(row)["balance_limit"]["part_only_min_board_C"]==pytest.approx(floor)
    with pytest.raises(ValueError,match="unique"):
        heat.preliminary(snap,dict(HEAT,part_W={"OTHER":1.}))
