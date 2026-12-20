# SPDX-License-Identifier: GPL-3.0-or-later
from haslamsynth import Design, PartDef, PinDef


def build():
    d = Design(
        "converter-test",
        title="Copper test fixture",
        brief="Simulation only. Ideal converter with no isolation or safety components.",
    )
    d.require(
        "REQ-1", "Benchmark 12 to 240 V DC or AC 50/60/400 Hz to 5.1/9/12/20 V at 3 A", verify="simulation"
    )
    b = d.block("ports", title="Abstract ports")

    def port(ref, numbers):
        return b.add(
            PartDef(
                value=ref + "TEST",
                generic=True,
                in_bom=False,
                prefix=ref[0],
                pins=[PinDef(i, "P" + str(i)) for i in numbers],
                footprint="custom:" + ref + "TEST",
            ),
            ref=ref,
        )

    j = port("J1", [1, 2])
    u = port("U1", [1, 2, 3, 4])
    k = port("J2", [3, 4])
    for i, n in enumerate(["VIN", "PGND", "VBUS", "GND"], 1):
        x = d.net(
            n,
            v=(0, 240 if i == 1 else 20) if i % 2 else 0,
            kind="power" if i % 2 else "ground",
            i_max=60 / 10.8 if i < 3 else 3,
            width_mm=4.4 if i < 3 else 2.3,
        )
        x.connect(u[i], (j if i < 3 else k)[i])
    for i in range(4):
        o = port("X" + str(i + 1), [1])
        o.nc_pins(1, reason="Floating mechanical copper obstacle")
    d.board(width_mm=76, height_mm=20, layers=2, fab="jlc-2layer-1oz")
    d.haslam.net("VIN", 12, range_V=(12, 240), source="J1", why="Synthetic input envelope")
    d.haslam.net(
        "VBUS",
        20,
        range_V=(5.1, 20),
        source="U1",
        from_="VIN",
        kind="switching",
        eta=(0.9, 0.9),
        why="Ideal test converter",
    )
    d.haslam.part("J2", I_A=3, why="Constant current load")
    return d
