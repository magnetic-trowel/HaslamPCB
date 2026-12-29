# SPDX-License-Identifier: GPL-3.0-or-later
"""Neutral pen. Write the literal drawing and charge exactly one refill and DRC."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copytree,copyfile
from time import perf_counter

from experiment9 import read,save,files,sha,native,restore,PCB
from haslam.place.writer import reposition
from haslam.review import drawing,sketch,stage
from haslam.review.dc import Snapshot
from haslam.review.summary import digest
from pilot import verify
from draw10 import shape


def posed(fixture,job,directory):
    item=read(job/"session.json")
    if not item.get("drawing"):
        raise ValueError("missing or invalid drawing")
    if item["drawing"]!=sha(job/"drawing.json"):
        raise RuntimeError("changed drawing")
    drawing=shape(read(job/"drawing.json"),read(job/"problem.json"))
    hold=read(fixture/"fixed.json")
    board=Snapshot(fixture/"start.kicad_pcb")
    geometry=sketch.brief(board,hold)
    if any(r["fixed"] is not None for k,r in geometry["parts"].items() if k in drawing["requested"]):
        raise RuntimeError("placement touched a fixed part")
    parts={f.ref:f for f in board.board.footprints}
    mapping={parts[k].uuid:(*values,parts[k].side) for k,values in drawing["requested"].items()}
    source=Path(board.board.path)
    text,_=reposition(source.read_text(),mapping)
    result=directory/"placed.kicad_pcb"
    with result.open("x") as fp:
        fp.write(text)
    restore(source,result)
    s=Snapshot(result)
    verify(board,s,drawing["requested"])
    sketch._verify(board.board,s.board,mapping)
    return s,drawing


def literal(fixture,job,directory):
    board,d=posed(fixture,job,directory)
    spec={k:d[k] for k in ("traces","vias","pours")}
    copper=drawing.expand(board,spec)
    content=drawing._compose(board,copper,stage._files(Path(board.board.path)),digest(spec))
    save(directory/"geometry.json",copper)
    with (directory/PCB).open("xb") as fp:
        fp.write(content)
    return board,d


def trial(origin,directory,key,job,*,assist=None):
    start=perf_counter()
    fixture=Path(job["data"])
    original=fixture/"start.kicad_pcb"
    before=files(original)
    if before[".kicad_pcb"]!=job["pcb"] or job["identity"]!=sha(origin/"problem.json"):
        raise ValueError("changed fixture")
    directory.mkdir(parents=True)
    for f in ("footprints","fp-lib-table"):
        src=fixture/f
        if src.exists():
            (copytree if src.is_dir() else copyfile)(src,directory/f)
    record=dict(start_sha256=job["pcb"],seed=job["seed"],source_files=before,
                mode="hybrid" if assist else "literal",status="invalid",name=job["board"],attempted=False)
    try:
        try:
            if assist:
                drawing=assist.stage(fixture,origin,directory,record)
            else:
                _,drawing=literal(fixture,origin,directory)
        except ValueError as e:
            record.update(error=str(e))
            return
        record["attempted"]=True
        save(directory/"decision.json",{"place":drawing["requested"]})
        info=native(directory,original)
        board=Snapshot(directory/PCB)
        verify(Snapshot(original),board,drawing["requested"])
        record.update(sha256=sha(directory/PCB),compiled=sha(directory/"geometry.json"),
                      errors=dict(Counter(info["errors"])),opens=info["opens"],
                      status="native" if info["clear"] else "DRC",warnings=info["warnings"])
        if assist:
            assist.feedback(directory,record,info["clear"])
    finally:
        record.update(total_s=perf_counter()-start,source_intact=files(original)==before)
        save(directory/"result.json",record)
        print(key,record["status"],record.get("error",""),record.get("errors"),record.get("opens"),flush=True)
        if not record["source_intact"]:
            raise ValueError("source changed")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--workers",type=int,default=2)
    a=p.parse_args()
    jobs=read(a.work/"inputs.json")
    def act(k):
        trial(a.work/"jobs"/k, a.out/k, k, jobs[k])
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(act,jobs))
