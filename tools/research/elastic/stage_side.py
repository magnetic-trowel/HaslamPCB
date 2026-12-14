# SPDX-License-Identifier: GPL-3.0-or-later
"""Ask copper growth to preserve a feasible approach on the specified half of a stage."""
from pathlib import Path
import json
import csv

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks
from haslam.stage.options import operating_facts
from haslam.stage.wire import envelope, faces
from stage_polish import polish, prefer
from stage_synth import source_circuit


def replay(doc, group, dest):
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    full = source_circuit(src,load(str(src.parent/"stage.work/board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]:s for s in build(full,facts=False)["structures"]}
    ids = data["groups"][group]["cells"]
    cells = [by[k] for k in ids]
    m = next(m for m in data["modules"] if m["cells"]==ids)
    original = Path(m["source"]["stage_board"])
    b = load(str(original))
    body = envelope(b,b.stackup.copper)
    cx, cy = body.centroid.coords[0]
    x,y,X,Y = body.bounds
    def side(p):
        dx,dy=(p["x"]-cx)/(X-x),(p["y"]-cy)/(Y-y)
        if abs(dx)>abs(dy):
            return (1 if dx>0 else -1,0)
        return (0,1 if dy>0 else -1)
    # Synthetic downstream request, independent of the new pour shape and layer.
    aim={e["net"]:side(e["port"]) for e in m["escapes"]}
    dest.mkdir(exist_ok=True,parents=True)
    alt=polish(m,original,dest/"growth.kicad_pcb",cells,full,facts,InterfaceChecks(),approach=aim)
    moved=[e for e in alt["escapes"] if "previous_port" in e]
    return dict(accepted=int(prefer(m,alt)),required=len(aim),
                wrong_half=sum(not faces(e["port"],(cx,cy),aim[e["net"]]) for e in alt["escapes"]),
                shifted=len(moved),changed_layer=sum(e["port"]["layer"]!=e["previous_port"]["layer"] for e in moved),
                loop_before_mW=sum(q["quote_W"] for q in m["quotes"].values())*1000,
                loop_after_mW=sum(q["quote_W"] for q in alt["quotes"].values())*1000)


if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path,help="campaign root")
    ap.add_argument("out",type=Path)
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    fields="case group status accepted required wrong_half shifted changed_layer loop_before_mW loop_after_mW".split()
    with (args.out/"directions.csv").open("w") as f:
        writer=csv.DictWriter(f,fields)
        writer.writeheader()
        for path in sorted(args.root.glob("*/copper/comparison.json")):
            for row in json.loads(path.read_text()):
                if "walled after refill" not in row.get("error",""):
                    continue
                i,g=row["case"],row["group"]
                result=dict(case=i,group=g)
                try:
                    result.update(replay(path.parent.parent/"fallback/stage.json",g,args.out/f"{i}-{g}"),status="compared")
                except Exception as exc:
                    print(i,g,repr(exc),flush=True)
                    result.update(status="failed")
                writer.writerow(result)
                f.flush()
