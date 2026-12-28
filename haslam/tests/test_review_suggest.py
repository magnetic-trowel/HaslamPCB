# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

from haslam.review.dc import Snapshot
from haslam.review.suggest import analyze
from haslam.review.loops import analyze as solve
from test_review_dc import pcb, track


def part(ref, x, *nets):
    pads = "".join(f'(pad "{i+1}" smd rect (at 0 {i*2}) (size 1 1) '
                   f'(layers "F.Cu") (net "{net}"))' for i, net in enumerate(nets))
    return f'(footprint "Device" (layer "F.Cu") (at {x} 0) (property "Reference" "{ref}") {pads})'


def test_auto_integrated_commutation_and_decoupling(tmp_path):
    device = part("U1", 11, "VIN", "GND", "SW", "3V3")
    caps = part("C1", 0, "VIN", "GND")+part("C2", 22, "3V3", "GND")
    b = Snapshot(pcb(tmp_path, device+caps+part("L1", 15, "SW", "3V3")
                     +track(0, 11, net="VIN")+track(0, 11, y=2, net="GND")))
    rows = analyze(b, {"auto": {}, "load": {"roles": {"U1": "load"}, "rail": "VIN"}})
    json.dumps(rows, allow_nan=False)
    h, downstream = rows["auto"]["hypotheses"]
    assert h["kind"] == "integrated_commutation" and h["inductors"] == ["L1"]
    assert h["drive"] == [["VIN", "C1.1", "U1.1"], ["GND", "U1.2", "C1.2"]]
    assert downstream["kind"] == "decoupling"
    assert solve(b, {"input": {"drive": h["drive"]}})["input"]["drive_area_mm2"] > 0
    assert rows["load"]["hypotheses"][0]["kind"] == "decoupling"
    assert rows["load"]["evidence"]["U1"]["source"] == "explicit"


def test_discrete_explicit_roles_and_bad_input(tmp_path):
    b = Snapshot(pcb(tmp_path, part("X1", 0, "a", "b")+part("X2", 5, "a", "c", "g")
                     +part("X3", 10, "c", "b", "g")))
    intent = {"rail": "a", "return": "b", "switch": "c",
              "roles": {"X1": "capacitor", "X2": "high_side", "X3": "low_side"}}
    rows = analyze(b, {"manual": intent, "auto": {}, "bad": {"roles": {"missing": "load"}},
                       "same": {"rail": "a", "return": "a"}})
    assert rows["auto"]["warnings"] and not rows["auto"]["hypotheses"]
    assert rows["manual"]["hypotheses"][0]["drive"] == [
        ["a", "X1.1", "X2.1"], ["c", "X2.2", "X3.1"], ["b", "X3.2", "X1.2"]]
    assert "error" in rows["bad"] and "error" in rows["same"]


def test_repeated_land_never_picks_first(tmp_path):
    b = Snapshot(pcb(tmp_path, part("C1", 0, "VDD", "GND")+part("U1", 5, "VDD", "GND", "GND")))
    row = analyze(b, {"auto": {}})["auto"]
    h, = row["hypotheses"]
    assert "drive" not in h and row["warnings"]
    assert h["unresolved_contacts"][0]["candidate_pads"] == ["U1.2", "U1.3"]
