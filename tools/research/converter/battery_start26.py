# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold enable and resistive load step on a bound TPS628437 deck, local TI archive only."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from scipy.optimize import brentq
from battery_corners26 import start
from battery19n26 import digest
from caps18g import capacitor
from model18f import PARTS, profile, require


def check_source(volts, ohms, minimum, output_W, charge_C, duration_s):
    """Necessary conditions only. Ignore conversion losses for the available-power bound."""
    require(all(math.isfinite(v) and v>0 for v in (volts,minimum,output_W,charge_C,duration_s))
            and math.isfinite(ohms) and ohms>=0, "invalid source or charge")
    # Supremum on V_pin >= V_min of V_pin (V_oc - V_pin) / R. A transient
    # can also draw stored input energy, so use this only for sustained load.
    v = max(minimum,volts/2)
    p = 0. if volts<minimum else v*(volts-v)/ohms if ohms else None
    return dict(loaded_supply_ceiling_W=p, steady_impossible=p is not None and p<output_W,
                charge_current_required_A=charge_C/duration_s)


def input_ramp(c,t):
    """Pre-enable Thevenin source and constant-C input network, with no IC current."""
    t = np.asarray(t,dtype=float)
    rs,cap,ramp = c["source_ohm"],c["cin_F"],c["ramp_s"]
    tau = (rs+c["esr_in_ohm"])*cap
    slope = c["ocv_V"]/ramp
    current = -cap*slope*np.expm1(-np.minimum(t,ramp)/tau)*np.exp(-np.maximum(t-ramp,0)/tau)
    return slope*np.minimum(t,ramp)-rs*current,current


def input_check(c, timeout):
    """Validate the initial network against a second, passive SPICE circuit."""
    v,i = input_ramp(c,c["ramp_s"])
    end = c["ramp_s"]+10*c["cin_F"]*(c["source_ohm"]+c["esr_in_ohm"])
    ready = None
    if input_ramp(c,end)[0]>=c["minimum_V"]:
        ready = brentq(lambda t:input_ramp(c,t)[0]-c["minimum_V"],0.,end,xtol=1e-16)
    report = dict(ideal_ready_s=ready,at_ramp_end_V=float(v),peak_charge_A=float(i))
    net = spice_text(c).split("Xd vin")[0].replace(".include vendor.lib","")
    net += f""".control
set wr_singlescale
set numdgt=14
tran {c['max_step_s']} {end} 0 {c['max_step_s']}
wrdata output v(vin) i(Vb)
quit
.endc
.end
"""
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/"passive.cir").write_text(net)
        try:
            subprocess.run([os.environ.get("NGSPICE","ngspice"),"-b","passive.cir"],cwd=d,
                           capture_output=True,timeout=timeout,check=True)
            t,measured,current = np.loadtxt(d/"output").T
            require(t[-1]>=end*(1-1e-8) and np.isfinite([t,measured,current]).all(),"passive sweep")
            ref,source = input_ramp(c,t)
            report.update(error_V=float(max(abs(ref-measured))),error_A=float(max(abs(source+current))))
        except (OSError,subprocess.SubprocessError,ValueError) as exc:
            report.update(unresolved=type(exc).__name__)
    return report


def ramp_demand(c,duration):
    """Inverse averaged buck model. Test a prescribed 0–95% ramp, without asserting it occurs."""
    # V and I below are the capacitor voltage and the total winding current.
    # A resistive startup load shares the same terminals as the series ESR.
    rate = .95*c["vout_V"]/duration
    charge_A = c["cout_F"]*rate
    load_S = c["low_A"]/c["vout_V"]
    out = .95*c["vout_V"]+c["esr_out_ohm"]*charge_A
    winding = charge_A+load_S*out
    # The voltage needed from the ideal high-side switch increases throughout
    # a linear ramp. Evaluate the last point, assuming Vin tracks its DC sag.
    # D (Voc - Rs D I - I (Rhs-Rls)) = Vout + L dI/dt + I (Rw+Rls).
    hs,ls = [x*.001 for x in PARTS["TPS628437DRLR"]["ron_mohm"]]
    u = c["ocv_V"]-winding*(hs-ls)
    required = out+1e-6*load_S*rate+winding*(c["winding_ohm"]+ls)
    disc = u*u-4*c["source_ohm"]*winding*required
    duty = 2*required/(u+math.sqrt(disc)) if disc>=0 and u>0 else None
    vin = c["ocv_V"]-c["source_ohm"]*duty*winding if duty is not None else None
    return dict(ramp_s=duration,mean_capacitor_A=charge_A,final_average_winding_A=winding,
                required_duty=duty,input_V=vin,
                dc_headroom=bool(duty is not None and duty<=1 and vin>=c["minimum_V"]))


def prepare(deck, volts, ramp_s, step_at_s, slew_s, end_s, dt_s, *, warm=False):
    s,d = profile(deck["request"]),deck["design"]
    require(s["ambient_C"]==25 and s["vin_V"][0]<=volts<=s["vin_V"][1] and
            d["coil"]=="LPS3015-102MRC" and d["uH"]==1, "unsupported line, winding or temperature")
    check = start(deck,25)
    require(all(math.isfinite(t) for t in (ramp_s,step_at_s,slew_s,end_s,dt_s))
            and 0<dt_s<=min(ramp_s,slew_s) and 0<step_at_s<step_at_s+slew_s<end_s
            and (warm or ramp_s<step_at_s),
            "specify a resolved cold ramp, load transition and observation window")
    low, high = min(s["loads"])[0]*.001,max(s["loads"])[0]*.001
    require(0<low<high, "two positive loads required")
    part = PARTS[d["part"]]
    f = part["clock_MHz"]*1e6
    ci,co = capacitor(d["C1"],volts,25,f),capacitor(d["C2"],s["vout_V"],25,f)
    resistance = s["resistance"]
    require("resistance_ohm" in deck["request"]["battery"],"explicit Thevenin resistance required")
    source = check_source(volts,resistance,part["vin_V"][0],s["vout_V"]*high,
                          check["charge_C"]["typ"],check["soft_start_max_s"])
    result = dict(ocv_V=volts,warm=warm,ramp_s=ramp_s,step_at_s=step_at_s,slew_s=slew_s,end_s=end_s,
                max_step_s=dt_s,low_A=low,high_A=high,vout_V=s["vout_V"],minimum_V=part["vin_V"][0],
                source_ohm=resistance,cin_F=ci["typ"]*1e-6,cout_F=co["typ"]*1e-6,
                esr_in_ohm=ci["esr"],esr_out_ohm=co["esr"],winding_ohm=.075,
                charge_test=source,soft_start=check)
    result["linear_ramp"] = [ramp_demand(result,check[x]) for x in ("soft_start_typ_s","soft_start_max_s")]
    return result


def spice_text(case):
    c = case
    vin = "src" if c["source_ohm"] else "vin"
    feed = f"Rs src vin {c['source_ohm']}" if c["source_ohm"] else ""
    drive = str(c["ocv_V"]) if c["warm"] else f"PWL(0 0 {c['ramp_s']} {c['ocv_V']})"
    return f"""TPS628437, EN tied to input, grounded VSET
.include vendor.lib
Vb {vin} 0 {drive}
{feed}
Ri vin cc {c['esr_in_ohm']}
Ci cc 0 {c['cin_F']}
Xd vin 0 sw vin out 0 TPS628437_TRANS params: SS_1={int(c["warm"])}
L1 sw a 1u
Rd a out {c['winding_ohm']}
Ro out co {c['esr_out_ohm']}
Co co 0 {c['cout_F']}
Rload out 0 {c['vout_V']/c['low_A']}
Vchange p 0 PWL(0 0 {c['step_at_s']} 0 {c['step_at_s']+c['slew_s']} 1)
Bstep out 0 I=V(out)*V(p)*{(c['high_A']-c['low_A'])/c['vout_V']}
{'.ic v(co)=1.8 v(out)=1.8' if c['warm'] else ''}
.save v(out) v(vin) i(L1)
.options method=gear reltol=.005 abstol=1n rshunt=1e12 vntol=5u trtol=7 chgtol=1e-13 itl4=50 temp=25
.tran {c['max_step_s']} {c['end_s']} 0 {c['max_step_s']}
.end
"""


DRIVER = """Vendor transient
.control
set ngbehavior=ps
source dut.cir
run
set wr_singlescale
wrdata result v(out) v(vin) i(L1)
quit
.endc
.end
"""


def analyze(c, rows):
    require(rows.ndim==2 and rows.shape[1]==4 and len(rows)>1 and np.isfinite(rows).all(),
            "missing or nonfinite transient samples")
    t,y,v,i = rows.T
    require(t[0]==0 and np.all(np.diff(t)>=0) and t[-1]>=c["end_s"]*(1-1e-7),
            "incomplete transient")
    before = t<c["step_at_s"]
    after = ~before
    def crossing(signal, threshold):
        ids = np.flatnonzero((signal>=threshold)&before)
        return float(t[ids[0]]) if len(ids) else None
    ready = crossing(v,c["minimum_V"])
    target = .95*c["vout_V"]
    reached = crossing(y,target)
    result = dict(samples=len(t),initial_V=float(y[0]),ready_s=ready,rise95_s=reached,
                  pre_step_V=float(y[before][-1]),startup_peak_V=float(max(y[before])),
                  startup_peak_A=float(max(i[before])),post_min_V=float(min(y[after])),
                  post_peak_A=float(max(i[after])),end_V=float(y[-1]))
    if c["warm"]:
        return dict(status="precharged transient",samples=len(t),initial_V=float(y[0]),
                    pre_step_V=result["pre_step_V"],post_min_V=result["post_min_V"],
                    post_peak_A=result["post_peak_A"],end_V=result["end_V"],
                    post_deficit_V=c["vout_V"]-result["post_min_V"])
    if ready is not None:
        result["minimum_after_ramp_V"] = float(min(v[t>=max(c["ramp_s"],ready)]))
    if ready is None or reached is None or not ready<=reached or y[before][-1]<target or y[0]>=target:
        return dict(result,status="startup unresolved")
    result["from_input_ready_s"] = reached-ready
    result["within_datasheet_time_sum"] = (reached-ready <=
        c["soft_start"]["delay_max_s"]+c["soft_start"]["soft_start_max_s"])
    result["input_in_range_after_ramp"] = result["minimum_after_ramp_V"]>=c["minimum_V"]
    result["post_deficit_V"] = c["vout_V"]-result["post_min_V"]
    return dict(result,status="95% observed")


def simulate(case, lib, timeout):
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/"vendor.lib").write_bytes(lib)
        (d/"driver.cir").write_text(DRIVER)
        (d/"dut.cir").write_text(spice_text(case))
        try:
            subprocess.run([os.environ.get("NGSPICE","ngspice"),"-b","-o","log","driver.cir"],
                           cwd=d,capture_output=True,timeout=timeout,check=True)
            return analyze(case,np.loadtxt(d/"result"))
        except (OSError,subprocess.SubprocessError,ValueError) as exc:
            return dict(status="simulation unresolved",reason=type(exc).__name__)


def assess(rows):
    observations = [r["result"] for r in rows]
    if any(x["case"]["charge_test"]["steady_impossible"] for x in rows):
        return "source cannot sustain the requested load"
    if not all(x["status"]=="95% observed" for x in observations):
        return "startup unresolved"
    if not all(x["input_in_range_after_ramp"] for x in observations):
        return "input outside model range after ramp"
    if not all(x["within_datasheet_time_sum"] for x in observations):
        return "modeled startup outside timing comparison"
    return "conditional startup observed at each time step"


def run(deck, archive, volts, ramp_s, step_at_s, slew_s, end_s, steps, timeout, warm=False):
    require(len(steps)>=2 and all(a>b for a,b in zip(steps,steps[1:])), "decrease maximum time step")
    require(math.isfinite(timeout) and timeout>0,"positive simulation timeout")
    lib = None
    if archive is not None:
        with ZipFile(archive) as z:
            names = [k for k in z.namelist() if k.upper().endswith("/TPS628437_TRANS.LIB")]
            require(len(names)==1,"one TI TPS628437 transient model required")
            lib = z.read(names[0])
        require(sha256(lib).hexdigest()=="21ce1d88fd26d859457ae44eb81c636e441ba9438c7feb9a930f086b353e155a",
                "unreviewed transient model")
    rows = []
    for dt in steps:
        case = prepare(deck,volts,ramp_s,step_at_s,slew_s,end_s,dt,warm=warm)
        passive = input_check(dict(case,warm=False),timeout)
        result = simulate(case,lib,timeout) if lib else dict(status="no vendor archive")
        rows.append(dict(case=case,result=result,input_check=passive))
    valid = all(x["result"]["status"]=="95% observed" for x in rows)
    complete = valid or all(x["result"]["status"]=="precharged transient" for x in rows)
    keys = ["post_min_V","post_peak_A","end_V"]
    if valid:
        keys.extend(("rise95_s","startup_peak_A"))
    ranges = {k:float(np.ptp([x["result"][k] for x in rows])) for k in keys} if complete else {}
    return dict(deck_sha256=digest(deck),model_sha256=sha256(lib).hexdigest() if lib else None,
                runs=rows,spread=ranges,all_observed=valid,startup_assessment=assess(rows),
                unresolved=["actual ramp, initial load, load law and slew","controller model correlation",
                            "PCB and source parasitics","transient rail limits","process and temperature coverage"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck",type=Path)
    parser.add_argument("archive",type=Path,nargs="?",help="local TI SLVMDZ5 ZIP for the active check")
    parser.add_argument("--warm",action="store_true",help="precharge output and skip startup in the vendor model")
    parser.add_argument("--steps",type=float,nargs="+",required=True)
    for key in ("volts","ramp_s","step_at_s","slew_s","end_s","timeout"):
        parser.add_argument("--"+key,type=float,required=True)
    args = vars(parser.parse_args())
    args["deck"] = json.loads(args["deck"].read_text())
    print(json.dumps(run(**args),allow_nan=False))
