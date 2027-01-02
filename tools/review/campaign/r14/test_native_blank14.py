# SPDX-License-Identifier: GPL-3.0-or-later
"""The no-zone route must never attest a different board or admit changed metal."""
from copy import deepcopy

import pytest
from native_blank14 import receipt,identical_bare
from options14 import bundle,stamp


@ pytest.fixture
def check_job(tmp_path):
    a,b,c=[tmp_path/(v+".kicad_pcb") for v in ("submitted","candidate","refill")]
    for f in (a,b,c):
        f.write_bytes(b"actual")
        f.with_suffix(".kicad_pro").write_bytes(b"actual rules")
    r=dict(strict=True,submitted_clean=True,refill_clean=True,changed_fill_mm2={},issues=[],
           saved_sha256=stamp(c))
    return a,c,bundle(a),dict(job="job",result=r),"job"


def test_identical(check_job):
    assert "migration" not in receipt(*check_job)
    a,c,files,native,job=check_job
    c.write_bytes(b"formatter changed")
    with pytest.raises(ValueError,match="output"):
        receipt(*check_job)
    native["result"]["saved_sha256"]=stamp(c)
    result=receipt(*check_job)
    assert result["board_sha256"]==stamp(a)!=stamp(c)
    assert result["migration"]["files"]==bundle(c)
    c.with_name("candidate.kicad_pcb").write_bytes(b"some other board")
    with pytest.raises(ValueError,match="submission"):
        receipt(*check_job)


def test_native_input_guards(check_job):
    a,c,files,native,job=check_job
    for key,value in [("strict",False),("refill_clean",False),("submitted_clean",False),
                      ("changed_fill_mm2",{"B.Cu":1e-12}),("issues",["open"])]:
        data=deepcopy(native)
        data["result"][key]=value
        with pytest.raises(ValueError):
            receipt(a,c,files,data,job)
    c.with_suffix(".kicad_pro").write_bytes(b"other rules")
    with pytest.raises(ValueError):
        receipt(*check_job)


def test_no_zone_geometry():
    old=dict(zones=0,copper_mask="x",canonical="y",rules="z",vias=16,pose="a")
    assert identical_bare(old,dict(old))==old
    for k in old:
        for pair in [(old,dict(old,**{k:1})),(dict(old,**{k:1}),old)]:
            with pytest.raises(ValueError):
                identical_bare(*pair)
    with pytest.raises(ValueError):
        identical_bare(dict(old,zones=1),dict(old,zones=1))


@ pytest.mark.parametrize("metadata",[
    {"enabled":True,"sheetname":""},
    {"enabled":False,"sheetname":"Power"},
    {"enabled":False,"component_class":""},
    {"enabled":False,"sheetname":"","extra":False},
    {"enabled":0,"sheetname":""},
    {"enabled":False},
    None,
])
def test_disabled_empty_placement_is_the_only_materialized_default(metadata):
    from physical_alias14 import placement_default
    assert placement_default({"sheetname":"","enabled":False})
    assert not placement_default(metadata)


def test_zone_requires_a_saved_fill_even_with_disabled_placement():
    from types import SimpleNamespace
    from physical_alias14 import bare_fingerprint
    fake=SimpleNamespace(board=SimpleNamespace(zones=[None]))
    with pytest.raises(ValueError,match="zero copper zones"):
        bare_fingerprint(fake,{})
