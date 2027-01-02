# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild signed current walks and verify neutral reset and held geometry."""
from argparse import ArgumentParser
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/x) for x in ("r12","r10","r9","r9/briefs","r14")]
from cohort10 import earlier
from corpus.identity9 import distinct,physical,fingerprint
from experiment9 import read,sha
from ports10 import Ports,load
from sources12 import verify,injections
from enroll14 import screen

PINS="394cad2a579f9c27af504e894b5c2f6066b12c98031e5f0c9bdf78c3fcf8a062"
TERMINALS="e7fbb9cc0ff0c8ca2ad5a7f40f043081c10706e2413d890b0acf4458e3a7c4d6"
SOURCES="1c6d5bb185895f0842b0bf5323c6b5821d6945cc4c502ada860c4bf04a95f79d"


def audit(enroll,out,history):
    specfile=root/"r18/terminals18.json"
    models=root/"r18/sources18.json"
    if (sha(specfile),sha(models),sha(enroll/"pins.json"))!=(TERMINALS,SOURCES,PINS):
        raise ValueError("changed enrollment")
    spec=read(specfile)
    sources=read(models)
    pins=verify(enroll)
    print("prior identities",len(history))
    if set(pins)!=set(sources) or len(pins)!=4:
        raise ValueError("missing fixture")
    for name,case in pins.items():
        fixture=enroll/"data"/name
        item=spec[case["source"]]
        if (item["name"]!=name or case["seeds"]!=[25117,62057]
                or item!=read(fixture/"diagnostic.json") or item["seeds"]!=case["seeds"]):
            raise ValueError("changed stimulus")
        start=fixture/"start.kicad_pcb"
        contacts=physical(start)
        graph=fingerprint(contacts)
        distinct(graph,history)
        if case["pins"]!=graph or fingerprint(physical(fixture/"human.kicad_pcb"))!=graph:
            raise ValueError("changed wiring")
        history[name]=dict(name=name,**graph)
        model=Ports(load(start)).probe(item)
        model["loads"],_=injections(model["loads"])
        if any(read(fixture/(k+".json"))!=v for k,v in model.items()):
            raise ValueError("incorrect injections")
        for s in sources[name]["sources"]:
            nets=[s["net"],*s["reference"],*s["victims"]]
            if len(nets)!=len(set(nets)) or set(nets)-set(contacts.values()):
                raise ValueError("unbound electrical probe")
        mechanical=screen(fixture,out/name)
        if not mechanical["compatible"]:
            raise ValueError("held objects fail geometry")
        print(name,len(contacts),mechanical)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("enroll",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("history",nargs="+",type=Path)
    a=p.parse_args()
    audit(a.enroll,a.out,earlier(a.history,root/"r9/corpus/history9.json"))
