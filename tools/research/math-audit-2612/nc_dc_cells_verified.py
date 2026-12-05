# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""VERIFIED (haslam.excite.dc injections(), _ratio, _cell_in, _cell_cap): for every cell class on hand-built plans
(as haslam/tests/test_excite_dc.py builds them) the injections sum to zero on every net group the lumped parts join,
and the source delivers P_out / eta: with the ledger's duty (eta folded into D for a boost and an inverting stage,
D x / eta for a buck) and with the facts' eta (applied once). Rails of either sign. The 4-switch `buckboost` cell is
continuous in V_in / V_out through 1.1, 1 and 0.9, and its I_L is compared with converter.operating().

Two things it prints that are not right, both latent or out of dc.py:
- a cell whose topology is "sepic" or "cuk" (haslam.circuit emits none) gets eta twice in _cell_in (D / (1 - D)
  already holds it, and the result is divided by the cell's eta again): P_in = P_out / eta^2;
- converter.operating("buck_boost_4switch") drops I_L from I_in to I_out at V_in / V_out = 1.1 whenever
  eta < 1 / 1.1 (the buck region with I_in > I_out, which a buck cannot do); dc's max(I_out, I_in) has no step."""
from haslam.excite import dc as DC
from haslam.excite.beliefs import Param
from haslam.physics import converter as CV

X = 0.7


def plan(cls, vin, vout, top=None, rect=None, eta_c=0.9, eta_f=None, I_hi=None):
    pl = DC.Plan()
    pl.grounds = {"GND"}
    pl.pads = {"J1": [("1", "VIN", "", ""), ("2", "GND", "", "")],
               "U1": [("1", "VIN", "power_in", "VIN"), ("2", "SW", "", "SW"), ("3", "GND", "", "GND"),
                      ("4", "VOUT", "", "VOUT"), ("5", "SW2", "", "SW2")],
               "U2": [("1", "VOUT", "power_in", "VDD"), ("2", "GND", "", "GND")]}
    pl.volts = {"VIN": vin, "VOUT": vout}
    c = dict(id="c", cls=cls, src="cell:c", vin="VIN", vout="VOUT", sw="SW", ctrl="U1", rect=rect, ind="L1",
             parts=set(), eta=eta_c)
    if top:
        c["top"] = top
    if cls == "buckboost":
        c["sw2"] = "SW2"
    pl.feeds = {"VOUT": dict(kind="cell", cell=c, ref="U1"),
                "VIN": dict(kind="external", ref="J1", out=["J1.1"], gnd=["J1.2"], rating=None)}
    if I_hi:
        pl.feeds["VOUT"]["I_hi"] = I_hi
    if eta_f:
        pl.feeds["VOUT"]["eta"] = Param("dc:U1", "eta", eta_f, eta_f, eta_f, "", "intent", "script")
    pl.loads = [dict(ref="U2", rail="VOUT", sup=["U2.1"], gnd=["U2.2"], key=("dc:U2", "I_A"))]
    return pl


def nets(pl, inj):
    at = {f"{r}.{n}": net for r, pp in pl.pads.items() for n, net, _, _ in pp}
    s = {}
    for t, a in inj.items():
        s[at[t]] = s.get(at[t], 0.0) + a
    return s


# which nets the lumped parts join (the inductor, a rectifier diode in the copper), per topology
def groups(top, rect):
    if top in ("boost",):
        return [{"VIN", "SW", "VOUT"}] if rect else [{"VIN", "SW"}]
    if top == "inverting_buck_boost":
        return [{"SW", "GND", "VOUT"}] if rect else [{"SW", "GND"}]
    if top == "buckboost":
        return [{"SW", "SW2"}]
    return [{"SW", "VOUT", "GND"}] if rect else [{"SW", "VOUT"}]       # buck, inverting buck: L from SW to VOUT


worst_kcl = worst_p = 0.0
print("class      topology              V_in  V_out rect  eta(facts)  P_in eta / P_out")
for cls, top, vin, vout, rect in [
        ("buck", None, 12, 3.3, None), ("buck", None, 12, 3.3, "D1"), ("buck", None, -12, -3.3, None),
        ("boost", None, 5, 12, None), ("boost", None, 5, 12, "D1"), ("boost", None, -5, -12, None),
        ("inverting", "inverting_buck_boost", 12, -5, None), ("inverting", "inverting_buck_boost", 12, -5, "D1"),
        ("inverting", "inverting_buck_boost", -12, 5, None), ("inverting", "inverting_buck", 12, -5, None),
        ("buckboost", None, 18, 13.5, None), ("buckboost", None, 5, 5, None), ("buckboost", None, 3.3, 5, None),
        ("buckboost", None, -18, -13.5, None)]:
    for eta_f in (None, 0.87):
        t = top or cls
        D = CV.duty("buck_boost_4switch" if t == "buckboost" else t, vin, vout, 0.9)
        pl = plan(cls, vin, vout, top, rect, eta_f=eta_f)
        cv = {("dc:U2", "I_A"): X, "cell:c": {"I_A": 1.0, "D": D}}
        if eta_f:
            cv[("dc:U1", "eta")] = eta_f
        lost = []
        inj = DC.injections(pl, cv, lost)
        assert not lost
        n = nets(pl, inj)
        gs = groups(t, rect)
        sums = [sum(n.get(k, 0.0) for k in g) for g in gs] + [v for k, v in n.items() if not any(k in g for g in gs)]
        worst_kcl = max(worst_kcl, max(abs(v) for v in sums))
        k = inj["J1.1"] * vin * (eta_f or 0.9) / (X * abs(vout))
        worst_p = max(worst_p, abs(k - 1))
        print(f"{cls:10s} {t:21s} {vin:5} {vout:5} {str(rect):5} {str(eta_f):10}  {k:.12f}")
print(f"worst |sum of injections| per net group {worst_kcl:.1e} A; worst |P_in eta / P_out - 1| {worst_p:.1e}")
assert worst_kcl < 1e-12 and worst_p < 1e-12

print("\n4-switch across the region boundaries (I_out 1 A, V_out 10 V, cap from I_hi = 2 A)")
print("V_in/V_out  eta   dc: I_in    I_L     cap    | converter.operating: I_in  I_L   region")
step = 0.0
for eta in (0.9, 0.8):
    prev = None
    for r in (2.0, 1.25, 1.1 + 1e-9, 1.1 - 1e-9, 1.0, 0.9 + 1e-9, 0.9 - 1e-9, 0.7):
        pl = plan("buckboost", 10.0 * r, 10.0, eta_c=eta, I_hi=2.0)
        cv = {("dc:U2", "I_A"): 1.0, "cell:c": {"I_A": 1.0, "D": 0.5}}
        inj = DC.injections(pl, cv)
        op = CV.operating("buck_boost_4switch", 10.0 * r, 10.0, 1.0, eta)
        IL = inj["U1.2"]
        assert abs(inj["U1.5"] + IL) < 1e-12 and abs(inj["J1.1"] * r * eta - 1.0) < 1e-12
        assert abs(IL - max(1.0, inj["J1.1"])) < 1e-12 and abs(DC._cell_cap(pl, "VOUT", cv) - 2.0 / max(1.0, inj["J1.1"])) < 1e-12
        if prev is not None and abs(prev[0] - r) < 1e-8:
            step = max(step, abs(IL - prev[1]))
        prev = (r, IL)
        print(f"{r:10.6f} {eta:5}  {inj['J1.1']:8.5f} {IL:8.5f} {DC._cell_cap(pl, 'VOUT', cv):7.4f} | "
              f"{op.I_in:8.5f} {op.I_L:8.5f}  {op.mode}" + ("   <- differs" if abs(op.I_L - IL) > 1e-9 else ""))
print(f"dc's I_L step across 1.1 and 0.9: {step:.1e} A (continuous)")
a, b = (CV.operating("buck_boost_4switch", 10.0 * r, 10.0, 1.0, 0.8).I_L for r in (1.1 - 1e-9, 1.1))
print(f"converter.operating at eta 0.8: I_L {a:.4f} A just below V_in / V_out = 1.1, {b:.4f} A at it (I_in {1 / (1.1 * 0.8):.4f} A)")

print("\nlatent: a SEPIC or Cuk topology in _cell_in (eta 0.9, 12 V -> 5 V)")
for top, vout in (("sepic", 5.0), ("cuk", -5.0)):
    D = CV.duty(top, 12.0, vout, 0.9)
    got = DC._cell_in(dict(cls="buck", top=top, eta=0.9), 1.0, D)
    print(f"{top:5s} I_in per A out {got:.4f} (right: |V_out| / (V_in eta) = {5 / (12 * 0.9):.4f}; ratio {got / (5 / 10.8):.4f} = 1 / eta)")
