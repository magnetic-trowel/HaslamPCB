"""A driver's switch-node sense and bias pins are not the external channel."""
import pytest

from haslam.excite import dc


def _plan(top, high="QH", low="QL", rect=None):
    pl = dc.Plan()
    pl.grounds = {"PGND", "AGND"}
    pl.volts = {"IN": 12., "OUT": 5. if top == "buck" else 24.}
    hv = "IN" if top == "buck" else "OUT"
    pl.pads = {
        "U": [("1","IN","","VIN"), ("2","SW","","SW"), ("3","PGND","","PGND"),
              ("4","AGND","","AGND"), ("5","OUT","","VOUT")],
        "QH": [("1",hv,"","D"), ("2","GH","","G"), ("3","SW","","S")],
        "QL": [("1","SW","","D"), ("2","GL","","G"), ("3","PGND","","S")],
        "L": [("1","SW","",""), ("2","OUT" if top == "buck" else "IN","","")],
    }
    cell = dict(cls=top, id="driver", src="cell", ctrl="U", vin="IN", vout="OUT",
                high=high, low=low, rect=rect, sw="SW", ind="L", eta=0.8)
    pl.feeds = {"IN": dict(kind="external", ref="J", out=["J.1"], gnd=["J.2"]),
                "OUT": dict(kind="cell", ref="U", cell=cell, rating=5.)}
    pl.loads = [dict(ref="K", rail="OUT", sup=["K.1"], gnd=["K.2"], key="load")]
    return pl


@ pytest.mark.parametrize("top, ih, il, source", [
    ("buck", 0.625, 0.375, "L.2"),
    ("boost", -1., -1., "QH.1"),
])
def test_driver_with_sw_pin_still_uses_external_pair(top, ih, il, source):
    pl = _plan(top)
    lost = []
    inj = dc.injections(pl, {"load": 1., "cell": {"D": .5}}, lost)
    assert not lost
    assert not any(t.startswith("U.") for t in inj)
    assert inj["QH.3"] == -inj["QH.1"] == pytest.approx(ih)
    assert inj["QL.1"] == -inj["QL.3"] == pytest.approx(il)
    assert sum(inj.values()) == pytest.approx(0)
    assert dc._load_sources(pl, pl.loads[0]) == ([source], ["QL.3"])


def test_catch_diode_is_already_in_the_circuit():
    pl = _plan("buck", low="D", rect="D")
    lost = []
    inj = dc.injections(pl, {"load": 1.}, lost)
    assert not lost
    assert inj["QH.3"] == -inj["QH.1"] == pytest.approx(.625)
    assert not any(t.startswith(("D.", "U.")) for t in inj)


def test_integrated_buck_retains_ic_ownership():
    pl = _plan("buck", high="U", low="U")
    inj = dc.injections(pl, {"load": 1.})
    assert inj["U.2"] == 1.
    assert inj["U.1"] == pytest.approx(-.625)
    assert inj["U.3"] + inj["U.4"] == pytest.approx(-.375)


def test_explicit_switch_with_missing_terminal_does_not_revert_to_driver():
    pl = _plan("buck")
    del pl.pads["QL"]
    lost = []
    inj = dc.injections(pl, {"load": 1.}, lost)
    assert len(lost) == 2
    assert not any(t.startswith("U.") for t in inj)


def test_incompatible_buck_duty_and_efficiency_invalidates_corner(monkeypatch):
    pl = _plan("buck")
    cv = {"load": 1., "cell": {"D": .95}}
    monkeypatch.setattr(dc, "_nominal_plan", lambda *args: (None, pl, cv))
    with pytest.raises(ValueError, match="unsupported reverse freewheel current"):
        dc.planned_injections(None, None)
