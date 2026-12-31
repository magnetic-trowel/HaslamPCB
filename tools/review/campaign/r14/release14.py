# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay all available R14 automatic alternatives from independent native receipts."""
from argparse import ArgumentParser
import os
import sys
from pathlib import Path
from subprocess import run

from options14 import read, save, stamp
from screen14 import prepare, stamps


def schedule(work, grade, out, cases, probes, python, tool):
    # Single worker. A rerun starts only newly qualified portfolios.
    archive=stamp(tool)
    out.mkdir(exist_ok=True)
    index=out/"tool.sha256"
    if not index.exists():
        with index.open("x") as f:
            f.write(archive)
    if index.read_text()!=archive:
        raise ValueError("different archived solver")
    rows=read(work/"controls.json")
    order=list(dict.fromkeys(r["study"] for r in sorted(rows,key=lambda r:not r["editor"])))
    for case in order:
        folder=out/case
        study=grade/("edit-"+case)
        if (work/"empty"/(case+".json")).exists():
            if read(work/"empty"/(case+".json"))!=[]:
                raise ValueError("contradictory empty manifest")
            folder.mkdir(exist_ok=True)
            if not (folder/"no-pair.json").exists():
                save(folder/"no-pair.json",dict(eligible=[],reason="no routed alternatives"))
            continue
        if (folder/"no-pair.json").exists():
            continue
        manifest=study/"manifest.json"
        if not manifest.is_file() or not (study/"audit.json").is_file():
            print(case,"native pending",flush=True)
            continue
        jobs={v["job"] for v in read(manifest)["rows"]}
        if not all((study/k/"native.json").is_file() for k in jobs):
            print(case,"awaiting native receipts",flush=True)
            continue
        if not folder.exists():
            prepare(study,cases,probes,folder)
        if (folder/"no-pair.json").exists():
            continue
        if stamps(study,folder/"manifest.json")!=read(folder/"proof.json"):
            raise ValueError("changed native proof")
        if not (folder/"bound.json").exists():
            # The independent reader rejects importing the portable
            # reviewer in its process. Bind only the already authenticated
            # files in a separate client process with its own environment.
            env={**os.environ,"PYTHONPATH":os.environ["REVIEW_CLIENT_PATH"]}
            run([sys.executable,Path(__file__).with_name("screen14.py"),
                 "local",folder],env=env,check=True)
        result=folder/"screen.json"
        if result.exists():
            read(result)
            continue
        if stamp(tool)!=archive:
            raise ValueError("archive changed")
        tmp=folder/"pending.json"
        with tmp.open("xb") as stream, (folder/"screen.log").open("xb") as errors:
            proc=run(["/usr/bin/time","-o","timing","-f","%e %U %S %M",python,
                      "-I",tool,"--portfolio","bound.json","--tradeoffs","--charge",
                      "charge.json","--refine"],env={**os.environ,"PATH":"/nonexistent"},
                     cwd=folder,stdout=stream,stderr=errors)
        data=read(tmp)
        if ((proc.returncode,data.get("status")) not in [(0,"screen_only"),(1,"held")]
                or stamp(tool)!=archive):
            raise ValueError("inconsistent isolated run")
        tmp.rename(result)
        print(case,data["status"],len(data["order"]),len(data["retained"]),
              (folder/"timing").read_text().splitlines()[-1],flush=True)


if __name__=="__main__":
    parser=ArgumentParser()
    for key in ("work","grade","out","cases","probes","python","tool"):
        parser.add_argument(key,type=Path)
    schedule(**{k:v.absolute() for k,v in vars(parser.parse_args()).items()})
