# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare one model and reviewer continuation from the same admitted board.

Uses local, trusted R9-format receipts and geometry. No network, editor, model
call, human geometry or solver labels. Keep the original input as a control.
"""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import process_time

from experiment9 import PCB, files, read, save, translate
from fidelity import gate9
from haslam.review import assist, checks, stage
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from haslam.review.summary import digest


def canonical(raw):
    return {k:v for k,v in raw.items() if k in {"tracks","width","geometry"}}


def classify(item,projection,raw,admitted):
    if admitted:
        return "replacement_on_saved" if item["edit"].get("remove") else "augmentation_of_saved"
    if item["kind"]=="projected":
        return "unchanged_request" if digest(item["edit"])==digest(raw) else "projected"
    if (projection and item.get("designer_edit") and item.get("parent_edit_sha256")==digest(projection)
            and assist.preserves_projection(projection,item["edit"])):
        return "augmentation_of_projection"
    if item.get("designer_edit") or item.get("corridors_from_edit"):
        return "partial_derivation"
    return "automatic_control"


def _mapping(snapshot):
    mapping = {}
    for i,t in enumerate(snapshot.board.tracks,1):
        if not t.uuid:
            raise ValueError("missing track identity")
        mapping[f"T{i}"] = t.uuid[:8]
    if (len(set(mapping.values()))!=len(mapping) or
            set(mapping.values()).intersection(v.uuid[:8] for v in snapshot.board.vias if v.uuid)):
        raise ValueError("ambiguous track prefix")
    return mapping


def _frame(snapshot,frame,original):
    """Use the new widths and contacts, keeping aliases on surviving objects."""
    reverse = {v:k for k,v in original.items()}
    latest = _mapping(snapshot)
    if not reverse.keys()<=set(latest.values()):
        raise ValueError("lost track identity on an additive revision")
    aliases = dict(original)
    tracks = []
    for t in snapshot.board.tracks:
        symbol = reverse.get(t.uuid[:8])
        if symbol is None:
            symbol = f"T{len(aliases)+1}"
            aliases[symbol] = t.uuid[:8]
        tracks.append([symbol,t.net,t.layer,t.width,t.start,t.end,t.mid,t.locked])
    b = snapshot.board
    revised = dict(frame,tracks=tracks,vias=[[v.net,[v.x,v.y],v.size,v.drill] for v in b.vias],
                   zones=[[z.net,z.layers,list(z.outline.bounds)] for z in b.zones])
    return revised,aliases


def _parent(start,first,original,loads,spec,aliases):
    """Separate clean realized edits from rejected geometry and stale evidence."""
    before = start/PCB
    board = first/PCB
    raw = read(first/"request.json")
    shown = read(first/"shown.json")
    if translate(shown,aliases)!=raw:
        raise ValueError("track aliases or submitted edit changed")
    outcome = read(first/"outcome.json")
    native = outcome.get("native",{})
    evidence = outcome.get("fidelity",{})
    current = board.is_file() and outcome.get("files")==files(board)
    exact = bool(current and gate9.current(evidence,before,board,raw,editable=list(loads),
                  preserve=spec.get("preserve_nets",()),source_sha256=original.saved.board_sha256,
                  saved_sha256=outcome["files"][".kicad_pcb"]))
    clean = (exact and outcome.get("selected")=="candidate" and native.get("clear") is True
             and native.get("errors")==[] and type(native.get("opens")) is int and native["opens"]==0
             and bool(native.get("versions")) and native["versions"][-1]==outcome["files"])
    if clean:
        parent = Snapshot(board)
        if parent.saved.board_sha256!=outcome["files"][".kicad_pcb"]:
            raise ValueError("candidate changed after admission")
    else:
        parent = original
    rejected = (exact and native.get("clear") is False and
                (native.get("errors") or type(native.get("opens")) is int and native["opens"]>0))
    status = "admitted" if clean else "native_rejected" if rejected else "missing_or_stale_evidence"
    record = dict(status=status,exact=exact,clean=clean,native_errors=native.get("errors"),
                  opens=native.get("opens"),warnings=native.get("warnings"),
                  input_sha256=original.saved.board_sha256,submitted_sha256=digest(raw),
                  source_sha256=parent.saved.board_sha256,
                  receipt_sha256=evidence.get("receipt_sha256") if exact else None)
    return parent,canonical(raw),record


def _review(parent,loads,spec,pitch,proposal):
    p = assist.intent(parent,loads,spec)
    report = inspect(parent,loads,pitch=pitch,sections=True,
                     fixed=p["preserve_nets"],compact=p["compact_nets"])
    report.update(checks_sha256=digest(spec),lands=assist.lands(parent))
    report["checks"] = checks.analyze(parent,spec,pitch,False,results=report["results"])
    def options(edit):
        return assist.build(parent,report,loads,p,pitch=pitch,edit=edit,loops=spec.get("loops",{}))
    rejected = None
    try:
        report["assist"] = options(proposal)
    except (ValueError,ArithmeticError) as exc:
        if proposal is None:
            raise
        rejected = str(exc)
        report["assist"] = options(None)
    return report,rejected


def _signature(parent,request,*,assisted):
    """Physical widths and additions, including electrode order and pour settings."""
    widths = dict(request.get("width",{}))
    wires = request.get("tracks",{})
    changes = {}
    for t in parent.board.tracks:
        if not t.uuid:
            raise ValueError("missing track identity")
        w = wires.get(t.uuid,wires.get(t.uuid[:8],widths.get(t.net,t.width)))
        if gate9.proof.nm(w)!=gate9.proof.nm(t.width):
            changes[t.uuid] = gate9.proof.nm(w)
    project = Path(parent.board.path).with_suffix(".kicad_pro")
    settings = read(project).get("board",{}).get("design_settings",{}) if project.is_file() else {}
    defaults = settings.get("defaults",{}).get("zones",{})
    additions = gate9.proof.requested(request,0,parent.board,assisted=assisted,zone_defaults=defaults)
    return changes,Counter(additions),request.get("remove",{})


def _screen(parent,report,raw,record):
    """A successful staged copy remains conditional on refill and native DRC."""
    variants = report["assist"]["variants"]
    projected = next((v["edit"] for v in variants if v["kind"]=="projected"),None)
    menu = assist.options(report)
    rows = []
    rejected = (_signature(parent,raw,assisted=False) if record["status"]=="native_rejected" else None)
    for item,info in zip(variants,menu["trials"],strict=True):
        row = {k:info[k] for k in ("id","slot","kind","parent_id","source","origin") if k in info}
        row.update(lineage=classify(item,projected,raw,record["clean"]),edit_sha256=digest(item["edit"]))
        if rejected is not None and _signature(parent,item["edit"],assisted=True)==rejected:
            row.update(staged=False,reason="Repeats a known native failure.")
            rows.append(row)
            continue
        try:
            with TemporaryDirectory() as work:
                staged = stage.stage(parent,report,item["id"],Path(work)/"trial")
                row.update(staged=True,refilled=staged["refilled"])
        except (ValueError,ArithmeticError) as exc:
            row.update(staged=False,reason=str(exc))
        rows.append(row)
    return rows


def prepare(start,first,destination,*,pitch=.5,checks_name="r9.json"):
    """Both possible next authors see exactly one geometry, load case and role set."""
    start,first,destination = map(Path,(start,first,destination))
    timing = process_time()
    original = Snapshot(start/PCB)
    loads = read(start/"loads.json")
    spec = read(start/checks_name)
    frame = read(start/"geometry.json")
    aliases = _mapping(original)
    if (frame["loads_A"]!=loads or sorted(frame["preserve_nets"])!=sorted(spec.get("preserve_nets",()))
            or sorted(frame["high_dv_dt"])!=sorted(spec.get("compact_nets",()))
            or digest(_frame(original,frame,aliases)[0]["tracks"])!=digest(frame["tracks"])):
        raise ValueError("supplied model context differs from the review problem")
    gate9.proof.aliases(start/PCB,frame,aliases)
    parent,raw,record = _parent(start,first,original,loads,spec,aliases)
    parent_files = files(Path(parent.board.path))
    frame,aliases = _frame(parent,frame,aliases)
    gate9.proof.aliases(Path(parent.board.path),frame,aliases)
    proposal = raw if record["status"]=="native_rejected" else None
    report,failure = _review(parent,loads,spec,pitch,proposal)
    if report["board_sha256"]!=record["source_sha256"]:
        raise ValueError("review used a different parent")
    reviewed = process_time()
    rows = _screen(parent,report,raw,record)
    if (parent_files[".kicad_pcb"]!=record["source_sha256"] or
            files(Path(parent.board.path))!=parent_files):
        raise ValueError("source changed during handoff")
    admitted = [r for r in rows if r["staged"]]
    projected = [r for r in admitted if r["lineage"] in ("projected","augmentation_of_projection")]
    if proposal and not projected and not failure:
        failure = "No changed designer projection passed offline staging."
    output = dict(schema="haslam.campaign.continuation/1",parent=record,alternatives=rows,
                  retain="saved_first" if record["clean"] else "original_input",
                  projection_unavailable=failure,
                  branch_input=dict(model=record["source_sha256"],reviewer=report["board_sha256"]),
                  files=parent_files,geometry_sha256=digest(frame),trackids_sha256=digest(aliases),
                  reviewer_cpu_s=reviewed-timing,stage_cpu_s=process_time()-reviewed,
                  scope="Independent input controls remain separate. Refill, verify and compare every staged copy.")
    destination.mkdir(exist_ok=False,parents=True)
    # Only geometry.json is a potential model-facing artifact. All other
    # files are local and can contain UUIDs, source hashes and check results.
    save(destination/"geometry.json",frame)
    save(destination/"trackids.json",aliases)
    save(destination/"review.json",report)
    save(destination/"lineage.json",output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start",type=Path)
    parser.add_argument("first",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--pitch",type=float,default=.5)
    parser.add_argument("--checks",default="r9.json")
    args = parser.parse_args()
    result = prepare(args.start,args.first,args.output,pitch=args.pitch,checks_name=args.checks)
    print(result["parent"]["status"],Counter(r["lineage"] for r in result["alternatives"] if r["staged"]))


if __name__=="__main__":
    main()
