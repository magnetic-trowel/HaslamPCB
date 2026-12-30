# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression checks on the independent study accounting."""
from copy import deepcopy
import pytest

import audit13
import offers13
import yield13


def test_two_opportunities_one_successful_start():
    parent = dict(sha256="h"*64)
    valid = dict(sha256="b"*64, passed="True", mechanical="True",
                 refill_changed="False",saved_opens="0",saved_errors="0",
                 refill_opens="0",refill_errors="0")
    samples = [{("a",1,"human"):parent} for _ in range(2)]
    for pair in yield13.ARMS.values():
        for r,k in zip(samples,pair):
            r["a",1,k] = dict(valid)
    rows = yield13.summarize(*samples)
    assert len(rows)==3 and all(r["artifacts"]==r["qualifying"]==1 for r in rows)
    samples[1]["a",1,"retry"]["refill_opens"]="1"
    with pytest.raises(ValueError,match="inconsistent"):
        yield13.summarize(*samples)


def test_disagree_overlap_and_incompatible_support():
    local = dict(holds={},status="screen_only",baseline="a",order=["a","b"],
                 measurements={"dc_uW":[[10,12],[8,9]]},
                 charge={"order":[],"sources":{}},board_sha256={"a":"ABC","b":"XYZ"})
    def row(label,value):
        axis = {"dc_W":{"peec":dict(low=value*1e-6,high=value*1e-6)}}
        return dict(board="case",seed=2,file_sha=label,strict=True,
                    measurements={"paired":dict(probe_mm=[.5,.25],axes=axis)})
    grade = dict(records=[row("ABC",1),row("XYZ",2)])
    assert audit13.compare(local,grade)[0]["status"]=="reverse"
    other = deepcopy(local)
    other["measurements"]["dc_uW"][1]=[8,11]
    assert audit13.compare(other,grade)[0]["status"]=="local_overlap"
    grade["records"][1]["measurements"]["paired"]["probe_mm"]=[.4,.2]
    assert audit13.compare(local,grade)[0]["status"]=="missing"
    local["holds"]={"invalid":True}
    with pytest.raises(ValueError,match="incomplete"):
        audit13.compare(local,grade)


def test_native_rewrite_isolated(tmp_path):
    parent = tmp_path/"source.kicad_pcb"
    parent.write_bytes(b"original")
    parent.with_suffix(".kicad_pro").write_bytes(b"original rules")
    after = tmp_path/"trial"/"board.kicad_pcb"
    after.parent.mkdir()
    after.write_bytes(b"candidate")
    after.with_suffix(".kicad_pro").write_bytes(b"changed rules")
    bound = offers13.under_original_rules(parent,after)
    assert bound.read_bytes()==b"candidate" and parent.read_bytes()==b"original"
    assert after.with_suffix(".kicad_pro").read_bytes()==b"changed rules"
    assert bound.with_suffix(".kicad_pro").read_bytes()==b"original rules"
    with pytest.raises(FileExistsError):
        offers13.under_original_rules(parent,after)
