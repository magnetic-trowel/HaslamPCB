# SPDX-License-Identifier: GPL-3.0-or-later
"""Gate pinned public fixtures before looking at placement or field performance."""
from concurrent.futures import ThreadPoolExecutor
import argparse
from collections import Counter
import os
from pathlib import Path
import shutil
import subprocess

from corpus.identity9 import physical, fingerprint, compare, distinct
from corpus.start9 import reset
from experiment9 import read,save,sha
from cohort10 import earlier
from haslam.board.kicad_file import load


def examine(src,out):
    dst = out/"validation"/src.name
    dst.mkdir(parents=True)
    info = {}
    for suffix,h in read(src/"files.json")["files"].items():
        p = src/("source."+suffix)
        if sha(p)!=h:
            raise ValueError("source digest mismatch")
        shutil.copyfile(p,dst/p.name)
    board = dst/"source.kicad_pcb"
    xml = dst/"sheet.xml"
    cli = os.environ["HASLAM_KICAD_CLI"]
    calls = [
        ["sch","export","netlist","--format","kicadxml","--output",xml.name,"source.kicad_sch"],
        ["pcb","drc","--all-track-errors","--format","json","-o","drc.json",board.name],
    ]
    for argv in calls:
        with (dst/(argv[0]+".log")).open("wb") as f:
            result = subprocess.run([cli,*argv],cwd=dst,stdin=subprocess.DEVNULL,
                                    stdout=f,stderr=subprocess.STDOUT,timeout=90)
        if result.returncode:
            raise ValueError(argv[0]+" native failure")
    status = read(dst/"drc.json")
    info["drc"] = dict(opens=len(status["unconnected_items"]),errors=dict(Counter(
        r["type"] for r in status["violations"] if r["severity"]=="error")))
    b=load(board)
    info["fingerprint"] = fingerprint(physical(board))
    try:
        info["sheet"] = compare(xml,b)
    except (KeyError,ValueError,AttributeError) as exc:
        info["unmatched"] = str(exc)[:90]
    return info


def gate(sources, out, history, workers=2):
    out.mkdir(parents=True)
    folders = [p.parent for p in sorted(sources.glob("*/files.json"))]
    def process(d):
        try:
            return d,examine(d,out)
        except (ValueError,KeyError,AttributeError,subprocess.TimeoutExpired) as exc:
            return d,dict(unavailable=type(exc).__name__,error=str(exc)[:70])
    summary = {}
    with ThreadPoolExecutor(workers) as pool:
        for d,report in pool.map(process,folders):
            summary[d.name] = report
            try:
                if "unavailable" in report:
                    raise ValueError("no native input")
                distinct(report["fingerprint"],history)
                history[d.name] = dict(name=d.name,**report["fingerprint"])
                if "unmatched" in report:
                    raise ValueError("no parity")
                if report["drc"]["opens"] or report["drc"]["errors"]:
                    raise ValueError("original native gate")
                reset(d/"source.kicad_pcb",out/"data"/d.name)
                res = read(out/"data"/d.name/"reset.json")
                if not res["free"]:
                    raise ValueError("no movable parts")
                report["status"] = "eligible"
                report["free"] = len(res["free"])
            except (KeyError,ValueError,RuntimeError,AttributeError,IndexError,AssertionError) as exc:
                report.update(status="exclude",reason=str(exc)[:90])
            save(out/"validation"/d.name/"preflight.json",report)
            print(d.name,report["status"],report.get("free",0),
                  report.get("reason",""),report.get("unmatched",""),flush=True)
    save(out/"inventory.json",summary)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("exclusions",type=Path)
    p.add_argument("--earlier",type=Path,nargs="+",required=True)
    a=p.parse_args()
    gate(a.sources.resolve(),a.output.resolve(),earlier(a.earlier,a.exclusions))
