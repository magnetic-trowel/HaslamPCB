# SPDX-License-Identifier: GPL-3.0-or-later
"""Partial observations remain inspectable, without weakening eligibility."""
from haslam.review import trade


def item(w, *issues, signed=None):
    return dict(signature="matched",samples=dict(probe_W=[w,w],max_drop_V=[.01,.01]),
                issues=list(issues),missing=[],signed=signed or {})


def test_unreliable_reference_does_not_hide_dc_measurements():
    for reason,axis in [("sense polarity reversed on a","sense_V/a"),
                        ("unresolved sense measurement or polarity on a","sense_V/a"),
                        ("coupling polarity reversed on a","mutual_nH/a")]:
        base=item(1.,reason,signed={axis:[-.2,-.1,.01]})
        menu=trade.rank(dict(orig=base,trial=item(.2),bad=item(.1,"split_nets")),"orig")
        assert menu["frontier"]==[] and menu["recommended"] is None
        a=trade.ranges(menu)["choices"]
        assert a["orig"]["unresolved_signed"][axis]==[-.2,.01]
        assert a["trial"]["diagnostic_only"]["probe_W"]==[.2,.2]
        assert "diagnostic_only" not in a["bad"]
        first=trade.decision(menu,limit=1)
        assert first["recommended"] is None
        assert first["diagnostics"]["count"]==2
        assert list(first["diagnostics"]["choices"])==["orig"]


def test_no_polarity_guess_or_cross_board_leak():
    issue="unresolved sense measurement or polarity on x"
    examples=[item(.5,issue),item(.5,issue,signed={"sense_V/y":[-.1,.1]}),
              item(.5,issue,"incomplete saved fills",signed={"sense_V/x":[-.1,.1]}),
              dict(item(.5,issue,signed={"sense_V/x":[-.1,.1]}),signature="wrong")]
    for bad in examples:
        data=trade.rank(dict(a=item(1.),b=bad),"a")
        assert "diagnostic_only" not in trade.ranges(data)["choices"]["b"]
        assert "diagnostics" not in trade.decision(data)
        assert data["recommended"]=="a"
