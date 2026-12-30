# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile imposed mean probes and freeze every input before asking the model."""
from argparse import ArgumentParser
from pathlib import Path
from math import fsum
import shutil

from cohort10 import capture, earlier
from corpus.identity9 import physical, fingerprint, distinct
from experiment9 import read,save,sha


def injections(loads):
    # A shared return pin can coincide with the output of one probe and the
    # input of another. Exact cancellation leaves a real contact, but no
    # current source. Preserve every observing tap and the native pin itself.
    checked,omissions = {},{}
    for net,terms in loads.items():
        kept = {pin:i for pin,i in terms.items() if i!=0}
        if len(kept)<2 or abs(fsum(kept.values()))>1.e-12:
            raise ValueError("missing or unbalanced net "+net)
        checked[net] = kept
        if kept!=terms:
            omissions[net] = sorted(terms.keys()-kept.keys())
    return checked,omissions


def seal(base,cases,history,folder):
    enrolled,bindings,public = {},{},[]
    folder.mkdir(parents=True)
    for job in read(base):
        d = Path(job["data"])
        k = job["name"]
        if k in enrolled:
            raise ValueError("nonunique fixture")
        reset = read(d/"reset.json")
        p = d/"start.kicad_pcb"
        term = fingerprint(physical(p))
        distinct(term,history)
        history[sha(p)] = dict(name=k,**term)
        if (term!=fingerprint(physical(d/"human.kicad_pcb")) or
                term!=fingerprint(physical(d/"reference.kicad_pcb")) or sha(p)!=reset["start"]):
            raise ValueError("source mismatch")
        src, = [i for i,v in cases.items() if v["name"]==k]
        if (not reset["original"].startswith(src) or sha(d/"human.kicad_pcb")!=reset["original"]
                or cases[src]!=read(d/"diagnostic.json") or job["seeds"]!=cases[src]["seeds"]):
            raise ValueError("changed source or probe")
        # Make this step repeatable on both a new and an already normalized fixture.
        from ports10 import Ports,load
        original = Ports(load(p)).probe(cases[src])
        normalized,omissions = injections(original["loads"])
        if read(d/"loads.json") not in (normalized,original["loads"]):
            raise ValueError("injection map is not derived from the probe")
        # Never rewrite the source folder or a previously sealed lock.
        target = (folder/"data"/k).resolve()
        if not k.isalnum() or target.parent!=(folder/"data").resolve():
            raise ValueError("invalid fixture ID")
        shutil.copytree(d,target,ignore=shutil.ignore_patterns("loads.json"))
        save(target/"loads.json",normalized)
        d = target
        public.append(dict(job,data=str(d)))
        for key,row in original.items():
            if key!="loads" and read(d/(key+".json"))!=row:
                raise ValueError("different circuit declaration for "+k)
        enrolled[k] = dict(inputs=capture(d),pins=term,source=src,movable=len(reset["free"]),
                           original=reset["original"],seeds=job["seeds"],omitted_zero=omissions)
        bindings[k] = str(d)
    if len(cases)!=len(enrolled):
        raise ValueError("incomplete enrollment")
    save(folder/"public.json",public)
    save(folder/"pins.json",enrolled)
    save(folder/"inputs.json",bindings)


def verify(directory):
    inputs = read(directory/"inputs.json")
    pins = read(directory/"pins.json")
    if pins.keys()!=inputs.keys():
        raise ValueError("unequal manifest keys")
    for k,d in inputs.items():
        if capture(Path(d))!=pins[k]["inputs"]:
            raise ValueError("changed input for "+k)
    return pins


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("base","cases","folder","exclusions"):
        p.add_argument(arg,type=Path)
    p.add_argument("--earlier",type=Path,nargs="+",required=True)
    a = p.parse_args()
    seal(a.base,read(a.cases),earlier(a.earlier,a.exclusions),a.folder)
    print("sealed",len(verify(a.folder)),sha(a.folder/"pins.json"))
