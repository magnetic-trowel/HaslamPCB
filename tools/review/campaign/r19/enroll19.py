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

PINS="ceae49f7a8586ebd2681c02277c92e43b1c7003a2f8ae3fe00c00863a4a65740"
TERMINALS="d483f3bcc6c2abc528f49b103fea4e4269e566d7ea4a681ad625171c9b55a2f9"
SOURCES="775581f30b437b89010e985d20b786bf32ba3dd1c728c5e8dd306adc560ee304"


def audit(enroll,out,history):
    specfile=root/"r19/terminals19.json"
    models=root/"r19/sources19.json"
    if (sha(specfile),sha(models),sha(enroll/"pins.json"))!=(TERMINALS,SOURCES,PINS):
        raise ValueError("changed enrollment")
    if sha(enroll/"aliases.json")!="7d1faeaaa109bd360fafd14b7393f2897534b68a5d3bacb7b561edf106d9d9ad":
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
        if (item["name"]!=name or case["seeds"]!=[29021,65413]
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
