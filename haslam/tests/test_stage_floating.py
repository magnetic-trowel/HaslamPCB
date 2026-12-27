# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent on/freewheel terminals for a differential load with a high-side shunt."""
from types import SimpleNamespace as NS
import numpy as np
import pytest
from haslam.stage import switching, commutation, dispatch


def circuit(monkeypatch):
    from haslam.circuit import brief, structures
    # Arbitrary rail labels. The IC senses both ends of R but neither
    # measurement terminal carries the inductor current.
    pins=dict(U=["S","G","P","A"],R=["P","A"],D=["S","P"],L=["S","B"],
              Cin=["P","G"],Cout=["A","B"])
    board=NS(footprints=[NS(ref=r,uuid=r,pads=[NS(number=str(i+1),net=n) for i,n in enumerate(nets)])
                         for r,nets in pins.items()])
    st={"id":"cell:buck:U","class":"buck","topology":"floating_buck","controller":"U","inductor":"L",
        "sw":"S","vin":"P","rail":"P","gnd":"G","vout":"A","output_return":"B",
        "caps":["Cin"],"output_caps":["Cout"],"series_shunt":["R"],
        "switches":{"low":"U","rectifier":"D"}}
    monkeypatch.setattr(brief,"build",lambda *a,**kw:dict(parts={r:dict(ref=r) for r in pins},structures=[st]))
    monkeypatch.setattr(structures,"converter_cells",lambda _: [st])
    return board,st


def test_switched_states_and_commutation_cycle(monkeypatch):
    board,_=circuit(monkeypatch)
    cell,=dispatch.recognize(board)
    assert cell["topology"]=="floating_buck" and cell["reason"] is None
    assert cell["operating_inputs"]["V_out_V"]==["A","B"]
    cell["current_A"]=2.
    drive,_=switching.terminals(board,cell)
    assert switching.state_weights(drive)==(.5,.5)
    expected={"P":{"Cin.1":[2,0],"R.1":[-2,-2],"D.2":[0,2]},
              "A":{"R.2":[2,2],"Cout.1":[-2,-2]},
              "B":{"Cout.2":[2,2],"L.2":[-2,-2]},
              "S":{"L.1":[2,2],"U.1":[-2,0],"D.1":[0,-2]},
              "G":{"U.2":[2,0],"Cin.2":[-2,0]}}
    assert set(drive)==set(expected)
    for net,values in drive.items():
        assert set(values)==set(expected[net])
        for pin,amps in values.items():
            np.testing.assert_array_equal(amps,expected[net][pin])
        np.testing.assert_array_equal(sum(values.values()),[0,0])
    cycle,=commutation.cycles(board,cell)
    assert cycle==[("D","P"),("Cin","P"),("Cin","G"),("U","G"),("U","S"),("D","S")]


@ pytest.mark.parametrize("key",["series_shunt","output_caps","output_return"])
def test_missing_load_boundary_cannot_be_screened_as_grounded(monkeypatch,key):
    board,st=circuit(monkeypatch)
    st.pop(key)
    cell,=dispatch.recognize(board)
    assert cell["reason"]
    with pytest.raises(ValueError):
        dispatch.resolve([cell],dict(schema=dispatch.SCHEMA,modules=[dict(cell=cell["cell"],topology="boost")]))
