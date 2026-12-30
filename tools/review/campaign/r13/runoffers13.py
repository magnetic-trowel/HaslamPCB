# SPDX-License-Identifier: GPL-3.0-or-later
"""Publish anonymous receipt fields for two independently authored copper opportunities."""
from argparse import ArgumentParser
from pathlib import Path

from routed12 import PCB, checked, files, read, receipt, save, sha


def capture(root):
    rows = []
    for name in read(root/"inputs.json"):
        base, source = checked(root,name)
        for arm in ("origin","plain"):
            folder = root/"trials"/name/arm
            asked = root/"requested"/name/arm
            saved = read(folder/"summary.json")
            response, meta = receipt(root,arm,name)
            raw = root/arm/"queue"/(meta["job"]+".1.json")
            if (saved["assisted"] or sha(raw)!=read(asked/"origin.json")["raw_sha256"]
                    or saved["edit_sha256"]!=sha(asked/"edit.json")
                    or saved["session"].get("usage")!=response["usage"]):
                raise ValueError("stale author or assisted evidence")
            native = saved.get("native",{})
            proof = saved.get("proof",{})
            if "files" in saved and files(folder/PCB)!=saved["files"]:
                raise ValueError("changed output")
            rows.append(dict(name=name,seed=source["seed"],arm=arm,status=saved["status"],
                    source_files=source["files"],files=saved.get("files"),prompt=meta["prompt"],
                    response=sha(raw),wall_s=meta["wall_s"],usage=meta["usage"],
                    fidelity=[{k:v for k,v in issue.items() if k in ("kind","object_type","layer","saved_net")}
                              for issue in proof.get("issues",[])],
                    warnings=native.get("warnings"),errors=native.get("errors"),opens=native.get("opens"),
                    edit_sha256=saved["edit_sha256"],receipt=sha(folder/"summary.json")))
    return rows


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    a = p.parse_args()
    rows = capture(a.root)
    save(a.out, rows)
    for r in rows:
        print(r["name"],r["arm"],r["status"],r["opens"],r["errors"],r["usage"],r["wall_s"])
