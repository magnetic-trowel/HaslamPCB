# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
import pytest
from haslam.stage import host_dual as hd


def case(over=0.0, output=True):
    def path(name, util, ok):
        p = dict(
            net=name,
            state="nominal",
            rise_K=4 if ok else 12,
            rise_delta_K=0.1,
            drop_mV=7,
            barrels=[dict(utilization=util)] * 2,
            max_via_util=util,
        )
        return [
            dict(
                load_A=1.054,
                path=p,
                contacts={"A": 1.054, "B": -1.054},
                within_limit=ok,
            )
        ] * 2

    return dict(
        connected=True,
        assembly=[],
        paired=over <= 1 and output,
        paths=dict(feed=path("in", over, over <= 1), output=path("out", 0, output)),
    )


def test_series():
    row = case(1.317)
    assert hd.propose(row, [0.3, 0.5])["feed"]["drill_mm"] == 0.5
    assert hd.propose(row, [0.3])["feed"]["action"] == "avoid transition"
    assert hd.drill_offer(1.054, [0.45, 0.5], max_util=0.95) == 0.5
    assert hd.drill_offer(3, [0.5]) is None


@pytest.mark.parametrize("load", [0, -1, float("nan"), float("inf")])
def test_bad(load):
    with pytest.raises(ValueError):
        hd.drill_offer(load, [0.3])


def test_fill():
    parent = case(output=False)
    saved = deepcopy(parent)

    def trial(s):
        if s == 1:
            raise ValueError
        if s == 2:
            return dict(connected=False)
        if s == 3:
            return case(1.3)
        return case()

    winner, h = hd.refine_fill(parent, trial, [5, 1, 2, 3, 4])
    assert winner["paired"] and len(h) == 4 and h[-1][0] == 4
    assert saved == parent
    assert hd.refine_fill(case(1.3), trial, [1]) == (None, [])


def test_basis():
    changed = case()
    changed["paths"]["feed"][0]["load_A"] = 3
    with pytest.raises(ValueError):
        hd.refine_fill(case(output=False), lambda s: changed, [1])
    with pytest.raises(ValueError):
        hd.finalists(dict(release=case(), early=changed))
    assert hd.finalists(dict(release=case(0.9), early=case(0.8), late=case(1.2))) == [
        "early"
    ]


@pytest.mark.parametrize(
    "barrels", [None, [dict(utilization=float("nan"))], [dict(utilization=1.3)]]
)
def test_missing(monkeypatch, barrels):
    row = case()["paths"]["output"][0]
    row["path"]["barrels"] = barrels
    monkeypatch.setattr(hd, "export_path", lambda *a, **kw: row)
    assert not hd.rail(None, None, dict(net="out", amps=1, contacts={}), 0.125)[
        "within_limit"
    ]


def test_distinct_paths():
    with pytest.raises(ValueError):
        hd.audit(
            None, None, None, None, None, dict(feed={"net": "n"}, output={"net": "n"})
        )


def test_check_both_pitches(monkeypatch):
    monkeypatch.setattr(hd, "inspect", lambda *a: dict(connected=True, qualified=False))
    monkeypatch.setattr(hd.assembly, "check_board", lambda *a: [])
    monkeypatch.setattr(hd, "rail", lambda b, f, l, p: dict(within_limit=p < 0.1))
    row = hd.audit(
        None, None, None, None, None, dict(feed={"net": "a"}, output={"net": "n"})
    )
    assert not row["paired"] and not row["qualified"]
