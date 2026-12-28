# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The optional access report cannot change placement proposals."""
import json

import pytest

from haslam.review.assist import settle
from test_review_pair_access import DRIVE, LOADS, scene


def test_paired_diagnostics_do_not_change_any_proposals(tmp_path):
    b = scene(tmp_path)
    spec = dict(fixed=["A"],drive=DRIVE,limit=1)
    baseline = settle(b,spec,LOADS,[])
    enriched = settle(b,dict(spec,pair_access=True),LOADS,[])
    observed = enriched.pop("saved_pair_access")
    assert baseline==enriched and "saved_pair_access" not in baseline
    assert observed["poses"]["A"]["hold"]==["fixed"]
    assert [p["pins"] for p in observed["pairs"]]==[["A.1","B.1"]]*2
    with pytest.raises(ValueError):
        settle(b,dict(spec,pair_access=1),LOADS,[])


def test_compact_actions_exposes_the_requested_access_and_holds(tmp_path, capsys):
    from test_review_r8assist import fixture, command
    path = tmp_path/"settle.json"
    path.write_text(json.dumps(dict(fixed=["A"], drive=DRIVE, pair_access=True)))
    reply = command(capsys, fixture(tmp_path)+["--settle",str(path),"--actions"])
    report = reply["placement"]["saved_pair_access"]
    assert report["poses"]["A"]["hold"] == ["fixed"]
    assert report["pairs"][0]["faces"][0]["sheet"] is True
