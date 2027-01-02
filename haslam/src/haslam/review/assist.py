# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offer bounded editor requests. Keep geometry out of the model context."""
from . import access_guard
from .summary import digest


def _sig(v):
    return float(f"{v:.5g}")


def brief(guide, *, detail="experiments", limit=5):
    """One observation per path before considering a second on the same path."""
    if detail not in ("rails","traces","experiments") or type(limit) is not int or limit<0:
        raise ValueError("invalid guide detail or limit")
    rails=[]
    work=[]
    for net,info in guide["nets"].items():
        if "unavailable" in info:
            rails.append(dict(net=net,unavailable=info["unavailable"]))
            continue
        row=dict(net=net,policy=info["policy"],A=_sig(info["injected_A"]),uW=_sig(info["loss_W"]*1e6),
                 mV=_sig(info["drop_V"]*1e3),path_mohm=_sig(info["distribution_mohm"]),sink=info["worst_sink"])
        rails.append(row)
        if detail=="rails":
            continue
        row.update(shared_uW=_sig(info["shared_or_pour_W"]*1e6),via_uW=_sig(info["via_loss_W"]*1e6))
        for i,r in enumerate(info["tracks"]):
            if r["exclusive_loss_W"]<=0:
                continue
            trial=r["trial"]
            measured=trial.get("measured") if detail=="experiments" else None
            # Retain each rail's leading bottleneck as well as tested moves.
            priority=0 if i==0 else 1 if measured else 2
            work.append((priority,i,-r["exclusive_loss_W"],net,r,measured))
    out=dict(rails=rails[:limit] if limit else rails,rail_count=len(rails))
    if detail=="rails":
        return out
    items=[]
    for _,_,_,net,r,m in sorted(work,key=lambda p:p[:4])[:limit or None]:
        currents=r["signed_A_range"]
        item=dict(net=net,uuid=r["uuid"],layer=r["layer"],width_mm=r["width_mm"],
                  length_mm=_sig(r["length_mm"]),exclusive_uW=_sig(r["exclusive_loss_W"]*1e6),
                  signed_A=[_sig(i) for i in currents] if currents else None,section_status=r["section_status"])
        if not r["uuid"]:
            item.update(start_mm=r["start_mm"],end_mm=r["end_mm"])
        if r.get("isolated_mohm_per_mm") is not None:
            item["isolated_mohm_per_mm"] = _sig(r["isolated_mohm_per_mm"])
        if r.get("loss_fraction") is not None:
            item["exclusive_pct_of_net"] = _sig(100*r["loss_fraction"])
        if detail=="experiments":
            t=r["trial"]
            if "unavailable" in t:
                item["blocked"]=t["unavailable"]
                if t.get("blocker"):
                    item["by"]=t["blocker"]
            if m:
                item.update(tried_mm=t["width_mm"],direction=m.get("loss_direction",m.get("error")))
                if "delta_W" in m:
                    item["delta_uW"]=[_sig(sample["delta_W"]*1e6) for sample in (m,m["refined"]) if "delta_W" in sample]
                    item["delta_mV"]=[_sig(sample["delta_V"]*1e3) for sample in (m,m["refined"]) if "delta_V" in sample]
        items.append(item)
    out.update(traces=items,trace_count=len(work),meaning=guide["interpretation"])
    return out


def netlist(report):
    """Keep parts and connected pins together, even when signal names are uninformative."""
    from .suggest import handoff
    if "inspect" not in report:
        raise ValueError("a saved report needs --inspect evidence for this view")
    data = report["inspect"]
    parts = [[p["ref"], p["value"], [[k["pin"], k["net"], k["function"]]
             for k in p["pads"] if k["net"]]] for p in data["parts"] if p["pads"]]
    from .dc_paths import notice
    circuit = {}
    notice(report, circuit)
    return dict(schema="haslam.review.netlist/1", board_sha256=report["board_sha256"], **circuit,
                columns=["reference","value",["number","net","function"]],
                parts=parts, locked=data["overview"]["locked"], warnings=data["survey"]["warnings"],
                **handoff(data["survey"]),
                request="Confirm roles, load cases including returns, nets to preserve, and compact switching nodes.")


def lands(snapshot):
    """Assess entry balance only on usable saved copper, with explicit coverage."""
    from haslam.route.land_balance import screen
    from shapely.errors import GEOSException
    unresolved = sorted(n for n, status in snapshot.zones.items() if status-{"saved_unverified"})
    if unresolved:
        return dict(checked=0, complete=False, warnings=[], rows=[], incomplete=[
            dict(net=n, why="missing or stale saved fill") for n in unresolved])
    try:
        # No path-based refill. Copy the mapping so an absent key does not
        # imply coverage, including for an overlapping copper plane.
        return screen(snapshot.board, {n:dict(layers) for n,layers in snapshot.fills.items()})
    except (ArithmeticError, GEOSException, ValueError) as exc:
        return dict(checked=0, complete=False, warnings=[], rows=[], incomplete=[dict(why=str(exc))])


def land_summary(assessment, limit):
    rows = sorted(assessment["rows"], key=lambda r:-r["entry_reflow"]["worst_abs_dt"])
    return dict(checked=assessment["checked"], complete=assessment["complete"],
                geometric_warnings=len(assessment["warnings"]), unavailable=len(assessment["incomplete"]),
                ramp_K_s=assessment.get("ramp_k_s"), ramp_source=assessment.get("ramp_source"),
                largest_imbalances=[dict(ref=r["ref"], pins=[[p["number"],p["exits_mm"][0]] for p in r["pads"]],
                    estimated_abs_delta_K=r["entry_reflow"]["worst_abs_dt"], warning=r["why"])
                    for r in rows[:limit or None]],
                coverage="Two-land SMD screen. Pins show first copper exit in mm. Check actual assembly process.")


def intent(snapshot, loads, checks):
    from .distribute import infer_compact
    from .guide import policy
    fixed = checks.get("preserve_nets", [])
    if "compact_nets" in checks:
        hypotheses = {}
        compact = checks["compact_nets"]
    else:
        hypotheses = infer_compact(snapshot, loads)
        compact = sorted(hypotheses)
    policy(snapshot, loads, fixed, compact)
    result = dict(preserve_nets=sorted(set(fixed)), compact_nets=sorted(set(compact)),
                  hypotheses=hypotheses, compact_declared="compact_nets" in checks,
                  checks_sha256=digest(checks))
    if "compact_widths" in checks:
        from .checks import roles
        roles(checks)
        result["compact_widths_sha256"] = digest(sorted(checks["compact_widths"]))
    if "return_trials" in checks:
        result["return_trials_sha256"] = digest(checks["return_trials"])
    if "layer_trials" in checks:
        result["layer_trials_sha256"] = digest(checks["layer_trials"])
    if "parts" in checks:
        result["parts_sha256"] = digest(checks["parts"])
    nodes = checks.get("switching",{}).get("nodes",{})
    active = {k:v for k,v in nodes.items() if v.get("explore_width") is True}
    if active:
        result["branch_widths_sha256"] = digest(active)
    paths = {k:v for k,v in nodes.items() if v.get("explore_path") is True}
    if paths:
        result["branch_paths_sha256"] = digest(paths)
    vias = {k:v for k,v in nodes.items() if v.get("explore_vias") is True}
    if vias:
        result["branch_vias_sha256"] = digest(vias)
    return result


def _binding(report):
    binding = {k:report.get(k) for k in (
        "board_sha256", "design_sha256", "fill_inputs_sha256", "loads_sha256",
        "checks_sha256", "solver_version")}
    if access_guard.bound_intent(report) is not None:
        binding["intent_sha256"] = report["inspect"]["intent_sha256"]
    return binding


def _identity(report, policy, item):
    return digest([_binding(report), policy, {k:v for k,v in item.items() if k!="id"}])[:16]


def build(snapshot, report, loads, policy, *, pitch, edit=None, automatic=True, loops=None, charge=None):
    """Trials are mutually exclusive children of the same saved board."""
    from .distribute import reuse_unions
    from haslam.route.land_balance import reuse_entries
    with reuse_unions(), reuse_entries():
        response = _build(snapshot,report,loads,policy,pitch=pitch,edit=edit,automatic=automatic,loops=loops,charge=charge)
        if automatic:
            from . import copper_followup
            response["followup"] = copper_followup.plan(snapshot, report, response, pitch)
        return response


def _build(snapshot,report,loads,policy,*,pitch,edit,automatic,loops,charge=None):
    from .distribute import propose
    from .refine import grow, project
    if policy.get("checks_sha256") != report.get("checks_sha256",digest({})):
        raise ValueError("the role policy must use the same check request as the report")
    if (report["loads_sha256"]!=digest(loads) or report["board_sha256"]!=snapshot.saved.board_sha256
            or report["fill_inputs_sha256"]!=digest(snapshot.saved.inputs)):
        raise ValueError("cannot propose on a different board, rule set or load case")
    options = dict(fixed=policy["preserve_nets"], compact=policy["compact_nets"])
    locked = {obj.net for group in (snapshot.board.tracks, snapshot.board.vias, snapshot.board.zones)
              for obj in group if obj.locked}
    solved = {n for n,r in report["results"].items() if "error" not in r}
    policy = dict(policy,editable_nets=sorted(solved-set(options["fixed"])-locked))
    response = dict(schema="haslam.review.assist/1", policy=policy, variants=[],
                    skipped={}, warnings=[], pending=[
                        "Confirm roles, permitted geometry, impedance and access.",
                        "Edit a separate copy, refill, check connectivity, protected geometry, masks and native DRC.",
                        "Compare actual copper, drop, loop, pickup, thermal relief and assembly with the parent."])
    if charge is not None:
        policy["charge_sha256"] = digest(charge)
        response["charge_request"] = charge
        probes = _probes(report, response)
        names = {n for p in probes for n in [p["net"], *p.get("victims", ()), *p.get("reference", ())]}
        if not names <= set(snapshot.board.nets):
            raise ValueError("unknown charge nets: " + ", ".join(sorted(names - set(snapshot.board.nets))))
    if "parts_sha256" in policy:
        parts = report.get("checks", {}).get("parts", {})
        failed = [ref for ref, row in parts.items() if "error" in row]
        if failed or digest({ref:r.get("expected") for ref,r in parts.items()}) != policy["parts_sha256"]:
            reason = "Resolve the requested part and pin checks" + (" for " + failed[0] if failed else "")
            response["skipped"]["all"] = reason
            response["warnings"].append(reason)
            return response
    request_intent = access_guard.bound_intent(report)
    if request_intent is not None:
        issues = access_guard.declared(report["inspect"]["preflight"])
        if issues:
            response["warnings"].append("Resolve board intent conflict: " + issues[0])
            response["skipped"]["all"] = issues[0]
            return response
    regions = access_guard.regions(request_intent)
    snapshot = access_guard.constrained(snapshot, regions)
    seen = set()

    def add(kind, request, **details):
        if not request or digest(request) in seen:
            return
        if regions:
            from .stage import access_conflicts
            blocked = access_conflicts(snapshot, request, regions)
            if blocked:
                reason = "board intent conflict: " + ", ".join(blocked)
                response["skipped"][kind] = reason
                if reason not in response["warnings"]:
                    response["warnings"].append(reason)
                return
        if locked or options["fixed"]:
            from .stage import protected_zone_conflicts
            affected = protected_zone_conflicts(snapshot, request, options["fixed"])
            if affected:
                response["skipped"][kind] = "protected fill may change on " + ", ".join(affected)
                return
        seen.add(digest(request))
        item = dict(kind=kind, edit=request, **details)
        if kind=="projected":
            # Screen the exact, admissible overlay. The other trials may
            # add different metal even when they originate from this edit.
            from .edit_preview import preview as screen_edit
            item.update(screen_edit(snapshot,request,policy["editable_nets"],policy=policy,report=report))
        item["id"] = _identity(report, policy, item)
        response["variants"].append(item)

    if edit is not None:
        from .edit_screen import evaluate
        try:
            response["preflight"] = evaluate(snapshot,edit,editable=solved,
                                             protected=options["fixed"],compact=options["compact"],
                                             preview_fill=True)
        except (ValueError, ArithmeticError) as exc:
            response["warnings"].append("Original edit screen unavailable. "+str(exc))
        result = project(snapshot, report, edit, **options)
        response["projection"] = {k:result[k] for k in ("edit_sha256", "changes")}
        response["projection"]["requested_operations"] = (sum(_counts(edit).values())
                                                         +len(edit.get("width",{})))
        if "compact_widths_sha256" in policy:
            from .compact_width import targets
            response["projection"]["compact_targets_mm"] = targets(snapshot,report,policy,edit)
        add("projected", result["alternative"], changes=len(result["changes"]))
    if automatic:
        # A projected designer request is a separate option. Build the standard
        # automatic menu from the same parent with its own reference edit.
        supplied = response["variants"][:]
        response["variants"].clear()
        distribution = propose(snapshot, loads, pitch=pitch, limit=None, _results=report["results"], **options)
        response["warnings"].extend(distribution.get("warnings", ()))
        response["skipped"].update(distribution.get("skipped", {}))
        if "errors" in distribution:
            response["errors"] = distribution["errors"]
        from .guarded import propose as shield
        shielded = shield(snapshot, loads, pitch=pitch, trials=distribution["trials"],
                          loops=loops, sensitive=policy["preserve_nets"], **options)
        response["projections"] = shielded["projections"]
        response["warnings"].extend(w for w in shielded["warnings"] if w not in response["warnings"])
        if shielded.get("errors"):
            response.setdefault("errors", {}).update(shielded["errors"])
        from .reinforce import propose as reinforce
        trials = shielded["trials"]+distribution["trials"]
        combined = reinforce(snapshot, loads, report=report, trials=trials, pitch=pitch, **options)
        response["skipped"].update(combined["skipped"])
        for trial in combined["trials"]:
            add(trial["kind"], trial["edit"], model=combined["model"],
                **{k:v for k,v in trial.items() if k not in ("edit","kind")})
        result = grow(snapshot, report, **options)
        add("joint", result["alternative"], changes=len(result["changes"]))
        for trial in trials:
            # A changed plane may move a protected return even with all its
            # saved outlines intact. Require remeasurement after refill.
            if set(trial.get("exposed_planes", ())) & set(policy["preserve_nets"]):
                response["warnings"].append(trial["kind"]+" omitted due to a protected plane")
                continue
            add(trial["kind"], dict(geometry=trial["geometry"]),
                **{k:v for k,v in trial.items() if k not in ("geometry","kind")})
        # Keep the old menu intact. Sample the switch-area trade on the
        # actual first proposal, with the same feed and return geometry.
        if options["compact"] and response["variants"]:
            from . import switch_area
            import shapely as sh
            first = response["variants"][0]
            if first.get("estimated_compact_added_mm2"):
                try:
                    for trial in switch_area.alternatives(snapshot,report,loads,first,options["compact"],pitch):
                        add(trial["kind"],trial["edit"],
                            **{k:v for k,v in trial.items() if k not in ("kind","edit")})
                except (ValueError,OverflowError,sh.errors.GEOSException) as exc:
                    response["skipped"]["switch_area"] = str(exc)
        blend = []
        # These are the independent RMS modes of this exact, unedited
        # parent. Do not carry them across requests or into child solves.
        drive_rows = {}
        if report.get("checks",{}).get("switching"):
            from . import commutate
            import shapely as sh
            try:
                request = supplied[0]["edit"] if supplied else None
                for trial in commutate.propose(snapshot,report,loads,policy,pitch,skipped=response["skipped"],
                                               proposal=request,drive_rows=drive_rows):
                    add(trial["kind"],trial["edit"],**{k:v for k,v in trial.items() if k not in ("kind","edit")})
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["pulse"] = str(exc)
                response["warnings"].append("Pulse trial unavailable. "+str(exc))
            # A blend can rank first on the screen. It must not displace
            # the automatic control it was built on, even for a two-slot
            # budget. Keep the no-edit branch ordering unchanged.
            variants = response["variants"]
            blend = [v for v in variants if v.get("corridors_from_edit")]
            variants[:] = [v for v in variants if not v.get("corridors_from_edit")]
            commutate.prioritize(variants)
            if "branch_paths_sha256" in policy:
                from .branch_path import propose as paths
                variants = response["variants"]
                first = len(variants)
                try:
                    for path in paths(snapshot,report,policy):
                        add(**path)
                except (ValueError,ArithmeticError,sh.errors.GEOSException) as exc:
                    response["skipped"]["branch-path"] = str(exc)
                if len(variants)>first:
                    variants.insert(min(2,first),variants.pop(first))
                else:
                    response["skipped"].setdefault("branch-path",
                        "No supported, unlocked two-terminal replacement passed the local checks.")
        if blend:
            response["variants"][1:1] = blend
        response["variants"][:0] = supplied
        # Keep the ordinary control and the leading proposal. Spend a
        # third slot avoiding a common-mode relief failure if available.
        menu = response["variants"]
        reserve = next((i for i,v in enumerate(menu) if v.get("thermal_reserve")),None)
        if reserve is not None and reserve>2:
            menu.insert(2,menu.pop(reserve))
        # Screen new transfer paths on a copy of each parent. Retain the
        # ordinary branch as a control. Report unavailable evidence.
        if menu:
            import shapely as sh
            from . import copper_hybrid
            try:
                for item in copper_hybrid.propose(snapshot, report, loads, policy, pitch,
                                                  variants=tuple(menu), edit=edit, drive_rows=drive_rows, loops=loops,
                                                  skipped=response["skipped"]):
                    add(**item)
                menu[:] = copper_hybrid.prioritize(menu)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["transfer"] = str(exc)
                response["warnings"].append("Parallel copper screen unavailable. " + str(exc))
        if "compact_widths_sha256" in policy:
            import shapely as sh
            from . import compact_width
            count = len(menu)
            try:
                if supplied:
                    for trial in compact_width.extend(snapshot,report,policy,response["projection"],supplied[0]):
                        add(**trial)
                for trial in compact_width.propose(snapshot,report,policy,response.get("projection",{})):
                    add(**trial)
                if len(menu)==count:
                    response["skipped"].setdefault("compact-width",
                        "No unambiguous loaded path with safe width headroom on the requested nodes.")
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["compact-width"] = str(exc)
        if "layer_trials_sha256" in policy:
            import shapely as sh
            from . import copper_layers
            try:
                trial = copper_layers.propose(snapshot,report,loads,policy,pitch,
                                              variants=tuple(menu),drive_rows=drive_rows)
                count = len(menu)
                add(**trial)
                if len(menu)==count:
                    response["skipped"].setdefault("contact-layers","Duplicates an earlier proposal.")
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["contact-layers"] = str(exc)
        if report.get("checks",{}).get("sense"):
            import shapely as sh
            from . import copper_taper
            try:
                for trial in copper_taper.propose(snapshot,report,loads,policy,pitch,
                                                   variants=tuple(menu),skipped=response["skipped"],
                                                   drive_rows=drive_rows):
                    add(**trial)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["contact-taper"] = str(exc)
        if "return_trials_sha256" in policy:
            import shapely as sh
            from . import copper_return
            try:
                for trial in copper_return.propose(snapshot,report,loads,policy,pitch,
                                                    variants=tuple(menu),skipped=response["skipped"],
                                                    drive_rows=drive_rows):
                    add(**trial)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["contact-return"] = str(exc)
        if edit and any(v.get("by",{}).get("kind")=="fill"
                        for v in response["projection"]["changes"] if v.get("by")):
            from . import refine
            base = supplied[0]["edit"] if supplied else {}
            parent = next((v["edit"] for v in menu if v.get("source")=="contact-transfer"
                           and preserves_projection(base,v["edit"])),base)
            try:
                candidate = refine.refill_trial(snapshot,report,policy,edit,parent)
                if candidate:
                    add(**candidate)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["refill-width"] = str(exc)
        if edit and edit.get("geometry",{}).get("tracks"):
            from . import refine
            parent = next((v["edit"] for v in menu if v["kind"]=="refill-width"),
                          supplied[0]["edit"] if supplied else {})
            try:
                candidate = refine.link_trial(snapshot,report,policy,edit,parent)
                if candidate:
                    add(**candidate)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["refill-links"] = str(exc)
        if charge is not None:
            import shapely as sh
            from . import copper_joint
            try:
                for trial in copper_joint.propose(snapshot, report, loads, policy, pitch, tuple(menu),
                                                  probes, response["skipped"], drive_rows):
                    add(**trial)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["exposure-width"] = str(exc)
        if menu:
            import shapely as sh
            from . import copper_optimize
            proposal = None
            try:
                proposal = copper_optimize.propose(snapshot, report, loads, policy, pitch,
                                                   tuple(menu), _probes(report, response), drive_rows)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                response["skipped"]["balanced-copper"] = str(exc)
            if charge is not None:
                from . import copper_guarded
                try:
                    controls = tuple(menu)
                    if proposal:
                        controls += (dict(kind=proposal["kind"], edit=proposal["request"]),)
                    guarded = copper_guarded.propose(snapshot, report, loads, policy, pitch,
                                                     controls, probes, drive_rows)
                    if guarded:
                        add(**guarded)
                except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                    response["skipped"]["guarded-copper"] = str(exc)
            if proposal:
                try:
                    add(**proposal)
                except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                    response["skipped"]["balanced-copper"] = str(exc)
        if "layer_trials_sha256" in policy:
            from . import copper_layers
            row=report.get("checks",{}).get("layer_trials",{}).get("permissions",{}).get("request")
            if isinstance(row,dict) and "inner_rails" in row:
                try:
                    count=len(menu)
                    for proposal in copper_layers.inner(snapshot,report,policy):
                        add(**proposal)
                    if count==len(menu):
                        response["skipped"].setdefault("inner-supply","No two eligible plane landings.")
                except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                    response["skipped"]["inner-supply"]=str(exc)
            if isinstance(row,dict) and "local_rails" in row:
                from . import copper_local
                try:
                    count = len(menu)
                    add(**copper_local.propose(snapshot,report,policy))
                    if len(menu)==count:
                        response["skipped"].setdefault("local-copper","Duplicates an earlier proposal.")
                except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                    response["skipped"]["local-copper"] = str(exc)
    return response


def _probes(report, data):
    """Bind the exact charge request to every trial identity, including stage."""
    from .charge_request import validate
    policy = data.get("policy", {})
    if "charge_sha256" not in policy and "charge_request" not in data:
        return ()
    if (not report.get("checks_sha256") or report["checks_sha256"] == digest({})
            or policy.get("checks_sha256") != report["checks_sha256"]):
        raise ValueError("charge assistance requires the original nonempty --checks")
    if "charge_request" not in data or policy.get("charge_sha256") != digest(data["charge_request"]):
        raise ValueError("missing or changed charge request")
    return validate(data["charge_request"])


def _counts(edit):
    counts = dict(resize=len(edit.get("tracks", {})))
    if edit.get("remove"):
        counts["remove"] = len(edit["remove"])
    counts.update({k:len(edit.get("geometry", {}).get(k, ())) for k in ("tracks", "vias", "pours")})
    return {k:v for k,v in counts.items() if v}


def request_status(data):
    """Separate the supplied edit from any alternatives, even on old reports."""
    info = data.get("projection")
    if info is None:
        return
    offered = next((v for v in data.get("variants",()) if v["kind"]=="projected"),None)
    notice = dict(status="not_offered",offered_operations=0,
                  message="The requested edit is unavailable. Keep the original. "
                          "Any automatic trial is a separate proposal.")
    if offered is not None:
        exact = digest(offered["edit"])==info["edit_sha256"]
        notice.update(status="as_requested" if exact else "adjusted",id=offered["id"],
                      offered_operations=sum(_counts(offered["edit"]).values()),
                      message="Original edit offered." if exact else
                      "A counterproposal is available. Check its changes and omissions before staging.")
    if "requested_operations" in info:
        notice["requested_operations"]=info["requested_operations"]
    changes = info.get("changes",[])
    if changes:
        notice.update(adjustment_count=len(changes),example=changes[0])
    elif "projected" in data.get("skipped",{}):
        notice["reason"]=data["skipped"]["projected"]
    if offered is None and data.get("variants"):
        first=data["variants"][0]
        notice["separate_trial"]=first["id"]
        if first.get("estimated_compact_added_mm2"):
            notice["first_trial_compact_area_change_mm2"]=first["estimated_compact_added_mm2"]
    return notice


def _estimate(report, item):
    """Whole-board probes only when the trial priced all directly affected nets."""
    import math
    delta = item.get("estimated_delta_W",{})
    drop = item.get("estimated_drop_V",{})
    nets = set(item.get("nets",())) | set(item.get("exposed_planes",()))
    info = {}
    if "bank_through_Hz" in item:
        info["bank_through_Hz"] = item["bank_through_Hz"]
    for term in ("pulse","charge","layout"):
        if "estimated_"+term+"_W" in item:
            info["estimated_"+term+"_uW"] = float(f"{item['estimated_'+term+'_W']*1e6:.6g}")
    area = item.get("estimated_compact_added_mm2",{})
    if area:
        info["estimated_compact_added_mm2"] = {k:float(f"{v:.5g}") if v is not None else None
                                               for k,v in area.items()}
    rx = report.get("results",{})
    if not rx or not nets or not nets <= rx.keys() or any("error" in r for r in rx.values()):
        return info
    if delta and nets <= delta.keys():
        value = math.fsum(r["loss_W"]+delta.get(n,0.) for n,r in rx.items())
        info["estimated_total_uW"] = float(f"{value*1e6:.6g}")
    if drop and nets <= drop.keys():
        worst = max(drop.get(n,r["drop_V"]) for n,r in rx.items())
        info["estimated_worst_mV"] = float(f"{worst*1e3:.6g}")
    return info


def preserves_projection(projection,child):
    """Verify retained operations only. New metal can still change a refill."""
    from collections import Counter
    if not projection or not child or projection.get("remove") or child.get("remove"):
        return False
    for key in ("tracks","width"):
        if any(child.get(key,{}).get(k)!=w for k,w in projection.get(key,{}).items()):
            return False
    if projection.get("width") and child.get("tracks",{}).keys()-projection.get("tracks",{}).keys():
        # A new per-track override could supersede a projected net width.
        return False
    before = projection.get("geometry",{})
    after = child.get("geometry",{})
    for key in ("tracks","vias"):
        if Counter(map(digest,before.get(key,())))-Counter(map(digest,after.get(key,()))):
            return False
    # Pour order is a physical priority. Extra rings may only follow the originals.
    rings = before.get("pours",[])
    if after.get("pours",[])[:len(rings)]!=rings:
        return False
    return bool(projection.get("width") or projection.get("tracks") or rings
                or before.get("tracks") or before.get("vias"))


def _choices(rows):
    """Small stable handles even when a preview omits most alternatives."""
    choices = {}
    for name, available in (
        ("reference", lambda r:"reference_forecast" in r),
        ("compact", lambda r:r.get("source")=="contact-compact"),
        ("designer", lambda r:r["kind"]=="projected"),
        ("designer_child", lambda r:r["origin"]=="derived"),
    ):
        first = next((r for r in rows if available(r)),None)
        if name=="designer_child":
            first = next((r for r in rows if r.get("relation")=="preserves_projection"),first)
        handle = choices[name] = dict(available=first is not None)
        if first is not None:
            handle.update({k:first[k] for k in ("id","slot","origin","parent_id","relation") if k in first})
            if "reference_forecast" in first:
                handle["method"] = first["reference_forecast"]["method"]
    return choices


def options(report):
    """Small trial table for deciding whether to explore another branch."""
    data = report.get("assist")
    if not data:
        raise ValueError("a trial list requires a saved --assist or --edit report")
    _probes(report, data)
    compact = set(data["policy"]["compact_nets"])
    balance = {v["parent_edit_sha256"]:v for v in data["variants"] if v.get("source")=="contact-reflow"}
    contrasts = {v["parent_edit_sha256"]:v for v in data["variants"] if v.get("source")=="contact-compact"}
    supplied = data.get("projection",{}).get("edit_sha256")
    variants = [(digest(v["edit"]),v) for v in data["variants"]]
    parents = {key:v["id"] for key,v in variants}
    projections = {key:v["edit"] for key,v in variants if v["kind"]=="projected"}
    rows = []
    for slot,(edit_key,item) in enumerate(variants,1):
        if _identity(report,data["policy"],item)!=item["id"]:
            raise ValueError("changed trial")
        origin = "automatic"
        if item["kind"]=="projected":
            origin = "designer" if edit_key==supplied else "projected"
        elif item.get("designer_edit") or item.get("corridors_from_edit"):
            origin = "derived"
        row = dict(id=item["id"],kind=item["kind"],slot=slot,origin=origin,counts=_counts(item["edit"]))
        if origin=="derived":
            prior = projections.get(item.get("parent_edit_sha256"))
            exact = item.get("designer_edit") and preserves_projection(prior,item["edit"])
            row["relation"] = "preserves_projection" if exact else "inspired_by_projection"
        if parent:=parents.get(item.get("parent_edit_sha256")):
            row["parent_id"] = parent
        if "transition_array" in item:
            row["additional_drills"] = item["transition_array"]
        for key in ("thermal_reserve","pulse_allocation","pulse_corridor",
                    "source","parent_edit_sha256","contact_screen_W","designer_edit","added_corridors",
                    "estimated_copper_rise_K","estimated_reflow","reflow_targets",
                    "switch_trade","switch_forecast","reference_forecast","layer_forecast","taper_forecast",
                    "return_forecast","coupling_forecast","allocation_forecast","guard_forecast","local_forecast"):
            if key in item:
                row[key] = item[key]
        if "edit_exposure" in item:
            from .edit_exposure import compact as compact_exposure
            row["edit_exposure"] = compact_exposure(item["edit_exposure"])
        if contrasts and (other:=contrasts.get(edit_key)):
            detail = other["switch_trade"]
            row["compact_alternative"] = dict(id=other["id"],net=detail["node"],
                                              added_mm2=_sig(detail["added_mm2"]),
                                              full_added_mm2=_sig(detail["full_added_mm2"]))
        if balance and (other:=balance.get(edit_key)):
            row["reflow_alternative"] = dict(id=other["id"],**other["estimated_reflow"]["after"])
            if "estimated_layout_W" in other and "estimated_layout_W" in item:
                change = (other["estimated_layout_W"]-item["estimated_layout_W"])*1.e6
                row["reflow_alternative"]["layout_change_uW"] = float(f"{change:.6g}")
            elif "estimated_delta_W" in other and "estimated_delta_W" in item:
                change = sum(other["estimated_delta_W"].values())-sum(item["estimated_delta_W"].values())
                row["reflow_alternative"]["probe_change_uW"] = float(f"{change*1.e6:.6g}")
        if "corridors_from_edit" in item:
            row["corridors_from_edit"] = item["corridors_from_edit"]
        additions = item["edit"].get("geometry",{})
        changed = {x["net"] for key in ("tracks","vias","pours") for x in additions.get(key,[])}
        if item["kind"] in ("compact-width","compact-extension"):
            row["profile"] = item["profile"]
            changed.update(item["compact_nodes"])
            row["scope"] = ("Widen existing current paths only. Edge rate and switching cost unknown. "
                            "Compare actual exposed metal, field coupling and displaced returns after refill.")
        if "branch" in item:
            changed.add(item["branch"]["net"])
            row["branch"] = item["branch"]
            row["scope"] = "Permitted widened power branch. Verify node area, capacitance and return after refill."
            if item["kind"]=="branch-flare":
                row["scope"] = ("Wider centerline and a pour inside the original switch hull. "
                                "Check both the neck and the added displacement current after refill.")
            if item["kind"]=="branch-vias":
                row["scope"] = ("Parallel transition at current-carrying crossings. Verify barrel sharing, "
                                "mask, return, charge and pickup on this saved copy.")
            if item["kind"]=="branch-path":
                row["scope"] = ("Full branch replacement on a copy. Review all removals, tap, drill and "
                                "clearance, then refill, check connectivity and remeasure switched copper.")
        if compact & changed:
            row["compact_additions"] = sorted(compact & changed)
        if item["kind"] in ("refill-width","refill-links"):
            row["scope"] = ("Refill required. Check connectivity and remeasure every affected "
                            "return, loss, coupling and heat against the original.")
        if item.get("exposed_planes"):
            row["exposed_planes"] = item["exposed_planes"]
        row.update(_estimate(report,item))
        rows.append(row)
    choices = _choices(rows)
    allocated = next((r for r in rows if "allocation_forecast" in r), None)
    if allocated:
        choices["balanced"] = dict(available=True, id=allocated["id"], slot=allocated["slot"],
                                   **allocated["allocation_forecast"])
    if "charge_sha256" in data["policy"]:
        guarded = next((r for r in rows if "guard_forecast" in r), None)
        if guarded:
            choices["guarded"] = dict(available=True, id=guarded["id"], slot=guarded["slot"],
                                      **guarded["guard_forecast"])
        elif "guarded-copper" in data.get("skipped", {}):
            choices["guarded"] = dict(available=False, reason=data["skipped"]["guarded-copper"])
        extra = [r for r in rows if r["kind"] == "exposure-width"]
        handle = choices["coupling"] = dict(available=bool(extra))
        if extra:
            handle.update({k:extra[0][k] for k in ("id","slot","origin","parent_id") if k in extra[0]})
            handle["profiles"] = {r["coupling_forecast"]["profile"]:
                                  {k:r[k] for k in ("id","estimated_total_uW") if k in r}
                                  for r in extra}
            handle["verify"] = "Compare saved loss and named receiver charge after refill."
        else:
            handle["reason"] = next((v for k,v in data.get("skipped",{}).items()
                                     if k.startswith("exposure-width")),
                                    "No distinct supported source growth. Keep the original for comparison.")
    if report.get("checks",{}).get("sense"):
        extra = [r for r in rows if r.get("source")=="contact-taper"]
        handle = choices["taper"] = dict(available=bool(extra))
        if extra:
            handle.update({k:extra[0][k] for k in ("id","slot","origin","parent_id") if k in extra[0]})
            handle["profile"] = extra[0]["taper_forecast"]["profile"]
            handle["count"] = len(extra)
        else:
            missing = data.get("skipped",{})
            handle["reason"] = next((v for k,v in missing.items() if k.startswith("contact-taper")),
                                     missing.get("all","No supported alternative on the editable rails."))
    if "compact_widths_sha256" in data["policy"]:
        enabled = [r for r in rows if r["kind"] in ("compact-width","compact-extension")]
        handle = choices["compact_widths"] = dict(available=bool(enabled), count=len(enabled))
        if enabled:
            handle.update({k:enabled[0][k] for k in ("id","slot","profile","scope")})
        else:
            handle["reason"] = data["skipped"].get("compact-width","Run automatic assistance for this option.")
    if "return_trials_sha256" in data["policy"]:
        extra = [r for r in rows if r.get("source")=="contact-return"]
        handle = choices["return_plane"] = dict(available=bool(extra),count=len(extra))
        if extra:
            handle.update({k:extra[0][k] for k in ("id","slot","origin","parent_id") if k in extra[0]})
            handle.update({k:extra[0]["return_forecast"][k] for k in ("profile","loop","common_net","layer")})
        else:
            missing = data.get("skipped",{})
            handle["reason"] = next((v for k,v in missing.items() if k.startswith("contact-return")),
                                     missing.get("all","No new paired copper was available."))
    if "layer_trials_sha256" in data["policy"]:
        first = next((r for r in rows if r.get("source")=="contact-layers"),None)
        handle = choices["layers"] = dict(experimental=True,available=first is not None)
        if first is not None:
            handle.update({k:first[k] for k in ("id","slot","origin","parent_id","additional_drills") if k in first})
            handle.update({k:first["layer_forecast"][k] for k in ("plane_displacement_mm2","risk")})
        else:
            skipped = data["skipped"]
            handle["reason"] = skipped.get("contact-layers",skipped.get("all","Run automatic assistance for this option."))
        local = next((r for r in rows if r.get("kind")=="local-copper"),None)
        if local:
            choices["local"] = dict(experimental=True,available=True,id=local["id"],slot=local["slot"],
                                    **local["local_forecast"])
        elif "local-copper" in data["skipped"]:
            choices["local"] = dict(experimental=True,available=False,reason=data["skipped"]["local-copper"])
    from .trial_order import independent_offers, order
    notice=request_status(data)
    return dict(schema="haslam.review.options/1",board_sha256=report["board_sha256"],trials=rows,
                **({"requested_edit":notice} if notice else {}),
                **({"followup":data["followup"]} if "followup" in data else {}),
                independent_offers=independent_offers(rows),
                planned_tests=order(rows,edits={v['id']:v['edit'] for _,v in variants}),
                copper_choices=choices,
                scope="One parent. Provisional sheet estimates before native refill. Missing figures are unknown. "
                      "Recheck return planes, loops, drop, coupling, land balance and DRC on each realized board.")


def preview(report, limit=5):
    """One trial to start, plus small handles for alternatives."""
    data = report["assist"]
    out = {k:v for k,v in data.items() if k not in (
        "variants","projection","projections","skipped","schema")}
    out["omitted_trials"] = len(data["skipped"])
    out["policy"] = {k:v for k,v in data["policy"].items() if k!="checks_sha256"}
    if "projection" in data:
        changes = data["projection"]["changes"]
        out.update(adjustments=changes[:limit or None], adjustment_count=len(changes))
    menu = options(report)
    if "requested_edit" in menu:
        out["requested_edit"]=menu["requested_edit"]
    out["copper_choices"] = menu["copper_choices"]
    rows = menu["trials"]
    if rows and data["variants"][0].get("nets"):
        rows[0]["nets"] = data["variants"][0]["nets"]
    if rows and rows[0].get("compact_additions"):
        fallback = next((row for row in rows[1:] if not row.get("compact_additions")
                         and not row.get("exposed_planes")),None)
        if fallback:
            rows[0]["without_compact_additions"] = {k:fallback[k] for k in ("id","kind")}
        high = rows[0].get("estimated_compact_added_mm2",{})
        def between(row):
            areas = row.get("estimated_compact_added_mm2",{})
            return (row["kind"] in ("switch-follow","switch-bridge") and
                    "estimated_total_uW" in row and high.keys()==areas.keys() and
                    all(v is not None and high[k] is not None and v<=high[k] for k,v in areas.items()) and
                    0<sum(areas.values())<sum(high.values()))
        middle = min((r for r in rows if between(r)), default=None,
                     key=lambda r:r["estimated_total_uW"])
        if middle:
            rows[0]["limited_compact_additions"] = {k:middle[k] for k in (
                "id","kind","estimated_total_uW","estimated_compact_added_mm2")}
        rows[0]["verify"] = "Compare switch area, return and coupling after refill."
    if rows and "estimated_delta_W" in data["variants"][0]:
        first = data["variants"][0]
        rows[0].update(estimated_delta_W={n:float(f"{v:.5g}") for n,v in first["estimated_delta_W"].items()},
                       model=first.get("model","Temporary sheet screen. Native refill required."))
    if not limit:
        out["trials"] = rows
    out.update(try_first=rows[0] if rows else None, alternative_count=max(0,len(rows)-1),
               alternatives=[(r["id"],r["kind"]) for r in rows[1:limit or None]],
               scope="Separate trials only. Keep the parent. Expand one ID with --report FILE --variant ID.")
    return out


def expand(report, key):
    """Detect edits or cross-board handoffs before sending to a trusted host."""
    data = report.get("assist", {})
    _probes(report, data)
    items = [r for r in data.get("variants", ()) if r.get("id")==key]
    if len(items)!=1 or _identity(report, data["policy"], items[0])!=key:
        raise ValueError("unknown, duplicate or changed variant")
    return dict(schema="haslam.review.variant/1", **_binding(report), policy=data["policy"],
                trial=items[0], pending=data["pending"])


def settle(snapshot, spec, loads, preserve_nets):
    from .settle import propose
    if (not isinstance(spec, dict) or spec.keys()-{"requested", "fixed", "drive", "limit", "pair_access"}
            or type(spec.get("pair_access", False)) is not bool):
        raise ValueError("settle accepts requested, fixed, drive, limit and optional boolean pair_access")
    fixed = spec.get("fixed", [])
    refs = {f.ref for f in snapshot.board.footprints}
    if not isinstance(fixed, list) or not all(isinstance(x, str) and x in refs for x in fixed):
        raise ValueError("fixed must list known references")
    if any(n not in snapshot.board.nets for n in preserve_nets):
        raise ValueError("unknown preserved net")
    drive = spec.get("drive", [])
    result = propose(snapshot, spec.get("requested", {}), fixed=fixed, drive=drive,
                     limit=spec.get("limit", 3), loads=loads, preserve_nets=preserve_nets)
    if spec.get("pair_access"):
        from .pair_access import assess
        result["saved_pair_access"] = assess(snapshot, loads=loads, drive=drive,
                                             fixed=fixed, preserve_nets=preserve_nets)
    return result
