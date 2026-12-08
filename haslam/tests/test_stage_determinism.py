# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A stage synthesis is a function of its input: the same trial (board, cell, knobs) run twice, in processes with
different PYTHONHASHSEED, writes the same board (search.trial_stage's seeded uuids: KiCad orders a saved board's
items by uuid, and that order steers the greedy steps that read the board back)."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from haslam.route.critical_write import new_uuid, seeded_uuids, soft_uuid, is_soft, uuid_seed

ROOT = Path(__file__).resolve().parents[2]


def test_seeded_uuids_repeat_per_seed_and_nest():
    with seeded_uuids(uuid_seed("a", {"k": 1, "s": {"x", "y"}})):
        a = [new_uuid() for _ in range(3)]
        with seeded_uuids("inner"):
            inner = new_uuid()
        a.append(new_uuid())
    with seeded_uuids(uuid_seed("a", {"s": {"y", "x"}, "k": 1})):   # same key: dict and set order do not matter
        b = [new_uuid() for _ in range(3)]
        with seeded_uuids("inner"):
            assert new_uuid() == inner
        b.append(new_uuid())
    assert a == b and len(set(a)) == 4
    assert all(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", u) for u in a)
    with seeded_uuids("b"):
        assert new_uuid() != a[0]
        assert is_soft(soft_uuid())
    assert new_uuid() != new_uuid()                       # outside any scope: random


_TRIAL = r'''
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[2]); sys.path.insert(0, sys.argv[3])
from test_stage_escape import _setup
from haslam.stage import cells as CL
import search as SR
w = Path(sys.argv[1]); w.mkdir(parents=True, exist_ok=True)
p, b, cell, info, _R = _setup(w)
k = dict(CL.DEFAULT, ind_dir=1, rect_dir=1, out_dir=1, margin=1.0, sw_scale=1.0, n_vias=12, bias=0.0,
         rule_no_gnd_under_ind=1, rule_sw_band_mm=0.0)
r = SR.trial_stage((str(p), cell, k, str(w / "t"), dict(unconnected=10**6, errors={})))
print(json.dumps(dict(error=r.get("error"), board=r.get("board"), synth=r.get("synth")), default=str))
'''


@pytest.mark.kicad
def test_the_same_trial_writes_the_same_board_under_any_hash_seed(tmp_path):
    from haslam.board import pcbnew_io
    if not pcbnew_io.available():
        pytest.skip("needs KiCad's pcbnew")
    out = []
    for h in ("1", "2"):
        w = tmp_path / f"w{h}"
        r = subprocess.run([sys.executable, "-c", _TRIAL, str(w), str(ROOT / "haslam" / "tests"),
                            str(ROOT / "tools" / "research" / "power")], capture_output=True, text=True,
                           env=dict(os.environ, PYTHONHASHSEED=h), timeout=900)
        assert r.returncode == 0, r.stderr[-2000:]
        rec = json.loads(r.stdout.strip().splitlines()[-1])
        assert rec["error"] is None, rec
        out.append(rec)
    # the items the synthesis wrote carry the same uuids, in the same order
    assert out[0]["synth"]["added_uuids"] == out[1]["synth"]["added_uuids"]
    # and the boards are the same item for item (uuids KiCad gave the fixture's own items lacking one aside)
    texts = [re.sub(r'"[0-9a-f]{8}-[0-9a-f-]{27}"', "U", Path(o["board"]).read_text()) for o in out]
    assert texts[0] == texts[1]
