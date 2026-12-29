# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-register optimistic draft predictions, then compare to native fill.

Developer benchmark only. The product does not invoke KiCad. Literal drawings
are reserialized from their literal path requests and posed start. Assisted
drafts retain their exact staging hashes. For each assisted draft additionally
strip the principal dual-face net's top-side additions as a negative control.
Do not count these synthetic faults as model attempts.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from statistics import median
from time import perf_counter

from haslam.review import drawing, stage
from haslam.review.dc import Snapshot
from haslam.review.plane_access import predict
from haslam.review.summary import digest


def read(path):
    return json.loads(path.read_bytes())


def h(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, payload):
    with path.open("x") as f:
        json.dump(payload,f,sort_keys=True,allow_nan=False,indent=1)
    return h(path)


def strip(board,geometry):
    """Pick by terminal count alone, before running the predictor."""
    def nets(face):
        return {z["net"] for z in geometry["pours"] if z["layer"]==face}
    copper = set(board.stackup.copper)
    counts = Counter(p.net for f in board.footprints for p in f.pads
                     if set(p.layers)&copper=={"F.Cu"})
    candidates = nets("F.Cu") & nets("B.Cu") & counts.keys()
    if not candidates:
        return None
    net = min(candidates,key=lambda n:(-counts[n],n))
    clean = {k:[row for row in geometry[k] if row["net"]!=net or row.get("layer")=="B.Cu"]
             for k in ("tracks","pours","vias")}
    return net,clean


def serialize(source,geometry,target):
    files = stage._files(source)
    s = Snapshot(source)
    data = drawing._compose(s,geometry,files,digest(geometry))
    stage._write(target,dict(files,**{".kicad_pcb":data}))
    return target/"board.kicad_pcb"


def forecast(path):
    start = perf_counter()
    s = Snapshot(path)
    loaded = perf_counter()
    evidence = predict(s)
    end = perf_counter()
    return dict(draft_sha256=h(path),split=s.connectivity["split_nets"],
                load_ms=(loaded-start)*1000,prediction_ms=(end-loaded)*1000,**evidence)


def forecasts(src,out):
    out.mkdir(parents=True)
    records = {}
    for kind in ("firstliteral","native02literal","native03literal","native04literal",
                 "firstassisted","help02assisted","help03assisted","help04assisted"):
        group = sorted((src/kind).glob("*/geometry.json"))
        if not group:
            raise ValueError("missing campaign round "+kind)
        for record in group:
            trial = record.parent
            key = kind+"/"+trial.name
            root = out/key
            root.mkdir(parents=True)
            geo = read(record)
            if kind.endswith("literal"):
                staged = serialize(trial/"placed.kicad_pcb",geo,root/"literal")
            else:
                staged = trial/"drawn/board.kicad_pcb"
                receipt = read(trial/"draw.json")
                assert not receipt["refilled"] and h(staged)==receipt["board_sha256"]
                assert all(h(staged.parent/k)==v for k,v in receipt["files"].items())
                placed = trial/"staged/board.kicad_pcb"
                assert h(placed)==receipt["parent_sha256"]
                fault = strip(Snapshot(placed).board,geo)
                if fault:
                    net,mutant = fault
                    path = serialize(placed,mutant,root/"removed")
                    records[key+"/removed"] = dict(removed_net=net,**forecast(path))
            records[key] = dict(geometry_sha256=h(record),**forecast(staged))
    if not records:
        raise ValueError("empty input")
    print("prediction SHA256",write(out/"forecasts.json",records),len(records),flush=True)


def control(folder,cad):
    source = folder/"removed/board.kicad_pcb"
    original = h(source)
    target = folder/"native"
    if target.exists():
        raise ValueError("choose a fresh prediction directory for native controls")
    project = {k:v for k,v in stage._files(source).items() if k!=".kicad_pcb"}
    stage._write(target,project)
    pcb = target/"board.kicad_pcb"
    calls = [[os.environ["HASLAM_KICAD_PYTHON"],cad,source,pcb,"{}"],
             [os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors",
              "--format","json","-o",target/"drc.json",pcb]]
    for name,cmd in zip(("refill","drc"),calls):
        with (target/(name+".log")).open("x") as log:
            subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    if h(source)!=original:
        raise ValueError("native source changed")
    return target


def compare(src,out,cad,seal):
    path = out/"forecasts.json"
    if h(path)!=seal:
        raise ValueError("prediction digest mismatch")
    rows = {}
    for key,forecast in read(path).items():
        mutant = "removed_net" in forecast
        if mutant:
            folder = (out/key).parent
            assert h(folder/"removed/board.kicad_pcb")==forecast["draft_sha256"]
            native = control(folder,cad)
        else:
            native = src/key
            draft = out/key/"literal/board.kicad_pcb" if key.split("/")[0].endswith("literal") \
                else native/"drawn/board.kicad_pcb"
            assert h(draft)==forecast["draft_sha256"]
            assert h(native/"geometry.json")==forecast["geometry_sha256"]
            assert h(native/"board.kicad_pcb")==read(native/"result.json")["sha256"]
        final = Snapshot(native/"board.kicad_pcb")
        drc = read(native/"drc.json")
        predicted = [q["net"] for q in forecast["unreachable"]]
        observed = final.connectivity["split_nets"]
        rows[key] = dict(draft_sha256=forecast["draft_sha256"],
                         final_sha256=final.saved.board_sha256,drc_sha256=h(native/"drc.json"),
                         control=mutant,predicted=predicted,conditional=forecast["conditional"],
                         unsupported=forecast["unsupported"],postfill_split=observed,
                         native_opens=len(drc["unconnected_items"]),
                         native_errors=Counter(r["type"] for r in drc["violations"] if r["severity"]=="error"),
                         unconfirmed=sorted(set(predicted)-set(observed)),
                         prediction_ms=forecast["prediction_ms"])
    print("comparison SHA256",write(out/"compared.json",dict(forecasts_sha256=seal,rows=rows)))
    for group in ("literal","assisted","removed"):
        items = [r for k,r in rows.items() if k.split("/")[0].endswith(group) and not r["control"]
                 or group=="removed" and r["control"]]
        if items:
            print(group,len(items),"median_ms",round(median(r["prediction_ms"] for r in items),3),
                  "natives with opens",sum(bool(r["native_opens"]) for r in items),
                  "direct predicted",sum(bool(r["predicted"]) for r in items),
                  {field:sum(len(r[field]) for r in items) for field in
                   ("predicted","conditional","unsupported","postfill_split","unconfirmed")})


if __name__=="__main__":
    parser = ArgumentParser()
    parser.add_argument("source",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--compare",help="frozen SHA256 of forecasts.json")
    parser.add_argument("--cad",type=Path,help="native CAD control runner")
    a = parser.parse_args()
    if not a.compare:
        forecasts(a.source,a.out)
    elif not a.cad:
        parser.error("--compare needs the native --cad script")
    else:
        compare(a.source,a.out,a.cad,a.compare)
