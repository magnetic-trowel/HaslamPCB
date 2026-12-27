# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS
import pytest
from haslam.optimization import CoverageError
from haslam.stage import battery_host as host


def test_mesh_schedule_and_converter_priority():
    from haslam.stage.selection import projections
    assert list(map(host.span_for,[.32,.24,.18,.14]))==[1.,.72,.52,.36]
    assert host.span_for(.1)<.36<host.span_for(.15)<.52
    for pitch in (0.,-1.,float("nan")):
        with pytest.raises(CoverageError):
            host.span_for(pitch)
    groups=projections({"converter.battery_loss_W","loss.copper","converter.inverse_hours"})
    assert "converter.battery_loss_W" in next(iter(groups.values()))


def test_loss_refinement_challenges_every_monitored_axis():
    from haslam.stage.promotion import reliable
    def sample(a):
        return {"converter.battery_loss_W":a,"heat.track":a,"loss.copper_ac":a}
    out=reliable({"a":[sample(10),sample(11)]},lambda _:sample(11.1),lambda _:sample(20))
    assert out["unstable"]==["a"]
    assert set(out["mesh_checks"]["a"])==set(sample(1))
    for key in sample(1):
        assert not out["mesh_checks"]["a"][key]["held_out"]
        assert out["bounds"]["a"][key][0]<=10


def test_drive_binding_respects_renumbering_and_does_not_assume_host_connectors():
    design=dict(part="chip",coil="inductor",C1="capA",C2="capB")
    parts={src:dict(ref=src[0]+str(300+int(src[1:])),value=design[key],pins={"1":"rail","2":"ground"})
           for src,key in [("U1","part"),("L1","coil"),("C1","C1"),("C2","C2")]}
    binding=dict(members=parts,boundary="capacitor terminals")
    board=NS(footprints=[NS(ref=x["ref"],value=x["value"],fields={},
                            pads=[NS(number=k,net=n) for k,n in x["pins"].items()]) for x in parts.values()])
    drives=[[("C1.1","U1.1")],[("U1.2","C2.2")],[("J1.2","C1.2")],[("J2.1","C2.1")]]
    assert host.terminal_drives(board,binding,drives,design)==[
        [("C301.1","U301.1")],[("U301.2","C302.2")]]
    with pytest.raises(CoverageError):
        host.terminal_drives(board,binding,drives,dict(design,coil="other"))
    board.footprints[0].fields["MPN"]="different"
    with pytest.raises(CoverageError):
        host.terminal_drives(board,binding,drives,design)
    board.footprints[0].fields.clear()
    board.footprints[0].pads.insert(0,NS(number="1",net="other"))
    with pytest.raises(CoverageError):
        host.terminal_drives(board,binding,drives,design)
    board.footprints[0].pads.pop(0)
    board.footprints[0].pads[0].net="other"
    with pytest.raises(CoverageError):
        host.terminal_drives(board,binding,drives,design)
