# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only source, mechanics and routing preflight. Does not compute electrical objectives."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from haslam.board.kicad_file import load
from haslam.stage import mechanics
from identity9 import contacts
from source9 import INPUTS, read
from start9 import digest, save


def native(path, previous=None):
    if previous:
        report = read(previous)
    else:
        with TemporaryDirectory() as scratch:
            out = Path(scratch)/"result.json"
            subprocess.run([os.environ["HASLAM_KICAD_CLI"], "pcb", "drc", "--refill-zones",
                            "--format", "json", "--output", out, path],
                           stdout=subprocess.DEVNULL,check=True)
            report = read(out)
    return dict(opens=len(report["unconnected_items"]),
                errors=dict(Counter(v["type"] for v in report["violations"] if v["severity"]=="error")),
                warnings=dict(Counter(v["type"] for v in report["violations"] if v["severity"]=="warning")))


def part_list(board):
    return sorted((p.ref,p.value,p.lib_id,p.side,p.path) for p in board.footprints if p.pads)


def inspect(path, human, anchors, rule, cache):
    board = load(path)
    row = native(path, path.with_suffix(".native.json") if cache else None)
    geometry = mechanics.inspect(board,anchors)
    row.update(sha256=digest(path), pin_parity=contacts(board)==contacts(human),
               component_parity=part_list(board)==part_list(human),
               mechanical_2d=geometry["clear"],
               mechanical_findings={k:len(geometry[k]) for k in ("moved","outside","overlap","pad_only")},
               project_parity=digest(path.with_suffix(".kicad_pro"))==rule)
    row["clear"] = (row["mechanical_2d"] and not row["errors"] and not row["opens"]
                    and row["pin_parity"] and row["component_parity"] and row["project_parity"])
    return row


def fixture(data, cache=False):
    src = data/"human.kicad_pcb"
    human = load(src)
    pins = INPUTS[data.name]["files"]
    rule = digest(data/"reference.kicad_pro")
    if digest(src)!=pins["original.kicad_pcb"] or rule!=pins["original.kicad_pro"]:
        raise ValueError("untrusted board or project")
    start = load(data/"start.kicad_pcb")
    fixed = read(data/"fixed.json")
    anchors = mechanics.anchor_parts(human,fixed)
    free = [f for f in start.footprints if f.pads and f.ref not in fixed]
    if (start.tracks or start.vias or len(start.zones)!=1 or len({(f.x,f.y) for f in free})!=1
            or any(f.locked or abs(f.rot)>1e-6 for f in free) or set(mechanics.anchor_parts(start))!=set(fixed)
            or part_list(human)!=part_list(start) or contacts(start)!=contacts(human)):
        raise ValueError("neutral reset disagreement")
    project = read(src.with_suffix(".kicad_pro"))["board"]["design_settings"]
    result = dict(anchors=sorted(anchors), movable=len(free), rules_sha256=rule,
                  exclusions=len(project.get("drc_exclusions",[])),
                  ignored=sorted(k for k,v in project.get("rule_severities",{}).items() if v=="ignore"),
                  human=inspect(src,human,anchors,rule,cache), attempts={})
    for attempt in sorted(d for d in data.glob("[0-9]*") if d.is_dir()):
        row = {}
        for stage in ("place","route"):
            timed = attempt/(stage+"-time.json")
            if timed.is_file():
                row[stage] = {k:v for k,v in read(timed).items() if k!="command"}
        place = attempt/"place.json"
        if place.is_file():
            record = read(place)
            row["reported_anchors_match"] = set(record["fixed"]["refs"])==set(fixed)
            row["neutral"] = not bool(record["physics"])
        path = attempt/"routed.kicad_pcb"
        if path.exists():
            row["board"] = inspect(path,human,anchors,rule,cache)
        result["attempts"][attempt.name]=row
    return result


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data",type=Path)
    p.add_argument("report",type=Path)
    p.add_argument("--cases", nargs="+",choices=sorted(INPUTS),default=list(INPUTS))
    p.add_argument("--reuse-private-drc",action="store_true",
                   help="Summarize existing private reports. Omit this flag for a fresh check.")
    args=p.parse_args()
    result={n:fixture(args.data/n,args.reuse_private_drc) for n in args.cases}
    save(args.report,result)
    for n,r in result.items():
        print(n,"human",r["human"]["clear"],"starts",
              {k:v["board"]["clear"] for k,v in r["attempts"].items() if "board" in v})
