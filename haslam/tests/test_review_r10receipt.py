# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the customer's chosen operating facts on a saved drawing."""
import json
import pytest

from haslam.review import draft, drawing, portfolio, realization
from haslam.review.dc import Snapshot
from haslam.review.__main__ import main
from test_review_r10draft import recipe
from test_review_r10drawing import blank


def test_staging_context_roundtrip_and_narrower_permissions(tmp_path,capsys):
    spec = recipe()
    spec["paths"]["route_sensitive"]=["N"]
    folder=tmp_path/"stage"
    checks={"preserve_nets":["N"]}
    loads={"P":{"J1.1":1.,"J2.1":-1.},"N":{"J1.2":-1.,"J2.2":1.}}
    r=draft.compose(blank(tmp_path),spec,loads=loads,checks=checks,destination=folder)
    def save(key,x):
        p=tmp_path/(key+".json")
        p.write_text(json.dumps(x))
        return str(p)
    b=folder/r["board"]
    args=[str(b),"--receipt",save("receipt",r),"--loads",save("loads",loads)]
    with pytest.raises(SystemExit):
        main(args)
    assert "--checks" in capsys.readouterr().err.splitlines()[-1]
    assert main([*args,"--checks",save("checks",checks)])==0
    report=json.loads(capsys.readouterr().out)
    assert report["staging_evidence"]["inputs_matched"]==["checks","loads"]
    loaded=Snapshot(b).board
    options=dict(loads=loads,checks=checks,intent=None,film=None)
    with pytest.raises(ValueError,match="--loads"):
        realization.verify(loaded,r,**dict(options,loads={}))
    with pytest.raises(ValueError,match="--checks"):
        realization.verify(loaded,r,**dict(options,checks={"preserve_nets":["P"]}))
    trial=dict(boards={"a":str(b),"b":str(b)},baseline="a",routes={"b":r},loads=loads,pitch_mm=.4)
    from pathlib import Path
    with pytest.raises(ValueError,match="--checks"):
        portfolio.load(Path(save("portfolio",trial)))
    result=portfolio.load(Path(save("portfolio",dict(trial,checks=checks))))
    assert len(result["records"])==2
    # Even a sufficiently small movement that leaves copper touching is a placement change.
    loaded.footprints[1].x+=.01
    with pytest.raises(ValueError,match="placement"):
        realization.verify(loaded,r,**options)


def test_routes_only_no_claim_on_unspecified_studies(tmp_path):
    s=Snapshot(blank(tmp_path))
    paths=recipe()["paths"]
    plan=drawing.plan(s,paths,checks={},intent=None)
    saved=drawing.write(s,plan,"exact",tmp_path/"v")
    b=Snapshot(tmp_path/"v"/saved["board"])
    assert not realization.verify(b.board,saved,loads={"P":{}},checks={},intent=None,film=None)["inputs_matched"]
    saved["context"]=realization.context(b.board,{"film":{"F.Cu":10.},"intent":{}})
    with pytest.raises(ValueError,match="--film, --intent"):
        realization.verify(b.board,saved,loads={},checks={},intent=None,film=None)


def test_unauthorized_permissions_name_nets_and_reason(tmp_path):
    s=Snapshot(blank(tmp_path))
    paths=recipe()["paths"]
    with pytest.raises(ValueError,match="route_sensitive.*P.*preserve_nets"):
        drawing.plan(s,dict(paths,route_sensitive=["P"]),checks={},intent=None)
    with pytest.raises(ValueError,match="steer.*N.*P"):
        drawing.plan(s,dict(paths,route_sensitive=["N"],steer=["N"]),checks={"preserve_nets":["N"]},intent=None)
