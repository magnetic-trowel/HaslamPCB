# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired relayout benchmark. Run under the KiCad-enabled Haslam environment."""
import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import subprocess
import sys

import shapely as sh
from shapely import affinity
from haslam.board.kicad_file import load
from haslam.stage import dispatch, mechanics
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.excite import evaluate
from haslam.physics.coverage import verified


def geometry(source, board, anchors):
    # Independent primitive transforms, exhaustive pairs, including reverse
    # courtyards. Do not reuse the stage's cached obstacle maps.
    def pins(b):
        return Counter((f.ref,f.lib_id,f.value,p.number,p.net) for f in b.footprints for p in f.pads)
    def poses(b):
        return {key:(round(f.x,5),round(f.y,5),round(f.rot%360,5),f.side)
                for key,f in mechanics.anchor_parts(b,anchors).items()}
    regions = []
    for f in board.footprints:
        if not f.pads or "fiducial" in f.lib_id.lower():
            continue
        for side,polys in ((f.side,f.courtyard or f.body),("B" if f.side=="F" else "F",f.courtyard_back)):
            if not polys:
                continue
            g = sh.union_all(polys)
            if f.side=="B":
                g = affinity.scale(g,1,-1,origin=(0,0))
            g = affinity.translate(affinity.rotate(g,-f.rot,origin=(0,0)),f.x,f.y)
            regions.append((side,f.ref,g))
    overlaps = []
    for (side,u,g),(other,v,h) in combinations(regions,2):
        if side==other and u!=v and g.intersection(h).area>1e-5:
            overlaps.append(sorted([u,v]))
    contract = mechanics.inspect(board,mechanics.anchor_parts(source,anchors))
    same = (pins(board)==pins(source) and board.stackup==source.stackup and
            sh.union_all(board.outline).symmetric_difference(sh.union_all(source.outline)).area<1e-5
            and poses(board)==poses(source) and len(source.keepouts)==len(board.keepouts))
    return dict(same=same,overlaps=overlaps,mechanical=contract,
                feasible_2d=same and not overlaps and contract["clear"])


def verify(source, path, anchors, output, pitch=.32, *, evidence_root=None):
    b = load(path)
    row = geometry(source,b,anchors)
    check = drc.run(str(path),str(output.with_suffix(".drc.json")),cache=False)
    row.update(opens=len(check["unconnected_items"]),
               errors=Counter(v["type"] for v in check["violations"] if v["severity"]=="error"),
               vias=len(b.vias),mm=sum(math.dist(t.start,t.end) for t in b.tracks))
    # No reuse of screening scores, optimistic path lengths or stored fills.
    from haslam.stage import evidence
    facts=evidence.inputs(evidence_root,path) if evidence_root else None
    ev = evaluate.evaluate(str(path),controller_evidence=facts,pitch=pitch,cell_pitch=pitch/2,nsub=2,n_corners=2,
                           fills=fills_of(path),log=lambda *_:None)
    if facts is not None:
        evidence.receipt(ev,facts)
    row.update(verified=bool(verified(ev) and ev["total"]["complete"] and
                             ev["cells"] and not ev["open_cells"] and not ev["dc_open_rails"]),
               pitch=pitch,ledger=ev["ledger"],loops=ev["cells"],observations=ev["observations"])
    row["clean"] = bool(row["feasible_2d"] and row["verified"] and not row["errors"] and not row["opens"])
    output.write_text(json.dumps(row,default=lambda a:a.tolist() if hasattr(a,"tolist") else str(a)))
    return row


def comparison(row,reference):
    """Pair only identical excitation probes. Never promote an open board."""
    def facts(result):
        return sorted((x["subject"],x["name"],str(x["typ"]),str(x.get("lo")),str(x.get("hi")))
                      for x in result["ledger"] if x["name"] in ("I_A","V_V","f_sw_Hz"))
    def vector(result):
        vec = {c["cell"]+"."+k:c[k] for c in result["loops"]
               for k in ("L_loop_nH","R_loop_mohm") if c.get(k) is not None}
        for key in ("loss.copper","loss.copper_ac","pickup.peak","overshoot.peak","temp.junction"):
            values = [o["values"][0] for o in result["observations"]
                      if o["id"]==key and o["values"][0] is not None]
            if values:
                vec[key] = max(values)
        return dict(vec,trace_mm=result["mm"],vias=result["vias"])
    matched = row["same"] and facts(row)==facts(reference)
    a,b = vector(row),vector(reference)
    delta = {k:100*(v/b[k]-1) for k,v in a.items() if b.get(k)} if matched else {}
    return dict(matched=matched,clean=row["clean"],human_clean=reference["clean"],
                candidate=a,human=b,delta_percent=delta)


def campaign(source, folder, seeds, seconds, trials, plane=False):
    folder.mkdir(parents=True,exist_ok=False)
    blank = folder/"in.kicad_pcb"
    anchors = mechanics.prepare(source,blank)
    if plane:
        mechanics.reference_plane(blank)
    b = load(source)
    references = {p:verify(b,source,anchors,folder/f"human-{p}.json",p) for p in (.42,.32)}
    for seed in seeds:
        d = folder/str(seed)
        d.mkdir()
        receipt = dispatch.prepare(blank,d,dict(schema=dispatch.SCHEMA,trials=trials))
        if not any(c.get("offers") for c in receipt["cells"]):
            (d/"unsupported.json").write_text(json.dumps(receipt))
            continue
        out,report = d/"out.kicad_pcb",d/"report.json"
        with (d/"log").open("w") as log:
            run = subprocess.run([sys.executable,"-m","haslam.joint.cli","run",str(blank),str(out),
                "--seed",str(seed),"--time",str(seconds),"--max-iters","0","--no-modules",
                "--report",str(report),"--set","stages.stage_modules="+receipt["offers"]],
                stdout=log,stderr=subprocess.STDOUT)
        if not report.exists() or not out.exists():
            (d/"failed.json").write_text(json.dumps(dict(exit_code=run.returncode)))
            continue
        stage = json.loads(report.read_text()).get("stage") or {}
        result = dispatch.audit(receipt,blank,out,stage)
        from verify19n5 import inspect_geometry
        for cell in result["cells"]:
            if cell.get("used"):
                m = Path(receipt["offers"])/cell["selected"]
                cell["witness"] = inspect_geometry(json.loads(m.read_text()),out)
        (d/"audit.json").write_text(json.dumps(result))
        summary = {}
        for pitch,ref in references.items():
            row = verify(b,out,anchors,d/f"candidate-{pitch}.json",pitch)
            stats = comparison(row,ref)
            stats["specialist"] = any(c.get("witness") for c in result["cells"])
            summary[str(pitch)] = stats
        (d/"comparison.json").write_text(json.dumps(summary,indent=2,default=float))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("boards",type=Path,nargs="+")
    parser.add_argument("--seeds",type=int,nargs="+",default=[73,101])
    parser.add_argument("--seconds",type=int,default=260)
    parser.add_argument("--trials",type=int,default=12)
    parser.add_argument("--plane",action="store_true",help="provide a fresh bottom reference plane")
    args = parser.parse_args()
    for path in args.boards:
        campaign(path,args.output/path.stem,args.seeds,args.seconds,args.trials,args.plane)
