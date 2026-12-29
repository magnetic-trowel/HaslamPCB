# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent checks on closed complex area and finite-edge displacement."""
from copy import deepcopy
import json
import math

import numpy as np
import pytest

from haslam.review import harmonics, loops, switching
from haslam.review.dc import Snapshot
from test_review_dc import pcb
from test_review_loops import branch, rect
from test_review_r9branch import scene
from test_review_r9switching import stimulus


def _case():
    return stimulus()["switching"]["nodes"]["S"]["corners"][0]


def _vector(h):
    return np.array(h["real_mm2"])+1j*np.array(h["imag_mm2"])


def test_voltage_harmonics_include_both_unequal_ramps():
    # Integrate dv/dt directly in the time domain, independently of the RMS
    # calculation. The finite edge correction at n=5 is deliberately large.
    point = dict(_case(), duty=.38, rise_s=150.e-9, fall_s=90.e-9)
    coupling = {"sense": {"pF": .8, "tracking_pF": .17}}
    rows = harmonics.electric(point, coupling)
    f = point["frequency_Hz"]
    t = (np.arange(100000)+.5)/100000
    up = f*point["rise_s"]
    center = point["duty"]+.5*up
    slew = point["swing_V"]*((t < up)/point["rise_s"]
                           - (abs(t-center) < .5*f*point["fall_s"])/point["fall_s"])
    assert [r["n"] for r in rows] == [1, 3, 5]
    for h in rows:
        expected = math.sqrt(2)*abs(np.mean(slew*np.exp(-2j*np.pi*h["n"]*t)))
        assert h["swing_rms_V"]*2*math.pi*h["frequency_Hz"] == pytest.approx(expected)
        measured = h["injected_rms_A"]["sense"]
        assert measured["fixed"] == pytest.approx(.8e-12*expected)
        assert measured["tracking"] == pytest.approx(.17e-12*expected)


def test_terminal_via_closure_and_reversal(tmp_path):
    snap, _, _ = scene(tmp_path)
    legs = [["V", "A.1", "B.1"], ["Z", "D.1", "C.1"]]
    rev = [[net, dst, src] for net, src, dst in reversed(legs)]

    def read(path):
        unit, _, _ = loops._loop(snap, path, .3, ac=True)
        response = switching.pulse(unit["legs"], _case(), snap.thickness, unit["ac"])
        legacy = switching.pulse(unit["legs"], _case(), snap.thickness, unit["ac"], readout=False)
        assert "magnetic_harmonics" not in legacy
        for key in ("pulse_W", "carrier_nH", "via_ac_rms_A", "induced_W"):
            assert response[key] == legacy[key]
        return response, unit

    fwd, unit = read(legs)
    back, _ = read(rev)
    height = snap.z["B.Cu"]-snap.z["F.Cu"]
    # Polygonized annuli perturb the in-plane current centroid slightly.
    dc = unit["ac"]["area"]["dc_mm2"]
    assert dc == pytest.approx(unit["area_vector_mm2"], abs=1.e-6)
    assert dc[:2] == pytest.approx([0., 7*height], abs=1.e-5)
    assert dc[2] == pytest.approx(33., rel=1.e-4)
    for a, b in [(fwd, back), (fwd["straight_links"], back["straight_links"])]:
        for h, r in zip(a["magnetic_harmonics"], b["magnetic_harmonics"], strict=True):
            assert h["closure_mm"] < 1.e-6 and r["closure_mm"] < 1.e-6
            assert _vector(h) == pytest.approx(-_vector(r), abs=1.e-7)
            assert _vector(h)[1] == pytest.approx(7*height, abs=1.e-5)
            area = np.linalg.norm(_vector(h))
            assert h["area_mm2"] == pytest.approx(area)
            assert h["uniform_field_V_per_T"] == pytest.approx(2*np.pi*h["frequency_Hz"]*area*1.e-6)
            assert h["source_moment_rms_A_mm2"] == pytest.approx(h["rms_A"]*area)


def test_two_declared_loops_and_uniform_field_null(tmp_path):
    board = Snapshot(pcb(tmp_path, branch("P", 0)+branch("G", 3)+branch("S", 8)+branch("T", 11)))
    drive = rect("P", "G")
    receiver = rect("S", "T")
    reverse = [[net, dst, src] for net, src, dst in reversed(receiver)]
    c = dict(_case(), frequency_Hz=100.)

    def sensitivity(path):
        leg, _, _ = loops._loop(board, path, .5, ac=True)
        row = switching.pulse(leg["legs"], c, board.thickness, leg["ac"])["magnetic_harmonics"][0]
        return -2j*np.pi*c["frequency_Hz"]*_vector(row)*1.e-6

    a, b, r = map(sensitivity, (drive, receiver, reverse))
    # Parallel uniform field in the plane induces no voltage. Translation
    # leaves the normal-field susceptibility unchanged. Reversal changes sign.
    expected = -2j*np.pi*c["frequency_Hz"]*(11*3)*1.e-6
    assert a == pytest.approx([0., 0., expected], abs=1.e-5)
    assert b == pytest.approx(a, abs=1.e-7)
    assert r == pytest.approx(-b, abs=1.e-7)


def test_single_complex_circulation_and_null():
    # Solve a two-current port directly. A known shorted loop generates
    # signed opposing flux and approaches full cancellation in the HF limit.
    f = 1.e6
    area = dict(dc_mm2=[0., 0., 8.], dc_residual_mm=[0.]*3, closure=[[0.]*3],
                area=[[0., 0., 16.]])
    model = dict(area=area, order=1, coupling=[50.], eigen_ns=[100.])
    z = 1.3+.8j
    rows = harmonics.magnetic(model, f, np.full(5, .25), np.full(5, z), 1.)
    for h in rows:
        omega = 2*np.pi*h["frequency_Hz"]*1.e-9
        induced = np.linalg.solve([[z+1j*omega*100.]], [-1j*omega*50.])[0]
        assert _vector(h) == pytest.approx([0., 0., 8.+16.*induced])
    null = dict(model, order=0, area=dict(area, dc_mm2=[0.]*3))
    for h in harmonics.magnetic(null, f, np.full(5, .25), np.full(5, z), 3.):
        assert h["source_moment_rms_A_mm2"] == h["uniform_field_V_per_T"] == 0.


def test_switching_readout_suppression_and_legacy(tmp_path):
    snap = Snapshot(pcb(tmp_path, branch("P", 0)+branch("G", 3)))
    spec = stimulus()["switching"]
    node = spec["nodes"]["S"]
    cap = dict(pF=2., coupling={"sense": dict(pF=.05)})
    legs = loops._one(snap, stimulus()["loops"]["bypass"], .5, ac=True)
    data = switching._sample(legs, node, spec, cap, snap.thickness)
    json.dumps(data, allow_nan=False)
    assert len(data["harmonic_context"]["origin_mm"]) == 3
    full = data["corners"]["run"]
    light = data["corners"]["light"]
    assert full["electric_harmonics"] == light["electric_harmonics"]
    for a, b in zip(full["magnetic_harmonics"], light["magnetic_harmonics"], strict=True):
        assert a["source_moment_rms_A_mm2"] == pytest.approx(20*b["source_moment_rms_A_mm2"])
        assert a["uniform_field_V_per_T"] == b["uniform_field_V_per_T"]
    # Independent-drive curves must never appear as a solved impedance bank.
    bank = switching._sample(legs, dict(node, bank={}), spec, cap, snap.thickness)
    assert "unavailable" in bank["harmonic_context"]
    for row in bank["corners"].values():
        assert not {"magnetic_harmonics", "electric_harmonics"}.intersection(row)
        assert "magnetic_harmonics" not in row["straight_links"]
    broken = deepcopy(legs)
    broken["drive"]["ac"]["area"]["dc_residual_mm"] = [1., 0., 0.]
    stale = switching._sample(broken, node, spec, cap, snap.thickness)["corners"]["run"]
    assert "magnetic_harmonics" not in stale and "close" in stale["magnetic_harmonics_unavailable"]
    assert "magnetic_harmonics" not in stale["straight_links"]
    broken["drive"]["ac"].pop("area")
    old = switching._sample(broken, node, spec, cap, snap.thickness)["corners"]["run"]
    assert "magnetic_harmonics" not in old and old["pulse_W"] == full["pulse_W"]
