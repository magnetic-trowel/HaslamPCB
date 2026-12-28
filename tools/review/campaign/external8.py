# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare untouched local holdout boards. No model interface or prompt files."""
import argparse
from pathlib import Path
import shutil
import time

from fixtures8 import read, save, sha, copy_board
from apply8 import prepare
from haslam.review.dc import Snapshot
from haslam.review.__main__ import inspect

NAMES = ("control1","motor3","boost5")


def freeze(src):
    cad=Path(__file__).with_name("cad.py")
    if not Path("cad.py").exists():
        shutil.copyfile(cad,Path("cad.py"))
    if sha(Path("cad.py"))!=sha(cad):
        raise ValueError("editor provenance mismatch")
    records={}
    for name in NAMES:
        key=name+"-local"
        data=Path("data")/name
        if not data.exists():
            shutil.copytree(src/"data"/name,data)
        draft=src/"checks"/name/"board.kicad_pcb"
        ref=read(draft.with_name("stats.json"))
        if not ref.get("clean") or ref["refilled_sha256"]!=sha(draft):
            raise ValueError("expected checked, refilled input")
        path=Path("starts")/key/"board.kicad_pcb"
        if not path.exists():
            copy_board(draft,path)
        if sha(path)!=ref["refilled_sha256"]:
            raise ValueError("holdout input changed")
        for suffix in (".kicad_pro",".kicad_dru"):
            original,copy=draft.with_suffix(suffix),path.with_suffix(suffix)
            if original.exists()!=copy.exists() or original.exists() and sha(original)!=sha(copy):
                raise ValueError("holdout project changed")
        record=records[key]=dict(board=name,seed=None,group="external",board_sha256=sha(path),source="local")
        for suffix in (".kicad_pro",".kicad_dru"):
            if path.with_suffix(suffix).exists():
                record[suffix]=sha(path.with_suffix(suffix))
        loads=read(data/"loads.json")
        t=time.perf_counter()
        snap=Snapshot(path)
        report=inspect(snap,loads,pitch=.5,sections=True,refine=True)
        if any("error" in v or "error" in v["refinement"] for v in report["results"].values()):
            raise ValueError("unresolved measurement")
        save(path.parent/"report.json",report)
        save(path.parent/"timing.json",dict(measure_s=time.perf_counter()-t))
        prepare(key)
        print(key,list(report["results"]),flush=True)
    save(Path("starts.json"),records)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    freeze(parser.parse_args().source)
