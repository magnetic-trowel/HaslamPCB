# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The standalone handoff has a small view, an explicit edit and matching evidence."""
import json
import pytest

from haslam.review.__main__ import main
from haslam.review.assist import expand
from test_review_dc import pad, pcb, track

EDGE = '(gr_rect (start -2 -3)(end 14 6)(stroke(width 0.1)(type solid))(fill no)(layer "Edge.Cuts"))'
ID = "abcd1234-abcd-1234-bcde-0123456789ab"


def fixture(tmp_path):
    path = pcb(tmp_path,EDGE+pad("A",0)+pad("B",11)+track(0,11,.2)[:-1]+f'(uuid "{ID}"))')
    load = tmp_path/"load.json"
    load.write_text(json.dumps({"V":{"A.1":.001,"B.1":-.001}}))
    return [str(path),"--loads",str(load),"--pitch",".3"]


def command(capsys, args):
    assert main(args)==0
    return json.loads(capsys.readouterr().out)


def test_bound_handoff(tmp_path, capsys):
    args = fixture(tmp_path)
    r = command(capsys,args+["--assist"])
    assert len(r["assist"]["variants"])>=2
    assert r["lands"]["checked"]==0 and not r["lands"]["complete"]
    saved = tmp_path/"result.json"
    saved.write_text(json.dumps(r))
    view = command(capsys,["--report",str(saved),"--actions","--limit","1"])
    assert not view["assist"]["alternatives"]
    assert view["assist"]["alternative_count"]>0
    first = view["assist"]["try_first"]
    handoff = command(capsys,["--report",str(saved),"--variant",first["id"]])
    assert handoff["trial"]==r["assist"]["variants"][0]
    assert handoff["board_sha256"]==r["board_sha256"]
    assert handoff["pending"]
    assert "ring" not in json.dumps(view["assist"])
    key = next(x["id"] for x in r["assist"]["variants"] if x["kind"]=="joint")
    assert expand(r,key)["trial"]["edit"]["tracks"][ID]>.2
    with pytest.raises(ValueError):
        expand(dict(r,loads_sha256="other"),key)
    with pytest.raises(ValueError):
        expand(r,"unknown")
    r["assist"]["policy"]["preserve_nets"]=["V"]
    with pytest.raises(ValueError):
        expand(r,key)


def test_project_does_not_widen_fixed_or_compact(tmp_path, capsys):
    args = fixture(tmp_path)
    spec = tmp_path/"edit.json"
    spec.write_text(json.dumps({"tracks":{ID[:8]:.46}}))
    checks = tmp_path/"checks.json"
    for config in ({"preserve_nets":["V"]},{"compact_nets":["V"]},{}):
        checks.write_text(json.dumps(config))
        result = command(capsys,args+["--edit",str(spec)]+(["--checks",str(checks)] if config else []))
        info = result["assist"]
        if config:
            assert not info["variants"] and info["projection"]["changes"]
        else:
            assert info["variants"][0]["edit"]["tracks"][ID]==.46
        assert info["policy"]["compact_declared"]==("compact_nets" in config)


def test_settle_fixed_and_rejected_input(tmp_path,capsys):
    args = fixture(tmp_path)
    req = tmp_path/"settle.json"
    req.write_text(json.dumps({"requested":{"A":[1,1,90]},"fixed":["A"]}))
    r=command(capsys,args+["--settle",str(req),"--actions"])
    assert r["placement"]["conflicts"][0]["ref"]=="A"
    assert not r["placement"]["alternatives"]
    req.write_text(json.dumps({"fixed":["Z"]}))
    for invalid in (["--settle",str(req)],["--variant","id"],["--plan",str(req),"--settle",str(req)]):
        with pytest.raises(SystemExit):
            main(args+invalid)
    with pytest.raises(SystemExit):
        main([args[0],"--assist"])


def test_netlist_and_saved_land_balance(tmp_path,capsys):
    part = """(footprint "R_0603_1608Metric" (layer "F.Cu") (at 0 0)
      (property "Reference" "R1")(property "Value" "4R7")
      (pad "1" smd rect (at 0 0) (size .8 .8) (layers "F.Cu")(net "S"))
      (pad "2" smd rect (at 2 0) (size .8 .8) (layers "F.Cu")(net "V")))"""
    before=pcb(tmp_path,EDGE+part+track(-1.2,0,.2,net="S")+track(2,5,.2),"old")
    after=pcb(tmp_path,EDGE+part+track(-1.2,0,.2,net="S")+track(2,5,1.25))
    data=command(capsys,[str(after),"--netlist"])
    assert data["parts"]==[["R1","4R7",[["1","S",""],["2","V",""]]]]
    r=command(capsys,[str(after),"--before",str(before),"--lands","--actions"])
    assert r["lands"]["complete"] and r["lands"]["geometric_warnings"]==1
    row,=r["lands"]["largest_imbalances"]
    assert row["ref"]=="R1" and row["estimated_abs_delta_K"]>0
    assert r["previous_lands"]["geometric_warnings"]==0
