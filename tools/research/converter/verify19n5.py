# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent witness for a specialist on a finished host.

Run with the original bound module and a delivered board, without using
dispatch, module.plan(), placement logs or the optimizer's score.
"""
import json
import math
from pathlib import Path
import sys
import tempfile

import shapely as sh
from haslam.board.kicad_file import load
from haslam.route import drc
from haslam.route.critical_recheck import fills_of


def check(ok, what):
    if not ok:
        raise ValueError(what)


def inspect_geometry(module, board_path):
    board = load(board_path)
    parts = {p.ref:p for p in board.footprints}
    anchor = parts[module["anchor"]["ref"]]
    check(anchor.side=="F", "independent control requires a front anchor")
    angle = math.radians(anchor.rot)
    co,si = math.cos(angle),math.sin(angle)

    def point(p):
        x,y = p
        return (anchor.x + co*x + si*y, anchor.y - si*x + co*y)

    nets = module["nets"]
    for pin,role in module["anchor"]["pins"].items():
        check(any(p.number==pin and p.net==nets[role] for p in anchor.pads),"wrong controller net")
    lands = 0
    for slot in module["slots"]:
        part = parts[slot["ref"]]
        for pad in slot["pads"]:
            xy = point([pad["x"],pad["y"]])
            check(any(p.number==pad["number"] and p.net==nets[pad["net"]] and math.dist((p.x,p.y),xy)<1e-5 for p in part.pads),
                  "wrong land "+part.ref)
            lands += 1
    check(lands and module["tracks"], "no physical witness")
    for t in module["tracks"]:
        a,b = point(t["a"]),point(t["b"])
        tracks = [r for r in board.tracks if r.net==nets[t["net"]] and r.layer==t["layer"]
                  and r.width+1e-5>=t["width"]]
        # Compare samples along the required centreline to the delivered metal.
        for i in range(17):
            q = sh.Point(*(x+(y-x)*i/16 for x,y in zip(a,b)))
            check(any(sh.LineString((r.start,r.end)).distance(q)<=(r.width-t["width"])/2+1e-5
                      for r in tracks), "missing track "+t["net"])
    for v in module["vias"]:
        xy = point((v["x"],v["y"]))
        check(any(p.net==nets[v["net"]] and math.dist((p.x,p.y),xy)<1e-5 and
                  abs(p.drill-v["drill"])<1e-5 and p.size+1e-5>=v["size"] for p in board.vias),
              "missing barrel")
    fills = fills_of(board_path)
    areas = []
    for z in module["copper"]:
        footprint = sh.Polygon([point(q) for q in z["outline"]],
                               [[point(q) for q in h] for h in z.get("holes",[])])
        actual = sh.union_all(fills.get(nets[z["net"]],{}).get(z["layer"],[]))
        area = actual.intersection(footprint).area
        check(area>0,"missing fill")
        areas.append(round(area,5))
    return dict(controller=anchor.ref, lands=lands,tracks=len(module["tracks"]),
                vias=len(module["vias"]),fill_mm2=areas)


def inspect(module, board_path):
    evidence = inspect_geometry(module,board_path)
    with tempfile.TemporaryDirectory() as td:
        report = drc.run(str(board_path),str(Path(td)/"drc.json"),cache=False)
    errors = [v for v in report["violations"] if v["severity"]=="error"]
    check(not errors and not report["unconnected_items"],"KiCad DRC failed")
    return dict(evidence,errors=0,opens=0)


def check_run(folder):
    """Find physical matches among all offers before consulting the selection."""
    import hashlib
    receipt = json.loads((folder/"eval/modules.json").read_text())
    board, = folder.glob("*.kicad_pcb")
    check(receipt["complete"] and receipt["output_sha256"]==hashlib.sha256(board.read_bytes()).hexdigest(),
          "incomplete or stale run")
    matches = {}
    for cell in receipt["cells"]:
        if not cell.get("offers"):
            continue
        witnesses = {}
        for entry in cell["offers"]:
            file = Path(receipt["offers"])/entry["file"]
            check(hashlib.sha256(file.read_bytes()).hexdigest()==entry["sha256"],"changed offer")
            proposal = json.loads(file.read_text())
            check(proposal["source"]["engine"]=="M19m","unexpected producer")
            try:
                witnesses[file.name] = inspect(proposal,board)
            except ValueError:
                continue
        chosen = cell.get("selected")
        check(chosen in witnesses and cell["used"],"no matching specialist geometry for "+cell["cell"])
        study = cell["study"]
        check(study["complete"] and study["selected"] in study["front"] and
              study["selected"] in study["coverage"],"incomplete routed study")
        matches[cell["cell"]] = dict(matches=sorted(witnesses),selected=chosen,
                                     study=study["selected"],**witnesses[chosen])
    check(matches,"no eligible specialist")
    return matches


if __name__=="__main__":
    if len(sys.argv)==2:
        print(json.dumps(check_run(Path(sys.argv[1]))))
    else:
        print(json.dumps(inspect(json.loads(Path(sys.argv[1]).read_text()),Path(sys.argv[2]))))
