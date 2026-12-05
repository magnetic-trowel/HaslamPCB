# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""BUG (haslam.excite.dc plan(), cells): an integrated 4-switch buck-boost found by haslam.circuit never becomes
the one `buckboost` cell that merge_buckboost() and injections() model. circuit.structures._buck_boost emits its
two legs with `rail` only (no `vin`, no `vout`), so both cells read vin = vout = None, the merged cell feeds no rail
and plan() falls back to a generic switching regulator: no inductor current at SW1 / SW2 (their copper carries no
DC), the class efficiency 0.85 (0.75 .. 0.95) in place of the cell's 0.9, and no cap from the cell's current.

The board: J1 -> VIN, U1 (TPS63020: VIN, L1, L2, VOUT, PGND) with L1 between its switch pins, J2 on VOUT at 1 A.
Second run: the same brief with each leg's vin / vout filled from its own and its sibling's `rail` (the proposed
fix), which reaches the buckboost branch: I_L = max(I_out, I_in) out of SW1 and back at SW2.

Also: the merged cell's cap I_hi is its buck leg's I_A only, which is (0, 0, 0) in the boost region (the leg is
static), so there the converter has no cap at all (shown on the external-FET fixture of haslam/tests)."""
import os
import pathlib
import sys
import tempfile

from haslam.board import kicad_file
from haslam.circuit import brief as B
from haslam.excite import dc as DC
from haslam.excite import models as M
from haslam.excite import sources as S
from haslam.excite.evaluate import ledger_for


def pad(num, x, net_id, net, fn="", pt=""):
    extra = (f' (pinfunction "{fn}")' if fn else "") + (f' (pintype "{pt}")' if pt else "")
    return (f'\t\t(pad "{num}" smd rect (at {x} 0) (size 0.8 0.8) (layers "F.Cu") (net {net_id} "{net}"){extra}'
            f' (uuid "00000000-0000-0000-0001-{net_id:06d}{int(x * 10):03d}{ord(str(num)[0]):03d}"))\n')


def fp(ref, value, lib, at, pads, k):
    return (f'\t(footprint "{lib}" (layer "F.Cu") (uuid "00000000-0000-0000-0000-{k:012d}") (at {at} 10)\n'
            f'\t\t(property "Reference" "{ref}" (at 0 0) (layer "F.SilkS"))\n'
            f'\t\t(property "Value" "{value}" (at 0 1) (layer "F.Fab"))\n' + "".join(pads) + '\t)\n')


def board(d):
    nets = ["VIN", "GND", "VOUT", "SW1", "SW2"]
    fps = [fp("J1", "Conn_01x02", "Connector:Header_1x02", 2, [pad("1", 0, 1, "VIN"), pad("2", 1, 2, "GND")], 1),
           fp("U1", "TPS63020", "Package_SON:VSON-14", 15,
              [pad("1", 0, 1, "VIN", "VIN", "power_in"), pad("2", 1, 4, "SW1", "L1", "passive"),
               pad("3", 2, 5, "SW2", "L2", "passive"), pad("4", 3, 3, "VOUT", "VOUT", "power_out"),
               pad("5", 4, 2, "GND", "PGND", "power_in")], 2),
           fp("L1", "2.2uH", "Inductor_SMD:L_1210", 25, [pad("1", 0, 4, "SW1"), pad("2", 2, 5, "SW2")], 3),
           fp("C1", "10uF", "Capacitor_SMD:C_0805", 30, [pad("1", 0, 1, "VIN"), pad("2", 2, 2, "GND")], 4),
           fp("C2", "22uF", "Capacitor_SMD:C_0805", 35, [pad("1", 0, 3, "VOUT"), pad("2", 2, 2, "GND")], 5),
           fp("C3", "22uF", "Capacitor_SMD:C_0805", 40, [pad("1", 0, 3, "VOUT"), pad("2", 2, 2, "GND")], 7),
           fp("J2", "Conn_01x02", "Connector:Header_1x02", 50, [pad("1", 0, 3, "VOUT"), pad("2", 1, 2, "GND")], 6)]
    head = '(kicad_pcb (version 20240108) (generator "test")\n\t(net 0 "")\n' + \
        "".join(f'\t(net {i} "{n}")\n' for i, n in enumerate(nets, 1))
    edge = "".join(f'\t(gr_line (start {a} {b}) (end {c} {e}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts"))\n'
                   for a, b, c, e in ((0, 0, 60, 0), (60, 0, 60, 20), (60, 20, 0, 20), (0, 20, 0, 0)))
    p = pathlib.Path(d) / "t.kicad_pcb"
    p.write_text(head + edge + "".join(fps) + ")\n")
    return kicad_file.load(p, rules=False)


def fill_rails(br):
    """The proposed fix, applied to the brief: a 4-switch leg's input is the buck leg's rail, its output the boost's."""
    sts = [s for s in br["structures"] if s.get("topology") == "buck_boost_4switch"]
    for s in sts:
        sib = next(x for x in sts if x["id"] != s["id"] and x["controller"] == s["controller"])
        s["vin"], s["vout"] = (s["rail"], sib["rail"]) if s["class"] == "buck" else (sib["rail"], s["rail"])


def flow(b, br, intent):
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    P, _ = ledger_for(bd, br, srcs, intent)
    pl = DC.plan(b, br, bd, P, srcs, intent)
    cv = {(p.subject, p.name): p.typ for p in pl.params}
    for s in srcs:
        if s.kind == "cell":
            cv[s.name] = {k: p.typ for k, p in P[s.name].items()}
    lost = []
    inj = DC.injections(pl, cv, lost)
    assert not DC.imbalance(pl, inj, lost)
    return pl, inj


print("V_in V_out  brief          feed       I_in    SW1     SW2     P_in/P_out   right: SW1 = -SW2 = I_L, P_in/P_out 1/0.9")
for vin, vout in ((12.0, 5.0), (5.0, 5.0), (3.6, 5.0)):
    intent = {"nets": {"VIN": {"source": "J1", "V_V": vin}, "VOUT": {"V_V": vout}}, "parts": {"J2": {"I_A": [1.0, 1.0]}}}
    for fix in (False, True):
        with tempfile.TemporaryDirectory() as d:
            b = board(d)
            br = B.build(b)
            if fix:
                fill_rails(br)
            pl, inj = flow(b, br, intent)
        io = -inj["J2.1"]
        IL = io * max(1.0, vout / (0.9 * vin))
        print(f"{vin:4g} {vout:4g}   {'vin/vout filled' if fix else 'as built      '} {pl.feeds['VOUT']['kind']:9s} "
              f"{inj['J1.1']:7.4f} {inj.get('U1.2', 0.0):7.4f} {inj.get('U1.3', 0.0):7.4f} "
              f"{inj['J1.1'] * vin / (io * vout):8.4f}     I_L {IL:.4f} A at I_out {io:.3f} A")
        if not fix:
            assert pl.feeds["VOUT"]["kind"] == "switching" and "U1.2" not in inj, "the bug is gone"

# the merged cell's cap comes from its buck leg alone
os.environ["HASLAM_CELLS_EXTBB"] = "1"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "haslam" / "tests"))
from hotloop_fixtures import write_extbb_board  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    b = kicad_file.load(str(write_extbb_board(pathlib.Path(d))))
    intent = {"nets": {"+12V": {"source": "J1", "V_V": 12.0}, "+15V": {"V_V": 15.0}}, "parts": {"J2": {"I_A": [3.0, 3.0]}}}
    br = B.build(b)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    P, _ = ledger_for(bd, br, srcs, intent)
    pl = DC.plan(b, br, bd, P, srcs, intent)
f = pl.feeds["+15V"]
his = {s.name: P[s.name]["I"].hi for s in srcs if s.kind == "cell"}
print(f"\nexternal-FET 4-switch, 12 V -> 15 V (boost region): cell {f['cell']['cls']}, ledger I_A tops {his}; "
      f"I_hi {f.get('I_hi')} (right: the boost leg's {max(his.values())} A, an output cap of "
      f"{max(his.values()) / (15 / (0.9 * 12)):.2f} A)")
