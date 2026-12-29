# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal optional native-host outcomes for a blind independent check of the installed workflow."""
import argparse
from pathlib import Path

from experiment9 import PCB, files, read, save, sha


def native_host(report, output, *, board, fixture, seed, label, parent):
    report=Path(report)
    work=Path(output)
    result=read(work/"result.json")
    source=read(report)
    decisions={k:result["next"][k]["choice"] for k in ("alternative",) if k in result.get("next",{})}
    if result.get("selected") is not None:
        decisions["selected"]=result["selected"]
    if result["parent_sha256"]!=sha(parent) or source["board_sha256"]!=sha(parent):
        raise ValueError("different staged parent")
    options={v["id"]:v for v in source["assist"]["variants"]}
    folder=work.parent/("requests-"+label)
    folder.mkdir()
    counts={}
    rows=[]
    for key,r in result["rows"].items():
        counts[key]=r["status"]
        if key not in result["boards"]:
            if key in decisions.values():
                raise ValueError("unexpected selection")
            continue
        if key not in ("input",) and not (key.startswith("trial-") and key[6:].isdecimal()):
            raise ValueError("expected only output from the stage host")
        f=work/key/PCB
        if (r["status"]!="checked" or not r["native"]["eligible"] or not r["native"]["routes_verified"]
                or r["native"]["board_sha256"]!=sha(f)
                or work/result["boards"][key]!=f):
            raise ValueError("unchecked trial")
        spec={}
        if key!="input":
            stage=read(work/key/"stage.json")
            if (stage["routes"]!=r["routes"] or stage["variant"]!=r["id"]
                    or stage["parent_sha256"]!=sha(parent)):
                raise ValueError("wrong stage receipt")
            spec=options[r["id"]]["edit"]
        elif files(f)!=files(parent):
            raise ValueError("native baseline changed")
        edit=folder/(key+".json")
        save(edit,spec)
        entry=dict(board=board,data=str(fixture),seed=seed,id=key,stage="edit",assisted=key!="input",
                   edited=key!="input",before=str(parent),before_sha256=sha(parent),
                   file=str(f),files=files(f),edit=str(edit),edit_sha256=sha(edit))
        for name,chosen in decisions.items():
            if name=="selected" or chosen==key:
                rows.append(dict(entry,arm=label+"-"+name,chosen=chosen==key))
    save(folder/"decisions.json",dict(host=sha(work/"result.json"),review=sha(report),decisions=decisions,
                                      opportunities=counts))
    return rows


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("fixture",type=Path)
    p.add_argument("seed",type=int)
    p.add_argument("labels",nargs="+")
    a=p.parse_args()
    base=a.root.resolve()
    fixture=a.fixture.resolve()
    labels=a.labels
    if not all(t.isalnum() for t in labels):
        raise ValueError("invalid label")
    manifest=[]
    for label in labels:
        manifest.extend(native_host(base/(label+".run"),base/(label+"-test"),board=fixture.name,
            label=label,fixture=fixture,seed=a.seed,parent=base/label/PCB))
    save(base/"audit.json",manifest)
    print(len(manifest),"requests",sha(base/"audit.json"))
