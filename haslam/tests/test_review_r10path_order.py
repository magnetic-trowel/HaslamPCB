# SPDX-License-Identifier: GPL-3.0-or-later
"""Spend scarce trials on complete paths without deleting their controls."""
from haslam.review.trial_order import order


def test_recoveries_keep_two_controls_and_the_parent():
    rows = [dict(id="base",kind="projected"),
            dict(id="other",kind="transfer",origin="automatic"),
            dict(id="width",kind="refill-width",parent_id="base",relation="preserves_projection"),
            dict(id="reference",kind="separate",reference_forecast={}),
            dict(id="links",kind="refill-links",parent_id="width",origin="derived")]
    plan = order(rows,edits={})
    assert [q["id"] for q in plan]==["base","other","links","reference","width"]
    assert rows[2]["kind"]=="refill-width"


def test_ring_traversal_alias_comes_last_but_remains_selectable():
    points = [[0,0],[1,0],[0,1]]
    def shape(vertices):
        return dict(geometry=dict(pours=[dict(net="G",layer="F.Cu",ring=vertices)]))
    rows = [dict(id=str(i),kind="option") for i in range(6)]
    edits = {"0":shape(points),"1":shape(points[2:]+points[:2]),
             "2":shape([[0,0],[1,0],[0,1.000001]]),
             "3":shape(points[::-1]),"4":dict(shape(points),tracks={"x":.3})}
    result = order(rows,edits=edits)
    assert [r["id"] for r in result]==["0","2","3","4","5","1"]
    assert [r["id"] for r in order(rows)]==[str(i) for i in range(6)]
