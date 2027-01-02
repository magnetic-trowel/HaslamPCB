# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild signed current walks and verify neutral reset and held geometry."""
from argparse import ArgumentParser
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/x) for x in ("r19","r12","r10","r9","r9/briefs","r14")]
from cohort10 import earlier
from corpus.identity9 import distinct,physical,fingerprint
from experiment9 import read,sha
from ports10 import Ports,load
from sources12 import verify,injections
from enroll14 import screen

PINS="9a627046e4022e32a46119e69e18cca5c9e365ef024c4de64dcfd8ddaf56d849"
TERMINALS="37ccf810b0c7c57f988d6014f6dafff0d40a44e6a2cca89e3ef7aab99d5e9c94"
SOURCES="9b877b81053743f70da3c88afb32ff75a996a51a4c779f28456445278703afc9"


def audit(enroll,out,history):
    specfile=root/"r21/terminals21.json"
    models=root/"r21/sources21.json"
    if (sha(specfile),sha(models),sha(enroll/"pins.json"))!=(TERMINALS,SOURCES,PINS):
        raise ValueError("changed enrollment")
    if sha(enroll/"aliases.json")!="ddacffcf071f4c83aa981a645f0e253d3e9b934a5ddd5d72c71f7f5acf25b444":
        raise ValueError("changed mechanical aliases")
    from aliases19 import translate
    ledger=read(enroll/"aliases.json")
    spec=read(specfile)
    sources=read(models)
    pins=verify(enroll)
    print("prior identities",len(history))
    if set(pins)!=set(sources) or len(pins)!=4:
        raise ValueError("missing fixture")
    for name,case in pins.items():
        fixture=enroll/"data"/name
        from hashlib import sha256
        h=ledger[name]
        reverse={u:(new,old) for u,(old,new) in h["table"].items()}
        raw=translate((fixture/"human.kicad_pcb").read_bytes(),reverse)
        if sha256(raw).hexdigest()!=h["original"] or not h["original"].startswith(case["source"]):
            raise ValueError("cannot reconstruct original board")
        item=spec[case["source"]]
        if (item["name"]!=name or case["seeds"]!=[41843,79357]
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
