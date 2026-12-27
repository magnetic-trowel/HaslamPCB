# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check differential voltage evidence and terminal conservation independently."""
from types import SimpleNamespace

import pytest

from circuit_fixtures import board,fp
from test_circuit_floating import stage
from haslam.circuit.brief import build
from haslam.excite import dc,params
from haslam.excite.beliefs import Ledger
from haslam.intent import facts
from haslam.physics import converter
from haslam.stage import ledger


SID="cell:buck:U9"


def fixture(extra=False):
    def plug(ref,a,b):
        return fp(ref,"Connector","Connector_Generic:Conn_01x02",
                  [("1",a,"","passive"),("2",b,"","passive")])
    parts=stage()+[plug("J1","bus","GND")]
    if extra:
        parts.append(plug("J8","bright","dim"))
    b=board(parts)
    brief=build(b,facts=False)
    intent={"cells":{SID:dict(V_in_V=24.,V_out_V=9.,eta=.9,I_out_A=.8,f_sw_Hz=600000.)}}
    return b,brief,intent


def test_operating_point_and_ledger_never_read_grounded_output():
    _,brief,intent=fixture()
    intent["nets"]={"bright":{"V_V":23.75,"I_A":3.,"eta":.8}}
    del intent["cells"][SID]["V_out_V"]
    facts.apply(brief,intent)
    cell=next(c for c in brief["structures"] if c.get("id")==SID)
    assert "V_in or V_out unknown" in str(cell["excite"]["basis"])
    src=SimpleNamespace(meta={"cell":SID,"cls":"buck","bus":"bus"})
    op=params.cell(Ledger(),src,brief,None,intent,"")
    assert op["D"].source=="prior" and "differential" in op["D"].basis
    evidence=ledger.stage_facts(brief,cell,dict(intent=intent,datasheets=[]))
    assert "V_out_V" not in ledger.to_intent_cells(evidence)
    assert "differential" in str(evidence["notes"])
    intent["cells"][SID]["V_out_V"]=[8,9,10]
    op=params.cell(Ledger(),src,brief,None,intent,"")
    assert (op["D"].lo,op["D"].typ,op["D"].hi)==pytest.approx((8/24,9/24,10/24))
    assert op["V"].typ==24 and op["I"].typ==.8
    del intent["cells"][SID]["I_out_A"],intent["cells"][SID]["eta"]
    evidence=ledger.stage_facts(brief,cell,dict(intent=intent,datasheets=[]))
    assert evidence["eta"]["source"]!="intent" and evidence["I_out_A"]["source"]!="intent"


def test_load_heat_uses_differential_voltage_or_declines():
    c=dict(id=SID,vout="bright",topology="floating_buck",excite={"I":.8,"V":24.})
    def loss(**points):
        return facts._loss(dict(law="converter",cell=SID),"U9",{SID:c},
                           {"bright":{"volts":23.75}},{"bright":{"V_V":23.75,"eta":.5}},
                           {},{SID},{SID:dict(eta=.9,**points)})
    assert loss() is None
    assert loss(V_out_V=9.)[0]==pytest.approx(.8)
    op=converter.operating("floating_buck",24,9,.8,.9,L=33e-6,f_sw=600000)
    assert op.dI==pytest.approx((24-9)*.375/33e-6/600000)
    assert op.I_sw==op.I_L==.8


def test_per_net_terminal_currents_from_two_state_balance():
    b,brief,intent=fixture()
    currents=dc.planned_injections(b,intent,brief,per_net=True)
    # On-state switch current 0.8 A for 9/24 of the cycle. In the
    # complement the diode sends the winding current back to the bus.
    for token,expect in {"J9.1":-.8,"J9.2":.8,"U9.1":-.3,"U9.2":1/3,
                         "J1.1":1/3,"J1.2":-1/3,"U9.5":-1/30}.items():
        assert currents[token]==pytest.approx(expect)
    for part in b.footprints:
        amps={"L9":.8,"D9":.5,"R9":.8}.get(part.ref)
        if amps:
            for pad in part.pads:
                assert abs(currents[f"{part.ref}.{pad.number}"])==pytest.approx(amps)
    for net in brief["nets"]:
        assert sum(currents.get(f"{f.ref}.{p.number}",0.) for f in b.footprints
                   for p in f.pads if p.net==net)==pytest.approx(0,abs=1e-8)


def test_multiple_exports_require_consistent_explicit_load():
    b,brief,intent=fixture(extra=True)
    with pytest.raises(ValueError,match="choose one floating load"):
        dc.planned_injections(b,intent,brief)
    intent["parts"]={"J8":{"I_A_by_rail":{"bright":.8}}}
    currents=dc.planned_injections(b,intent,brief)
    assert currents["J8.2"]==.8 and "J9.2" not in currents
    intent["parts"]["J8"]["I_A_by_rail"]["bright"]=.7
    with pytest.raises(ValueError,match="disagrees"):
        dc.planned_injections(b,intent,brief)
    del intent["cells"][SID]["V_out_V"]
    with pytest.raises(ValueError,match="differential V_out_V"):
        dc.planned_injections(b,intent,brief)
