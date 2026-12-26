# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Assembly evidence must survive role inference, brief export and circuit construction."""
import pytest

from haslam.circuit import brief
from haslam.excite import models
from test_excite_physics_set import _board, _fp, _pad


@ pytest.mark.parametrize("ref,value,lib", [
    ("CH7", "", "SCREWTERMINAL-3.5MM-2_LOCK"),
    ("JP6", "M02PTH", "1X02@1"),
    ("JP9", "", "headers:1X02@23_LOCK"),
    ("JP7", "POWER_JACKPTH", "POWER_JACK_PTH"),
])
def test_imported_connector_does_not_bridge_output(tmp_path, ref, value, lib):
    b = _board(tmp_path, ["OUT+", "OUT-"], [
        _fp(ref, value, lib, 10, [_pad("1", 0, 1, "OUT+"), _pad("2", 2, 2, "OUT-")], 1)])
    bd = models.build(b, brief.build(b, facts=False))
    assert bd.part_kind[ref][0] == bd.port[ref] == "connector"
    assert all(e.name != ref for e in bd.circuit.elems)


@ pytest.mark.parametrize("value,lib,opened", [
    ("NO Jumper", "SMT-JUMPER_2_NO_NO-SILK", True),
    ("", "SMT-JUMPER_2_NO_NO-SILK", True),
    ("NO Jumper", "1X02@1", True),
    ("", "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad", True),
    ("", "Jumper:SolderJumper-2_P1.3mm_Bridged", False),
    ("", "SMT-JUMPER_2_NC_NO-SILK", False),
    ("", "SMT-JUMPER_2_NC_NO_PASTE", False),
])
def test_jumper_state_reaches_model_without_losing_pads(tmp_path, value, lib, opened):
    b = _board(tmp_path, ["VIN", "AUX"], [
        _fp("SJ5", value, lib, 10, [_pad("1", 0, 1, "VIN"), _pad("2", 2, 2, "AUX")], 1)])
    br = brief.build(b, facts=False)
    rec, = br["parts"].values()
    assert rec["kind"] == "jumper"
    assert (rec["subtype"] == "normally_open") is opened
    bd = models.build(b, br)
    assert bd.net_of["SJ5.1"] == "VIN" and bd.net_of["SJ5.2"] == "AUX"
    assert "SJ5" not in bd.port
    assert [e.kind for e in bd.circuit.elems if e.name == "SJ5"] == ([] if opened else ["short"])
    if opened:
        assert any("SJ5: normally open" in note for note in bd.assumptions)
