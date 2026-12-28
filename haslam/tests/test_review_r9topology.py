# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recognize connectivity and polarity under arbitrary names, before any field solve."""
from haslam.review import assist
from haslam.review.dc import Snapshot
from haslam.review.intent import inspect
from haslam.review.suggest import analyze
from test_review_dc import pcb
from test_review_suggest import part


def device(ref,x,*pins):
    pads = "".join(f'(pad "{k}" smd rect (at 0 {i*2}) (size 1 1) '
                   f'(layers "F.Cu")(net "{net}")(pinfunction "{fn}"))'
                   for i,(k,net,fn) in enumerate(pins))
    return f'(footprint "Device" (layer "F.Cu") (at {x} 0) (property "Reference" "{ref}") {pads})'


def survey(tmp_path,data):
    board = Snapshot(pcb(tmp_path,data))
    report = {"inspect":inspect(board),"board_sha256":board.saved.board_sha256}
    return board,assist.netlist(report)


def test_rectified_output_and_polarity(tmp_path):
    data = device("U4",6,("a","input","VIN"),("b","p","LX"),("c","n","GND"))
    data += part("L8",4,"input","p")+part("C8",11,"o","n")+part("C3",20,"o","n")
    data += part("C2",0,"input","n")
    board,info = survey(tmp_path,data+device("D4",8,("A","p",""),("C","o","")))
    row, = info["commutation"]["candidates"]
    assert row["drive_to_confirm"]==[["p","U4.b","D4.A"],["o","D4.C","C8.1"],["n","C8.2","U4.c"]]
    assert row["pulsed_capacitor_side"]=="output"
    assert row["other_capacitors"]==["C3"] and row["inductors"]==["L8"]
    assert set(row["bank_to_confirm"])=={"C8","C3"}
    assert sorted(row["bank_to_confirm"]["C3"]["pins"])==[["n","C3.2"],["o","C3.1"]]
    restricted = analyze(board,{"in":{"rail":"input"},"out":{"rail":"o"}})
    assert not any(h.get("switch") for h in restricted["in"]["hypotheses"])
    assert len(restricted["out"]["hypotheses"])==2
    for d in (part("D4",8,"p","o"),device("D4",8,("a","o","A"),("k","p","K"))):
        _,info = survey(tmp_path,data+d)
        assert "commutation" not in info


def test_catch_path_and_spare_ground_pin(tmp_path):
    data = (device("U1",5,("1","VIN","PVIN"),("2","edge","PH"))
            +part("C1",0,"VIN","GND")+part("L1",11,"edge","out")
            +device("D2",8,("1","edge","K"),("2","GND","A")))
    _,card = survey(tmp_path,data)
    row, = card["commutation"]["candidates"]
    assert row["pulsed_capacitor_side"]=="input"
    assert row["drive_to_confirm"]==[["VIN","C1.1","U1.1"],["edge","U1.2","D2.1"],["GND","D2.2","C1.2"]]


def test_matching_function_is_not_clearance_to_energize_a_contact(tmp_path):
    data = (device("IC8",5,("1","x","VIN"),("4","feedback","VOUT"),
                   ("2","feedback","FB"),("8","y","GND"),("6","z","L"))
            +part("C8",0,"feedback","y")+part("L8",8,"x","z"))
    b,card = survey(tmp_path,data)
    h, = analyze(b,{"auto":{}})["auto"]["hypotheses"]
    assert "drive" not in h
    row, = card["commutation"]["candidates"]
    assert row["drive_to_confirm"]==[["feedback","IC8.4","C8.1"],["y","C8.2","IC8.8"]]
    contacts, = row["unresolved_contacts"]
    assert contacts["function_match"]=="IC8.4"
    assert "FB" in contacts["pin_functions"] and "IC8.2" in contacts["candidate_pads"]


def test_device_ignore_and_ambiguous_return(tmp_path):
    data = (device("U1",5,("1","VIN","VIN"),("2","SW","SW"),
                   ("3","GND","GND"),("4","GND","PGND"))
            +part("L1",7,"SW","VOUT")+part("C1",0,"VIN","GND"))
    board,card = survey(tmp_path,data)
    row, = card["commutation"]["candidates"]
    assert "drive_to_confirm" not in row and row["path_to_confirm"]
    h = analyze(board,{"manual":{"roles":{"U1":"ignore"}}})
    assert not h["manual"]["hypotheses"]
