# SPDX-License-Identifier: GPL-3.0-or-later
"""Detect cuts in the intended circuit, independently of routed connectivity."""
import json

import pytest

from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.dc_paths import survey
from test_review_dc import pcb
from test_review_r8settle import FRAME


def device(ref, x, a, b, value, extra=""):
    return f'''(footprint "Device" (at {x} 0) (layer "F.Cu") {extra}
        (property "Reference" "{ref}") (property "Value" "{value}")
        (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net "{a}"))
        (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net "{b}")))'''


def test_capacitor_only_return_is_not_a_dc_path(tmp_path, capsys):
    p = pcb(tmp_path, FRAME + device("BT1",-4,"V","RET","Battery_Cell")
            + device("U2",0,"V","GND","unknown") + device("C6",4,"GND","RET","4.7µF"))
    request = tmp_path/"sketch.json"
    request.write_text("{}")
    assert main([str(p),"--sketch",str(request)]) == 0
    result = json.loads(capsys.readouterr().out)["circuit"]
    row, = result["findings"]
    assert row["kind"]=="no_board_dc_path" and row["confidence"]=="inferred"
    assert row["boundary"]==[dict(ref="C6",kind="capacitor",nets=["GND","RET"])]
    assert row["terminals"]==["BT1.1","BT1.2"]
    main([str(p),"--netlist"])
    assert json.loads(capsys.readouterr().out)["circuit_review"]["first"] == row
    main([str(p),"--inspect","--next"])
    assert json.loads(capsys.readouterr().out)["step"] == row["question"]


def test_explicit_source_cannot_supply_its_own_return(tmp_path):
    source = device("J1",-4,"V","RET","Barrel")
    def run(extra="", terminals=("J1.1","J1.2")):
        board = Snapshot(pcb(tmp_path, FRAME + source + extra)).board
        return survey(board, dict(adapter=dict(source="brief", confidence="declared",
                                             terminals=list(terminals))))
    assert run()["sources"][0]["status"]=="no_board_dc_path"
    assert run(device("D1",0,"V","RET","diode"))["sources"][0]["status"]=="possible"
    assert run(device("D1",0,"V","RET","diode","(attr dnp)"))["findings"][0]["boundary"][0]["kind"]=="DNP"
    assert run(device("J2",0,"V","RET","External"))["findings"]==[]
    with pytest.raises(ValueError, match="unambiguous"):
        run(device("J1",0,"V","RET","dup"))
    with pytest.raises(ValueError, match="unambiguous"):
        run(terminals=["J1.1","X.1"])


def test_no_overlap_between_value_and_connectivity_warnings(tmp_path):
    p = pcb(tmp_path, FRAME + device("BAT1",-4,"V","V","Battery_Cell")
            + device("L2",0,"V","A","22uF") + device("C1",4,"V","A","22u"))
    data = survey(Snapshot(p).board)
    assert [(r["kind"],r.get("ref")) for r in data["findings"]] == [
        ("unit_disagreement","L2"), ("same_net",None)]
    # An operator-supplied role is stronger than the reference guess.
    assert survey(Snapshot(p).board, roles={"L2":"capacitor"})["findings"][0]["kind"]=="same_net"
