# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent current integration and charge checks on a saved battery19n26 sweep."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from caps18g import capacitor, data
from battery19n26 import digest, board_hashes
from cell18b import pulse
from model18f import PARTS, point, surface, require
from power18g import metrics, plan, scenario


def check_inputs(deck, results, boards=None):
    """Require a complete paired export. Hashes detect accidental mismatches."""
    require(results.get("sha256") == digest({k:v for k,v in results.items() if k!="sha256"}),
            "missing or inconsistent paired sweep checksum")
    require(results.get("deck_sha256") == digest(deck), "different converter deck")
    hashes = results.get("boards_sha256", {})
    require(set(hashes)=={"parent","child"} and all(len(v)==64 for v in hashes.values()),
            "incomplete board hashes")
    if boards is not None:
        require(hashes == board_hashes(*boards), "different board pair or order")
    return dict(boards_checked=boards is not None, boards_sha256=hashes,
                deck_sha256=results["deck_sha256"], sweep_sha256=results["sha256"])


def integrate(z, henry, resistance):
    """Hold gate timing, initial current and line fixed. Integrate i, q and i²dt."""
    current = z["valley"]
    charge = copper = 0.
    for j, (duration, drive, r) in enumerate((
            (z["on"], z["v"]-z["o"], z["rh"]), (z["off"], -z["o"], z["rl"]))):
        def rhs(t, state):
            i = state[0]
            return [(drive-r*i)/henry, i, i*i]
        sol = solve_ivp(rhs, [0., duration], [current, 0., 0.], method="DOP853",
                        rtol=1e-11, atol=[1e-13, 1e-20, 1e-20])
        require(sol.success, "pulse integration")
        current, q, action = sol.y[:, -1]
        if not j:
            peak = current
        charge += q
        copper += resistance[j, j]*action
    return dict(peak_A=peak, average_A=charge*z["rate"], copper_W=copper*z["rate"],
                closure_A=current-z["valley"])


def start(deck, temp):
    """Conditional soft start for grounded VSET only, TI SLVSFU8C §§6.5,7.3.2."""
    part = deck["design"]
    pins = deck["host"]["members"]["U1"]["pins"]
    require(part["part"] == "TPS628437DRLR" and pins["1"] != pins["2"] and pins["3"] == pins["1"] and
            pins["4"] == pins["2"], "requires TPS628437, VSET grounded and EN tied to VIN")
    name = part["C2"]
    end = .95*deck["request"]["vout_V"]
    curve = data(name)["curves"]["capacitance_vs_dc_bias_smallsignal_model"]["points"]
    volts = [0., *[v for v, _ in curve if 0 < v < end], end]
    caps = [capacitor(name, v, temp) for v in volts]
    # Exact integral of the piecewise-linear differential C(V) model.
    charge = {k:sum(dv*(a[k]+b[k])*5e-7 for dv,a,b in zip(np.diff(volts),caps,caps[1:]))
              for k in ("low","typ","high")}
    # Datasheet table gives 0–95% time, no minimum duration.
    return dict(charge_C=charge, capacitor_mean_A_at_typical_time={k:q/.0007 for k,q in charge.items()},
                delay_typ_s=.00033, delay_max_s=.00056, soft_start_typ_s=.0007,
                soft_start_max_s=.001, minimum_duration_known=False,
                inrush_peak_verified=False)


def process(d, z, r, ma, delta, period):
    """Fixed nominal PFM on-time, solve new packet rate for the load at each L."""
    require(d["coil"]=="LPS3015-102MRC" and d["uH"]==1, "unreviewed winding tolerance")
    if z["mode"]!="PFM":
        return [dict(status="unsupported nominal mode")]
    cases = []
    # Coilcraft LPS3015-102MRC initial L ±20%, 75 mΩ maximum DCR at 25 °C.
    for uH in (.8, 1.2):
        q = pulse(z["v"], z["o"], ma*.001, z["rh"], z["rl"], L=uH*1e-6,
                  f=1/period, on_factor=z["on"]*z["v"]/z["o"]/period)
        if q["mode"]!="PFM" or q["rate"]*period>1:
            cases.extend(dict(uH=uH, tolerance=end, status="requires timing change")
                         for end in ("low","high"))
            continue
        ref = integrate(q,uH*1e-6,r)
        caps = capacitor(d["C2"],z["o"],25,q["rate"])
        for end in ("low","high"):
            c = caps[end]*1e-6
            cases.append(dict(status="fixed on time", uH=uH, tolerance=end, output_F=c,
                              rate_Hz=q["rate"], **ref,
                              ripple_screen_V=ma*.001/q["rate"]/c + caps["esr"]*ref["peak_A"],
                              step_one_clock_V=delta*(caps["esr"]+period/c)))
    return cases


def audit(deck, fields):
    req, d = deck["request"], deck["design"]
    require(req["ambient_C"] == 25, "preset loss transfer at 25 C only")
    startup = start(deck, 25)
    s = scenario(req)
    p = plan(s, d)
    rows = [x for x in fields if not x["full"]]
    require(rows and all(a["span_mm"] > b["span_mm"] for a,b in zip(rows, rows[1:])),
            "expected decreasing span")
    row = rows[-1]
    r,l = (np.array(row[k]) for k in ("R","L"))
    for m in (r,l):
        require(m.shape == (4,4) and np.isfinite(m).all() and not m[2:].any()
                and not m[:,2:].any() and np.allclose(m,m.T,atol=1e-18)
                and np.linalg.eigvalsh(m[:2,:2]).min()>0, "invalid host field")
    model = metrics(p,r,l,None,None)
    for key in ("loop_H","hours","copper_W"):
        require(np.isclose(model[key], row["metrics"][key], rtol=1e-9, atol=1e-18),
                "incompatible saved sweep")
    curve = req["battery"]["discharge_mAh_V"]
    energy = sum((b-a)*(x+y)*.0005 for (a,x),(b,y) in zip(curve,curve[1:]))
    input_W = energy/model["hours"]
    part = d["part"]
    tab = surface(part)[0]
    source = s["resistance"]
    delta = .001*(max(s["loads"])[0]-min(s["loads"])[0])
    period = 1e-6/PARTS[part]["clock_MHz"]
    points = []
    for v in sorted(set(req["vin_V"]+[x for _,x in curve])):
        for ma, _ in s["loads"]:
            def residual(vin):
                loss = point(part,d["uH"],vin,ma)[1]
                return vin + source*(.0018*ma+loss)/vin - v
            vin = brentq(residual,(v+1.8)/2,v) if source else v
            _,_,_,z = point(part,d["uH"],vin,ma)
            ref = integrate(z,d["uH"]*1e-6,r)
            copper = z["bh"]*r[0,0]+z["bl"]*r[1,1]
            limits = capacitor(d["C2"],1.8,25,z["rate"])
            c = limits["low"]*1e-6
            points.append(dict(ocv_V=v, vin_V=vin, load_mA=ma, mode=z["mode"],
                process=process(d,z,r,ma,delta,period),
                waveform=ref, peak_error_A=abs(ref["peak_A"]-z["peak"]),
                average_error_A=abs(ref["average_A"]-ma*.001),
                copper_error_W=abs(ref["copper_W"]-copper),
                within_efficiency_table=bool(tab[0]<=vin<=tab[-1]),
                current_limit_applicable=bool(vin>=2.2),
                step_esr_V=delta*limits["esr"], step_one_clock_V=delta*(limits["esr"]+period/c),
                step_one_packet_V=delta*(limits["esr"]+1/(z["rate"]*c))))
    return dict(start=startup, span_mm=row["span_mm"], points=points,
                declared_step_s=req["battery"].get("step_s"), closed_loop_verified=False,
                model_droop_V=model["droop_V"], input_W=input_W, output_W=s["mean"],
                mean_loss_W=input_W-s["mean"], profile_efficiency=s["mean"]/input_W,
                energy_Wh=energy, hours=model["hours"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("--boards", nargs=2, type=Path, metavar=("PARENT","CHILD"))
    args = parser.parse_args()
    deck = json.loads(args.deck.read_text())
    results = json.loads(args.sweep.read_text())
    identity = check_inputs(deck,results,args.boards)
    print(json.dumps(dict(identity=identity, **{k:audit(deck,results[k]) for k in ("parent","child")}),
                     allow_nan=False))
