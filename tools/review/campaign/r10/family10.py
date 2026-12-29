# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic source circuits for controlled out-of-family layout experiments.

Only connector interfaces are placed. Passive values and thermal conditions are
test assumptions for comparative simulations, not fabrication specifications.
"""
from collections import defaultdict
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from shutil import copyfile, copytree
import subprocess

from haslamsynth import Design
from haslamsynth.lib import R, C, L, Conn

PAIR = "Connector_Wire:SolderWire-0.25sqmm_1x02_P4.2mm_D0.65mm_OD1.7mm"
WINDING = "Inductor_SMD:L_1210_3225Metric"
SEEDS = (2749,6311)


class Network:
    """Build both the netlist and signed terminal tests from the same branches."""
    def __init__(self, name, title, width, height, voltage, *, layers=2):
        self.name,self.title=name,title
        self.w,self.h=width,height
        self.max_V=voltage
        self.design=d=Design(name,title=title,brief="Electrical comparison fixture, full qualification open.")
        d.domain("dc",ref="GND",kind="selv",description="External isolated bench supply")
        d.board(width_mm=width,height_mm=height,layers=layers,thickness_mm=1.6,
                zones=[dict(net="GND",layer="B.Cu")],outline_required=True)
        self.block=d.block("circuit",title=title)
        self.loads=defaultdict(dict)
        self.terminals=defaultdict(list)
        self.fixed={}
        self.parts={}
        self.watts={}
        self.terms={}
        self.sensitive=[]
        self.checks={}
        self.assumptions=[]

    def part(self, ref, symbol, a, b, amps=0., dissipation=None):
        # Positive amps run from pin 1 to pin 2 INSIDE the component.
        obj=self.parts[ref]=self.block.add(symbol,ref=ref,p_diss=dissipation)
        for n,net,i in ((1,a,-amps),(2,b,amps)):
            token=f"{ref}.{n}"
            self.terminals[net].append(obj[n])
            self.terms[token]=net
            if i:
                self.loads[net][token]=i
        if dissipation is not None:
            self.watts[ref]=dissipation
        return obj

    def port(self, index, a, b, edge, t, amps=0.):
        # Absolute locations come solely from the external mechanical brief.
        if edge in ("left","right"):
            x,y,angle=(2. if edge=="left" else self.w-2.),self.h*t-2.1,-90
        else:
            x,y,angle=self.w*t-2.1,(2. if edge=="top" else self.h-2.),0
        ref=f"J{index}"
        obj=self.part(ref,Conn(2,PAIR,i_max=3.,v_max=24.),a,b,amps)
        self.design.place.fixed(obj,x,y,rotation=angle,source="Declared two-wire interface")
        self.fixed[ref]="connector"

    def resistor(self, i, a, b, value, current, size="1206"):
        self.part(f"R{i}",R(str(value),size),a,b,current,current*current*value)

    def capacitor(self, i, a, b="GND", value="1u"):
        self.part(f"C{i}",C(value,25,"0805"),a,b)

    def winding(self, i, a, b, current, r):
        self.part(f"L{i}",L("2.2u",WINDING,i_max=2.,i_sat=3.,generic=True),a,b,current,current*current*r)
        self.assumptions.append(f"L{i} has {r} ohms DC winding resistance for the part heat scenario.")

    def tap(self, label, a, b):
        n=self.terms[a]
        if n!=self.terms[b] or not self.loads[n]:
            raise ValueError("sense on an unprobed rail")
        self.checks.setdefault("sense",{})[label]=dict(net=n,positive=a,negative=b)

    def ports(self, first, second, third=None, fourth=None):
        def pair(a,b):
            result=[]
            for i,(src,dst) in enumerate(((a,b),(b,a)),1):
                p,q=f"{src}.{i}",f"{dst}.{i}"
                if self.terms[p]!=self.terms[q]:
                    raise ValueError("mismatched loop contacts")
                result.append([self.terms[p],p,q])
            return result
        loop=dict(drive=pair(first,second),current_A=.25,di_dt_A_per_s=5.e6)
        if third:
            loop["receiver"]=pair(third,fourth)
        loop["contact_layers"]={t:"F.Cu" for leg in loop["drive"]+loop.get("receiver",[])
                                for t in leg[1:] if t.startswith("J")}
        self.checks["loops"]=dict(injection=loop)
        self.assumptions.append("A separate 0.25 A, 50 ns edge between paired contacts tests interference. "
                                "Closures are straight package links on the top face.")

    def connect(self):
        for n,pins in self.terminals.items():
            if len(pins)<2 or abs(math.fsum(self.loads.get(n,{}).values()))>1.e-12:
                raise ValueError("unbalanced or disconnected network "+n)
            if n=="GND":
                spec=dict(v=0,kind="ground")
            elif n in self.sensitive:
                spec=dict(v=(0,self.max_V))
            else:
                spec=dict(v=(0,self.max_V),kind="power",i_max=max(0.05,sum(
                    v for v in self.loads.get(n,{}).values() if v>0)),external=n=="VIN")
            self.design.net(n,domain="dc",**spec).connect(*pins)
        return self.design

    def evidence(self):
        assumption=["Mean terminal currents imposed by test equipment. High impedance instruments.",
                    "Thermal comparison at 25 C with an assumed 10 W/(m² K) on exposed faces.",
                    "Only specified resistor and winding dissipation and simulated copper are included.",
                    *self.assumptions]
        return dict(fixed=self.fixed,loads=dict(self.loads),checks=self.checks,
                    plan=dict(drive=self.checks.get("loops",{}).get("injection",{}).get("drive",[])),
                    roles=dict(compact=[],preserve_nets=self.sensitive),
                    thermal=dict(source="Controlled passive network test",assumptions=assumption,
                                 h_W_m2K=10.,ambient_C=25.,part_W=self.watts),
                    brief=dict(seeds=SEEDS,title=self.title,human=False,limitations=assumption))


def distribution():
    c=Network("split","Unequal distribution branches",36,26,6.)
    currents=(.8,.45,.25)
    c.port(1,"VIN","GND","left",.5,-sum(currents))
    c.capacitor(1,"VIN")
    for i,(current,edge,pos) in enumerate(zip(currents,("right","top","bottom"),(.5,.34,.63)),2):
        net=f"BUS{i}"
        c.port(i,net,"GND",edge,pos,current)
        c.resistor(i-1,"VIN",net,.05,current)
        c.capacitor(i,net)
    c.ports("J2","C2","J3","C3")
    c.tap("return","J3.2","J2.2")
    return c


def monitor():
    c=Network("monitor","Four-terminal current monitor",32,21,12.)
    c.port(1,"VIN","GND","left",.5,-2.)
    c.port(2,"OUT","GND","right",.5,2.)
    c.port(3,"HI","LO","top",.38)
    c.resistor(1,"VIN","OUT",.01,2.)
    c.resistor(2,"VIN","HI",100,0.,"0603")
    c.resistor(3,"OUT","LO",100,0.,"0603")
    c.capacitor(1,"VIN")
    c.capacitor(2,"OUT")
    c.capacitor(3,"HI","LO","10n")
    c.sensitive=["HI","LO"]
    c.tap("positive","R2.1","R1.1")
    c.tap("negative","R3.1","R1.2")
    c.ports("J1","C1","J3","C3")
    return c


def bridge():
    c=Network("bridge","Bridge excitation and differential readout",26,22,5.)
    c.port(1,"VIN","GND","top",.32,-.05)
    c.port(2,"PLUS","MINUS","bottom",.69)
    for i,net in enumerate(("PLUS","MINUS")):
        c.resistor(1+2*i,"VIN",net,100,.025)
        c.resistor(2+2*i,net,"GND",100,.025)
    c.capacitor(1,"VIN")
    c.capacitor(2,"PLUS","MINUS","100n")
    c.capacitor(3,"PLUS",value="10n")
    c.capacitor(4,"MINUS",value="10n")
    c.tap("left","J2.1","R2.1")
    c.tap("right","J2.2","R4.1")
    c.ports("J1","C1","J2","C2")
    c.sensitive=["PLUS","MINUS"]
    return c


def filter_pair():
    c=Network("filterpair","Two independent filtered supplies with common return",38,22,9.)
    c.port(1,"VIN","GND","bottom",.56,-1.55)
    c.port(2,"QUIET","GND","right",.5,.35)
    c.port(3,"PULSE","GND","left",.5,1.2)
    c.winding(1,"VIN","MID",.35,.04)
    c.winding(2,"MID","QUIET",.35,.08)
    c.winding(3,"VIN","PULSE",1.2,.04)
    for i,n in enumerate(("VIN","QUIET","PULSE","MID"),1):
        c.capacitor(i,n)
    c.capacitor(5,"PULSE",value="100n")
    c.tap("reference","J2.2","C2.2")
    c.ports("J3","C3","J2","C2")
    return c


def loadbank():
    c=Network("loadbank","Distributed resistive load with taps",30,18,3.3,layers=4)
    c.port(1,"VIN","GND","left",.5,-.3)
    c.port(2,"VIN","GND","right",.5)
    for i in range(1,7):
        c.resistor(i,"VIN","GND",66,.05)
    c.capacitor(1,"VIN")
    c.capacitor(2,"VIN",value="100n")
    c.tap("in","J2.1","J1.1")
    c.tap("return","J2.2","J1.2")
    c.ports("J1","C1","J2","C2")
    return c


def attenuator():
    c=Network("taps","Divided reference with driven end load",41,15,8.)
    c.port(1,"VIN","GND","left",.52,-.505)
    c.port(2,"OUT","GND","right",.46,.5)
    c.port(3,"LOW","HIGH","bottom",.51)
    c.resistor(1,"VIN","OUT",.2,.5)
    c.resistor(2,"VIN","HIGH",400,.005,"0603")
    c.resistor(3,"HIGH","LOW",800,.005,"0603")
    c.resistor(4,"LOW","GND",400,.005,"0603")
    for i,n in enumerate(("VIN","OUT","LOW","HIGH"),1):
        c.capacitor(i,n)
    c.sensitive=["HIGH","LOW"]
    c.tap("tap","J3.1","R4.1")
    c.ports("J2","C2","J1","C1")
    return c


CASES=(distribution,monitor,bridge,filter_pair,loadbank,attenuator)


def write(path,value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,indent=1,sort_keys=True,allow_nan=False)
        f.write("\n")


def materialize(case,root,out):
    from haslamsynth.build import build
    from haslam.board.kicad_file import load

    c=case()
    design=c.connect()
    source=out/"build"/c.name
    target=out/"data"/c.name
    source.mkdir(parents=True)
    _,_,status,check=build(design,source,date="2026-12-29")
    if (not status["ok"] or status["waived"] or not check.get("ran") or check.get("erc_error")
            or check.get("netlist_problems") or check["dru"]!="ok"):
        raise ValueError("schematic verification failed, review build diagnostics")
    result=subprocess.run([os.environ["HASLAM_KICAD_PYTHON"],root/"scripts"/"sch_to_board.py",source,"--report"],
                          cwd=source,capture_output=True,text=True,check=False)
    (source/"native.log").write_text(result.stderr,encoding="utf-8")
    if result.returncode:
        raise ValueError("native board import failed")
    frame=json.loads(result.stdout.strip().splitlines()[-1])
    if any(p["edge_gap_mm"] < -1e-6 or p["overlaps"] for p in frame["fixed_report"]):
        raise ValueError("check the external interface declarations")
    path=source/(c.name+".kicad_pcb")
    b=load(path)
    pins={f.ref+"."+p.number:p.net for f in b.footprints for p in f.pads if p.net}
    if pins!=c.terms:
        raise ValueError("input and physical terminal map differ")
    if b.tracks or b.vias or "(filled_polygon" in path.read_text():
        raise ValueError("unexpected routing")
    target.mkdir(parents=True)
    for ext in (".kicad_pro",".kicad_dru",".kicad_pcb"):
        for prefix in ("reference","start"):
            copyfile(source/(c.name+ext),target/(prefix+ext))
    copyfile(source/(c.name+".haslam_intent.json"),target/"start.haslam_intent.json")
    for file in ("report.md","findings.json","board.json","netlist.json","fp-lib-table"):
        copyfile(source/file,target/file)
    if (source/"footprints").exists():
        copytree(source/"footprints",target/"footprints")
    for k,v in c.evidence().items():
        write(target/(k+".json"),v)
    write(target/"provenance.json",dict(human=False,
        source="Generated with HaslamSynth for controlled development and holdout tests",
        fixture_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        netlist_sha256=sha256((target/"netlist.json").read_bytes()).hexdigest()))
    print(c.name,len(b.footprints),len(c.terms),"pins",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("synth",type=Path,help="tools/research/llm-design/synth")
    p.add_argument("out",type=Path)
    p.add_argument("--cases",nargs="+",choices=[f.__name__ for f in CASES])
    a=p.parse_args()
    failed=0
    for fn in CASES:
        if not a.cases or fn.__name__ in a.cases:
            try:
                materialize(fn,a.synth.resolve(),a.out.resolve())
            except (ValueError,KeyError,TypeError,RuntimeError) as exc:
                print(fn.__name__,type(exc).__name__,str(exc)[:170],flush=True)
                failed+=1
    raise SystemExit(bool(failed))
