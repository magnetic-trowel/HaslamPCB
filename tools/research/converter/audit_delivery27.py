# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only cross-check of a completed stage.production search directory.

Reconstruct interval witnesses from samples without calling promotion or
selection. Verify delivered board and module bytes plus per-mesh model
coverage. Does not rerun the optimization or certify an application.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def coverage(receipt, selected):
    plan = receipt["plan"]
    require(receipt["schema"]=="haslam.physics/1" and receipt["complete"] is True and
            receipt["missing"]==[] and not plan["diagnostic"], "incomplete physics")
    required = {axis+("/"+src if src else "") for axis,src in plan["required"]}
    require(required and all(receipt["observed"].get(k,0)>0 for k in required), "unobserved model")
    for cell in selected:
        require("hotloop/cell:"+cell in required, "missing specialist loop")
    return required


def envelope(pop, tag):
    """Rebuild the last-step bounds, retained excursions and phase expansion."""
    rows = list(pop["samples"][tag])
    require(len(rows)==2, "missing base sample")
    for key in ("refined","confirmed"):
        if tag in pop[key]:
            rows.append(pop[key][tag])
    if tag in pop["confirmed"]:
        require(tag in pop["refined"], "missing refinement")
    axes = rows[0].keys()
    wide = {"pickup.peak","loop_nH","loss.copper"}
    require(pop.get("grid_policy") in (None,"all-axes/2"),"unknown grid policy")
    complete=pop.get("grid_policy")=="all-axes/2"
    if complete:
        wide=set(axes)
        require(sorted(axes)==pop.get("monitored_axes"),"incomplete holdout coverage")
    elif "monitored_axes" in pop:
        wide.update(("loss.copper_ac","heat.track","drop.rail","overshoot.peak"))
        wide.update(k for k in axes if k.startswith("converter."))
        require(wide & axes==set(pop["monitored_axes"]),"incomplete holdout coverage")
    out = {}
    def step(old,new,keys):
        require(new.keys()==axes and old.keys()==axes, "inconsistent sample axes")
        for k in keys:
            x,y = old[k],new[k]
            require(math.isfinite(x) and math.isfinite(y), "non-finite sample")
            first = -math.inf if k.startswith("converter.") else 0.
            require(min(x,y)>=first, "invalid sample")
            lo,hi = out.get(k,(math.inf,-math.inf))
            out[k]=[max(first,min(lo,y-abs(x-y))),max(hi,y+abs(x-y))]
    step(rows[-2],rows[-1],axes)
    for a,b in zip(rows,rows[1:-1]):
        step(a,b,axes & wide)
    unstable = False
    if tag in pop["confirmed"]:
        for k in axes & wide:
            prior=[r[k] for r in rows[:-1]]
            excursion=max(abs(a-b) for a,b in zip(prior,prior[1:]))
            ok=min(prior)-excursion<=rows[-1][k]<=max(prior)+excursion
            if complete:
                require(pop["mesh_checks"][tag][k]["held_out"] is ok,"wrong axis holdout")
            unstable |= not ok
    if tag in pop["shifted"]:
        shift=pop["shifted"][tag]["values"]
        unstable |= any(not lo<=shift[k]<=hi for k,(lo,hi) in out.items())
        step(rows[-1],shift,axes)
    if tag in pop["phase_checks"]:
        values=pop["phase_checks"][tag]["peak_V"]
        require(len(values)==4 and all(math.isfinite(p) for p in values) and
                values[0]==rows[-1]["pickup.peak"],"invalid phase check")
        probes=pop["phase_checks"][tag]
        readings={"pickup.peak":values}
        if complete:
            raw=probes.get("samples",[])
            require(len(raw)==3 and all(r.keys()==axes for r in raw),"missing phase axes")
            if tag in pop["shifted"]:
                require(raw[-1]==pop["shifted"][tag]["values"],"inconsistent diagonal")
            readings={k:[r[k] for r in (rows[-1],*raw)] for k in axes}
            require(readings["pickup.peak"]==values,"changed phase pickup")
        escaped=[]
        for key,series in readings.items():
            lo,hi=out[key]
            first=-math.inf if key.startswith("converter.") else 0.
            require(all(math.isfinite(x) and x>=first for x in series),"invalid phase sample")
            if not lo<=min(series)<=max(series)<=hi:
                escaped.append(key)
            span=max(series)-min(series)
            out[key]=[max(first,min(lo,min(series)-span)),max(hi,max(series)+span)]
        if complete:
            require(sorted(escaped)==probes.get("escaped"),"incorrect phase escapes")
        unstable |= bool(escaped)
    require(out==pop["bounds"][tag],"changed bounds")
    return out,unstable


def frontier(pop, tags):
    """Every deletion needs a distinct, confirmed and stable interval witness."""
    require(set(pop["samples"])==set(pop["bounds"])==tags, "candidate missing from frontier inputs")
    bounds={}
    unstable=set()
    for tag in tags:
        bounds[tag],unsafe=envelope(pop,tag)
        if unsafe:
            unstable.add(tag)
    require(len({frozenset(x) for x in bounds.values()})==1 and all(bounds.values()),
            "incomparable axes")
    require(unstable==set(pop["unstable"]), "changed instability flags")
    failures=set(pop.get("interface_failures",{}))
    require(failures<=tags,"unknown interface failure")
    stable=(tags & pop["confirmed"].keys())-unstable-failures
    def beats(a,b):
        return all(a[k][1]<=b[k][0] for k in b) and any(a[k][1]<b[k][0] for k in b)
    lost={}
    for b in stable:
        winners={a for a in stable if a!=b and beats(bounds[a],bounds[b])}
        if winners:
            lost[b]=winners
    require({k:set(v) for k,v in pop["eliminated_by"].items()}==lost, "invalid removal witness")
    front=tags-lost.keys()-failures
    require(set(pop["front"])==front and len(pop["front"])==len(front), "lost or extra frontier entry")
    require(pop["representative"] in front and pop["selection"]["balanced"]==pop["representative"]
            and pop["selection"]["retained"]==len(front), "invalid recommendation")
    return sorted(front)


def check_preference(pop,delivery):
    """Verify the host tie-break separately from the full frontier."""
    if "preference" not in pop and "preference" not in delivery:
        return
    choice=delivery["preference"]
    require(choice==pop["preference"] and choice["tag"] in pop["front"],"invalid tie-break")
    winner=pop["representative"]
    parent="incumbent"
    if winner==parent or parent not in pop["front"]:
        require(choice["tag"]==winner,"changed primary selection")
        return
    pair={winner,parent}
    if (not pair<=pop["confirmed"].keys() or pair.intersection(pop["unstable"]) or
            (parent in pop["shifted"])!=(winner in pop["shifted"]) or
            (parent in pop["phase_checks"])!=(winner in pop["phase_checks"])):
        require(choice["tag"]==parent,"unsupported numerical promotion")
        return
    groups=pop["selection"]["groups"]
    primary=pop["selection"].get("primary",next(iter(groups)))
    require(primary in groups and ("balanced" not in groups or primary=="balanced"),
            "wrong primary projection")
    projection=groups[primary]
    def scores(k):
        points=[*pop["samples"][k],pop["refined"][k],pop["confirmed"][k]]
        if k in pop["shifted"]:
            points.append(pop["shifted"][k]["values"])
        if k in pop["phase_checks"]:
            points.extend(pop["phase_checks"][k]["samples"])
        for x in points:
            values=[]
            for key in projection["axes"]:
                basis=projection["references"][key]
                d=x[key]-basis["best"]
                values.append(d/(abs(d)+basis["scale"]))
            yield max(values),math.fsum(values)
    better=all(b<a for a,b in zip(scores(parent),scores(winner),strict=True))
    require(choice["tag"]==(winner if better else parent),"inconsistent matched preference")


def inventory(summary, progress):
    attempted=summary["attempted"]
    missed=summary.get("missed",[])
    require(missed==progress.get("missed",[]) and
            all(r.get("status")=="missed" and r.get("reason") for r in missed),
            "unaccounted local failure")
    require(len(attempted)+len(missed)==len(set(attempted)|{r["tag"] for r in missed})==summary["count"] and
            [r["tag"] for r in progress["members"]]==["incumbent",*attempted], "lost attempt")
    rejected=summary["rejected"]
    require(set(rejected)<=set(attempted) and all(rejected.values()), "missing rejection reason")
    tags={"incumbent",*("final-"+k for k in attempted if k not in rejected)}
    require(tags==set(summary["certified"])==set(summary["runs"]), "missing delivered candidate")
    return tags


def coupled(root, member, row, levels, proof):
    from haslam.stage.host_models import read_receipt
    model=root/"power-model.json"
    axes={k:v for k,v in row["axes"].items() if k.startswith("converter.")}
    require(bool(axes)==model.is_file(), "lost or unexpected converter axes")
    if not axes:
        return []
    deck=read(model)
    receipt=read_receipt(member/"coupled.json",deck)
    require(receipt and receipt["axes"]==axes and receipt["inputs"]["deck"]==digest(model) and
            all(receipt["inputs"][k]==v for k,v in row["evaluation_context"].items()), "stale model")
    ran={k for k,v in receipt["proof"]["operators"].items() if v["status"]=="ran"}
    require(ran and all(proof["operators"][k]=="ran" for k in ran), "operator omitted")
    failed=set()
    battery="converter.battery_loss_W" in axes
    thermal="thermal_dc" in deck.get("interface",{})
    if battery or thermal or "switched_copper" in deck or "copper_dc" in deck.get("interface",{}):
        for p in {float(k.split(":")[0]) for k in levels}:
            path=member/("coupled.json" if p==.24 else f"coupled-{p}.json")
            record=read_receipt(path,deck)
            require(record and record["inputs"]==dict(receipt["inputs"],pitch_mm=p), "lost switched mesh")
            require(record["axes"]=={k:levels[str(p)][k] for k in axes},
                    "switched sample mismatch")
            if thermal:
                data=record["proof"]["interface"]["thermal_dc"]
                for sample in data["samples"]:
                    calc=[math.fsum(a*b for a,b in zip(r,sample["heat_W"],strict=True)) for r in data["R_K_W"]]
                    require(all(math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-12)
                                for x,y in zip(calc,sample["rise_K"],strict=True)),
                            "thermal superposition mismatch")
                require(str(p) in proof["thermal_interface_meshes"],"missing thermal grid")
            if battery:
                sample,=record["proof"]["operators"]["battery_buck"]["evidence"]["observations"]
                expected={.32:1.,.24:.72,.18:.52,.14:.36}
                require(sample["field"]["span_mm"]==expected[p] and
                        proof["battery_meshes"][str(p)]==dict(sample["field"],battery_h=sample["battery_h"],
                        copper_W=sample["copper_W"],profile_energy=sample["profile_energy"]),
                        "unverified battery mesh")
            if record["proof"].get("interface",{}).get("limits_ok") is False:
                failed.add(str(p))
    elif receipt["proof"].get("interface",{}).get("limits_ok") is False:
        failed={k for k in levels if ":" not in k}
    require(failed==set(proof.get("interface_failures",[])), "mismatched host limits")
    return sorted(ran)


def drc_clean(report):
    require(not report["unconnected_items"] and not any(v["severity"]=="error" for v in report["violations"]),
            "open or DRC error")


def check_member(root, run, item, source, expected, refill, filename):
    from haslam.stage import production, dispatch
    from haslam.route import drc
    tag=item["tag"]
    member=root/tag
    local=member/"out.kicad_pcb"
    actual=run/filename
    require(digest(actual)==digest(local)==item["output"]==expected, "changed candidate")
    for key in ("member","fitness"):
        data=read(member/(key+".json"))
        require(all(data[k]==item[k] for k in ("tag","input","output","selected","retained")), "member mismatch")
    require(data["axes"]==item["axes"] and item["retained"] and item["mechanical"]["clear"]
            and not item["opens"] and not item["errors"],"unclean member")
    modules=read(run/"eval/modules.json")
    require(modules["complete"] and modules["output_sha256"]==expected and digest(source)==
            modules["input_sha256"]==item["input"], "stale module binding")
    rerun=read(run/"work/restarts/report.json")["stage"]
    require(not any(c["required"] and not c.get("used") for c in modules["cells"]),"lost required cell")
    fresh=dispatch.audit(modules,source,actual,rerun)
    require(fresh["complete"] and fresh["mechanics"]["clear"] and fresh["pads_match"], "mechanics or netlist")
    selected={}
    loops={}
    for cell in fresh["cells"]:
        if not cell.get("used"):
            continue
        name=cell["selected"]
        require(Path(name).name==name and cell["study"]["complete"] and
                cell["geometry"]["retained"] and digest(member/"offers"/name)==digest(Path(modules["offers"])/name),
                "changed specialist")
        selected[cell["cell"]]=name
        origin=read(member/"offers"/name)["source"]
        legs=origin.get("leg_ids",[cell["cell"]])
        require(legs==cell.get("leg_ids",[cell["cell"]]) and len(set(legs))==len(legs)
                and len(legs)==(2 if cell["topology"]=="buck_boost_4switch" else 1),
                "wrong physical loop binding")
        loops[cell["cell"]]=legs
    require(selected and selected==item["selected"], "lost specialist")
    drc_clean(read(member/"check.json"))
    drc_clean(read(run/"eval/drc.json"))
    if refill:
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/actual.name
            production.copy_board(actual,dest)
            drc_clean(drc.run(str(dest),str(Path(tmp)/"drc.json"),cache=False))
    width=read(run/"eval/width.json")
    require(not width["fail"],"failed width gate")
    return dict(selected=selected,physical_loops=loops,width_warnings=width["warn"],
                tombstone=[w["ref"] for w in read(run/"eval/tombstone.json")["warnings"]],
                status_available=(run/"eval/status.json").is_file())



def attempt_integrity(root, progress, delivery):
    """Preserve raw-to-finished ancestry, including the rejected attempt ledger."""
    seen={}
    for row in progress["members"]:
        tag=row["tag"]
        require(Path(tag).name==tag and tag not in ("",".",".."), "invalid tag")
        if row.get("parent_sha"):
            require(seen.get(row["parent"])==row["parent_sha"], "wrong parent")
        if tag in delivery["rejected"]:
            continue
        folder=root/tag
        raw=read(folder/"member.json")
        require(row["output"]==digest(folder/"out.kicad_pcb") and
                all(raw[k]==row[k] for k in ("tag","output","input","selected")), "changed raw candidate")
        seen[tag]=row["output"]
        if tag!="incumbent":
            run=Path(delivery["runs"]["final-"+tag])
            require(read(run/"work/restarts/report.json")["origin"]==tag, "wrong delivery origin")
            for name in row["selected"].values():
                require(Path(name).name==name and
                        digest(folder/"offers"/name)==digest(root/("final-"+tag)/"offers"/name),
                        "changed offer during finishing")


def geometry_id(board):
    """Canonical file fingerprint ignoring top-level record order and UUIDs only."""
    from haslam.board.sexpr import parse
    def omit_uuid(x):
        return ([omit_uuid(y) for y in x if not (isinstance(y,list) and y and y[0]=="uuid")]
                if isinstance(x,list) else x)
    blocks=sorted(json.dumps(omit_uuid(r),separators=(",",":")) for r in parse(board.read_text())[1:])
    return hashlib.sha256("\n".join(blocks).encode()).hexdigest()


def recovery(root, refill):
    from haslam.stage import production
    from haslam.route import drc
    result=read(root/"recovery.json")
    require(result["accepted"] and result["attempts"] and not result["attempts"][-1]["error"]
            and result["accepted"]==result["attempts"][-1]["folder"], "missing recovery")
    target=Path(result["accepted"])
    board,=target.glob("*.kicad_pcb")
    source=root.parents[4]/"out"/board.name
    parent=root.parents[3]/"layout"/target.name
    require(digest(source)==digest(root/"in.kicad_pcb") and
            digest(parent/board.name)==result["parent"]==digest(root/"incumbent/out.kicad_pcb")
            and result["output"]==digest(board)!=result["parent"], "wrong recovery inputs")
    raw=root/read(target/"work/restarts/report.json")["origin"]
    require(raw.resolve().parent==root, "invalid recovery origin")
    entry=read(raw/"member.json")
    require(entry["parent_sha"]==result["parent"] and entry["output"]==digest(raw/"out.kicad_pcb"),
            "wrong recovery parent")
    before=read(parent/"eval/width.json")
    after=read(target/"eval/width.json")
    require(before["fail"] and not after["fail"], "return gate did not recover")
    original=production.verified(source,parent)[1]
    selected=production.verified(source,target)[1]
    require(set(original)==set(selected) and selected==entry["selected"] and
            production.same_project(source,parent/board.name,board), "changed project or coverage")
    drc_clean(read(target/"eval/drc.json"))
    if refill:
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/board.name
            production.copy_board(board,dest)
            drc_clean(drc.run(str(dest),str(Path(tmp)/"drc.json"),cache=False))
    return dict(geometry=geometry_id(board),selected=selected,refilled=refill,
                hot_rise_c={k:[r["nets"][k]["hot_rise_c"] for r in (before,after)] for k in before["fail"]})

def check_promotion(promoted,pop,delivery):
    # Only the member inventory and host preference are added after promotion.
    require(pop["clean"] and promoted=={k:v for k,v in pop.items() if k not in ("members","preference")},
            "promotion mismatch")
    require(("preference" in pop)==("preference" in delivery),"missing host preference")
    check_preference(pop,delivery)


def audit(root, *, refill=False):
    root=Path(root).resolve()
    if (root/"recovery.json").is_file():
        return recovery(root,refill)
    delivery=read(root/"delivery.json")
    pop=read(root/"population.json")
    check_promotion(read(root/"promotion.json"),pop,delivery)
    require(pop["assurance"]==delivery["assurance"]==read(root/"assurance.json") and
            all(pop[k]==delivery[k] for k in ("front","representative")), "delivery mismatch")
    progress=read(root/"progress.json")
    tags=inventory(delivery,progress)
    require(tags==set(pop["coverage"])==set(pop["assurance"]["members"])=={x["tag"] for x in pop["members"]}
            and len(tags)==len(pop["members"]), "missing candidate proof")
    attempt_integrity(root,progress,delivery)
    require(delivery.get("interface_failures",{})==pop.get("interface_failures",{})==
            {k:m["interface_failures"] for k,m in pop["assurance"]["members"].items()
             if m.get("interface_failures")}, "unverified host limits")
    front=frontier(pop,tags)
    parent=Path(delivery["runs"]["incumbent"])
    original,=parent.glob("*.kicad_pcb")
    source=root/"in.kicad_pcb"
    # The source and layout have different stems on host projects.
    report={}
    baseline=None
    for item in pop["members"]:
        tag=item["tag"]
        run=Path(delivery["runs"][tag])
        proof=pop["assurance"]["members"][tag]
        require(proof["output"]==item["output"] and proof["retained"] and
                proof["selected"]==(tag==pop["representative"]), "wrong assurance binding")
        info=check_member(root,run,item,source,delivery["certified"][tag],refill,original.name)
        levels=pop["coverage"][tag]
        loops=info["physical_loops"]
        if "physical_loops" in proof or any(len(ids)>1 for ids in loops.values()):
            require(proof.get("physical_loops")==loops==item.get("physical_loops"),"missing physical loops")
        legs=[leg for ids in loops.values() for leg in ids]
        expected=coverage(item["coverage"],legs)
        require({"0.32","0.24"}<=levels.keys() and sorted(levels)==proof["verification_levels"],
                "missing refinement")
        for receipt in levels.values():
            require(coverage(receipt,legs)==expected,"coverage changed")
        key=(set(item["selected"]),expected)
        require(baseline is None or key==baseline,"different specialist or models")
        baseline=key
        rows=dict(zip(("0.32","0.24"),pop["samples"][tag],strict=True))
        for k,p in (("refined","0.18"),("confirmed","0.14")):
            if tag in pop[k]:
                rows[p]=pop[k][tag]
        if tag in pop["phase_checks"]:
            require({"0.14:(0.5, 0)", "0.14:(0, 0.5)", "0.14:(0.5, 0.5)"}<=levels.keys(),
                    "missing phase coverage")
        require(rows.keys()<=levels.keys(),"unverified sample")
        info.update(levels=len(levels),operators=coupled(root,root/tag,item,rows,proof))
        report[tag]=info
    return dict(front=front,representative=pop["representative"],unstable=pop["unstable"],
                members=report,refilled=refill)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path,nargs="+")
    parser.add_argument("--refill",action="store_true")
    args=parser.parse_args()
    for folder in args.root:
        print(json.dumps(audit(folder,refill=args.refill),indent=2),flush=True)
