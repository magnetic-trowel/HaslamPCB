# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Assemble a complete arm using the frozen, paired inputs and all local reruns."""
from pathlib import Path
import shutil
import sys
from compare19n20 import compare,ARMS,read,save

SEEDS=(2309,2417,2531)


def copy_result(src,out,name,original=None):
    receipt=name+".run.json"
    r=read(src/"receipts"/receipt)
    if original is not None:
        old=read(original/"receipts"/receipt)
        if (old["inputs"],old["parent"])!=(r["inputs"],r["parent"]):
            raise ValueError("changed replay inputs")
    shutil.copyfile(src/"receipts"/receipt,out/"receipts"/receipt)
    for s in r["slots"]:
        stem=name+"-"+s["tag"]
        result=read(src/"checked"/(stem+".check.json"))
        matched=None
        if original is not None and result["eligible"]:
            first=original/"checked"/(stem+".kicad_pcb")
            second=src/"checked"/first.name
            if first.exists() and second.read_bytes()==first.read_bytes():
                matched=original
        for base in [matched,src]:
            if base is None:
                continue
            for p in (base/"checked").glob(stem+"*"):
                if p.name[len(stem)] not in ".BF" or p.suffix not in (".json",".kicad_pcb",".wkb"):
                    continue
                if p.name.endswith(".drc.json"):
                    continue
                if base==matched and not any(k in p.name for k in (".verified.",".span",".phase.",".shift",".paired.")):
                    continue
                shutil.copyfile(p,out/"checked"/p.name)


def assemble(root,out):
    boards=sorted(p.parent.name for p in (root/"sources").glob("*/dispatch.json"))
    (out/"receipts").mkdir(parents=True,exist_ok=False)
    (out/"checked").mkdir()
    updated=[]
    for board in boards:
        for seed in SEEDS:
            for arm in ARMS:
                name=f"{arm}-{board}-{seed}"
                r=read(root/"receipts"/(name+".run.json"))
                # Every search which tried local copper, regardless of its score.
                local=arm=="m20" and any(s["local"] for s in r["slots"])
                if local:
                    updated.append(name)
                copy_result(root/"guarded" if local else root,out,name,root if local else None)
    save(out/"checked"/"repeated.json",updated)
    compare(out,boards,SEEDS)


if __name__=="__main__":
    assemble(Path(sys.argv[1]),Path(sys.argv[2]))
