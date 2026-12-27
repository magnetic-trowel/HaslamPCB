# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Persistent routed population search on a fixed host interface contract."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

from . import dispatch,mechanics,host_models


def save(path,value,*,compact=False):
    """Publish a complete receipt even when another process is scoring it."""
    import tempfile
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode="w") as file:
        file.write(json.dumps(value,indent=None if compact else 2,allow_nan=False,default=lambda v:v.item()))
    Path(file.name).replace(path)


def shortlist(cell,focus=None):
    """Prefer host-feasible variants by worst rank, then total rank."""
    from .integrate import WINDING_AXES
    offers=cell.get("offers",[])
    legal=[e for e in offers if e["metrics"].get("interface_turns")] or offers
    if not legal:
        raise ValueError("empty switching menu")
    if focus in ("port_ohm","flux_mm2","spatial_probe_mm"):
        legal=[e for e in legal if e["metrics"].get(focus) is not None] or legal
    axes=[k for k in ("flux_mm2","port_ohm","loop_mm","exposure","sheet_W","switch_mm2","path_probe_mm","vias","spatial_probe_mm",*WINDING_AXES)
          if all(e["metrics"].get(k) is not None for e in legal)]
    ports = [k for k in ("trapped_ports", "unlaunched_ports")
             if all(e["metrics"].get(k) is not None for e in legal)]
    # Only strictly smaller values count. Tied variants occupy slots
    # together, so the next distinct value skips the full tie group.
    positions={}
    for k in axes:
        ranks={}
        for index,value in enumerate(sorted(e["metrics"][k] for e in legal)):
            ranks.setdefault(value,index)
        positions[k]=ranks
    def rank(e,k):
        return positions[k][e["metrics"][k]]
    def key(e):
        ranks=[rank(e,k) for k in axes]
        access = () if focus in axes else tuple(e["metrics"][k] for k in ports)
        return (*access,rank(e,focus) if focus in axes else max(ranks,default=0),sum(ranks),e["file"])
    return sorted(legal,key=key)


def continuity(root,parent,menu):
    """Offer the last physically retained geometry alongside fresh mutations.

    This is a proposal, never a pre-approved placement. Legalization still
    checks all other cells, pinned footprints and fixed metal.
    """
    if (not parent or not parent.get("retained") or
            parent.get("opens") or not parent.get("mechanical",{}).get("clear")):
        return {}
    d=Path(root)/parent["tag"]
    src=d/"out.kicad_pcb"
    if dispatch.digest(src)!=parent["output"]:
        raise ValueError("stale continuity parent")
    board=dispatch.load(src)
    parts={p.ref:p for p in board.footprints}
    extra={}
    for cell,name in sorted(parent["selected"].items()):
        if parent.get("mutate",cell)!=cell:
            continue
        f=d/"offers"/name
        if f.name!=name or not f.is_file():
            raise ValueError("missing parent module")
        module=json.loads(f.read_text())
        if not dispatch.measure(board,module)["retained"]:
            continue
        anchor=parts[module["anchor"]["ref"]]
        module["host_poses"]=[[anchor.x,anchor.y,anchor.rot]]
        module.pop("current_path_poses", None)  # An inherited hold stays at its realized pose.
        file=menu/("retained-"+dispatch.digest(f)[:16]+".module.json")
        save(file,module)
        extra[cell]=dict(file=file.name,sha256=dispatch.digest(file),engine="M19m",
                         metrics=dict(inherited=True))
    return extra


def routing_evidence(report):
    """Separate the initial host router from connectivity after finishing."""
    iterations=report.get("iterations") or []
    first=iterations[0] if iterations else {}
    stages=first.get("stages") or {}
    router=stages.get("route") or {}
    fallback=(report.get("stage") or {}).get("default_flow") or {}
    held=fallback.get("held_initial")
    if held:
        first=held
        router=held.get("route") or {}
    return dict(status=router.get("status") or "unknown",router_s=router.get("router_s"),
                place_s=first.get("place_s"),stops=router.get("stops"),delivered=fallback.get("delivered"))


def retry_shares(root,history,seconds):
    """On a longer resume, give a starved host router the additional budget.

    Do this only when the previous global attempts never wrote a session
    and the final pass still had opens. Do not retune successful archives.
    """
    if not history or any(not r.get("opens") for r in history):
        return None
    attempts=[r for r in history if not r.get("local")]
    if not attempts or any(not r.get("seconds") or seconds<=r["seconds"] for r in attempts):
        return None
    for r in attempts:
        evidence=r.get("host_routing")
        if not evidence:
            path=Path(root)/r["tag"]/"report.json"
            if not path.is_file():
                return None
            evidence=routing_evidence(json.loads(path.read_text()))
        if evidence["status"]!="no_session":
            return None
    # The joint loop already grants placement at least 20 seconds and
    # reserves 10% of the remaining module budget for work after routing.
    return min(1.,20./seconds),.9


def route(root,tag,*,plane,seed,focus=None,seconds=260,parent=None,history=(),menu_report=None,repair_iters=0,warm=None,shared_trials=None,incremental=False,shares=None,local_only=False):
    """One generation member. Keep the parent and route in a fresh directory."""
    root=Path(root).resolve()
    if shared_trials is not None:
        from . import shared
        if incremental:
            growth=not any(r.get("local") and r.get("local",{}).get("growth") for r in history)
            # A clean incumbent can remain preferred after the first growth
            # trial. Give its vias a turn even if the growth child lost.
            pending=local_only and not any(
                r.get("parent")==parent["tag"] and
                (r.get("local") or {}).get("proposal",{}).get("mode")=="via_descent"
                for r in history)
            via_first=not growth and (focus=="vias" or pending or
                                      (not local_only and parent.get("local",{}).get("growth")))
            seen={r["output"] for r in history if r.get("output")}
            from .local_search import local as move_via
            def via():
                return move_via(root,tag,parent,seed,seconds,field=parent.get("rail_field"),exclude=seen)
            if local_only and focus in LOCAL_FOCUSES:
                via_first=focus=="vias"
            if local_only and focus=="placement":
                child=move_via(root,tag,parent,seed,seconds,field=parent.get("rail_field"),
                               exclude=seen,translate_group=True)
            else:
                child=via() if via_first else None
            if not child:
                attempts=sum(1 for r in history if r.get("parent")==parent["tag"] and
                             (r.get("local") or {}).get("return_trial"))
                burden=parent.get("return_dominant") or parent.get("return_hotspot")
                child=shared.local(root,tag,parent,seed,seconds,field=parent.get("rail_field"),growth=growth,
                                   return_first=(focus=="return_access" if local_only and focus in LOCAL_FOCUSES
                                                 else attempts<2 and (burden or not growth)),
                                   parallel=bool(burden) != bool(attempts%2),
                                   exclude=seen)
            if not child and not via_first and shared.clean(parent):
                child=via()
            if child:
                if child.get("local"):
                    child.update(requested_focus=focus,operator=local_operator(child))
                for key in ("selection","edge_search","field_tournament"):
                    if parent.get(key):
                        child[key]=parent[key]
                if child.get("local") or parent.get("selection"):
                    save(root/tag/"member.json",child)
                return child
        if local_only:
            return None
        menu_report=shared.menu(root,parent,shared_trials,tag)
        warm=parent
    if local_only:
        raise ValueError("a local search requires a routed parent")
    src=root/("plane.kicad_pcb" if plane else "in.kicad_pcb")
    report=menu_report or json.loads((root/"dispatch.json").read_text())
    if report["input_sha256"]!=dispatch.digest(root/"in.kicad_pcb"):
        raise ValueError("stale host population")
    d=root/tag
    menu=d/"offers"
    menu.mkdir(parents=True,exist_ok=True)
    if (d/"member.json").exists():
        raise ValueError("use evolve to resume a completed member")
    genes={}
    guided=[]
    for cell in report["cells"]:
        if not cell.get("offers"):
            continue
        ranked=shortlist(cell,focus)
        preferred=(parent or {}).get("selected",{}).get(cell["cell"])
        # Mutate a routed parent by exchanging the cell with the best
        # alternative on the chosen axis. Keep the other cells intact.
        target=(parent or {}).get("mutate")
        if preferred and target and target!=cell["cell"]:
            # File names encode seed numbers, not immutable geometry.
            same=root/parent["tag"]/"offers"/preferred
            shutil.copyfile(same,menu/same.name)
            genes[cell["cell"]]=same.name
            cell["offers"]=[dict(file=same.name,sha256=dispatch.digest(same),engine="M19m",metrics={})]
            continue
        if preferred and not focus:
            ranked.sort(key=lambda x:x["file"]!=preferred)
        elif focus:
            used=[r["selected"].get(cell["cell"]) for r in history]
            ranked.sort(key=lambda x:(used.count(x["file"]),x["file"]==preferred))
        # Tie the primary variant to a real host. Alternate poses are
        # rechecked by the joint solver, including the routing occupancy.
        if menu_report and (not target or target==cell["cell"]):
            ranked.sort(key=lambda x:not x["metrics"].get("guided"))
        best=ranked[0]
        if best["metrics"].get("guided"):
            guided.append(cell["cell"])
        path=Path(report["offers"])/best["file"]
        if dispatch.digest(path)!=best["sha256"]:
            raise ValueError("stale module")
        shutil.copyfile(path,menu/path.name)
        genes[cell["cell"]]=path.name
        if menu_report or (parent and not parent.get("axes")):
            # The host can reject a seemingly legal cell during full placement.
            # Offer independent placements in the same run before retrying.
            # Keep an unconstrained control and a capacity-priced specialist.
            alternatives=ranked[1:3]
            strategy=best["metrics"].get("negotiated",False)
            other_strategy=next((x for x in ranked[1:] if x["metrics"].get("negotiated",False)!=strategy),None)
            if other_strategy and other_strategy not in alternatives:
                alternatives[-1]=other_strategy
            for alt in alternatives:
                other=Path(report["offers"])/alt["file"]
                if dispatch.digest(other)!=alt["sha256"]:
                    raise ValueError("stale alternate module")
                shutil.copyfile(other,menu/other.name)
    extra=continuity(root,parent,menu) if menu_report else {}
    for cell in report["cells"]:
        if cell["cell"] in extra:
            cell["offers"].append(extra.pop(cell["cell"]))
    if extra:
        raise ValueError("missing parent cell")
    if not genes:
        raise ValueError("no specialist offers")
    for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
        if src.with_suffix(ext).exists():
            shutil.copyfile(src.with_suffix(ext),d/("out"+ext))
    original_input=dispatch.digest(src)
    neighborhood={}
    if warm and warm.get("retained") and not (warm.get("errors") or warm.get("opens")) and warm.get("axes"):
        from .channels import transplant
        prev=root/warm["tag"]/"out.kicad_pcb"
        if dispatch.digest(prev)!=warm["output"]:
            raise ValueError("changed neighborhood")
        excluded={n for c in report["cells"] for n in c["nets"].values()}
        warmed=d/"warm.kicad_pcb"
        from .channels import blockers,anchored
        from .copper import _track_spec
        released=[]
        if warm.get("escapes"):
            source,old=dispatch.load(src),dispatch.load(prev)
            nets=anchored(source,old,excluded)
            pitch=max((sum(_track_spec(source,n)[:2]) for n in nets),default=0.)
            released=blockers(old,nets,warm["escapes"],pitch)
        neighborhood=transplant(src,prev,warmed,excluded.union(released))
        if released:
            neighborhood["released"]=released
        if neighborhood.get("items"):
            for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
                if src.with_suffix(ext).exists():
                    shutil.copyfile(src.with_suffix(ext),warmed.with_suffix(ext))
            src=warmed
    record=dict(tag=tag,plane=plane,seed=seed,focus=focus,seconds=seconds,
                neighborhood=neighborhood,host_input=original_input,
                parent=(parent or {}).get("tag"),acquisition=(parent or {}).get("acquisition"),selected=genes,guided=guided,input=dispatch.digest(src))
    if parent and parent.get("selection"):
        record["selection"]=parent["selection"]
    record["spatial_available"]=any(e["metrics"].get("spatial_probe_mm") is not None
                                    for c in report["cells"] for e in c.get("offers",[]))
    allocation=[]
    if shares is None:
        shares=retry_shares(root,history,seconds)
    if shares is not None:
        place_share,route_share=shares
        if not 0<place_share<=1 or not 0<route_share<=1:
            raise ValueError("invalid joint loop budget shares")
        record["shares"]=dict(place_share=place_share,route_share=route_share)
        for key,value in record["shares"].items():
            allocation.extend(["--set",f"loop.{key}={value}"])
    (d/"proposal.json").write_text(json.dumps(record))
    out=d/"out.kicad_pcb"
    if parent and "field_tournament" in parent:
        record["field_tournament"]=parent["field_tournament"]
        if parent.get("edge_search"):
            record["edge_search"]=parent["edge_search"]
    with (d/"log").open("w") as log:
        rc=subprocess.run([sys.executable,"-m","haslam.joint.cli","run",str(src),str(out),
            "--seed",str(seed),"--time",str(seconds),"--max-iters",str(repair_iters),"--no-modules",
            "--report",str(d/"report.json"),"--set","stages.stage_modules="+str(menu),
            *allocation,
            *(["--set","stages.keep_input_locks=true"] if neighborhood.get("items") else []),
            *(["--set","stages.stage_pick_axes=W,displaced"+(",spatial" if focus=="spatial_probe_mm" else "")]
              if menu_report else [])],
            stdout=log,stderr=subprocess.STDOUT).returncode
    record["exit"]=rc
    if out.exists() and (d/"report.json").exists():
        joint=json.loads((d/"report.json").read_text())
        record["host_routing"]=routing_evidence(joint)
        stage=joint.get("stage") or {}
        report["input_sha256"]=record["input"]
        report["offers"]=str(menu)
        audit=dispatch.audit(report,src,out,stage)
        if neighborhood.get("items"):
            from haslam.route import critical_write as w
            held={r["uuid"] for r in w.routing(out)}
            neighborhood["kept"]=len(held.intersection(neighborhood["items"]))
        record["proposed"]=dict(genes)
        record["guided"]=[]
        for c in audit["cells"]:
            if c.get("used"):
                genes[c["cell"]]=c["selected"]
                actual=next(e for e in c["offers"] if e["file"]==c["selected"])
                if actual["metrics"].get("spatial_probe_mm") is not None:
                    record.setdefault("spatial_offers",{})[c["cell"]]=actual["metrics"]["spatial_probe_mm"]
                if c.get("spatial_pose_matched"):
                    record.setdefault("spatial_poses",[]).append(c["cell"])
                if actual["metrics"].get("guided"):
                    record["guided"].append(c["cell"])
        for offered in menu.glob("*.module.json"):
            if offered.name not in genes.values():
                (d/"alternates").mkdir(exist_ok=True)
                offered.replace(d/"alternates"/offered.name)
        record.update(output=audit["output_sha256"],mechanical=audit["mechanics"],
                      retained=all(c.get("used") for c in audit["cells"] if c.get("offers")) and audit["pads_match"])
    save(d/"member.json",record)
    return record


def needs_expansion(menu,target):
    """Spend an extra menu round before routing a known interface miss."""
    for cell in menu["cells"]:
        if cell["cell"]==target:
            turns=[e["metrics"].get("interface_turns") for e in cell.get("offers",())]
            return bool(turns) and all(v==0 for v in turns)
    return False


def inherited_errors(root,failed,parent):
    """Identical DRC witnesses cannot demonstrate a lost routing hold."""
    def errors(record):
        check=root/record["tag"]/"check.json"
        if not check.exists():
            return []
        return sorted((v["type"],sorted((i["description"],str(i["pos"])) for i in v["items"]))
                      for v in json.loads(check.read_text())["violations"] if v["severity"]=="error")
    if not failed.get("errors") or failed["errors"]!=parent.get("errors"):
        return False
    prev=errors(parent)
    return len(prev)==failed["errors"] and errors(failed)==prev


def retained_menu(root,parent,folder):
    """Re-legalize the whole proven set as one transaction, including untouched cells."""
    report=json.loads((root/"dispatch.json").read_text())
    folder.mkdir(exist_ok=True)
    entries=continuity(root,{k:v for k,v in parent.items() if k!="mutate"},folder)
    required={c["cell"] for c in report["cells"] if c.get("offers")}
    if not entries or set(entries)!=required:
        return None
    report["offers"]=str(folder)
    for cell in report["cells"]:
        if cell["cell"] in entries:
            cell["offers"]=[entries[cell["cell"]]]
    return report


def escape_links(root,row):
    """Report actual unresolved endpoint pairs in host coordinates."""
    path=root/row["tag"]/"check.json"
    if not row.get("opens") or not path.exists():
        return []
    links=[]
    for error in json.loads(path.read_text())["unconnected_items"]:
        pts=[(i["pos"]["x"],i["pos"]["y"]) for i in error["items"] if i.get("pos")]
        links.extend((*a,*b) for a,b in zip(pts,pts[1:]) if a!=b)
    return links


def recover(root,failed,parent,trials,seconds):
    """Try a distinct host-feasible specialist. Never relabel an ordinary fallback."""
    if failed.get("retained") and not failed.get("opens") and failed.get("axes"):
        if not failed.get("errors") or inherited_errors(root,failed,parent):
            return None
    tag=failed["tag"]+"-retry"
    menu=retained_menu(root,parent,root/failed["tag"]/"reserve")
    if (root/tag/"member.json").exists():
        result=evaluate_member(root,tag)
        if "recovery_of" not in result or (result.get("axes") and not result["errors"] and not result["opens"]):
            return result
    elif menu:
        save(root/failed["tag"]/"retry.json",dict(strategy="retained",menu=menu))
        route(root,tag,plane=parent["plane"],seed=failed["seed"],seconds=seconds,
              menu_report=menu,repair_iters=1,warm=dict(parent,escapes=escape_links(root,failed)),
              shares=retry_shares(root,[failed],seconds))
        child=json.loads((root/tag/"member.json").read_text())
        child.update(parent=parent["tag"],recovery_of=failed["tag"])
        save(root/tag/"member.json",child)
        result=evaluate_member(root,tag)
        if result.get("axes") and not result["errors"] and not result["opens"]:
            return result
    if menu:
        # Preserve the historical alternate-interface branch on failure or resume.
        tag+="-alternate"
        if (root/tag/"member.json").exists():
            return evaluate_member(root,tag)
    receipt=root/failed["tag"]/("alternate.json" if tag.endswith("-alternate") else "retry.json")
    parent=dict(parent,escapes=escape_links(root,failed))
    menu=guided_menu(root,parent,2*trials)
    for cell in menu["cells"]:
        if cell.get("offers") and parent.get("mutate",cell["cell"])==cell["cell"]:
            old=failed["selected"].get(cell["cell"])
            choices=[x for x in cell["offers"] if x["metrics"].get("interface_turns") and x["file"]!=old]
            if not choices:
                save(receipt,dict(reason="no alternate interface",cell=cell["cell"]))
                return None
            cell["offers"]=choices
    save(receipt,menu)
    route(root,tag,plane=False,seed=failed["seed"]+1,focus="path_probe_mm",seconds=seconds,
          menu_report=menu,parent=parent,history=[failed],repair_iters=2)
    return evaluate_member(root,tag)


def evaluate_member(root,tag):
    from haslam.route import drc
    from haslam.route.critical_recheck import fills_of
    from haslam.excite import evaluate
    from haslam.physics.coverage import verified
    d=Path(root)/tag
    record=json.loads((d/"member.json").read_text())
    record["converter_model"]="pending" if host_models.required(Path(root)) else "no qualified deck supplied"
    if not record.get("output"):
        return record
    p=d/"out.kicad_pcb"
    if dispatch.digest(p)!=record["output"]:
        raise ValueError("stale routed candidate")
    from .shared import signature
    from .assurance import context
    record['evaluation_context']=context(root,p,record['output'])
    stamp=record.get("preflight")
    prior=d/"local.json"
    if (stamp and prior.is_file() and stamp["files"]==signature(p)
            and stamp["report"]==dispatch.digest(prior)):
        shutil.copyfile(prior,d/"check.json")
        check=json.loads(prior.read_text())
    else:
        # Work-budget DRC can canonicalize copper in place. Preserve the
        # signed candidate and check it under the exact same project rules.
        import tempfile
        with tempfile.TemporaryDirectory(dir=d) as scratch:
            probe=Path(scratch)/p.name
            for suffix in signature(p):
                shutil.copyfile(p.with_suffix(suffix),probe.with_suffix(suffix))
            check=drc.run(str(probe),str(d/"check.json"),cache=False)
    record.update(errors=sum(x["severity"]=="error" for x in check["violations"]),
                  opens=len(check["unconnected_items"]))
    if record["retained"] and record["mechanical"]["clear"] and not record["opens"]:
        fills=fills_of(p)
        from . import evidence
        facts=evidence.inputs(Path(root),p)
        ev=evaluate.evaluate(str(p),controller_evidence=facts,pitch=.42,cell_pitch=.21,nsub=2,n_corners=2,
                             fills=fills,log=lambda *_:None)
        record["evidence"]=evidence.receipt(ev,facts)
        record["coverage"]=ev.get("capabilities")
        if verified(ev) and ev["total"]["complete"] and ev["cells"] and not ev["dc_open_rails"]:
            from .routed_feedback import signals
            board=dispatch.load(p)
            cells=dispatch.recognize(board)
            from .assurance import physical_loops,check_loops
            record["physical_loops"]=physical_loops(cells,record.get("selected",{}))
            check_loops(record["physical_loops"],record["coverage"])
            power={n for c in cells for n in c["nets"].values()}
            record["axes"]=dict(objectives(ev),**signals(board,power))
            coupled=host_models.measure(Path(root),p,fills)
            if coupled:
                record["converter_model"]="coupled.json"
                record["axes"].update(coupled)
                if "converter.return_W" in coupled:
                    event=json.loads((d/"coupled.json").read_text())["proof"]["operators"]["switched_copper"]
                    obs,=event["evidence"]["observations"]
                    record["return_dominant"]=coupled["converter.return_W"]==max(obs["power_W"].values())
            record["frequencies"]={x["subject"]:x["typ"] for x in ev["ledger"] if x["name"]=="f_sw_Hz"}
    save(d/"fitness.json",record)
    return record


def objectives(ev):
    out={"loop_nH":max(c["L_loop_nH"] for c in ev["cells"]),
         "loop_mohm":max(c["R_loop_mohm"] for c in ev["cells"])}
    for k in ("pickup.peak","overshoot.peak","supply.peak","loss.copper","loss.copper_ac",
              "loss.swnode","heat.track","temp.junction","cable_cm.v","drop.rail"):
        values=[o["values"][0] for o in ev["observations"] if o["id"]==k and o["values"][0] is not None]
        if values:
            out[k]=float(max(values))
    if "loss.copper" not in out or not all(math.isfinite(x) and x>=0 for x in out.values()):
        raise ValueError("missing or invalid routed metrics")
    return out


def archive(records):
    """Keep tradeoffs separate. Missing measurements cannot dominate."""
    live=[r for r in records if r.get("axes") and r.get("retained") and
          not r["opens"] and r["mechanical"]["clear"]]
    def better(a,b):
        x,y=a["axes"],b["axes"]
        return (a["errors"]<b["errors"] or
                (a["errors"]==b["errors"] and x.keys()==y.keys() and
                 all(x[k]<=y[k] for k in x) and any(x[k]<y[k] for k in x)))
    return [b for b in live if not any(better(a,b) for a in live)]


def representative(records):
    from .selection import representative as select
    return select(archive(records))


LOCAL_FOCUSES=("copper","vias","return_access","placement")


def local_operator(child):
    mode=child["local"]["proposal"].get("mode")
    if mode=="via_descent":
        return "vias"
    if mode=="rigid_translation":
        return "placement"
    return "return_access" if mode=="return_access" else "copper"


def mutation(records,*,local_only=False):
    """Alternate exploitation of routed parents with an uncovered screen axis."""
    front=archive(records)
    viable=front or records
    focuses=("exposure","flux_mm2","port_ohm","loop_mm","path_probe_mm","sheet_W","switch_mm2","vias")
    if local_only:
        focuses=LOCAL_FOCUSES
    elif any(r.get("spatial_available") for r in records):
        focuses+=("spatial_probe_mm",)
    focus=min(focuses,key=lambda k:sum(r.get("operator",r.get("focus"))==k for r in records))
    def priority(r):
        return (sum(c.get("parent")==r["tag"] for c in records),
                r.get("opens",math.inf),r.get("errors",math.inf),
                r.get("axes",{}).get("loss.copper",math.inf))
    parent=min(viable,key=priority)
    if front and (local_only or len(records)>1):
        from .allocation import choose
        parent,focus=choose(front,records,focuses) or (parent,focus)
    if local_only and len(records)==1 and (parent.get("return_dominant") or parent.get("return_hotspot")):
        focus="return_access"
    cells=sorted(parent["selected"])
    return dict(parent,mutate=cells[max(0,len(records)-2)%len(cells)]),focus


def guided_menu(root,parent,trials):
    from .guidance import analyze
    from haslam.route.critical_recheck import fills_of
    path=root/parent["tag"]/"out.kicad_pcb"
    if dispatch.digest(path)!=parent["output"]:
        raise ValueError("changed feedback parent")
    b=dispatch.load(path)
    cells=json.loads((root/"dispatch.json").read_text())["cells"]
    fills=fills_of(path)
    hints={c["cell"]:analyze(b,c,fills,parent.get("frequencies",{}).get(c["cell"],0.))
           for c in cells if c.get("offers")}
    for hint in hints.values():
        hint["links"].extend(parent.get("escapes",()))
        from .channels import congestion
        hint["local_pressure"]=congestion(b,hint["links"])
    if parent.get("field_hint"):
        from .field_search import pressure
        for hint in hints.values():
            pressure(b,hint,{"pads":parent["field_hint"]})
    save(path.parent/"feedback.json",hints)
    report=dispatch.expand(root/"in.kicad_pcb",root,json.loads((root/"dispatch.json").read_text()),trials,feedback=hints)
    if {c["cell"] for c in report["cells"] if c.get("offers")}!=set(hints):
        raise ValueError("feedback lost a required cell")
    return report


def evolve(root,count,seed,seconds=260,*,initial=(),trials=24,local_only=False):
    """Resume a population without discarding earlier routed or failed members."""
    root=Path(root)
    from .field_search import Search
    field=Search(root)
    records=list(initial)
    missed=[]
    if local_only and not any(not row.get("errors") for row in archive(records)):
        raise ValueError("local evolution requires an eligible incumbent")
    for i in range(count):
        tag=f"p{i}"
        d=root/tag
        if not (d/"member.json").exists():
            if i<2 and not initial:
                from .shared import cold
                menu=cold(root,tag,trials) if i==0 else None
                route(root,tag,plane=bool(i),seed=seed,seconds=seconds,menu_report=menu)
            else:
                parent,focus=mutation(records+missed,local_only=True) if local_only else mutation(records)
                nominee=parent["tag"]
                from .shared import clean
                if not (i%2==0 and clean(parent) and not parent.get("local")):
                    parent=field.choose(records,parent,i%2==0)
                elif i>0:
                    data=field.evaluate(parent)
                    if data.get("field"):
                        parent=dict(parent,rail_field=data["field"])
                if local_only:
                    parent=dict(parent,selection=dict(parent.get("selection") or {},
                                nominee=nominee,realized_parent=parent["tag"],requested_focus=focus))
                    attempt=dict(tag=tag,parent=parent["tag"],parent_sha=parent["output"],
                                 seed=seed+i-1,focus=focus,selection=parent["selection"])
                    d.mkdir(exist_ok=True)
                    receipt=d/"attempt.json"
                    if receipt.is_file():
                        previous_attempt=json.loads(receipt.read_text())
                        if any(previous_attempt.get(k)!=v for k,v in attempt.items()):
                            raise ValueError("changed local attempt context")
                        if previous_attempt["status"]=="missed":
                            missed.append(previous_attempt)
                            continue
                    save(receipt,dict(attempt,status="running"))
                parent["escapes"]=[link for r in records if r.get("parent")==parent["tag"]
                                   for link in escape_links(root,r)]
                previous=[r for r in records if r.get("parent")==parent["tag"]]
                fresh=not parent.get("local") and not any(r.get("local") for r in previous)
                via=focus=="vias" and not any(r.get("focus")=="vias" for r in previous)
                routed=route(root,tag,plane=parent["plane"],seed=seed+i-1,focus=focus,
                      seconds=seconds,parent=parent,history=records,shared_trials=trials,
                      incremental=local_only or (i%2==0 and (fresh or via)),local_only=local_only)
                if local_only and not routed:
                    missed.append(dict(attempt,status="missed",reason="no eligible local child"))
                    save(receipt,missed[-1])
                    save(root/"progress.json",dict(members=records,missed=missed,
                                                  front=[r["tag"] for r in archive(records)]))
                    continue
        record=json.loads((d/"member.json").read_text())
        src=root/("plane.kicad_pcb" if record["plane"] else "in.kicad_pcb")
        if record.get("neighborhood",{}).get("items"):
            if dispatch.digest(src)!=record["host_input"]:
                raise ValueError("changed replay source")
            src=d/"warm.kicad_pcb"
        if dispatch.digest(src)!=record["input"] or (record.get("output") and
                dispatch.digest(d/"out.kicad_pcb")!=record["output"]):
            raise ValueError("changed population member")
        if local_only and (d/"attempt.json").exists():
            attempt=json.loads((d/"attempt.json").read_text())
            if (attempt["status"]=="missed" or attempt["parent"]!=record["parent"] or
                    attempt["seed"]!=seed+i-1 or attempt["parent_sha"]!=record["parent_sha"] or
                    attempt.get("output",record["output"])!=record["output"]):
                raise ValueError("changed local attempt")
            save(d/"attempt.json",dict(attempt,status="generated",operator=record.get("operator"),
                                       output=record["output"]))
        if (d/"fitness.json").exists():
            result=json.loads((d/"fitness.json").read_text())
            if result.get("output")!=record.get("output"):
                raise ValueError("stale score")
            if result.get("output") and (result.get("evaluation_context") or (root/"dispatch.json").exists()):
                from .assurance import context
                if result.get("evaluation_context")!=context(root,d/"out.kicad_pcb",result["output"]):
                    result=evaluate_member(root,tag)
        else:
            result=evaluate_member(root,tag)
        records.append(result)
        source=next((r for r in records if r["tag"]==record.get("parent") and r.get("axes")),None)
        if source and not local_only:
            if record.get("field_tournament") and (not result.get("axes") or result.get("errors")):
                # Carry the same field feedback into reroutes and resumed retries.
                receipt=field.evaluate(source)
                if "field" in receipt:
                    source=dict(source,field_hint=receipt["field"]["pads"],
                                field_tournament=record["field_tournament"])
            retry=recover(root,result,source,trials,seconds)
            if retry:
                records.append(retry)
        for child in records[-2:]:
            if (child.get("field_tournament") and child.get("axes") and not child["errors"]
                    and not child["opens"] and child["retained"] and not child.get("field_search")):
                field.evaluate(child)
        state=dict(members=records,missed=missed,front=[r["tag"] for r in archive(records)])
        save(root/"progress.json",state)
    return records


def late_return(root,record):
    """Try a reference plane after routing without disturbing signal escapes.
    Leave the output as an independent child, never overwrite a parent.
    """
    from .copper import _append_zones,STAGE_ZONE_MIN_THICKNESS
    from .integrate import board_inside
    import shapely as sh
    root=Path(root)
    src=root/record["tag"]
    board=dispatch.load(src/"out.kicad_pcb")
    modules=[json.loads(p.read_text()) for p in (src/"offers").glob("*.module.json")]
    grounds={m["nets"]["gnd"] for m in modules}
    if len(grounds)!=1 or record["plane"] or record["opens"] or not record.get("axes"):
        return None
    if dispatch.digest(src/"out.kicad_pcb")!=record["output"]:
        raise ValueError("stale plane parent")
    net,=grounds
    layer=board.stackup.copper[-1]
    # Do not give new ground copper priority over existing power distribution.
    reserved=[z.outline for z in board.zones if layer in z.layers and z.net!=net and not z.priority]
    shape=board_inside(board).difference(sh.union_all(reserved).buffer(.2))
    # The ordinary router may have supplied a partial reference already.
    # Equal-priority duplicates are KiCad errors even on the same net.
    existing=[z.outline for z in board.zones if layer in z.layers and z.net==net and not z.priority]
    shape=shape.difference(sh.union_all(existing).buffer(1e-5))
    zones=[(net,layer,[list(g.exterior.coords),*[list(h.coords) for h in g.interiors]],
            "host-return",0,STAGE_ZONE_MIN_THICKNESS) for g in sh.get_parts(shape)
           if g.geom_type=="Polygon" and not g.buffer(-STAGE_ZONE_MIN_THICKNESS/2).is_empty]
    if not zones:
        return None
    tag=record["tag"]+"g"
    d=root/tag
    if (d/"fitness.json").exists():
        old=json.loads((d/"fitness.json").read_text())
        if old["parent_sha"]!=record["output"] or old["output"]!=dispatch.digest(d/"out.kicad_pcb"):
            raise ValueError("stale plane member")
        return old
    d.mkdir(exist_ok=True)
    shutil.copytree(src/"offers",d/"offers",dirs_exist_ok=True)
    for ext in (".kicad_pcb",".kicad_pro",".kicad_dru",".haslam_intent.json"):
        if (src/("out"+ext)).exists():
            shutil.copyfile(src/("out"+ext),d/("out"+ext))
    out=d/"out.kicad_pcb"
    _append_zones(out,zones)
    child=dict(record,tag=tag,parent=record["tag"],parent_sha=record["output"],
               plane=True,late_return=True,output=dispatch.digest(out))
    child.pop("axes",None)
    save(d/"member.json",child)
    return evaluate_member(root,tag)


def polish(root,record):
    """Preserve the scored parent. Reopen the realized host for combined
    return pours, stitching, bypass and width trials under full recheck.
    """
    from .switching import refine
    if not record.get("axes") or record["errors"]:
        raise ValueError("a clean routed parent is required")
    root=Path(root)
    src=root/record["tag"]/"out.kicad_pcb"
    if dispatch.digest(src)!=record["output"]:
        raise ValueError("stale refinement parent")
    tag=record["tag"]+"r"
    d=root/tag
    if (d/"fitness.json").exists():
        stored=json.loads((d/"fitness.json").read_text())
        if stored["parent_sha"]!=record["output"] or stored["output"]!=dispatch.digest(d/"out.kicad_pcb"):
            raise ValueError("stale refined member")
        return stored
    d.mkdir(exist_ok=True)
    out=d/"out.kicad_pcb"
    shutil.copyfile(src,out)
    shutil.copytree(src.parent/"offers",d/"offers",dirs_exist_ok=True)
    for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
        if (root/"in.kicad_pcb").with_suffix(ext).exists():
            shutil.copyfile((root/"in.kicad_pcb").with_suffix(ext),out.with_suffix(ext))
    cells=json.loads((root/"dispatch.json").read_text())["cells"]
    trace={}
    for i,cell in enumerate(cells):
        if cell["cell"] in record["selected"]:
            trace[cell["cell"]]=refine(out,cell,d/f"refine-{i}")
    (d/"trace.json").write_text(json.dumps(trace,default=str))
    board=dispatch.load(out)
    src_board=dispatch.load(root/"in.kicad_pcb")
    held=all(dispatch.measure(board,json.loads(f.read_text()))["retained"]
             for f in (d/"offers").glob("*.module.json"))
    mech=mechanics.inspect(board,mechanics.anchor_parts(src_board))
    child=dict(record,tag=tag,parent=record["tag"],parent_sha=record["output"],
               retained=held,mechanical=mech,output=dispatch.digest(out))
    child.pop("axes",None)
    save(d/"member.json",child)
    return evaluate_member(root,tag)


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("root",type=Path)
    parser.add_argument("--count",type=int,default=4)
    parser.add_argument("--seed",type=int,default=211)
    parser.add_argument("--seconds",type=int,default=200)
    parser.add_argument("--trials",type=int,default=24)
    parser.add_argument("--refine",action="store_true",help="expand clean routed frontier members")
    parser.add_argument("--incumbent",action="append",type=Path,default=[],
                        help="import a previous campaign front, repeat for multiple campaigns")
    parser.add_argument("--power-model",type=Path,help="qualified physics19n2 deck for this circuit")
    args=parser.parse_args()
    deck=args.power_model or args.source.with_suffix(".power.json")
    if args.power_model and not deck.is_file():
        parser.error("missing power model")
    root=args.root.resolve()
    manifest=root/"source.json"
    cfg=dict(source=dispatch.digest(args.source),seed=args.seed,trials=args.trials,seconds=args.seconds)
    for suffix in (".kicad_dru",".kicad_pro"):
        sidecar=args.source.with_suffix(suffix)
        if sidecar.is_file():
            cfg[suffix]=dispatch.digest(sidecar)
    components=args.source.with_suffix(".components.json")
    if components.is_file():
        from . import evidence
        evidence.bind(dispatch.load(args.source),json.loads(components.read_text()))
        cfg["components"]=dispatch.digest(components)
    original=args.source.with_suffix(".haslam_intent.json")
    if original.exists():
        cfg["intent"]=dispatch.digest(original)
    if deck.is_file():
        cfg["model"]=dispatch.digest(deck)
    if not manifest.exists():
        root.mkdir(parents=True,exist_ok=False)
        if deck.is_file():
            shutil.copyfile(deck,root/"power-model.json")
        if components.exists():
            shutil.copyfile(components,root/"components.json")
        mechanics.prepare(args.source,root/"in.kicad_pcb")
        mechanics.prepare(args.source,root/"plane.kicad_pcb")
        mechanics.reference_plane(root/"plane.kicad_pcb")
        report=dispatch.prepare(root/"in.kicad_pcb",root,dict(schema=dispatch.SCHEMA,trials=args.trials))
        (root/"dispatch.json").write_text(json.dumps(report))
        manifest.write_text(json.dumps(cfg))
    if (dispatch.digest(root/"power-model.json") if host_models.required(root) else None)!=cfg.get("model"):
        raise ValueError("changed power model")
    copy=root/"components.json"
    if (dispatch.digest(copy) if copy.exists() else None)!=cfg.get("components"):
        raise ValueError("changed component evidence")
    if json.loads(manifest.read_text())!=cfg:
        raise ValueError("resume requires the original inputs and budgets")
    from . import incumbent,planes,promotion,shortcuts
    prior=list(args.incumbent)
    # Reuse completed sibling populations of exactly the same design.
    for previous in sorted(root.parent.glob("*/source.json")):
        if previous.parent!=root and (previous.parent/"population.json").is_file():
            if json.loads(previous.read_text()).get("source")==cfg["source"]:
                prior.append(previous.parent)
    completed=root/"population.json"
    # Preserve previous champions on resume, even if a sibling disappears.
    if completed.is_file():
        prior.insert(0,root)
    initial=incumbent.restore(root,prior)
    records=evolve(root,args.count,args.seed,args.seconds,initial=initial,trials=args.trials)
    if args.refine:
        for row in archive(records):
            if not row["errors"]:
                for joint in (True,False):
                    shortened=shortcuts.expand(root,row,joint=joint)
                    if shortened:
                        records.append(shortened)
        for row in archive(records):
            extra=late_return(root,row)
            if extra:
                records.append(extra)
        records.extend(polish(root,r) for r in archive(records) if not r["errors"])
        for row in archive(records):
            if row["errors"]:
                continue
            for spread,distribute,close_loop in ((.5,False,False),(1.,True,False),(1.,True,True)):
                child=planes.expand(root,row,spread=spread,distribute=distribute,close_loop=close_loop)
                if child:
                    records.append(child)
        from .promotion import directions
        clean={r["tag"]:r for r in archive(records) if not r["errors"]}
        picks=directions({k:r["axes"] for k,r in clean.items()})
        for axis,mode in (("pickup.peak","balance"),("loss.copper","shield"),("pickup.peak","robust")):
            if axis in picks:
                child=planes.expand(root,clean[picks[axis]],cancellation=mode)
                if child:
                    records.append(child)
        from . import field_search
        child=field_search.grow(root,records)
        if child:
            records.append(child)
    # A resumed run can reach an imported champion again by content.
    distinct={}
    for r in records:
        distinct.setdefault(r.get("output") or r["tag"],r)
    records=list(distinct.values())
    result=promotion.certify(root,records)
    from .assurance import record as assurance_record
    if "assurance" not in result:
        result["assurance"]=assurance_record(root,records,result)
    save(root/"assurance.json",result["assurance"])
    state=dict(members=records,**result)
    save(root/"population.json",state)
    summary={k:state[k] for k in ("front","representative","clean")}
    if "sensitive" in state:
        summary["sensitive"]={k:state["sensitive"][k] for k in ("status","balanced","quiet","screen_quiet","edge","edge_intervals","edge_refinement","noise")
                              if k in state["sensitive"]}
        if "coupled" in state["sensitive"]:
            summary["sensitive"]["coupled"]={k:v for k,v in state["sensitive"]["coupled"].items()
                                               if k!="runs"}
    print(json.dumps(summary))


if __name__=="__main__":
    main()
