# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Switching probes must use the same power devices as the loop detector."""
from types import SimpleNamespace as NS
import numpy as np
from haslam.stage import switching, commutation


def fixture(kind):
    nets=dict(vin="A",vout="B",sw="S",gnd="G")
    rail,quiet=("A","B") if kind=="buck" else ("B","A")
    pins=dict(U=[rail,"G","S","G"],Q=[rail,"S"],F=["S","G"],L=["S",quiet],
              Cin=["A","G"],Cout=["B","G"])
    b=NS(footprints=[NS(ref=r,pads=[NS(net=n,number=str(i+1)) for i,n in enumerate(row)])
                     for r,row in pins.items()])
    roles=dict(controller=["U"],switches=["Q","F"],inductor=["L"],
               input_caps=["Cin"],output_caps=["Cout"])
    return b,dict(topology=kind,nets=nets,roles=roles)


def test_external_leg_takes_precedence_over_switch_sensing_pins():
    for kind,sign in (("buck",1),("boost",-1)):
        b,c=fixture(kind)
        assert commutation.switch_legs(b,c)==(["Q"],["F"])
        drive,loops=switching.terminals(b,c)
        assert switching.state_weights(drive)==(.5,.5)
        assert "U" not in loops[0][0]
        for probes in drive.values():
            assert not any(t.startswith("U.") for t in probes)
            np.testing.assert_allclose(sum(probes.values()),[0,0])
        np.testing.assert_array_equal(drive["S"]["Q.2"],[sign,0])
        np.testing.assert_array_equal(drive["S"]["F.1"],[0,sign])
        np.testing.assert_array_equal(drive["S"]["L.1"],[-sign,-sign])
        np.testing.assert_array_equal(drive["G"]["F.2"],[0,-sign])
        np.testing.assert_array_equal(drive["A"]["Cin.1"],[1,0 if kind=="buck" else 1])
        np.testing.assert_array_equal(drive["B"]["Cout.1"],[-1,-1 if kind=="buck" else 0])


def test_boost_diode_and_grounded_enable():
    b,c=fixture("boost")
    c["roles"]["switches"]=["Q","U"]
    controller=b.footprints[0]
    controller.pads[1].pinfunction="GND"
    controller.pads[3].pinfunction="ON/OFF"
    drive,_=switching.terminals(b,c)
    assert "U.4" not in drive["G"]
    np.testing.assert_array_equal(drive["G"]["U.2"],[0,1])
    assert "U.1" not in drive["B"]
