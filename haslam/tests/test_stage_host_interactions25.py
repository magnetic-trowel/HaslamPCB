# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check reduced interacting supplies against full synthetic networks."""
import json
from pathlib import Path

import numpy as np
import pytest

from haslam.stage import interfaces


@ pytest.fixture
def fixture(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import host_interactions25
    return host_interactions25


def test_three_port_network_full_and_reduced(fixture):
    deck=json.loads(json.dumps(fixture.spec(),allow_nan=False))
    report=fixture.compare(deck)
    for domain,size,count in (("electrical",28,89),("thermal",24,26)):
        r=report[domain]
        assert r["full"]==size and r["samples"]==count
        assert r["used"]=="reduced" and r["projected"]<size
        assert max(r["max_error"],r["max_residual"])<1e-9
        assert np.all(np.array(r["dc"])>np.array(r["dc_self_only"]))
    assert report["electrical"]["dc"]==pytest.approx([.05495065,.05519663,.05448848],abs=1e-8)
    assert report["thermal"]["dc"]==pytest.approx([44.71043,44.57795,42.18577],abs=1e-5)


def test_staggering_drives_can_help_one_rail_and_hurt_another(fixture):
    result=interfaces.evaluate(fixture.spec())
    assert result["limits_ok"] is None
    assert result["closed_loop_stability"]=="unverified"
    rows=result["electrical"]["samples"]
    assert any(r["active_incremental"] for r in rows)
    same,staggered=[abs(fixture.unpack(r["full"])) for r in rows if r["frequency_Hz"]==400e3]
    assert same[0]>staggered[0] and same[2]<staggered[2]


def test_full_oracle_rejects_cross_port_sign_error(fixture):
    deck=fixture.spec()
    e=deck["electrical"]
    # Congruence flips a differential port without violating passivity.
    # A passivity check alone cannot detect that the pad order was reversed.
    sign=np.array([1.,-1.,1.])
    for k in ("R_ohm","L_H"):
        e[k]=(np.asarray(e[k])*np.outer(sign,sign)).tolist()
    e["g_sqrt_ohm"]=(np.asarray(e["g_sqrt_ohm"])*sign).tolist()
    assert interfaces.evaluate(deck)["complete"]
    with pytest.raises(ValueError,match="full network mismatch"):
        fixture.compare(deck)


def test_excessive_thermal_compression_falls_back_to_full(fixture):
    deck=fixture.spec()
    deck["thermal"]["reduction"]["order"]=1
    report=fixture.compare(deck)["thermal"]
    assert report["used"]=="full"
    assert report["max_projection_error"]>deck["thermal"]["reduction"]["max_error_K"]
