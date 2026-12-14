# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS
from copy import deepcopy
import pytest
from haslam.stage import host_menu as hm


def arms():
    a = dict(
        name="m",
        cells=["c"],
        parts={"L": [0, 0]},
        interface_complete=True,
        ports=[dict(net="o", w_mm=0.2, current_A=None)],
        anchor={},
        copper=[],
        lanes=[],
        vias=[],
        zone_objects=[],
        feedback={},
        alternatives=[{}],
    )
    b = deepcopy(a)
    b["ports"][0]["w_mm"] = 1.2
    return hm.menu(a, b, "frozen")


def report(m):
    a = dict(
        stage="m",
        required=1,
        missing=[],
        missing_or_narrow_tracks=[],
        unknown_current=["o"],
        changed_pads=False,
    )
    final = dict(
        stages=[a],
        status="connected_after_refill",
        errors={},
        invalid=[],
        unconnected=0,
        unauthorized_vias=0,
    )
    return dict(
        judge=dict(invalid=0, unconnected=0, counts={}),
        stages=dict(
            placed=[dict(deepcopy(m), parts=["L"])], final=final, pick=[dict(chosen=0)]
        ),
    )


def test_separate():
    a = arms()
    m = a["early"]
    assert m["variant"] != a["late"]["variant"]
    assert "feedback" not in m and "alternatives" not in m
    r = report(m)
    v = hm.inspect(r, m)
    assert v["connected"] and v["retained"] and not v["qualified"]
    assert "current" in v["reason"]
    assert not hm.inspect(r, a["late"])["retained"]
    assert not hm.inspect(r, None)["connected"]
    r["stages"]["placed"] = []
    assert not hm.inspect(r, m)["retained"]
    assert hm.inspect({"judge": r["judge"]}, None)["connected"]


@pytest.mark.parametrize("field", ["variant", "parts", "ports", "cells"])
def test_change(field):
    m = arms()["early"]
    r = report(m)
    r["stages"]["placed"][0][field] = []
    assert not hm.inspect(r, m)["retained"]


@pytest.mark.parametrize(
    "field",
    ["invalid", "errors", "unauthorized_vias", "status", "unconnected", "stages"],
)
def test_missing(field):
    m = arms()["early"]
    r = report(m)
    del r["stages"]["final"][field]
    assert not hm.inspect(r, m)["connected"]


def board():
    return NS(
        footprints=[NS(ref="L", pads=[NS(number=str(i), net="o") for i in range(3)])]
    )


@pytest.mark.parametrize(
    "flow",
    [{"L.0": 3}, {"L.0": 2, "L.1": -2}, {"L.0": 3, "L.9": -3}, {"L.1": float("nan")}],
)
def test_bad_load(flow):
    with pytest.raises(ValueError):
        hm.export_path(board(), {}, "o", flow, 3)


def test_split(monkeypatch):
    from haslam.stage import dc_screen

    flow = {"L.0": 3, "L.1": -2, "L.2": -1}
    r = dict(
        net="o",
        state="nominal",
        rise_K=4,
        loss_W=0.1,
        rise_delta_K=0.1,
        drop_mV=9,
        over_limit=False,
    )

    def screen(b, f, p, i, **kw):
        assert not p and i == flow
        return [r]

    monkeypatch.setattr(dc_screen, "screen", screen)
    assert hm.export_path(board(), {}, "o", flow, 3)["within_limit"]
    r["over_limit"] = True
    assert not hm.export_path(board(), {}, "o", flow, 3)["within_limit"]


def test_policy():
    d = {"facts": {"load": 3}}
    assert hm.host_intent(d)["knobs"]["stage"] == {}
    assert "knobs" not in d
    d["knobs"] = {"stage": {"via_in_pad": "allow"}}
    assert hm.host_intent(d) == d


@pytest.mark.parametrize("failed", [True, False])
def test_release_assembly(monkeypatch, failed):
    from haslam.stage import assembly

    monkeypatch.setattr(assembly, "check_board", lambda b, p: ["via"] if failed else [])
    monkeypatch.setattr(hm, "export_path", lambda *a: dict(within_limit=True))
    r = hm.audit(
        dict(judge=report(arms()["early"])["judge"]),
        None,
        None,
        False,
        None,
        "o",
        {},
        3,
    )
    assert r["screened"] != failed
    assert not r["qualified"]


def test_finalists():
    def trial(r, d):
        return dict(
            screened=True,
            load_A=3,
            contacts={"a": 3, "b": -3},
            path=dict(net="n", rise_K=r, rise_delta_K=0.01, drop_mV=d),
        )

    a = dict(release=trial(6, 8), early=trial(3, 9), late=trial(7, 10))
    assert hm.finalists(a) == ["early", "release"]
    a["early"]["contacts"]["a"] = 2
    with pytest.raises(ValueError):
        hm.finalists(a)
    assert hm.finalists(dict(release={}, early={})) == []
