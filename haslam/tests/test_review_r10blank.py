# SPDX-License-Identifier: GPL-3.0-or-later
"""Do not promote the first filename to an incumbent when comparing blank starts."""
import json

import pytest

from haslam.review.contrast import contrasts
from haslam.review.portfolio import load
from haslam.review.trade import compact, decision, table
from test_review_dc import pcb, pad, track


def panel(tmp_path):
    blank = pad("A",0)+pad("B",8)
    pcb(tmp_path,blank,"bare")
    pcb(tmp_path,blank+track(0,3),"open")
    pcb(tmp_path,blank+track(0,8,.4),"thin")
    pcb(tmp_path,pad("A",0)+pad("B",6)+track(0,6,.8),"wide")
    return dict(blank="bare.kicad_pcb",loads={"V":{"A.1":1,"B.1":-1}},pitch_mm=.5,
                observe_nets=["V"],boards={k:k+".kicad_pcb" for k in ("open","thin","wide")})


def analyze(tmp_path,config,refine=False):
    p=tmp_path/"portfolio.json"
    p.write_text(json.dumps(config))
    return load(p,refine=refine)


def test_blank_invalid_first_is_neither_parent_nor_winner(tmp_path):
    config=panel(tmp_path)
    result=analyze(tmp_path,config,refine=True)
    assert set(result["unresolved"])=={"open"}
    assert result["recommended"]=="wide"
    assert result["records"]["wide"]["confirmation"]
    assert result["blank"]["reference"] in ("thin","wide")
    other="wide" if result["baseline"]=="thin" else "thin"
    assert not result["records"][other]["metal_change"]["V"].get("unchanged")
    for present in (contrasts,decision,table,compact):
        assert present(result)["blank"]==result["blank"]
    config["boards"]=dict(reversed(list(config["boards"].items())))
    assert analyze(tmp_path,config)["recommended"]=="wide"
    del config["blank"]
    result=analyze(tmp_path,dict(config,baseline="open"))
    assert result["recommended"] is None and len(result["unresolved"])==3


def test_blank_requires_matching_design_and_protected_geometry(tmp_path):
    config=panel(tmp_path)
    name=pcb(tmp_path,pad("A",0).replace("(size 1 1)","(size 1.5 1)")+
             pad("B",3)+track(0,3,.8),"changed")
    config["boards"]["changed"]=name.name
    result=analyze(tmp_path,config)
    assert any("differ from blank" in m for m in result["unresolved"]["changed"])
    assert result["recommended"]=="wide"
    config["checks"]={"preserve_nets":["V"]}
    result=analyze(tmp_path,config)
    assert result["recommended"] is None and result["frontier"]==[]
    assert all("protected geometry differs from blank" in reasons for reasons in result["unresolved"].values())
    assert "Keep the input" not in decision(result)["step"]


def test_blank_refuses_existing_routes_locks_and_ambiguous_authority(tmp_path):
    config=panel(tmp_path)
    with pytest.raises(ValueError,match="never both"):
        analyze(tmp_path,dict(config,baseline="wide"))
    with pytest.raises(ValueError,match="contains copper"):
        analyze(tmp_path,dict(config,blank="thin.kicad_pcb"))
    with pytest.raises(ValueError,match="common unrouted board"):
        analyze(tmp_path,dict(config,blank=True))
    path=tmp_path/config["blank"]
    path.write_text(path.read_text().replace('(at 0 0)','(locked yes) (at 0 0)',1))
    result=analyze(tmp_path,config)
    assert result["recommended"] is None
    assert "protected geometry differs from blank" in result["unresolved"]["thin"]
