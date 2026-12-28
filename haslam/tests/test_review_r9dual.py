# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare both field assumptions with an independent dense constrained solve."""
import numpy as np
import pytest
from scipy import sparse
from scipy.linalg import null_space

from haslam.review import eddy, switching, trade
from haslam.review.dc import Snapshot
from test_review_r9switching import specimen, stimulus


def test_block_reduction_agrees_with_dense_system():
    gen = np.random.default_rng(62300)
    n = 19
    a = gen.normal(size=(n,8))
    s = sparse.csr_matrix(a)
    b = gen.normal(size=(21,n))
    k = gen.normal(size=(7,7))
    k = k @ k.T + np.eye(7)
    dc = a @ gen.normal(size=8)
    dc /= np.linalg.norm(dc)
    local = gen.random(n)
    z = null_space(a.T)
    full = np.kron(k,np.eye(3))
    inductance = b.T @ full @ b + np.diag(local)
    currents = (b @ dc).reshape(-1,3)
    linked = currents + gen.normal(size=currents.shape)
    for fields in ([currents,linked],[currents,currents],[linked,currents]):
        bases,residual,q,rot,eigs,g = eddy._reduce(
            s,np.ones(n,dtype=bool),sparse.csr_matrix(b),k,fields,dc,local,12)
        assert residual < 1.e-12
        assert len(eigs) == z.shape[1]
        assert np.linalg.norm(q.T @ q - np.eye(len(eigs))) < 1.e-12
        for source,coeff,base in zip(fields,g,bases,strict=True):
            v = source.ravel()
            assert base == pytest.approx(v @ full @ v + (dc*local) @ dc)
            forcing = b.T @ full @ v + local*dc
            for w in (1.e-5,.017,9.0):
                slab = complex(1.+w,w)
                block = slab*np.eye(n) + 1j*w*inductance
                exact = z @ np.linalg.solve(z.T @ block @ z,-1j*w*z.T @ forcing)
                approx = q @ rot @ (-1j*w*coeff/(slab+1j*w*eigs))
                np.testing.assert_allclose(approx,exact,atol=1.e-11,rtol=1.e-10)
                assert np.linalg.norm(a.T @ approx)<1.e-12


def test_saved_measurements_keep_two_drives_separate(tmp_path):
    board,loads = specimen(tmp_path)
    report = trade.measure(Snapshot(board),loads,stimulus(),.4)
    evidence = switching.capture(report)["S"]
    samples = trade.record(report)["samples"]
    linked = evidence["straight_links_pulse_uW"]*1.e-6
    assert linked == pytest.approx(samples["linked_pulse_W/S"][-1],rel=1.e-4)
    for i in (0,1):
        common = samples["probe_W"][i]+samples["charge_W/S"][i]
        for tag in ("","linked_"):
            assert samples[tag+"layout_W"][i] == pytest.approx(common+samples[tag+"pulse_W/S"][i])
    value = switching.brief(report)["S"]
    assert value["straight_links_pulse_uW"] == evidence["straight_links_pulse_uW"]


def test_separate_envelopes_preserve_a_reversal():
    x = dict(samples={"probe_W":[.2,.21],"charge_W/X":[.05,.02],"pulse_W/X":[.05,.04],
                      "linked_pulse_W/X":[.08,.06],"linked_layout_W":[.33,.29]})
    assert trade.interval(x,"linked_layout_W") == pytest.approx([.28,.34])


def test_same_package_contact_adjoint_matches_finite_differences(tmp_path):
    from test_review_dc import pcb, track
    from haslam.review.loops import contact_sensitivity
    def body(ref,x,offset):
        return f'''(footprint "IC" (at {x} 0) (layer "F.Cu") (property "Reference" "{ref}")
        (pad "1" smd rect (at 0 0)(size .7 .7)(layers "F.Cu")(net "V"))
        (pad "EP" smd rect (at {offset} 0)(size .7 .7)(layers "F.Cu")(net "V")))'''
    s = Snapshot(pcb(tmp_path,body("A.2",0,2.)+body("B",11,-3.)+track(0,11)))
    drive = {"A.2.1":1.,"B.1":-1.}
    baseline = s.solve("V",drive,pitch=.3)
    rows = contact_sensitivity(s,"V","A.2.1","B.1",baseline["pad_V"],pitch=.3)
    assert len(rows)==2
    for row in rows:
        src,alt = row["terminal"],row["other"]
        def solve(fraction):
            moved = dict(drive)
            moved[alt] = fraction*drive[src]
            moved[src] -= moved[alt]
            return s.solve("V",moved,pitch=.3)["loss_W"]
        expected = (solve(.001)-solve(-.001))/.002
        assert expected < 0
        assert row["dR_ohm_per_fraction"] == pytest.approx(expected,rel=1.e-8)
        for f in (.1,.37,.95,1.):
            predicted = baseline["loss_W"] + expected*f + row["pair_ohm"]*f*f
            assert solve(f) == pytest.approx(predicted,rel=1.e-9)
    assert drive == {"A.2.1":1.,"B.1":-1.}
