# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare neutral and human files from the same pinned project.

The operator supplies circuit facts, never coordinates or a proposed layout.
Each mean probe is a closed walk. Derive net currents, signs, layer contacts
and interface holds from the verified source. Never emit a powered design.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
import shutil

from corpus.identity9 import fingerprint, physical
from corpus.start9 import free_parts, sidecars
from experiment9 import files,read,save,sha
from haslam.board.kicad_file import load
from haslam.stage import mechanics


class Ports:
    def __init__(self, board):
        self.by_name = defaultdict(list)
        for f in board.footprints:
            for p in f.pads:
                if p.number:
                    self.by_name[f.ref+"."+p.number].append((f,p))
        self.board = board

    def pin(self,k):
        if len(self.by_name.get(k, ()))!=1:
            raise ValueError("unknown or ambiguous pad "+k)
        f,p = self.by_name[k][0]
        if not p.net or p.kind=="np_thru_hole" or "dnp" in f.attrs:
            raise ValueError("unavailable pad "+k)
        return f,p

    def _resolve(self,k,peer):
        if not k.endswith(".*"):
            return k
        net=self.pin(peer)[1].net
        matches=[n for n,parts in self.by_name.items() if len(parts)==1 and
                 parts[0][0].ref==k[:-2] and parts[0][1].net==net]
        if len(matches)!=1:
            raise ValueError(f"expected a unique contact for {k} on {net}")
        return matches[0]

    def leg(self,a,b):
        a,b=self._resolve(a,b),self._resolve(b,a)
        fa,pa=self.pin(a)
        fb,pb=self.pin(b)
        if a==b or pa.net!=pb.net:
            raise ValueError(f"{a}, {b} must be distinct pads on the same net")
        return [pa.net,a,b]

    def walk(self,keys):
        if len(keys)<4 or len(keys)%2:
            raise ValueError("provide all terminal pairs of a closed probe")
        result=[self.leg(a,b) for a,b in zip(keys[::2],keys[1::2])]
        for i,(_,start,_) in enumerate(result):
            if self.pin(result[i-1][2])[0].uuid!=self.pin(start)[0].uuid:
                raise ValueError("unclosed path at "+start)
        return result

    def probe(self, spec):
        currents=defaultdict(Counter)
        for amps,*pins in spec["paths"]:
            if type(amps) not in (int,float) or amps<=0 or not math.isfinite(amps):
                raise ValueError("test currents must be positive and finite")
            for n,a,b in self.walk(pins):
                currents[n][a]+=amps
                currents[n][b]-=amps
        if not currents or any(abs(math.fsum(r.values()))>1.e-12 or max(r.values())<=0
                for r in currents.values()):
            raise ValueError("unbalanced or cancelling currents")
        if set(spec.get("fixed",()))-set(f.ref for f in self.board.footprints):
            raise ValueError("unknown functional anchor")
        checks={}
        for name,(a,b) in spec.get("sense",{}).items():
            net,a,b=self.leg(a,b)
            if net not in currents:
                raise ValueError("sense requires a loaded rail")
            checks.setdefault("sense",{})[name]=dict(net=net,positive=a,negative=b)
        drive=[]
        for name,probe in spec.get("loops",{}).items():
            trial=dict(drive=self.walk(probe["drive"]))
            if not drive:
                drive=trial["drive"]
            if "receiver" in probe:
                trial.update(receiver=self.walk(probe["receiver"]),
                             current_A=probe["current_A"],di_dt_A_per_s=probe["di_dt_A_per_s"])
            contact={}
            for role in ("drive","receiver"):
                legs=trial.get(role,[])
                if len({n for n,_,_ in legs})!=len(legs):
                    raise ValueError("duplicate net in probe")
                for _,a,b in legs:
                    for key in (a,b):
                        f,p=self.pin(key)
                        if p.kind=="thru_hole":
                            contact[key]=f.side+".Cu"
            if contact:
                trial["contact_layers"]=contact
            checks.setdefault("loops",{})[name]=trial
        assumptions = [spec["test"],
                       "Test currents and thermal inputs are imposed comparison probes, not vendor ratings.",
                       "Idealized in-package links. Through-hole contacts on the body side.",
                       "Only specified board heat and copper losses. No enclosure, airflow changes or RF claims."]
        heat = spec["watts"]
        for ref,w in heat.items():
            if w<=0 or not math.isfinite(w) or sum(f.ref==ref for f in self.board.footprints)!=1:
                raise ValueError("invalid thermal source "+ref)
        roles=dict(compact=spec.get("compact",[]), preserve_nets=spec.get("sensitive",[]))
        return dict(loads=currents,roles=roles,checks=checks,plan=dict(drive=drive),
                    thermal=dict(source="Paired terminal stress test",assumptions=assumptions,
                                 h_W_m2K=10.,ambient_C=25.,part_W=heat),
                    brief=dict(title=spec["test"],human=True,limitations=assumptions))


def prepare(key, spec, panel, out):
    origin = panel/"data"/key
    if read(panel/"inventory.json")[key]["status"]!="eligible":
        raise ValueError("ineligible input "+key)
    src = origin/"human.kicad_pcb"
    if sha(src)!=read(origin/"reset.json")["original"] or not sha(src).startswith(key):
        raise ValueError("changed native source")
    b=load(src)
    inputs=Ports(b).probe(spec)
    folder=out/"data"/spec["name"]
    folder.mkdir(parents=True)
    human,ref,start=(folder/(stem+".kicad_pcb") for stem in ("human","reference","start"))
    for p in (human,ref):
        shutil.copyfile(src,p)
        sidecars(src,p)
    if files(human)!=files(ref):
        raise ValueError("project split")
    anchors=mechanics.prepare(human,start,fixed=spec.get("fixed",()),
                              fixed_overlaps=spec.get("fixed_overlaps",()))
    mechanics.reference_plane(start)
    reset=load(start)
    free=free_parts(reset,anchors)
    if not free or len({(f.x,f.y) for f in free})!=1 or any(f.locked or f.rot for f in free):
        raise ValueError("non-neutral start")
    if reset.tracks or reset.vias or reset.copper or set(mechanics.anchor_parts(reset))!=set(anchors):
        raise ValueError("unreset copper or interfaces")
    a={key:(f.x,f.y,f.side,f.rot) for key,f in mechanics._parts(b).items()}
    for key,f in mechanics._parts(reset).items():
        if key in anchors and a[key]!=(f.x,f.y,f.side,f.rot):
            raise ValueError("lost interface "+f.ref)
    if fingerprint(physical(start))!=fingerprint(physical(human)):
        raise ValueError("circuit changed at reset")
    if inputs!=Ports(reset).probe(spec):
        raise ValueError("contact facts changed at reset")
    for k,r in inputs.items():
        save(folder/(k+".json"),r)
    save(folder/"fixed.json",anchors)
    save(folder/"diagnostic.json",spec)
    save(folder/"reset.json",dict(original=sha(human),start=sha(start),fixed=anchors,
         free=sorted(f.ref for f in free), keepouts=len(reset.keepouts), zones=len(reset.zones)))
    return dict(name=spec["name"],data=str(folder),seeds=spec["seeds"])


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("cases",type=Path)
    p.add_argument("panels",type=Path,nargs="+")
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    dest=args.out.resolve()
    dest.mkdir(parents=True)
    def make(item):
        k,r=item
        panel,=(d.resolve() for d in args.panels
                if read(d/"inventory.json").get(k,{}).get("status")=="eligible"
                and (d/"data"/k/"human.kicad_pcb").is_file())
        job=prepare(k,r,panel,dest)
        print(k,job["name"],flush=True)
        return job
    jobs=read(args.cases)
    if len(set(r["name"] for r in jobs.values()))!=len(jobs):
        raise ValueError("duplicate job")
    with ThreadPoolExecutor(2) as pool:
        save(dest/"public.json",list(pool.map(make,jobs.items())))
