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

PINS="0129828742493926a986c75cec7f79c98c49fbb13b7cc081187be915aa710113"
TERMINALS="71b419799db0a249e6fddc008c6d0681ee6d491602497619887cb0d5568585b7"
SOURCES="9bfdf201d735f9b8533d41fe8295436d767426ebaf710901dde92f1cfb27b0e0"


def audit(enroll,out,history):
    specfile=root/"r16/terminals16.json"
    models=root/"r16/sources16.json"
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
        if (item["name"]!=name or case["seeds"]!=[23017,58757]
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
