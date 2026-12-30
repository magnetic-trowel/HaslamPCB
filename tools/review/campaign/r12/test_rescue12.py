# SPDX-License-Identifier: GPL-3.0-or-later
"""The decision can only see first-slot native receipts."""
import pytest
from rescue12 import apply, choose


def test_replay_preserves_each_accepted_retry():
    clear=dict(errors={},opens=0,sha256="abc")
    for original in ("fit","hybrid",None):
        assert choose("reset_fit",clear,{},dict(choice=original))==("hybrid",original)
    turn=choose("reset_literal",clear,clear,dict(choice="retry"))
    assert turn==("retry","retry")
    for bad in (dict(clear,errors={"clearance":2}),dict(clear,opens=1),{},dict(clear,sha256=None)):
        assert choose("reset_literal",bad,clear,{})==("auto","auto")
        assert choose("reset_fit",bad,bad,{})==("auto",None)


def test_no_upgrade_despite_clean_native_status():
    g=dict(records=[dict(arm="automatic",id="auto",board="A",case="x",seed=2,
                         chosen=False,strict=False,artifact_sha="b",file_sha="x")])
    n=dict(rows=[dict(board="A",seed=2,eligible={"auto":"x"},arm="reset_fit",choice="auto")])
    r=apply(g,n)
    assert r["records"][-1]["chosen"] and not r["records"][-1]["strict"]
    assert len(g["records"])==1 and not g["records"][0]["chosen"]
    n["rows"][0]["eligible"]["auto"]="edited"
    with pytest.raises(ValueError,match="changed"):
        apply(g,n)
