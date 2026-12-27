# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Share the routed incumbent, geometry alternatives and local metal mutations."""
import json
import shutil
from pathlib import Path
import shapely as sh
from . import dispatch
from .commutation import switch_nodes


def clean(r):
    return bool(r and r.get("axes") and r.get("retained") and r.get("mechanical",{}).get("clear")
                and not r.get("errors") and not r.get("opens"))


def pool(reports,folder):
    """Merge immutable menus by content, retaining every distinct strategy."""
    from copy import deepcopy
    result=deepcopy(reports[0])
    folder.mkdir(exist_ok=True,parents=True)
    cells={c["cell"]:c for c in result["cells"]}
    for c in cells.values():
        c["offers"]=[]
    for r in reports:
        if r["input_sha256"]!=result["input_sha256"] or {c["cell"] for c in r["cells"]}!=set(cells):
            raise ValueError("incompatible menu")
        for c in r["cells"]:
            dest=cells[c["cell"]]
            if any(c.get(k)!=dest.get(k) for k in ("nets","roles","bound","required","declared")):
                raise ValueError("changed cell binding")
            for entry in c.get("offers",()):
                file=Path(r["offers"])/entry["file"]
                key=dispatch.digest(file)
                if key!=entry["sha256"]:
                    raise ValueError("changed proposal")
                name=key+".module.json"
                if any(e["file"]==name for e in dest["offers"]):
                    continue
                shutil.copyfile(file,folder/name)
                dest["offers"].append(dict(entry,file=name))
    result["offers"]=str(folder)
    return result


def menu(root,parent,trials,tag):
    from . import population as pop
    raw=json.loads((root/"dispatch.json").read_text())
    reports=[raw]
    if parent.get("axes"):
        guided=pop.guided_menu(root,parent,trials)
        reports.insert(0,guided)
    target=parent["mutate"]
    if all(pop.needs_expansion(r,target) for r in reports):
        # Increase geometric diversity before committing an impossible interface.
        depth=max(2*trials,1+max((int(e["file"].split("-")[-1].split(".")[0])
            for c in raw["cells"] for e in c.get("offers",()) if e["file"].startswith("stage-")
            and e["file"].split("-")[-1].split(".")[0].isdigit()),default=0)+trials)
        reports.insert(0,pop.guided_menu(root,parent,depth) if parent.get("axes") else
                       dispatch.expand(root/"in.kicad_pcb",root,raw,depth))
    return pool(reports,root/tag/"pool")


def cold(root,tag,trials):
    """Offer supply-aware poses beside the original cold-start translations."""
    from . import pathways,population
    raw=json.loads((root/"dispatch.json").read_text())
    reports=[raw]
    if any(population.needs_expansion(raw,c["cell"]) for c in raw["cells"]):
        reports.append(dispatch.expand(root/"in.kicad_pcb",root,raw,2*trials))
    folder=root/tag/"pool"
    report=pool(reports,folder)
    board=dispatch.load(root/"in.kicad_pcb")
    from .spatial import Atlas
    atlas=None
    for c in report["cells"]:
        for entry in c.get("offers",()):
            m=json.loads((folder/entry["file"]).read_text())
            if atlas is None or atlas.feeds!=m.get("feeds"):
                atlas=Atlas(board,m.get("feeds"))
            extra=[]
            fits=pathways.proposals(board,m,c,feeds=m.get("feeds"),capacity=True,anticipate=True,
                                    atlas=atlas,extra=extra)
            if not fits:
                continue
            poses=[list(p) for _,p in fits]
            poses.extend(p for p in m.get("host_poses",()) if p not in poses and p not in m.get("spatial_poses",()))
            pathways.merge(m,entry["metrics"],poses,extra)
            path=folder/("feed-"+entry["file"])
            path.write_text(json.dumps(m,allow_nan=False))
            entry.update(file=path.name,sha256=dispatch.digest(path))
            entry["metrics"].update(path_probe_mm=fits[0][0],interface_turns=len({p[2] for p in poses}),
                                    feed_poses=len(m["host_poses"]))
    return report


def signature(path):
    """Only reuse a preflight if board and rule inputs are byte-identical."""
    return {s:dispatch.digest(path.with_suffix(s)) for s in
            (".kicad_pcb",".kicad_pro",".kicad_dru",".haslam_intent.json")
            if path.with_suffix(s).is_file()}


def reinforce(board,fills,cells):
    """Offer independent-sided growth and parallel via captures on power rails."""
    from .spread import proposals
    currents={}
    protected=set()
    for cell in cells:
        protected.update(cell.get("sensitive",()))
        protected.update(switch_nodes(cell))
        for k in ("vin","vout","gnd"):
            net=cell["nets"][k]
            currents[net]=max(currents.get(net,0.),cell.get("current_A") or 1.)
    rails=sorted(currents.keys()-protected)
    addition=proposals(board,fills,rails,currents,limit=None,protected=protected)
    return addition["zones"],addition["vias"]


def _portfolio(b,fills,cells,seed,growth,field):
    """Original additive routing choices for open-ended local search."""
    from . import opportunities,planes
    from .copper import _via_spec
    grounds={c["nets"]["gnd"] for c in cells}
    net=min(grounds)
    stitches=[]
    for g in sorted(grounds):
        ctx=opportunities.Routing(b,fills,{},dict(loss={}),(g,),(),(),(),via=_via_spec(b,g))
        stitches.extend(opportunities.barrels(ctx,stitch=True))
    from . import rail_search
    from .spread import centerline
    rails={n for c in cells for n in (c["nets"]["vin"],c["nets"]["vout"],*switch_nodes(c))}
    def deficit(layer):
        copper=sh.union_all(fills.get(net,{}).get(layer,[]))
        return sum(centerline(t).difference(copper).length
                   for t in b.tracks if t.net in rails and t.layer!=layer)
    missing={l:deficit(l) for l in b.stackup.copper}
    # Cover the least supported spans first. Separate plane and rail trials
    # keep a bad refill from vetoing all of the other opportunities.
    spread=(.5,1.,1.5,2.)[(seed//2)%4]
    regions=planes.regions(b,cells,spread,True,close_loop=True)
    zones=planes.effective_zones(regions,fills)
    ground=[z for z in zones if z["net"]==net]
    supply=[z for z in zones if z["net"]!=net]
    from .integrate import board_inside
    from .copper import _track_spec
    layer=max(missing,key=missing.get)
    reserved=sh.union_all([z.outline for z in b.zones if layer in z.layers and z.net!=net])
    sheet=board_inside(b).difference(reserved.buffer(_track_spec(b,net)[1]))
    full=[dict(layer=layer,net=net,outline=list(g.exterior.coords),
               holes=[list(r.coords) for r in g.interiors])
          for g in sh.get_parts(sheet) if g.geom_type=="Polygon" and not g.buffer(-.125).is_empty]
    simple=len(grounds)==1 and len(b.stackup.copper)==2
    trials=[(zones,stitches),(full,stitches),(ground,[]),(supply,[]),([],stitches)] if simple else [([],stitches)]
    if simple and (seed//2)%4>=2:
        trials[0],trials[1]=trials[1],trials[0]
    if growth:
        extra,barrels=reinforce(b,fills,cells)
        additions=[(extra,barrels),(extra,[]),([],barrels)]
        # Alternate a rail-only trial with a combined return/rail trial.
        if (seed//2)%4>=2 and extra:
            additions.insert(0,(ground+extra,barrels))
        trials=additions+trials
    # Interleave the three electrical priorities across exploration seeds.
    shaped,taps,proposal=rail_search.propose(b,fills,cells,seed//2,field)
    original=shaped
    try:
        shaped,protected=rail_search.guard_cuts(b,fills,original)
        proposal["protected"]=protected
    except (ValueError,sh.errors.GEOSException) as exc:
        # Projection is a proposal only. Keep the unchanged, DRC-gated path.
        proposal["projection_error"]=str(exc)
    combined=[(shaped,taps),(shaped,stitches),(shaped,[])]
    if original is not shaped:
        combined.extend([(original,taps),(original,stitches),(original,[])])
    # Retain the earlier full rail proposal as a first-class alternative.
    trials=trials+combined if growth and simple and seed%5==2 else combined+trials
    return trials,shaped,proposal,missing


def local(root,tag,parent,seed,seconds,*,growth=False,field=None,return_first=False,parallel=False,exclude=(),return_only=()):
    """Freeze all legal poses and wiring. Verify only an additive change, then recheck globally."""
    from . import additive,planes,population as pop
    from haslam.route.critical_recheck import fills_of
    from haslam.route import drc
    if not clean(parent):
        return None
    root=Path(root)
    d=root/tag
    base=root/parent["tag"]
    p=base/"out.kicad_pcb"
    if dispatch.digest(p)!=parent["output"]:
        raise ValueError("stale local parent")
    b=dispatch.load(p)
    if len(b.stackup.copper)<2:
        return None
    cells=[c for c in dispatch.recognize(b) if c["cell"] in parent["selected"]]
    if len(cells)!=len(parent["selected"]) or not cells:
        return None
    fills=fills_of(p)
    if return_only:
        trials,shaped,proposal,missing=[],None,None,{}
    else:
        trials,shaped,proposal,missing=_portfolio(b,fills,cells,seed,growth,field)
    from . import return_access
    try:
        if return_only:
            reference,access,detail=[],[],dict(mode="return_access",domains=[])
            for ground in sorted(set(return_only)):
                group=[c for c in cells if c["nets"]["gnd"]==ground]
                zones,holes,info=return_access.propose(b,fills,group,seed,parallel=parallel,follow=True)
                reference.extend(zones)
                access.extend(holes)
                detail["domains"].append(info)
        else:
            reference,access,detail=return_access.propose(b,fills,cells,seed,parallel=parallel,follow=return_first)
    except (ValueError,sh.errors.GEOSException) as exc:
        reference,access,detail=[],[],dict(mode="return_access",error=str(exc))
    if reference or access:
        trials.insert(0 if return_first else len(trials),(reference,access))
    d.mkdir(parents=True,exist_ok=True)
    out=d/p.name
    for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
        if p.with_suffix(ext).exists():
            shutil.copyfile(p.with_suffix(ext),out.with_suffix(ext))
    seen=set()
    attempts=[]
    for patches,holes in trials:
        if not patches and not holes:
            continue
        text=additive.apply(p.read_text(),dict(zones=patches,vias=holes))
        if text in seen:
            continue
        seen.add(text)
        out.write_text(text)
        if exclude and dispatch.digest(out) in exclude:
            continue
        report=drc.run(str(out),str(d/"local.json"),cache=False)
        if exclude and dispatch.digest(out) in exclude:
            continue
        mode=detail if patches is reference else proposal if patches is shaped else {"mode":"fallback"}
        attempts.append(dict(zones=len(patches),vias=len(holes),mode=mode.get("mode"),opens=len(report["unconnected_items"]),
                             errors=sum(v["severity"]=="error" for v in report["violations"])))
        if attempts[-1]["errors"] or attempts[-1]["opens"]:
            continue
        after=fills_of(out)
        delta=planes.metal_delta(fills,after)
        # Ignore fill rounding at old edges if no requested patch actually
        # gained conductive area outside the original same-net fill.
        if not holes and not any(g.difference(sh.union_all(fills.get(z["net"],{}).get(z["layer"],[]))).area>0
                for z in patches for g in [sh.Polygon(z["outline"],z["holes"]).intersection(
                    sh.union_all(after.get(z["net"],{}).get(z["layer"],[])))]):
            continue
        if not delta and not holes:
            continue
        board=dispatch.load(out)
        if not all(dispatch.measure(board,json.loads((base/"offers"/f).read_text()))["retained"]
                   for f in parent["selected"].values()):
            continue
        shutil.copytree(base/"offers",d/"offers",dirs_exist_ok=True)
        src=root/("plane.kicad_pcb" if parent["plane"] else "in.kicad_pcb")
        r=dict(tag=tag,parent=parent["tag"],parent_sha=parent["output"],seed=seed,seconds=seconds,
               preflight=dict(files=signature(out),report=dispatch.digest(d/"local.json")),
               selected=parent["selected"],focus="reference",plane=parent["plane"],input=dispatch.digest(src),
               output=dispatch.digest(out),retained=True,mechanical=parent["mechanical"],
               local=dict(unsupported_mm=missing,changed_mm2=delta,attempts=attempts,growth=growth,
                          return_trial=any(a["mode"]=="return_access" for a in attempts),
                          return_offer=detail,proposal=mode))
        pop.save(d/"member.json",r)
        return r
    out.unlink(missing_ok=True)
    pop.save(d/"local-rejections.json",attempts)
    return None
