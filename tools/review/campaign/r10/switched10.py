# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled, graph-disjoint electrical briefs for direct PCB drawing.

Only the external connectors have coordinates. All load and temperature
probes are declared independently of the layouts. Controller pin maps and
typical clocks come from the reviewed in-tree component library. No claim of
operating qualification, magnetic saturation, stability or measured losses.
"""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import math

from family10 import Network, WINDING, materialize, write
from haslamsynth.lib import C, L, R, D
from schematics import controller

REPEATS = (1187, 6841)
SOT = "Package_TO_SOT_SMD:TSOT-23-6"
RWU = "Package_DFN_QFN:Texas_RWU0007A_VQFN-7_2x2mm_P0.5mm"
WSON = "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm"


class Power(Network):
    def __init__(self, directory, name, title, outline, volts, vout, io, eta, package, part, pins,
                 *, layers=2, diode_W=0.):
        super().__init__(name,title,*outline,max(*volts,vout),layers=layers)
        self.board_name = part
        self.volts = volts
        self.vin,self.vout,self.io,self.eta = volts[1],vout,io,eta
        self.ii = vout*io/(eta*self.vin)
        if not (min(volts)>vout or max(volts)<vout):
            raise ValueError("test requires a single topology")
        self.buck = self.vin>vout
        self.diode_W = diode_W
        self.loss = self.vin*self.ii - vout*io
        self.catalog = directory/(part+".json")
        self.record = json.loads(self.catalog.read_text(encoding="utf-8"))
        if part!=self.record["mpn"]:
            raise ValueError("controller mismatch")
        self.pins = pins
        self.u = self.parts["U1"] = self.block.add(
            controller(self.record, package, tuple(pins)), ref="U1")
        self.by_name = {}
        self.signal = {}
        self.observed = []
        self.follow = []
        for i,(pin,net) in enumerate(pins.items(),1):
            if net is None:
                raise ValueError("declare every controller pin connection")
            token = "U1."+str(i)
            self.by_name[pin] = token
            self.terms[token] = net
            self.terminals[net].append(self.u[pin])
        self.sensitive = [net for net in pins.values() if net and net not in ("VIN","GND","VOUT","SW")]

    def divider(self, high, low):
        self.part("R1",R(high,"0603"),"VOUT","FB")
        self.part("R2",R(low,"0603"),"FB","GND")
        self.observed.append("FB")
        self.signal["FB"] = 1.4

    def bootstrap(self, name):
        self.part("C3",C("100n",16,"0402"),name,"SW")
        self.follow.append(name)

    def coil(self, value, ohm):
        a,b = ("SW","VOUT") if self.buck else ("VIN","SW")
        current = self.io if self.buck else self.ii
        self.part("L1",L(value,WINDING,i_max=2.5,i_sat=3.,generic=True),a,b,current,current**2*ohm)
        self.assumptions.append(f"Imposed L1 winding resistance {ohm:g} ohm for heat allocation.")

    def connect(self):
        # Mean injections by power conservation at the pins, separate from
        # the on-minus-off pulse loop. Pin current is positive INTO copper.
        at = self.by_name
        self.loads["GND"][at["GND"]] = self.ii-self.io
        if self.buck:
            self.loads["VIN"][at["VIN"]] = -self.ii
            self.loads["SW"][at["SW"]] = self.io
        elif self.diode_W:
            self.loads["SW"][at["SW"]] = self.io-self.ii
        else:
            self.loads["SW"][at["SW"]] = -self.ii
            self.loads["VOUT"][at["VOUT"]] = self.io
        self.watts["U1"] = self.loss - math.fsum(self.watts.values())
        if self.watts["U1"]<=0:
            raise ValueError("inconsistent heat budget")
        d = self.design
        for net,pins in self.terminals.items():
            if len(pins)<2 or abs(math.fsum(self.loads.get(net,{}).values()))>1e-12:
                raise ValueError("unbalanced or disconnected "+net)
            domain = "dc"
            if net in self.follow:
                domain = "bootstrap"
                d.domain(domain,ref="SW",kind="elv",description="Floating driver supply")
                spec = dict(v=(0,5.5),kind="switching")
            elif net=="GND":
                spec = dict(v=0,kind="ground")
            elif net in self.signal:
                spec = dict(v=(0,self.signal[net]))
            else:
                hi = dict(VIN=max(self.volts),VOUT=self.vout*1.05).get(net,self.max_V)
                spec = dict(v=(0,hi),kind="high_current" if net!="VIN" else "power",
                            i_max=max(.05,math.fsum(i for i in self.loads[net].values() if i>0)),
                            external=net in ("VIN","VOUT"))
            d.net(net,domain=domain,**spec).connect(*pins)
        return d

    def evidence(self):
        p = self.by_name
        def leg(a,b):
            net = self.terms[a]
            if self.terms[b]!=net or a==b:
                raise ValueError("terminal pair mismatch")
            return [net,a,b]
        if self.buck:
            drive = [leg("C1.1",p["VIN"]),leg(p["GND"],"C1.2")]
        else:
            out = p.get("VOUT","D1.1")
            drive = [leg(p["SW"],"D1.2")] if self.diode_W else []
            drive.extend([leg(out,"C2.1"),leg("C2.2",p["GND"])])
        if self.observed:
            rx = [leg(p["FB"],"R2.1"),leg("R2.2",p["GND"])]
            self.tap("quiet","R2.2",p["GND"])
        else:
            rx = [leg(p["FB"],"C2.1"),leg("C2.2",p["GND"])]
            self.tap("quiet","C2.2",p["GND"])
        clock = self.record["params"]["clock_kHz"]
        def corner(name, index, speed, edge):
            v = self.volts[index]
            # Lump losses into the series path. The pulsed rail must
            # deliver exactly its imposed mean at every operating corner.
            # For boost this is the conducting (SW high) interval.
            ii = self.io*self.vout/(self.eta*v)
            amplitude, mean = (self.io,ii) if self.buck else (ii,self.io)
            duty = mean/amplitude
            if not 0 < duty < 1:
                raise ValueError("infeasible two-state mean current")
            return dict(name=name,frequency_Hz=1000.*clock.get(speed,clock["typ"]),
                        swing_V=v if self.buck else self.vout,rise_s=edge,fall_s=edge,
                        duty=duty,
                        current_A=amplitude)
        corners = [corner("nominal",1,"typ",5e-9),corner("slow",0,"min",10e-9),
                   corner("fast",2,"max",2e-9)]
        amp = corners[0]["current_A"]
        self.checks["loops"] = dict(bypass=dict(drive=drive,receiver=rx,current_A=amp,di_dt_A_per_s=amp/5e-9))
        self.tap("return_drop","J2.2","J1.2")
        self.tap("feed_drop","L1.2" if self.buck else p.get("VOUT","D1.1"),"J2.1")
        t = self.record["mpn"]
        source = next(s for s in self.record["sources"] if s["id"]=="ds")
        detail = f'{t}, {source["revision"]}, {clock["loc"]}. {source["url"]}'
        notes = [
            "Layout comparison on an imposed operating point. No measured switching waveforms or efficiency.",
            f"Steady-state mean current assumes {self.eta:.0%} stage efficiency. Bias and divider currents neglected.",
            "Active-cycle CCM current step. Duty makes the pulse mean agree with DC, lumping losses into "
            "the conducting path. Ripple and skip cycles excluded. Two hard edges with imposed voltage swing.",
            "Assumed 5 ns edges and sensitivity at 2 and 10 ns. Clock evidence applies under "+clock["cond"]+".",
            "Straight top-side closure through the indicated component contacts. No package parasitics.",
            "The paired receiver test is a differential susceptibility probe, not a closed-loop stability result.",
            *self.assumptions,
        ]
        if not self.buck:
            notes.append("Boost duty is the rectifier conduction fraction, SW high and complementary to low-side storage.")
        heat = ["Loss remaining after winding and rectifier allocation is imposed on U1.",
                "25 C ambient, 10 W/(m^2 K) on exposed faces. No component junction or enclosure model.",
                "Copper heat is additional to the imposed component heat. No thermal ratings inferred."]
        return dict(fixed=self.fixed,loads=dict(self.loads),checks=self.checks,plan=dict(drive=drive),
            roles=dict(compact=["SW"],preserve_nets=self.sensitive),
            thermal=dict(source="Declared comparison scenario",assumptions=notes+heat,ambient_C=25.,
                         h_W_m2K=10.,part_W=self.watts),
            observations=dict(victims=self.observed,followers=self.follow,source=detail,assumptions=notes),
            switching=dict(schema="haslam.review.switching/1",nodes=dict(
                SW=dict(drive="bypass",source=detail,assumptions=notes,corners=corners))),
            operating=dict(controller="U1",part=t,topology="buck" if self.buck else "boost",
                           vin="VIN",vout="VOUT",ground="GND",V_in_V=self.vin,V_out_V=self.vout,
                           I_in_A=self.ii,I_out_A=self.io,pins=p,switch="SW"),
            brief=dict(seeds=REPEATS,title=self.title,human=False,limitations=notes+heat),
            component_record=dict(part=t,sha256=sha256(self.catalog.read_bytes()).hexdigest(),source=detail))

def fork(directory):
    c = Power(directory,"fork","Dual socket rail",(32,20),(7.5,12.,15.),3.3,1.3,.90,
              SOT,"AP63203WU-7",dict(FB="VOUT",EN="VIN",VIN="VIN",GND="GND",SW="SW",BST="BST"))
    c.port(1,"VIN","GND","left",.51,-c.ii)
    c.port(2,"VOUT","GND","right",.29,.95)
    c.port(3,"VOUT","GND","right",.76,.35)
    c.coil("3.9u",.042)
    c.part("C1",C("22u",25,"1206"),"VIN","GND")
    c.part("C2",C("22u",10,"0805"),"VOUT","GND")
    c.bootstrap("BST")
    c.tap("cross","J2.1","J3.1")
    return c


def train(directory):
    c = Power(directory,"train","Feedback reference and distributed load", (29,21),(9.,14.,18.),5.,.85,.9,
              SOT,"TPS54302DDCR",dict(GND="GND",SW="SW",VIN="VIN",FB="FB",EN="EN",BOOT="BOOT"))
    c.part("R3",R("200k","0603"),"VIN","EN")
    c.part("R4",R("47k","0603"),"EN","GND")
    c.signal["EN"] = 4.0
    c.port(1,"VIN","GND","top",.24,-c.ii)
    c.port(2,"VOUT","GND","right",.67,c.io)
    c.coil("15u",.075)
    c.divider("100k","13.5k")
    c.part("C1",C("10u",35,"1206"),"VIN","GND")
    c.part("C2",C("22u",10,"0805"),"VOUT","GND")
    c.bootstrap("BOOT")
    c.capacitor(4,"VOUT",value="10u")
    return c


def camera(directory):
    c = Power(directory,"camera","Sensor supply", (22,20),(4.6,5.,5.25),1.8,.72,.9,
              "Package_TO_SOT_SMD:SOT-563","AP61100Z6-7",
              dict(FB="FB",GND="GND",VIN="VIN",SW="SW",EN="EN",OUT="VOUT"))
    c.port(1,"VIN","GND","bottom",.65,-c.ii)
    c.port(2,"VOUT","GND","top",.36,c.io)
    c.coil("1u",.032)
    c.divider("40k","20k")
    c.part("R3",R("100k","0402"),"VIN","EN")
    c.part("R4",R("100k","0402"),"EN","GND")
    c.signal["EN"] = 2.7
    c.part("C1",C("22u",10,"0805"),"VIN","GND")
    c.part("C2",C("22u",10,"0805"),"VOUT","GND")
    return c


def dock(directory):
    c = Power(directory,"dock","Synchronous low voltage lift", (26,17),(2.6,3.6,4.2),5.,.48,.88,
              RWU,"TPS61022RWUR",dict(GND="GND",SW="SW",VOUT="VOUT",FB="FB",EN="VIN",
                                      MODE="VIN",VIN="VIN"))
    c.port(1,"VIN","GND","left",.41,-c.ii)
    c.port(2,"VOUT","GND","right",.56,c.io)
    c.coil("1u",.041)
    c.divider("732k","100k")
    c.part("C1",C("22u",10,"0805"),"VIN","GND")
    c.part("C2",C("47u",10,"1210"),"VOUT","GND")
    c.part("C3",C("100p",16,"0402",dielectric="C0G"),"VOUT","FB")
    return c


def panel(directory):
    c = Power(directory,"panel","Display bias with separate rectifier",(26,24),(4.5,5.,5.25),12.,.12,.84,
              WSON,"TPS61170DRVR",dict(FB="FB",COMP="COMP",GND="GND",SW="SW",
                                      CTRL="VIN",VIN="VIN",thermal="GND"),layers=4,diode_W=.054)
    c.port(1,"VIN","GND","left",.3,-c.ii)
    c.port(2,"VOUT","GND","bottom",.68,c.io)
    c.coil("15u",.12)
    c.divider("87.6k","10.1k")
    c.part("C1",C("4.7u",16,"0805"),"VIN","GND")
    c.part("C2",C("4.7u",25,"1206"),"VOUT","GND")
    c.part("D1",D("SS14","Diode_SMD:D_SMA",40,1,kind="D_Schottky"),"VOUT","SW",-c.io,c.diode_W)
    c.part("R3",R("10k","0603"),"COMP","RC")
    c.part("C3",C("680p",16,"0402",dielectric="C0G"),"RC","GND")
    c.signal.update(COMP=3.,RC=3.)
    c.sensitive.append("RC")
    c.assumptions.append("Imposed D1 forward drop 0.45 V for heat. DC ground current through pin 3 only.")
    return c


def receiver(_):
    c = Network("receiver","Biased differential pickup and supply",32,21,5.)
    c.port(1,"VIN","GND","left",.52,-1.22)
    c.port(2,"BUS","GND","right",.33,1.2)
    c.port(3,"P","N","bottom",.58)
    c.winding(1,"VIN","BUS",1.22,.034)
    c.capacitor(1,"VIN")
    c.capacitor(2,"P","N","10n")
    c.capacitor(3,"BUS",value="10u")
    for i,(net,ra,rb) in enumerate((("P",250.,250.),("N",220.,280.))):
        c.resistor(1+i*2,"BUS",net,ra,.01,"0805")
        c.resistor(2+i*2,net,"GND",rb,.01,"0805")
    c.tap("reference","R2.2","R4.2")
    c.ports("J1","C1","J3","C2")
    c.sensitive = ["P","N"]
    return c


def splice(_):
    c = Network("splice","Branch shunts and distribution",38,23,12.,layers=4)
    c.port(1,"VIN","GND","left",.46,-2.65)
    for i,(name,edge,position,current) in enumerate([("A","top",.69,1.55),("B","right",.54,.82),
                                                    ("C","bottom",.44,.28)],1):
        c.port(1+i,name,"GND",edge,position,current)
        c.resistor(i,"VIN",name,.025,current)
        c.capacitor(i,name,value="4.7u")
        c.tap("feed"+name,f"R{i}.2",f"J{i+1}.1")
    c.tap("remote","J4.2","J2.2")
    c.ports("J2","C1","J4","C3")
    return c


def crossover(_):
    c = Network("xover","Parallel filtered channels",35,23,8.)
    c.port(1,"VIN","GND","top",.44,-1.88)
    c.port(2,"A","GND","left",.53,1.7)
    c.port(3,"B","GND","right",.63,.18)
    c.winding(1,"VIN","A",1.7,.025)
    c.resistor(1,"VIN","F",.45,.18)
    c.winding(2,"F","B",.18,.08)
    for i,name in enumerate(("VIN","A","B","F"),1):
        c.capacitor(i,name)
    c.ports("J2","C2","J3","C3")
    c.tap("rail","C3.1","J3.1")
    c.tap("regulation","C3.2","J3.2")
    return c


CASES = (fork, train, camera, dock, panel, receiver, splice, crossover)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for n in ("synth","catalog","out"):
        parser.add_argument(n,type=Path)
    parser.add_argument("--only",nargs="+",choices=[f.__name__ for f in CASES])
    a = parser.parse_args()
    invalid = 0
    spec = []
    for fn in CASES:
        if a.only and fn.__name__ not in a.only:
            continue
        try:
            c = fn(a.catalog.resolve())
            details = c.evidence
            def evidence():
                data = details()
                data["brief"]["seeds"] = REPEATS
                data["brief"]["experiment_sha256"] = sha256(Path(__file__).read_bytes()).hexdigest()
                return data
            c.evidence = evidence
            materialize(lambda: c,a.synth.resolve(),a.out.resolve())
            spec.append(dict(name=c.name,seeds=list(REPEATS),data=str(a.out.resolve()/"data"/c.name)))
        except (KeyError,ValueError,TypeError,RuntimeError) as exc:
            print(fn.__name__,type(exc).__name__,str(exc)[:250],flush=True)
            invalid+=1
    if not invalid:
        write(a.out/"inventory.json",spec)
    raise SystemExit(bool(invalid))
