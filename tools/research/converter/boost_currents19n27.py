# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ideal CCM reference for the frozen up3 schematic and relayout.

Positive current enters PCB copper. Input current is smoothed by C1 and
the output load is constant. U1 bias and leakage, ESR, switching edges,
diode drop and conversion losses are neglected. Optional geometry replay
uses the existing resistive sheet backend, independent of its current planner.
"""
import argparse
import json
import math
from pathlib import Path

NETS = {
    "BAT+": "J1.1 C1.1 L1.1 U1.4 U1.5",
    "VBUS": "D1.1 C2.1 J2.1 R1.1",
    "Net-(D1-Pad2)": "L1.2 U1.1 D1.2",
    "GND": "J1.2 J2.2 C1.2 C2.2 U1.2 R2.2",
    "Net-(R1-Pad2)": "R1.2 R2.1 U1.3",
}
PINS = {pin:net for net,pins in NETS.items() for pin in pins.split()}


def samples(load_a):
    vin,vout,inductance,frequency=3.,5.,22e-6,1.2e6
    d=1-vin/vout
    fb=vout/(110e3+15e3)
    io=load_a+fb
    dc=io/(1-d)
    ripple=vin*d/(inductance*frequency)
    if not math.isfinite(dc) or dc<=ripple/2:
        raise ValueError("requires continuous conduction")
    for on,weight in [(True,d),(False,1-d)]:
        # Two-point Gauss integration of each linear ramp is exact through i².
        for sign in (-1,1):
            il=dc+sign*ripple/math.sqrt(12)
            sw,diode=(il,0.) if on else (0.,il)
            currents=dict.fromkeys(PINS,0.)
            for part,current in [("J1",dc),("J2",-load_a),("C1",il-dc),("C2",io-diode),
                                 ("U1",-sw),("D1",diode),("L1",-il),("R1",-fb),("R2",-fb)]:
                currents[part+".1"]=current
                currents[part+".2"]=-current
            for pins in NETS.values():
                if abs(math.fsum(currents[p] for p in pins.split()))>1e-12:
                    raise ValueError("KCL error on "+pins)
            yield weight/2,currents


def check(path,load_a,*,pitch=None):
    from haslam.board.kicad_file import load
    board=load(path)
    labels={p.ref:p.value.replace(" ","") for p in board.footprints}
    for k,v in dict(U1="MT3608",L1="22uH",D1="1N5817",C1="22uF",C2="22uF",R1="110K",R2="15K").items():
        if labels.get(k)!=v:
            raise ValueError("wrong assembly "+k)
    terminals={}
    for f in board.footprints:
        for p in f.pads:
            key=f.ref+"."+p.number
            if key=="U1.6" and p.net.startswith("unconnected"):
                continue
            if key in terminals or key not in PINS or p.net!=PINS[key]:
                raise ValueError("wrong pin "+key)
            terminals[key]=dict(net=p.net,x_mm=p.x,y_mm=p.y,side=f.side)
    if terminals.keys()!=PINS.keys():
        raise ValueError("missing terminal")
    states=list(samples(load_a))
    mean={p:math.fsum(w*i[p] for w,i in states) for p in terminals}
    for p in terminals:
        rms=math.sqrt(math.fsum(w*i[p]**2 for w,i in states))
        terminals[p].update(mean_A=mean[p],rms_A=rms)
    result=dict(ideal_ccm=True,load_A=load_a,vin_V=3.,vout_V=5.,pins=terminals)
    if pitch:
        from haslam.route.power_copper import PowerCopper
        from haslam.physics import copper_sheet
        pc=PowerCopper(str(path),{},log=lambda *a,**kw:None)
        net_loss={}
        for net,pins in NETS.items():
            contacts=[(f"{pad.owner[0]}.{pad.owner[1]}",pad.geom,pad.layers)
                      for fps in pc.sp.pads_by_fp.values() for pad in fps
                      if pad.kind=="pad" and isinstance(pad.owner,tuple) and pad.net==net]
            if {t[0] for t in contacts}!=set(pins.split()):
                raise ValueError("missing copper contacts")
            def power(state):
                inj={p:state[p] for p in pins.split()}
                amps=sum(max(a,0.) for a in inj.values())
                response=copper_sheet.evaluate(net,pc.board.tracks,pc.board.vias,contacts,
                       pc.fills.get(net) or {},inj,dict(pc.sp.tcu),pc.sp.thickness,dict.fromkeys(pc.sp.tcu,0.),
                       pitch=pitch,z=pc.sp.z,electrical_only=True)
                return response["power"]*amps**2
            net_loss[net]=dict(mean_only_W=power(mean),
                               cycle_average_W=math.fsum(w*power(s) for w,s in states))
        result.update(pitch_mm=pitch,quasistatic_sheet=net_loss)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board",type=Path)
    parser.add_argument("--load-a",required=True,type=float)
    parser.add_argument("--pitch-mm",type=float)
    args=parser.parse_args()
    print(json.dumps(check(args.board,args.load_a,pitch=args.pitch_mm),allow_nan=False,indent=2))
