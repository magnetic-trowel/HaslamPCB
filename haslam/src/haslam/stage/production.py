# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Evolve actual finished host layouts and certify the bytes the host will score.

The host owns finishing, DRC and its application gates. It supplies a delivery
callback which must re-run those gates in an isolated candidate directory.
An original passing run is never edited or removed by this service.
"""
from copy import deepcopy
import json
from pathlib import Path
import shutil

from . import dispatch, population, promotion, shared


def read(file):
    return json.loads(file.read_text(encoding="utf8"))


def copy_board(src, dest):
    shutil.copyfile(src, dest)
    for suffix in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        sidecar = src.with_suffix(suffix)
        if sidecar.exists():
            shutil.copyfile(sidecar, dest.with_suffix(suffix))


def verified(source, run):
    """Reopen specialist geometry independently of the router exit status."""
    from . import evidence
    board = run / source.name
    report = read(run / "eval/modules.json")
    from haslam.drc_items import TRACK_CHECK
    if any(c.get("used") and c.get("study",{}).get("track_check")!=TRACK_CHECK
           for c in report.get("cells",())):
        raise ValueError("refinement requires complete track checks")
    if "components_sha256" in report:
        stamp,_=evidence.controller_document(source,report)
        if any(c.get("used") and c.get("study",{}).get("components_sha256")!=stamp for c in report["cells"]):
            raise ValueError("refinement used different controller evidence")
    if (not report.get("complete") or report.get("schema") != dispatch.SCHEMA or
            dispatch.digest(board) != report.get("output_sha256")):
        raise ValueError("missing or stale delivered module receipt")
    selected = {c["cell"]: c["selected"] for c in report["cells"] if c.get("used")}
    if not selected:
        raise ValueError("missing specialist")
    stage = dispatch.restart_stage(run / "work/restarts")
    if not stage or stage.get("hold_error") and not stage.get("summary"):
        raise ValueError("missing specialist placement provenance")
    report = dispatch.audit(report, source, board, stage)
    if not report["complete"] or any(not c.get("used") or c.get("selected") != selected[c["cell"]]
                                     or not c.get("study", {}).get("complete")
                                     for c in report["cells"] if c["cell"] in selected):
        raise ValueError("specialist did not survive delivery")
    actual, expected = shared.signature(board), shared.signature(source)
    expected[".kicad_pcb"] = report["output_sha256"]
    # KiCad can generate its own project when none was supplied. Retain it
    # for this candidate and require all challengers to use those same rules.
    if ".kicad_pro" not in expected:
        actual.pop(".kicad_pro", None)
    if actual != expected:
        raise ValueError("changed project rules or intent")
    return report, selected


def return_priority(report, width):
    """Use the host's hottest observed branch only to order proposals."""
    grounds={c["nets"]["gnd"] for c in report["cells"] if c.get("used") and c.get("nets",{}).get("gnd")}
    if width.get("plan_error") or width.get("unresolved_inputs") or not grounds:
        return False
    rise={n:r["hot_rise_c"] for n,r in width.get("nets",{}).items()
          if isinstance(r.get("hot_rise_c"),(int,float)) and r["hot_rise_c"]>0}
    return bool(rise) and any(rise.get(n)==max(rise.values()) for n in grounds)


def import_run(root, tag, source, run, seed):
    report, selected = verified(source, run)
    folder = root / tag
    offers = folder / "offers"
    offers.mkdir(parents=True)
    for name in selected.values():
        if Path(name).name != name:
            raise ValueError("invalid offer name")
        shutil.copyfile(Path(report["offers"]) / name, offers / name)
    board = folder / "out.kicad_pcb"
    copy_board(run / source.name, board)
    record = dict(tag=tag, seed=seed, plane=False, selected=selected, focus=None,
                  input=dispatch.digest(source), output=dispatch.digest(board), retained=True,
                  mechanical=report["mechanics"])
    width=run/"eval/width.json"
    if width.is_file():
        record["return_hotspot"]=return_priority(report,read(width))
    population.save(folder / "member.json", record)
    result = population.evaluate_member(root, tag)
    if not shared.clean(result):
        raise ValueError("ineligible delivered specialist")
    return result


def delivery_inputs(root, source, raw, entry, target):
    """Bind the selected menu to a new run, never mutate the parent's report."""
    member = root / entry["tag"]
    board = member / "out.kicad_pcb"
    if dispatch.digest(board) != entry["output"]:
        raise ValueError("changed offspring")
    report = deepcopy(raw)
    report.update(offers=str(member / "offers"), complete=False)
    chosen = {}
    for c in report["cells"]:
        if not c.get("offers"):
            continue
        name = entry["selected"][c["cell"]]
        if Path(name).name != name:
            raise ValueError("invalid offer name")
        path = member / "offers" / name
        module = read(path)
        if module["source"]["cell"] != c["cell"]:
            raise ValueError("changed cell identity")
        c["offers"] = [dict(file=name, sha256=dispatch.digest(path),
                            engine=module["source"]["engine"], metrics={})]
        chosen[c["cell"]] = dict(module=str(path))
    stage = dict(summary=dict(chosen=chosen))
    report = dispatch.audit(report, source, board, stage)
    if not report["complete"]:
        raise ValueError("missing routed offer")
    (target / "eval").mkdir(parents=True)
    (target / "work/restarts").mkdir(parents=True)
    copy_board(board, target / source.name)
    population.save(target / "eval/modules.json", report)
    population.save(target / "work/restarts/report.json", dict(stage=stage, origin=entry["tag"]))


def same_project(source,parent,child):
    """Compare actual project rules even when KiCad generated the project."""
    a,b=shared.signature(parent),shared.signature(child)
    for sig in (a,b):
        sig.pop(".kicad_pcb",None)
    if a==b:
        return True
    if source.with_suffix(".kicad_pro").is_file():
        return False
    # KiCad adds the root schematic record when it opens a generated project.
    if ".kicad_pro" not in a or ".kicad_pro" not in b:
        return False
    def generated(p):
        doc=read(p.with_suffix(".kicad_pro"))
        doc.get("schematic",{}).pop("top_level_sheets",None)
        return doc
    a.pop(".kicad_pro")
    b.pop(".kicad_pro")
    return a==b and generated(parent)==generated(child)


def recover_return(source,parent,root,finish,*,seed):
    """Challenge a width-blocked return before layout selection. Never admit the parent."""
    source,parent,root=(Path(p).resolve() for p in (source,parent,root))
    raw=read(parent/"eval/modules.json")
    width=read(parent/"eval/width.json")
    used=[c for c in raw["cells"] if c.get("used")]
    grounds={c["nets"]["gnd"] for c in used}
    if not width["fail"] or not set(width["fail"])<=grounds:
        raise ValueError("not a return-only width failure")
    root.mkdir(parents=True,exist_ok=False)
    copy_board(source,root/"in.kicad_pcb")
    for suffix,name in ((".components.json","components.json"),(".power.json","power-model.json")):
        if source.with_suffix(suffix).exists():
            shutil.copyfile(source.with_suffix(suffix),root/name)
    if source.with_suffix(".synth-power.json").exists():
        if (root/"power-model.json").exists():
            raise ValueError("ambiguous converter decks")
        shutil.copyfile(source.with_suffix(".synth-power.json"),root/"power-model.json")
    for c in raw["cells"]:
        if not c.get("used"):
            c["offers"]=[]
    population.save(root/"dispatch.json",raw)
    original=import_run(root,"incumbent",source,parent,seed)
    result=dict(parent=original["output"],attempts=[],accepted=None)
    seen={original["output"]}
    for i,parallel in enumerate((True,False)):
        entry=shared.local(root,f"local-{i}",original,seed+i,0,return_first=True,
                           parallel=parallel,exclude=seen,return_only=width["fail"])
        if entry is None:
            result["attempts"].append(dict(parallel=parallel,error="no legal return proposal"))
            continue
        seen.add(entry["output"])
        target=root/f"finished-{i}"/parent.name
        delivery_inputs(root,source,raw,entry,target)
        failure=finish(source,target,seed)
        if not failure and not same_project(source,parent/source.name,target/source.name):
            failure="different final project rules or intent"
        result["attempts"].append(dict(parallel=parallel,error=failure,folder=str(target)))
        if failure:
            continue
        report,selected=verified(source,target)
        if set(selected)!=set(original["selected"]):
            raise ValueError("specialist coverage changed")
        result.update(accepted=str(target),output=report["output_sha256"])
        break
    population.save(root/"recovery.json",result)
    return result


def challenge(source, parent, root, finish, *, seed, count=1, seconds=0, synthesized=False):
    """Return rechecked host candidates. Zero router seconds permits local work only."""
    source, parent, root = (Path(p).resolve() for p in (source, parent, root))
    if count < 1 or seconds < 0:
        raise ValueError("invalid evolution rounds or routing budget")
    root.mkdir(exist_ok=False, parents=True)
    raw = read(parent / "eval/modules.json")
    for cell in raw["cells"]:
        if not cell.get("used"):
            # Automatic optional cells may have been routed as ordinary host components.
            if cell.get("required"):
                raise ValueError("missing required specialist")
            cell["offers"] = []
        for key in ("study", "selected", "geometry", "used"):
            cell.pop(key, None)
    raw["complete"] = False
    # Do not reintroduce an optional cell completed by the ordinary host
    # during a later round of guided specialist proposal generation.
    population.save(root / "dispatch.json", dict(raw, cells=[c for c in raw["cells"] if c.get("offers")]))
    copy_board(source, root / "in.kicad_pcb")
    if not (root / "in.kicad_pro").exists() and (parent / source.with_suffix(".kicad_pro").name).exists():
        shutil.copyfile(parent / source.with_suffix(".kicad_pro").name, root / "in.kicad_pro")
    model = ".power.json"
    if source.with_suffix(model).is_file() and source.with_suffix(".synth-power.json").is_file():
        raise ValueError("ambiguous converter models (.power.json and .synth-power.json)")
    if synthesized and not source.with_suffix(model).is_file():
        model = ".synth-power.json"
        if not source.with_suffix(model).is_file():
            raise ValueError("missing bound converter model")
    for suffix, name in ((".components.json", "components.json"), (model, "power-model.json")):
        if source.with_suffix(suffix).is_file():
            shutil.copyfile(source.with_suffix(suffix), root / name)
    original = import_run(root, "incumbent", source, parent, seed)
    trials = max(len(c.get("offers", ())) for c in raw["cells"])
    rows = population.evolve(root, count, seed, seconds=seconds, trials=trials,
                             initial=[original], local_only=seconds == 0)
    live = [original]
    runs = {"incumbent": str(parent)}
    rejected = {}
    for entry in rows[1:]:
        tag = entry["tag"]
        if not shared.clean(entry):
            rejected[tag] = "incomplete route or screen"
            continue
        if any(r["output"] == entry["output"] for r in live):
            rejected[tag] = "duplicate"
            continue
        target = root / "delivered" / (parent.name + "-" + tag)
        delivery_inputs(root, source, raw, entry, target)
        error = finish(source, target, entry["seed"])
        if error:
            rejected[tag] = error
            continue
        if not same_project(source,parent / source.name,target / source.name):
            rejected[tag] = "different final project rules or intent"
            continue
        delivered = "final-" + tag
        row = import_run(root, delivered, source, target, entry["seed"])
        # Preserve search provenance alongside independently recomputed final
        # axes. A field hint here describes proposal generation, not the
        # post-finish mesh or its coverage.
        for key in ("parent", "local", "host_routing", "spatial_poses", "spatial_available",
                    "spatial_offers", "selection", "focus", "field_search","operator","requested_focus",
                    "edge_search","field_tournament"):
            if key in entry:
                row[key] = entry[key]
        if set(row["selected"]) != set(original["selected"]):
            raise ValueError("changed module coverage")
        live.append(row)
        runs[delivered] = str(target)
    result = promotion.certify(root, live)
    if not result.get("clean") or not result.get("representative") or not result.get("assurance"):
        raise ValueError("no certified alternative")
    from .selection import delivery_preference
    result["preference"]=delivery_preference(result)
    population.save(root / "population.json", dict(result, members=live))
    population.save(root / "assurance.json", result["assurance"])
    summary = dict(runs=runs, representative=result["representative"], front=result["front"],
                   preference=result["preference"],
                   interface_failures=result.get("interface_failures",{}),
                   selection=result.get("selection"),
                   model=model if (root/"power-model.json").is_file() else None,
                   rejected=rejected, count=count, seconds=seconds, attempted=[r["tag"] for r in rows[1:]],
                   missed=read(root/"progress.json").get("missed",[]) if (root/"progress.json").exists() else [],
                   certified={r["tag"]: r["output"] for r in live},
                   assurance=result.get("assurance"))
    population.save(root / "delivery.json", summary)
    return summary
