# SPDX-License-Identifier: GPL-3.0-or-later
from cohort14 import PRIMARY, SMALL, LARGE, SEEDS, bind, contrast_rows, contrast

import pytest


def data():
    for b in sorted(SMALL|LARGE):
        for s in SEEDS:
            for m,v in PRIMARY.items():
                for i,a in enumerate(v):
                    success = m == "R14" and i == 0 and b==sorted(LARGE)[0]
                    g = dict(group="primary", board=b, seed=str(s), arm=a, strict=str(success),
                             original_opens=str(int(not success)), original_errors="0",
                             refill_opens="0", refill_errors="0", changed_fill="False",
                             mechanical="True", issues="", submission="submitted", sha256=b)
                    t = dict(case=f"{b}-{s}",slot=a,board_sha256=b,kind=m,
                             native_stop="TIMED_OUT" if success else None, opens=int(not success))
                    yield g,t


def test_one_circuit_cannot_appear_as_three_independent_successes():
    g,t=zip(*data())
    rows=list(contrast_rows(bind(g,t)))
    a,b=[q for q in rows if q["scope"]=="all" and q["left"]=="R14" and
         q["right"]=="Astra" and q["trial"].startswith("either")]
    assert (a["left_only"], a["circuit_wins"]) == (3,1)
    assert (a["circuit_ties"], a["leave_one_out_low_points"]) == (7,0.)
    assert b["left_only"]==b["circuit_wins"]==0
    assert contrast(False,True)=="right only"
    with pytest.raises(ValueError):
        bind(g,t[1:])
    with pytest.raises(ValueError):
        bind([dict(g[0],sha256="stale"),*g[1:]],t)
    with pytest.raises(ValueError):
        bind([dict(g[0],strict="True"),*g[1:]],t)
