# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay only literal pre-CAD placement timeouts under the same policy in WSL."""
from pathlib import Path
from types import SimpleNamespace
import sys
import run20
from run18 import read,save,base,sha,pilot,wheel

def main(root,cad,python):
    run20.run18.SEEDS=run20.SEEDS
    run20.run18.CONTROL=run20.R19
    run20.run18.setup()
    assert wheel(python)==run20.R19
    pilot.decision=run20.run18.decide
    pilot.Stages=base.Stages
    out=root/"replay"
    out.mkdir()
    (out/"common").symlink_to(root/"common",target_is_directory=True)
    args=SimpleNamespace(base=python,resume=False,cad=cad)
    manifests={}
    ledger=[]
    for key,j in base.inputs(root).items():
        p=root/"runs"/key/"raw"/"result.json"
        orig=read(p)
        if orig.get("failed_stage")!="place" or not orig["stages"]["place"].get("timeout"):
            continue
        if orig.get("sha256") or "route" in orig["stages"]:
            raise ValueError("replay of native result is not allowed")
        base.trial(out,key,j,"raw",args)
        packet=out/"runs"/key/"raw"/"result.json"
        r=read(packet)
        if r["start_sha256"]!=orig["start_sha256"] or not r["source_intact"]:
            raise ValueError("source changed")
        if sha(root/"runs"/key/"raw.json")!=sha(out/"runs"/key/"raw.json"):
            raise ValueError("new drawing")
        manifest=manifests.setdefault(j["board"],[])
        if r.get("sha256"):
            file=packet.parent/"board.kicad_pcb"
            if sha(file)!=r["sha256"]:
                raise ValueError("changed replay")
            manifest.append(dict(board=j["board"],seed=j["seed"],arm="raw",file=str(file),sha256=r["sha256"]))
        ledger.append(dict(case=key,status=r["status"],original_sha256=sha(p),
                  charged_first_s=orig["total_s"],charged_second_s=r["total_s"],
                  result_sha256=sha(packet),peak_KiB=r["peak_stage_rss_KiB"],
                  opens=r.get("opens"),errors=sum(r["errors"].values()) if "errors" in r else None,
                  pre_errors=sum(r["pre_errors"].values()) if "pre_errors" in r else None,
                  board_sha256=r.get("sha256")))
    for board,rows in manifests.items():
        file=out/(board+".json")
        save(file,rows)
        print(board,len(rows),sha(file))
    save(out/"replay.json",ledger)

if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
