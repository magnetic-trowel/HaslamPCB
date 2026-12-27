# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.net_current: a current, its source and confidence for every power net (width_check.py's i_max when a design
states none), and width_check's warn for low-confidence estimates. Synthetic boards, no KiCad."""
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("shapely")
pytest.importorskip("haslam.excite.dc")
from shapely.geometry import box  # noqa: E402

from haslam.physics import net_current as nc  # noqa: E402
from haslam.physics import width_check as wc  # noqa: E402


def _pad(num, net, fn="", pt="passive", drill=0.0):
    return NS(number=num, net=net, pinfunction=fn, pintype=pt, drill=drill)


def test_plan_requires_opposite_currents_on_passive_series_terminals(monkeypatch):
    from haslam.excite import dc
    board = NS(footprints=[NS(ref="L7", pads=[_pad("1", "in"), _pad("2", "sw")])])
    brief = {"parts":{"L7":{"ref":"L7","kind":"inductor"}}}
    currents = {"L7.1":0.3,"L7.2":0.3}
    def plan(*args, **kwargs):
        assert kwargs["per_net"]
        return currents
    monkeypatch.setattr(dc,"planned_injections",plan)
    with pytest.raises(ValueError, match="unbalanced series part L7"):
        nc.checked_plan(board,None,brief=brief)
    currents["L7.1"] = -0.3
    assert nc.checked_plan(board,None,brief=brief) == currents
    del currents["L7.1"]
    with pytest.raises(ValueError, match="unbalanced series part"):
        nc.checked_plan(board,None,brief=brief)
    def partial(*args, **kwargs):
        kwargs["boundaries"].add("L7.1")
        return currents
    monkeypatch.setattr(dc,"planned_injections",partial)
    boundary = set()
    assert nc.checked_plan(board,None,brief=brief,boundaries=boundary) == currents
    assert boundary == {"L7.1"}


def test_replayed_dc_estimate_is_not_a_user_limit(tmp_path,monkeypatch):
    report=dict(nets=[dict(name="rail",kind="power",tier="dc_plan",i_max=.08,shape={"L1.1":.08}),
                      dict(name="other",kind="power",i_max=.2)])
    def estimate(path,**kw):
        assert kw["declared"]=={"other":.2}
        return {"rail":dict(i_max=2.6,tier="dc_plan",kind="power")},{}
    monkeypatch.setattr(nc,"estimate",estimate)
    first,other=wc.netlist_with_estimates(tmp_path/"board.kicad_pcb",report)["nets"]
    assert first["i_max"]==2.6 and "shape" not in first
    assert other["i_max"]==.2 and report["nets"][0]["i_max"]==.08


def _fp(ref, value, lib_id, pads, side=None):
    cy = [box(0, 0, side, side)] if side else []
    return NS(ref=ref, value=value, lib_id=lib_id, fields={}, attrs=[], pads=pads, courtyard=cy, body=[])


def _track(net, w, a, b):
    return NS(net=net, width=w, start=a, end=b, layer="F.Cu")


def _brief(parts, nets):
    return {"parts": {f"u{i}": dict(ref=r, kind=k, subtype=s) for i, (r, k, s) in enumerate(parts)}, "nets": nets}


def test_ratings_from_values_part_numbers_and_sizes():
    assert nc.amps_in("Polyfuse 500mA") == pytest.approx(0.5)
    assert nc.amps_in("10uH 3A") == 3.0 and nc.amps_in("10uH") is None and nc.amps_in("4.7uF 25V") is None
    assert nc.fuse_rating("MF-MSMF050-2") == (0.5, "part-number code")
    assert nc.fuse_rating("nanoSMDC110F") == (1.1, "part-number code")
    assert nc.fuse_rating("Fuse:Fuse_1206_3216Metric")[1].endswith("chip size")
    assert nc.regulator_rating(None, "AMS1117-3.3 Package_TO_SOT_SMD:SOT-223", "regulator_linear")[0] == 1.0
    assert nc.regulator_rating(None, "L78L05 TO-92", "regulator_linear")[0] == 0.1
    assert nc.regulator_rating(None, "TPS78233", "regulator_linear") == (0.3, "small package")
    fp = _fp("L1", "10uH", "Inductor_SMD:L_Bourns_SRR1260", [], side=12.0)
    assert nc.inductor_rating(fp, fp.value + " " + fp.lib_id)[0] == pytest.approx(0.42 * 12)


def _board():
    """J1 (USB) -> VBUS -> F1 (500 mA polyfuse) -> VIN -> U1 (LDO) -> +3V3 -> U2 (MCU), C1 on +3V3, all on GND."""
    fps = [
        _fp("J1", "USB_B_Micro", "Connector_USB:USB_Micro-B", [_pad("1", "VBUS", "VBUS"), _pad("5", "GND", "GND")]),
        _fp("F1", "MF-MSMF050", "Fuse:Fuse_1206", [_pad("1", "VBUS"), _pad("2", "VIN")]),
        _fp("U1", "AMS1117-3.3", "Package_TO_SOT_SMD:SOT-223", [_pad("3", "VIN", "VI", "power_in"),
                                                                 _pad("2", "+3V3", "VO", "power_out"),
                                                                 _pad("1", "GND", "GND", "power_in")]),
        _fp("U2", "MCU", "Package_QFP:LQFP-48", [_pad("1", "+3V3", "VDD", "power_in"), _pad("2", "GND", "VSS")]),
        _fp("C1", "10uF", "Capacitor_SMD:C_0805", [_pad("1", "+3V3"), _pad("2", "GND")]),
        _fp("R1", "10k", "Resistor_SMD:R_0402", [_pad("1", "+3V3"), _pad("2", "SIG")]),
    ]
    tracks = [_track("+3V3", 0.5, (0, 0), (30, 0)), _track("+3V3", 0.2, (30, 0), (35, 0)),
              _track("VIN", 0.3, (0, 5), (10, 5)), _track("VBUS", 0.3, (0, 9), (10, 9)),
              _track("GND", 1.0, (0, 20), (40, 20))]
    brief = _brief([("J1", "connector", "usb"), ("F1", "fuse", None), ("U1", "ic", "regulator_linear"),
                    ("U2", "ic", "mcu"), ("C1", "capacitor", None), ("R1", "resistor", None)],
                   {"VBUS": {"role": "rail", "volts": 5.0, "source": {"ref": "J1"}},
                    "VIN": {"role": "rail", "volts": 5.0, "source": {"ref": "J1", "path_ref": ["F1"]}},
                    "+3V3": {"role": "rail", "volts": 3.3, "source": {"ref": "U1"}},
                    "GND": {"role": "ground"}, "SIG": {"role": "signal"}})
    return NS(footprints=fps, tracks=tracks), brief


def test_shape_from_part_roles():
    b, br = _board()
    s = nc.infer_shape(b, br, "+3V3")
    assert s == {"U1.2": 1.0, "U2.1": -1.0}            # the cap and the pull-up are stubs
    v = nc.infer_shape(b, br, "VIN")                  # fed through the fuse on the brief's source path
    assert v["F1.2"] == 1.0 and v["U1.3"] == -1.0
    g = nc.infer_shape(b, br, "GND", ground=True)
    assert g["J1.5"] == 1.0 and g["U1.1"] + g["U2.2"] == pytest.approx(-1.0)


def test_copper_current_reads_the_designers_wide_track():
    b, _ = _board()
    a, w = nc.copper_current(b, "+3V3")
    assert w == 0.5                                     # 30 of 35 mm at 0.5 mm
    assert a == pytest.approx(0.95 * wc.ampacity(0.5, 0.035, 9.0))
    assert nc.copper_current(b, "SIG") is None


def test_tiers_and_confidence():
    b, br = _board()
    est, meta = nc.estimate(None, board=b, brief=br, tiers=("declared", "part_rating", "rail_return", "copper"),
                            declared={"SIG": 0.01})
    assert est["SIG"]["tier"] == "declared" and est["SIG"]["confidence"] == "high"
    # the fuse's hold current and the USB default are the designer's / the standard's numbers: they may fail
    assert est["VBUS"]["tier"] == "part_rating" and est["VBUS"]["confidence"] == "medium"
    assert est["VBUS"]["i_max"] == pytest.approx(0.5)
    assert est["VIN"]["i_max"] == pytest.approx(0.5) and est["VIN"]["confidence"] == "medium"
    assert "fuse F1" in est["VIN"]["i_max_src"]
    # the LDO's headline current is a ceiling: low, and no more than the 0.5 mm copper the designer drew carries
    e = est["+3V3"]
    assert e["tier"] == "part_rating" and e["confidence"] == "low"
    assert e["i_max"] == pytest.approx(min(1.0, nc.copper_current(b, "+3V3")[0]))
    assert e["shape_src"] == "part roles"
    # the ground returns its largest rail (low)
    assert est["GND"]["tier"] == "rail_return" and est["GND"]["confidence"] == "low"
    assert est["GND"]["i_max"] == pytest.approx(max(est[n]["i_max"] for n in ("VBUS", "VIN", "+3V3")))
    assert meta["power_nets"] == 4


def test_copper_tier_when_nothing_else_applies():
    b, br = _board()
    br["nets"]["+3V3"]["source"] = {}
    b.footprints = [f for f in b.footprints if f.ref != "U1"]
    est, _ = nc.estimate(None, board=b, brief=br, tiers=("part_rating", "copper"), nets=["+3V3"])
    assert est["+3V3"]["tier"] == "copper" and est["+3V3"]["confidence"] == "low"
    assert "0.5 mm" in est["+3V3"]["i_max_src"]


def test_low_confidence_fails_only_warn():
    r = wc.low_confidence_warns({"confidence": "low", "physics_verdict": "fail", "ipc_verdict": "pass"})
    assert r["physics_verdict"] == "warn" and r["ipc_verdict"] == "pass"
    r = wc.low_confidence_warns({"confidence": "medium", "physics_verdict": "fail", "ipc_verdict": "fail"})
    assert r["physics_verdict"] == "fail" and r["ipc_verdict"] == "fail"


def test_drop_only_on_estimated_current_warns():
    est = {"tier": "dc_plan", "confidence": "medium", "physics_verdict": "fail", "physics_fail": ["drop"]}
    assert wc.low_confidence_warns(dict(est))["physics_verdict"] == "warn"
    assert wc.low_confidence_warns(dict(est, physics_fail=["drop", "heat"]))["physics_verdict"] == "fail"
    assert wc.low_confidence_warns(dict(est, tier="declared"))["physics_verdict"] == "fail"
