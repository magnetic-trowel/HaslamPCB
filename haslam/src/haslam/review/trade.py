# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, comparable decision records for an editor's independently checked branches."""
from .anchors import mounting
from collections import defaultdict
import math

from .frontier import _dominates, intent_issues
from .summary import contact_limits, digest, uncertain_refinement


def exposure(snapshot, compact, *, opposite=None):
    """Adjacent faces only. Keep area and estimated capacitance separate."""
    import shapely as sh
    if not compact:
        return {}
    from .fills import drill_mask
    clip = drill_mask(snapshot)
    stack = snapshot.board.stackup
    metal = defaultdict(list)
    for layer,items in snapshot._shapes.items():
        for n,g,_ in items:
            metal[n,layer].append(g)
    rows = {}
    for net in sorted(compact):
        area, facing = {}, []
        for i,layer in enumerate(stack.copper):
            if (net,layer) not in metal:
                continue
            face = clip(layer,sh.union_all(metal[net,layer]))
            area[layer] = face.area
            for j in (i-1,i+1):
                if not 0<=j<len(stack.copper):
                    continue
                k = min(i,j)
                h,er = stack.gaps[k],stack.er[k]
                for (n,l),shapes in metal.items():
                    if n==net or l!=stack.copper[j] or (opposite is not None and n not in opposite):
                        continue
                    near = [g for g in shapes if g.intersects(face)]
                    overlap = face.intersection(clip(l,sh.union_all(near))).area if near else 0
                    if overlap:
                        cap = (.0088541878128*overlap*er/h if h and h>0 and er and er>=1 else None)
                        facing.append(dict(layer=layer, opposite=l, net=n, mm2=overlap, plate_pF=cap))
        if not area:
            rows[net] = dict(error="no compact copper")
            continue
        rows[net] = dict(area_mm2=math.fsum(area.values()), by_layer_mm2=area,
                         overlap_mm2=math.fsum(x["mm2"] for x in facing), facing=facing,
                         plate_pF=math.fsum(x["plate_pF"] for x in facing)
                         if all(x["plate_pF"] is not None for x in facing) else None)
    return rows


def _opposite(faces):
    """Sum adjacent faces by the net actually facing the switching copper."""
    by_net = defaultdict(list)
    for face in faces:
        by_net[face["net"]].append(face)
    return {net:dict(mm2=math.fsum(x["mm2"] for x in rows),
                     pF=math.fsum(x["plate_pF"] for x in rows)
                     if all(x["plate_pF"] is not None for x in rows) else None)
            for net,rows in sorted(by_net.items())}


def _facing_axes(records):
    """Equal total overlap can conceal a new victim. Only fill observed zeros.

    Compare across the union of adjacent victims. An empty opposing face
    is measured zero direct overlap. An unavailable switch surface or a
    missing dielectric for a nonempty overlap is unknown. Copy on write,
    since a record can be compared in several different portfolios.
    """
    pairs = sorted({(n,v) for r in records.values() for n,faces in r.get("facing",{}).items()
                    for v in faces})
    derived = ("facing_mm2/","facing_pF/")
    if not pairs and not any(any(k.startswith(derived) for k in (*r["samples"],*r["missing"]))
                             for r in records.values()):
        return records
    def escape(name):
        return name.replace("~","~0").replace("/","~1")
    result = {}
    for name,row in records.items():
        # A second comparison may have fewer victims, new missing
        # dielectric data, or different combinations of measured faces.
        # Do not carry derived zeros or stale measurements across groups.
        samples = {k:v for k,v in row["samples"].items() if not k.startswith(derived)}
        missing = {k for k in row["missing"] if not k.startswith(derived)}
        for net,victim in pairs:
            suffix = "/"+escape(net)+"/"+escape(victim)
            measured = row.get("facing",{}).get(net)
            values = {} if measured is None else measured.get(victim,dict(mm2=0.,pF=0.))
            for unit in ("mm2","pF"):
                key = "facing_"+unit+suffix
                if values.get(unit) is None:
                    missing.add(key)
                else:
                    samples[key] = [values[unit]]
        result[name] = dict(row,samples=samples,missing=sorted(missing))
    return result


def fixed_drawing(snapshot):
    """Keep drawing geometry, layer and electrical ownership through external routing."""
    areas = [("",layer,g.normalize().wkb_hex)
             for layer,shapes in snapshot.saved.artwork.items() for g in shapes]
    areas.extend((net,layer,g.normalize().wkb_hex)
                 for net,layers in snapshot.board.copper.items()
                 for layer,shapes in layers.items() for g in shapes)
    return sorted(areas)


def preserved(snapshot, fixed, *, from_blank=False):
    """Bind edits to actual protected geometry, not just existing net names.

    Routing locks reserve their whole net, as for trial generation. Compare
    saved fill polygons independently of zone IDs and serialization order.
    Footprint-owned keepouts legitimately move with unlocked components.
    """
    b = snapshot.board
    copper = (b.tracks, b.vias, b.zones)
    # A validated blank contains no locked copper. A new autorouter lock
    # belongs to that drawing alone. It still protects any subsequent edit.
    keep = set(fixed)
    if not from_blank:
        keep.update(item.net for items in copper for item in items if item.locked)
    def shape(g):
        return g.normalize().wkb_hex
    def primitive(item):
        data = item.to_dict()
        data.pop("uuid",None)
        if hasattr(item,"outline"):
            data["outline"] = shape(item.outline)
        return digest(data)
    poses = sorted((f.ref,f.x,f.y,f.rot,f.side) for f in b.footprints if f.locked or mounting(f))
    areas = sorted(primitive(k) for k in b.keepouts if not k.footprint)
    paths = sorted(primitive(obj) for items in copper for obj in items if obj.net in keep)
    contacts = sorted((net,terminal,shape(g),sorted(layers))
                      for net in keep for terminal,g,layers in snapshot.pads.get(net,()))
    fills = sorted((net,layer,shape(g)) for net in keep
                   for layer,geoms in snapshot.fills.get(net,{}).items() for g in geoms)
    data = [sorted(keep), poses, areas, paths, contacts, fills]
    # Preserve existing signatures for designs with no such drawings.
    if drawing:=fixed_drawing(snapshot):
        data.append(drawing)
    return digest(data)


def _pair(row, metric):
    other = row.get("refinement", {})
    from .summary import unresolved_drive
    blocked = unresolved_drive if metric in ("drive_area_mm2","drive_resistance_ohm","drive_copper_nH") else uncertain_refinement
    if "error" in row or blocked(other):
        return None
    x, y = row.get(metric), other.get(metric)
    if (not all(type(v) in (int,float) and math.isfinite(v) for v in (x,y))
            or x*y<0 or not row.get("pitch_mm") or other.get("pitch_mm")!=row["pitch_mm"]/2):
        return None
    return [abs(x),abs(y)]


def record(report):
    """Use complete physical axes. No imputation on missing or repeated grids."""
    from .returns import concerns
    c = report["connectivity"]
    pins = {n:sorted(k for g in groups for k in g) for n,groups in c["terminal_groups"].items()}
    pitch = {n:r.get("pitch_mm") for n,r in report["results"].items()}
    signature = digest([report.get(k) for k in ("design_sha256","solver_version","assumptions",
                        "loads_sha256","checks_sha256","preserved_sha256")]+[pins,pitch])
    if "intent" in report:
        signature = digest([signature,report["intent"]])
    issues = list(intent_issues(report))
    if not report.get("design_sha256") or not report.get("results"):
        issues.append("missing design or loads")
    from .net_tie import contact_holds
    for name in ("split_nets","possible_shorts","refill_required"):
        if c[name]:
            issues.extend(contact_holds(c) if name == "possible_shorts" else (name,))
    incomplete = [z for z in report["zone_layers"] if z["status"]!="saved_unverified"]
    if incomplete:
        issues.append("incomplete saved fills")
        issues.extend(f"{z['status']} fill on {z.get('net') or '(no net)'} {z.get('layer','?')} zone {z.get('id','?')}"
                      for z in incomplete)
    for section,group in report.get("checks",{}).items():
        for key,row in group.items():
            if "error" in row:
                issues.append(f"unresolved check {section}/{key} — {row['error']}")
    axes, missing, signed = {}, [], {}
    disputed, enclosure = {}, {}
    for n,r in sorted(report["results"].items()):
        if r.get("refinement",{}).get("same_mesh"):
            issues.append("repeated mesh on "+n+". Start one pitch coarser and use --portfolio with --refine.")
        for metric in ("loss_W","drop_V","rise_K"):
            if metric=="rise_K" and not report["assumptions"].get("effective_film_W_m2K"):
                continue
            key = metric+"/"+n
            sample = _pair(r,metric)
            if sample is None:
                issues.append("unresolved "+key)
            else:
                axes[key] = sample
    nets = report["results"]
    if not issues:
        axes["probe_W"] = [math.fsum(axes["loss_W/"+n][j] for n in nets) for j in (0,1)]
        axes["max_drop_V"] = [max(axes["drop_V/"+n][j] for n in nets) for j in (0,1)]
    taps = {}
    for name,row in report.get("checks",{}).get("sense",{}).items():
        if "error" in row:
            continue
        sample = _pair(row,"sense_V")
        if sample is None:
            issues.append("unresolved sense measurement or polarity on "+name)
            fine = row.get("refinement",{})
            if fine.get("sign_reversal") and "sense_V" in fine:
                disputed["sense_V/"+name] = [row["sense_V"],fine["sense_V"]]
            continue
        key = "sense_V/"+name
        axes[key] = sample
        signed[key] = [row["sense_V"],row["refinement"]["sense_V"]]
        taps[name] = {k:row[k] for k in ("net","positive","negative")}
    links = {}
    for k,row in report.get("checks",{}).get("loops",{}).items():
        fine = row.get("refinement",{})
        if "error" in fine:
            issues.append(f"finer loop on {k} failed — {fine['error']}")
        elif fine.get("sign_reversal") or any(
                m in row and m in fine and row[m]*fine[m]<0
                for m in ("mutual_nH","shared_ohm","magnetic_V","shared_V")):
            issues.append("coupling polarity reversed on "+k)
            for m in ("mutual_nH","magnetic_V","shared_ohm","shared_V"):
                if m in row and m in fine:
                    disputed[m+"/"+k]=[v for s in (row,fine) for v in s.get("kernel_intervals",{}).get(m,[s[m]])]
        if row.get("unverified_links"):
            links[k] = row["unverified_links"]
            missing.append("external_links/"+k)
        if row.get("drive_copper_error") or ("drive_copper_nH" in fine and "drive_copper_nH" not in row):
            missing.append("drive_copper_nH/"+k)
        if row.get("copper_partial_error") or ("copper_partial_nH" in fine and "copper_partial_nH" not in row):
            missing.append("copper_partial_nH/"+k)
        for m in ("drive_area_mm2","drive_resistance_ohm","drive_copper_nH","mutual_nH","copper_partial_nH","magnetic_V","shared_ohm","shared_V"):
            if m not in row:
                continue
            key = m+"/"+k
            sample = None if k in links else _pair(row,m)
            if m=="copper_partial_nH":
                raw = [v for s in (row,fine) if m in s for v in s.get("kernel_intervals",{}).get(m,[s[m]])]
                if min(raw)<0<max(raw):
                    disputed[key]=raw
                    sample=None
            if sample is None:
                missing.append(key)
            else:
                axes[key] = sample
                for s in (row,fine):
                    if m in s.get("kernel_intervals",{}):
                        enclosure.setdefault(key,[]).extend(map(abs,s["kernel_intervals"][m]))
                if m in ("mutual_nH","copper_partial_nH","shared_ohm","magnetic_V","shared_V"):
                    signed[key] = [row[m],row["refinement"][m]]
    if "switching" in report.get("checks", {}):
        from .switching import record as switch_record
        switch_record(report, axes, issues, missing)
    if heat := report.get("checks",{}).get("heat"):
        from .heat import record as heat_record
        heat_record(heat["board"],axes,issues,missing)
        board_heat = heat["board"]
        if "pin_sharing" in board_heat and "board_rise_K" in axes:
            from .heat_sharing import enclose
            enclose([board_heat,board_heat["refinement"]],enclosure,issues)
    return_concerns = {}
    for k,row in report.get("checks",{}).get("returns",{}).items():
        flags = concerns(row)
        if flags:
            return_concerns[k] = flags
        if flags.get("unverified"):
            missing.append("uncovered_mm/"+k)
        else:
            axes["uncovered_mm/"+k] = [row["uncovered_mm"]]
    for n,r in sorted(report["exposure"].items()):
        for m in ("area_mm2","overlap_mm2","plate_pF"):
            if r.get(m) is not None:
                axes[m+"/"+n] = [r[m]]
            else:
                missing.append(m+"/"+n)
    lands = report["lands"]
    if lands["complete"]:
        axes["land_delta_K"] = [max(r["entry_reflow"]["worst_abs_dt"] for r in lands["rows"])]
        axes["land_warnings"] = [len(lands["warnings"])]
    elif lands["checked"] or lands["incomplete"]:
        missing.append("land balance")
    result = dict(board_sha256=report["board_sha256"], signature=signature, samples=axes,
                  signed=signed, issues=issues, missing=sorted(missing), conditional_nets=c["conditional_nets"],
                  lands_checked=lands["checked"], land_warnings=[r["ref"] for r in lands["warnings"]])
    if heat and "through_contacts" in heat["board"]:
        from .heat_contacts import attach
        attach(result,heat["board"])
    sensitive = [k for k,row in report.get("checks",{}).get("loops",{}).items()
                 if row.get("closure_sensitive") or row.get("refinement",{}).get("closure_sensitive")]
    if sensitive:
        result["closure_sensitive"] = sorted(sensitive)
    if disputed:
        result["unresolved_signed"] = disputed
    if enclosure:
        result["grid_samples"] = enclosure
    if c.get("fill_precision"):
        from .readback import precision_notice
        precision_notice(report,result)
        # Include grid variants in ranges only. Keep primary and refined
        # saved-copper samples in order for nominal reporting.
        extra = result.setdefault("grid_samples",{})
        for net,row in nets.items():
            for sample in (row,row.get("refinement",{})):
                for axis in ("drop_V","loss_W","rise_K"):
                    value = sample.get("grid_check",{}).get(axis)
                    if value is not None:
                        extra.setdefault(axis+"/"+net,[]).append(value)
    from .crowding import attach
    attach(result,nets)
    if links:
        result["unverified_links"] = links
    from .neighbors import unpaired
    if drives := unpaired(report):
        result["drive_without_receiver"] = drives
    if taps:
        from .layout_feedback import tap_role
        result["sense"] = taps
        roles = {key:r for key,spec in taps.items()
                 if (r:=tap_role(nets.get(spec["net"],{}),spec))}
        if roles:
            result["tap_roles"] = roles
        if branches := {k:v["one_port"] for k,v in report["checks"]["sense"].items()
                        if "one_port" in v}:
            result["ideal_branches"] = branches
    if report.get("checks",{}).get("contacts"):
        from .contacts import attach as contacts
        contacts(report,result)
    if report.get("neighbors") and not incomplete:
        result["neighbors"] = report["neighbors"]
    if report.get("checks",{}).get("switching") and not issues:
        from .switching import capture
        result["switching_evidence"] = capture(report)
    if "refill_evidence" in report:
        result["refill_evidence"]=report["refill_evidence"]
    if limits:=contact_limits(report):
        result["contact_limits"] = limits
    if report["exposure"]:
        result["facing"] = {net:_opposite(row["facing"]) for net,row in report["exposure"].items()
                            if "facing" in row and "error" not in row and not incomplete}
    result["build"] = {k:report["assumptions"][k] for k in ("stackup","copper_source","copper_mm",
                       "copper_C","via_plating_mm","effective_film_W_m2K")
                       if k in report["assumptions"]}
    if return_concerns:
        result["return_concerns"] = return_concerns
    if report.get("teardrops"):
        result["teardrops"] = {k:report["teardrops"][k] for k in
                               ("enabled_items","generated_zones","generated_with_fill") if k in report["teardrops"]}
    return result


def measure(snapshot, loads, checks, pitch, film=None, *, request=None):
    from .neighbors import watch
    from .__main__ import inspect
    from .assist import intent, lands
    from .checks import analyze, sense_ports
    policy = intent(snapshot,loads,checks)
    report = inspect(snapshot,loads,pitch=pitch,refine=True,film=film,fixed=policy["preserve_nets"],
                     taps=sense_ports(checks))
    if request is not None:
        from .access_guard import conflicts
        report["intent"] = request
        report["intent_conflicts"] = conflicts(snapshot,request,loads=loads)
    if checks:
        report["checks"] = analyze(snapshot, checks, pitch, True,results=report["results"])
    report["checks_sha256"] = digest(checks)
    report["exposure"] = exposure(snapshot,policy["compact_nets"])
    report["neighbors"] = watch(snapshot,loads,report,policy["compact_nets"])
    report["lands"] = lands(snapshot)
    return report


def _range(v):
    return [min(v), max(v)]


def interval(record, axis):
    """Avoid error cancellation between feed and return or between two sinks.

    Keep actual simultaneous samples separately. Extrema of per-net samples
    are a sensitivity check, not a guarantee of numerical accuracy.
    """
    axes = record["samples"]
    if axis.startswith("alternate_layout_W/"):
        pulse = axis.replace("alternate_layout_W/","alternate_pulse_W/",1)
        parts = ["probe_W",pulse,*(k for k in axes if k.startswith("charge_W/"))]
        if len(parts)==3 and all(k in axes for k in parts):
            return [math.fsum(interval(record,k)[j] for k in parts) for j in (0,1)]
    if axis in ("linked_layout_W","bank_layout_band_W"):
        pulse = "linked_pulse_W/" if axis=="linked_layout_W" else "bank_copper_band_W/"
        parts = ["probe_W",*(k for k in axes if k.startswith(("charge_W/",pulse)))]
        if len(parts)==3 and all(k in axes for k in parts):
            return [math.fsum(interval(record,k)[j] for k in parts) for j in (0,1)]
    if axis=="layout_W" or axis.startswith("switching_W/"):
        # The DC sheet and electrostatic meshes are independent. A
        # cancellation at the same refinement index is not convergence.
        if axis=="layout_W":
            parts = ["probe_W", *(k for k in axes if k.startswith("switching_W/"))]
        else:
            net = axis.split("/",1)[1]
            parts = ["pulse_W/"+net,"charge_W/"+net]
        if len(parts)==2 and all(k in axes for k in parts):
            return [math.fsum(interval(record,k)[j] for k in parts) for j in (0,1)]
    if axis in ("probe_W","max_drop_V"):
        prefix, combine = ("loss_W/",math.fsum) if axis=="probe_W" else ("drop_V/",max)
        values = [interval(record,m) for m in axes if m.startswith(prefix)]
        if values:
            return [combine(op(v) for v in values) for op in (min,max)]
    return _range([*axes[axis],*record.get("grid_samples",{}).get(axis,())])


def _changed_signs(a, b):
    x,y = a.get("signed",{}),b.get("signed",{})
    return sorted(k for k in x.keys() & y.keys() if min(x[k]+y[k])<0<max(x[k]+y[k]))


def direction(values, baseline):
    if max(values)<min(baseline):
        return "lower"
    if min(values)>max(baseline):
        return "higher"
    return "same" if values==baseline else "overlap"


def rank(records, baseline, *, prefer="probe_W", independent=False):
    """Offer one provisional minimum, retain every trade and all unresolved rows."""
    if not isinstance(baseline,str) or baseline not in records:
        raise ValueError("name the unchanged baseline in boards")
    if not isinstance(prefer,str) or not prefer:
        raise ValueError("prefer must name a reported axis")
    base = records[baseline]
    blocked = {k:r["issues"] for k,r in records.items() if r["issues"]}
    for name,r in records.items():
        if r["signature"]!=base["signature"]:
            reason = ("protected geometry changed" if r.get("protected_changes") else
                      "design, protected geometry, operating case, pins or mesh settings changed")
            blocked[name] = [reason,*blocked.get(name,())]
    if baseline in blocked:
        for name in records:
            blocked.setdefault(name, ["unchanged baseline unresolved"])
    eligible = _facing_axes({k:v for k,v in records.items() if k not in blocked})
    records = {**records, **eligible}
    base = records[baseline]
    axes = sorted(set.intersection(*(set(r["samples"]) for r in eligible.values()))) if eligible else []
    if eligible and prefer not in axes:
        raise ValueError("preferred axis is unavailable or unmatched")
    all_axes = set().union(*(r["samples"] for r in eligible.values()))
    missing = sorted(all_axes.difference(axes).union(*(set(r["missing"]) for r in eligible.values())))
    bounds = {k:[interval(r,m) for m in axes] for k,r in eligible.items()}
    dominated = {k:[p for p,b in bounds.items() if p!=k and _dominates(b,a)] for k,a in bounds.items()}
    # A missing axis on C cannot undo A's dominance over B. Only prune
    # fully observed pairs with compatible polarity on all requested axes.
    complete = {k:[interval(r,m) for m in sorted(all_axes)] for k,r in eligible.items()
                if not r["missing"] and not r.get("fill_precision") and all_axes==r["samples"].keys()}
    contact_study = any("through_contacts" in r for r in eligible.values())
    if contact_study:
        from .heat_contacts import preserves
    dropped = {k:[p for p,b in complete.items() if p!=k and _dominates(b,a) and
                  (not contact_study or preserves(eligible[p],eligible[k])) and
                  not _changed_signs(eligible[p],eligible[k])] for k,a in complete.items()}
    front = sorted(k for k in eligible if not dropped.get(k))
    result = dict(schema="haslam.review.choices/1",baseline=baseline,prefer=prefer,
                  recommended=None,frontier=front,unresolved=blocked,axes=axes,missing=missing,
                  dominated_on_common_axes=dominated,records=records,
                  dominated_by={k:v for k,v in dropped.items() if v},
                  coverage="Saved geometry screen. Verify roles, native refill, rules, access and assembly. "
                           "Adjacent-face plate proxy excludes fringing. Mesh samples are not error bounds.")
    if not front:
        return result
    ref = base["samples"]
    def order(k):
        x = records[k]["samples"][prefer]
        tie = records[k]["board_sha256"] if independent else k!=baseline
        return interval(records[k],prefer)[1],max(x),x[-1],tie,k
    # Missing diagnostics are never a reason to win a default recommendation.
    comparable = [k for k in front if ref.keys() <= records[k]["samples"].keys()
                  and set(records[k]["missing"]) <= set(base["missing"])]
    best = min(comparable,key=order)
    if not independent and baseline in front and direction(interval(records[best],prefer),interval(base,prefer))!="lower":
        best = baseline
    if (contact_study and not independent and best != baseline and baseline in front and
            (prefer == "board_rise_K" or prefer.startswith("contact_rise_K/")) and
            not preserves(records[best],base,prefer=prefer)):
        from .readback import compare_contacts as compare
        result["contact_review"] = dict(withheld=best, evidence=compare(records[best],base))
        best = baseline
    after = records[best]["samples"]
    result.update(recommended=best, sign_changes=_changed_signs(base,records[best]), compared_to_parent={
        m:dict(direction=direction(interval(records[best],m),interval(base,m)),
               before=ref[m],after=after[m]) for m in sorted(after.keys() & ref.keys())})
    for m in ("probe_W","max_drop_V","layout_W"):
        if m in result["compared_to_parent"]:
            r = result["compared_to_parent"][m]
            if interval(base,m)!=_range(ref[m]) or interval(records[best],m)!=_range(after[m]):
                r.update(per_net_envelopes=[interval(base,m),interval(records[best],m)])
    return result


def copper_identity(snapshot, *, collect=None):
    """Suppress repeated copper in the follow-up queue, without merging observations."""
    import shapely as sh
    from .fills import drill_mask
    clip = drill_mask(snapshot)
    layers = defaultdict(list)
    for layer, items in snapshot._shapes.items():
        for net, geom, _ in items:
            layers[net,layer].append(geom)
    def shape(net,layer,parts):
        face = sh.union_all(sorted(parts,key=lambda g:g.wkb))
        metal = clip(layer,face).normalize().simplify(0).normalize()
        if collect is not None and net in collect:
            collect[net][layer] = metal
        return metal.wkb_hex
    copper = [(net,layer,shape(net,layer,parts)) for (net,layer),parts in sorted(layers.items())]
    board = snapshot.board
    poses = sorted((p.ref,p.x,p.y,p.rot,p.side) for p in board.footprints)
    vias = sorted((v.net,v.x,v.y,v.size,v.drill,v.layers,v.type) for v in board.vias)
    return digest([poses,vias,copper])


def changed_metal(before,after):
    """Disclose actual planar growth separately from via or stack changes."""
    import shapely as sh
    empty = sh.Polygon()
    def sizes(net):
        prior,later = before[net],after[net]
        if not prior or not later:
            return dict(unknown="missing conductor surface")
        layers = {}
        for name in sorted(set(prior)|set(later)):
            p,q = prior.get(name,empty),later.get(name,empty)
            if p.equals(q):
                continue
            layers[name] = dict(added_mm2=q.difference(p).area,removed_mm2=p.difference(q).area)
        return dict(unchanged=not layers, added_mm2=math.fsum(v["added_mm2"] for v in layers.values()),
                    removed_mm2=math.fsum(v["removed_mm2"] for v in layers.values()),by_layer=layers)
    if before.keys()!=after.keys():
        raise ValueError("different metal monitors")
    return {net:sizes(net) for net in sorted(before)}


def verification(result, identities):
    """Extra candidates for field checks on axes beyond the measured front.

    The original stays available. Use the stated objective to order the
    rest. Never change the choice or pretend extra checks already happened.
    """
    parent = result["baseline"]
    retained = {parent,*result["frontier"],*result["unresolved"]}
    records = result["records"]
    others = set(records)-retained
    if not others:
        return result
    axis = result["prefer"]
    def order(name):
        row = records[name]
        values = row["samples"][axis]
        return interval(row,axis)[1],max(values),values[-1],name
    # Incompatible boards cannot represent a verified design.
    seen = {identities[name] for name in retained-set(result["unresolved"])}
    queue = []
    for name in sorted(others,key=order):
        identity = identities[name]
        if identity not in seen:
            seen.add(identity)
            queue.append(name)
    if queue:
        result["verification"] = dict(queue=queue, scope=(
            "Outside the measured front. Check distinct copper for omitted effects such as "
            "switching loss, victim pickup and component heating before discarding."))
    return result


def _layout(samples):
    def micro(w):
        return float(f"{1e6*w:.6g}")
    if "layout_W" not in samples:
        return {}
    linked = (dict(linked_layout_uW=micro(samples["linked_layout_W"][-1]))
              if "linked_layout_W" in samples else {})
    if "bank_layout_band_W" in samples:
        linked["bank_layout_band_uW"] = micro(samples["bank_layout_band_W"][-1])
        linked["bank_ESR_band_uW"] = micro(next(v[-1] for k,v in samples.items() if k.startswith("bank_ESR_band_W/")))
    return dict(layout_uW=micro(samples["layout_W"][-1]),**linked,
                pulse_uW=micro(next(x[-1] for m,x in samples.items() if m.startswith("pulse_W/"))),
                charge_uW=micro(next(x[-1] for m,x in samples.items() if m.startswith("charge_W/"))))


def readout(result):
    """Render the fine samples with explicit units. Keep sensitivity separate."""
    key = result["recommended"]
    if key is None:
        return None
    base = result["records"][result["baseline"]]["samples"]
    row = result["records"][key]["samples"]
    if any(not r.get(k) for r in (base,row) for k in ("probe_W","max_drop_V")):
        return None
    before,after = base["probe_W"][-1],row["probe_W"][-1]
    def value(x):
        return float(f"{x:.6g}")
    extra = {}
    if "layout_W" in row:
        extra.update(before_layout=_layout(base), after_layout=_layout(row),
                     layout_saved_uW=value((base["layout_W"][-1]-row["layout_W"][-1])*1e6))
    return dict(sample="fine",before_uW=value(before*1e6),after_uW=value(after*1e6), **extra,
                saved_uW=value((before-after)*1e6),
                before_worst_mV=value(base["max_drop_V"][-1]*1e3),
                after_worst_mV=value(row["max_drop_V"][-1]*1e3))


def alternative(result, *, pending=None):
    """Explain one measured trade without changing the recommendation or frontier.

    Offer an intermediate option when it improves the chosen axis and
    removes a subset of the observed land, switch or sense penalties without
    introducing another. Show residual increases at full precision.
    """
    parent, best = result["baseline"], result["recommended"]
    if best is None or parent==best:
        return None
    data = result["records"]
    base, chosen = data[parent],data[best]
    physical = [k for k in base["samples"] if k.startswith(
        ("area_mm2/","plate_pF/","facing_mm2/","facing_pF/"))]
    taps = [k for k in base["samples"] if k.startswith(("sense_V/","contact_sense_V/"))]
    measured = set(physical + taps)
    def penalties(row):
        if not (base["samples"].keys()<=row["samples"].keys() and
                set(row["missing"])<=set(base["missing"])):
            return None
        values = [k for k in physical if interval(row,k)[1]>interval(base,k)[0]]
        # An offset is a field reading. Never call an overlap a strict
        # increase or use it to claim that an observed increase is gone.
        values.extend(k for k in taps if direction(interval(row,k),interval(base,k))=="higher")
        if "land_warnings" in base["samples"]:
            values.extend("land/"+k for k in set(row["land_warnings"])-set(base["land_warnings"]))
        return sorted(values)
    costs = penalties(chosen)
    if not costs:
        return None
    axis = result["prefer"]
    old = interval(base,axis)
    options = {}
    for k in result["frontier"]:
        if k in (parent,best):
            continue
        row = data[k]
        remaining = penalties(row)
        if remaining is None or not set(remaining)<set(costs):
            continue
        if any(m in taps and direction(interval(row,m),interval(base,m))=="overlap"
               for m in set(costs)-set(remaining)):
            continue
        if any(interval(row,m)[1]>interval(chosen,m)[1] for m in remaining if m in measured):
            continue
        change = direction(interval(row,axis),old)
        if change=="lower":
            options[k] = remaining
        elif change=="overlap" and pending is not None:
            pending.append(k)
    if not options:
        return None
    # Give the caller a real contrast. Suppress a partial relief here when
    # another option removes every one of the same warnings and more. Sets
    # with different risks remain incomparable. The full menu stays intact.
    distinct = [k for k,v in options.items() if not any(set(w)<set(v) for w in options.values())]
    key = min(distinct,key=lambda k:(interval(data[k],axis)[1],data[k]["samples"][axis][-1],k))
    result = dict(choice=key,avoids=sorted(set(costs)-set(options[key])),
                  readout=readout(dict(result,recommended=key)),
                  scope="Improves the preferred axis vs input. Check other trade-offs beyond switch area, "
                        "plate estimates, new land warnings and declared sense offsets.")
    if options[key]:
        result["remaining_vs_input"] = {
            m:dict(delta=data[key]["samples"][m][-1]-base["samples"][m][-1]) if m in measured
            else "new warning" for m in options[key]}
    return result


def _faces(before, after):
    """Always identify changed victims, even if the total overlap decreased."""
    for source,opposite in after.get("facing",{}).items():
        prior = before.get("facing",{}).get(source)
        if prior is None:
            continue
        for net,values in opposite.items():
            old = prior.get(net)
            if old is None or any(values[u] is not None and old[u] is not None and values[u]>old[u]
                                  for u in ("mm2","pF")):
                yield dict(source=source, opposite=net, change="new" if old is None else "increased")


def _conditions(result, out, limit):
    if "blank" in result:
        out["blank"] = result["blank"]
    parent = result["records"][result["baseline"]]
    if "assumed" in parent.get("build",{}).values():
        out["build"] = parent["build"]
    if parent.get("unverified_links"):
        out["unverified_links"] = parent["unverified_links"]
    if parent.get("drive_without_receiver"):
        out["drive_without_receiver"] = parent["drive_without_receiver"]
    seams = {k:r["fill_precision"] for k,r in result["records"].items() if r.get("fill_precision")}
    if seams:
        out["fill_precision"] = dict(count=len(seams),boards=dict(list(seams.items())[:limit or None]))
    limits = {k:r["contact_limits"] for k,r in result["records"].items() if r.get("contact_limits")}
    if limits:
        if len(limits)==len(result["records"]) and all(x==limits[result["baseline"]] for x in limits.values()):
            out["contact_limits"] = limits[result["baseline"]]
        else:
            out["contact_limits"] = dict(count=len(limits),boards=dict(list(limits.items())[:limit or None]))
    checks = [r["confirmation"] for r in result["records"].values() if "confirmation" in r]
    if checks:
        nets = sorted({n for c in checks for n in c["repeated"]})
        loops = sorted({k for c in checks for k in c["limited_loops"]})
        out["refinement"] = dict(requested_mm=checks[0]["requested_mm"],repeated_nets=nets,
                                 limited_loops=loops,
                                 scope="All sampled ranges retained. Repetition adds no convergence evidence.")
    rows = [(k,r["teardrops"]) for k,r in result["records"].items() if r.get("teardrops")]
    if rows:
        out["teardrops"] = dict(boards=dict(rows[:limit or None]), count=len(rows),
            action="Regenerate teardrops and refill every board in the same native editor. "
                   "Counts do not prove freshness. Remeasure on the saved copies.")


def decision(result, limit=0):
    """One provisional choice and one measured trade. Never re-rank saved work.

    The caller can see every increase with --limit 0. Keep warnings by
    reference even when an equal number of unrelated warnings went away.
    """
    if limit < 0:
        raise ValueError("--limit must be nonnegative")
    if "menu" in result:
        from .choices import delivery
        return delivery(result)
    key, parent, axis = result["recommended"], result["baseline"], result["prefer"]
    records = result["records"]
    base = records[parent]
    out = dict(baseline=parent, prefer=axis, recommended=key,
               frontier_count=len(result["frontier"]))
    _conditions(result,out,limit)

    if "contact_review" in result:
        out["contact_review"] = result["contact_review"]
    def show(row, name, items):
        if items:
            row[name] = items[:limit or None]
            if len(row[name]) < len(items):
                row[name+"_count"] = len(items)

    if result["unresolved"]:
        show(out,"unresolved",sorted(result["unresolved"]))
        first = parent if parent in result["unresolved"] else out["unresolved"][0]
        out["blocked"] = dict(choice=first)
        show(out["blocked"],"reasons",result["unresolved"][first])
    if partial:=_diagnostic_view(result,limit):
        out["diagnostics"]=partial
    if key is None:
        out["step"] = ("" if "blank" in result else "Keep the input. ")+(
            "Resolve the blocked evidence and repeat the comparison.")
        return out
    if key not in result["frontier"] or key in result["unresolved"] or parent in result["unresolved"]:
        raise ValueError("inconsistent comparison recommendation")
    show(out,"missing",result["missing"])
    if "verification" in result:
        out["extra_checks"] = len(result["verification"]["queue"])
        out["check_next"] = dict(choice=result["verification"]["queue"][0],
                                 reason="Other copper may matter for unmeasured pickup, heat or switching loss.")

    def fine(v):
        return float(f"{v:.6g}")

    def choice(name):
        record = records[name]
        samples = record["samples"]
        common = sorted(base["samples"].keys() & samples.keys())
        changes = {m:direction(interval(record,m),interval(base,m)) for m in common}
        row = dict(choice=name, after_uW=fine(samples["probe_W"][-1]*1e6),
                   saved_uW=fine((base["samples"]["probe_W"][-1]-samples["probe_W"][-1])*1e6),
                   worst_mV=fine(samples["max_drop_V"][-1]*1e3),
                   loss=changes["probe_W"], drop=changes["max_drop_V"])
        from .readback import spoke_notice as notice
        notice(record,row,limit=limit)
        if "board_rise_K" in samples:
            from .readback import show_heat
            show_heat(row,record,base)
        if "layout_W" in samples:
            row.update(**_layout(samples), layout=changes["layout_W"],
                       layout_saved_uW=fine((base["samples"]["layout_W"][-1]-samples["layout_W"][-1])*1e6))
        if axis not in ("probe_W","max_drop_V"):
            row["preferred"] = dict(before=fine(base["samples"][axis][-1]),
                                    after=fine(samples[axis][-1]), direction=changes[axis])
        higher = [m for m in common if changes[m]=="higher"]
        if higher:
            # Show the actual magnitude in the named units, including
            # tiny differences. Do not silently turn roundoff into a tie.
            # Surface different concerns before showing an overlapping
            # copper area already represented by a plate estimate or a
            # warning count already represented by the component names.
            higher.sort(key=lambda m:m=="land_warnings" or (
                m.startswith("overlap_mm2/") and "plate_pF/"+m.split("/",1)[1] in changes))
            row["higher_delta"] = {
                m:fine(samples[m][-1]-base["samples"][m][-1]) for m in higher[:limit or None]}
            if len(row["higher_delta"]) < len(higher):
                row["higher_count"] = len(higher)
        show(row,"overlap",[m for m in common if changes[m]=="overlap"])
        show(row,"sign_changes",_changed_signs(base,record))
        # A bypass loop can carry large pulsed current even if the
        # simultaneous DC loads put little current through its copper.
        show(row,"drive_mohm",[
            dict(loop=m.split("/",1)[1],before=fine(1e3*base["samples"][m][-1]),
                 after=fine(1e3*samples[m][-1]),direction=changes[m])
            for m in common if m.startswith("drive_resistance_ohm/")])
        if record.get("sense"):
            offsets = []
            for tap, pair in record["sense"].items():
                m = "sense_V/"+tap
                signed = record["signed"][m]
                offset = dict(name=tap,**pair,before_uV=fine(base["signed"][m][-1]*1e6),
                              after_uV=fine(signed[-1]*1e6),magnitude=changes[m],
                              signed_range_uV=[fine(op(signed)*1e6) for op in (min,max)])
                if name!=key:
                    offset["magnitude_vs_primary"] = direction(interval(record,m),interval(records[key],m))
                offsets.append(offset)
            show(row,"sense",offsets)
        if record.get("ideal_branches"):
            show(row,"ideal_contact_only",sorted(record["ideal_branches"]))
        show(row,"contact_cases",[dict(probe=m,signed_uV=[fine(v*1e6) for v in record["signed"][m]],
                                       magnitude=changes[m]) for m in common if m.startswith("contact_sense_V/")])
        show(row,"check_returns",sorted(record.get("return_concerns",{})))
        show(row,"check_facing",sorted(_faces(base,record),key=lambda f:f["change"]!="new"))
        from .neighbors import annotate
        annotate(row,base.get("neighbors"),record.get("neighbors"),limit or 3)
        show(row,"conditional_nets",record.get("conditional_nets",[]))
        if "land_warnings" in common:
            show(row,"new_land_warnings",sorted(set(record["land_warnings"])-set(base["land_warnings"])))
        else:
            row["land_balance"] = "unknown"
        return row

    out["input"] = dict(probe_uW=fine(base["samples"]["probe_W"][-1]*1e6),
                        worst_mV=fine(base["samples"]["max_drop_V"][-1]*1e3))
    out["input"].update(_layout(base["samples"]))
    out["primary"] = choice(key)
    pending = []
    other = alternative(result,pending=pending)
    if other:
        option = out["alternative"] = choice(other["choice"])
        show(option,"avoids",other["avoids"])
    elif pending:
        name = min(pending,key=lambda k:(interval(records[k],axis)[1],k))
        out["withheld"] = dict(choice=name, axis=axis, before_range=interval(base,axis),
                               after_range=interval(records[name],axis),
                               reason="Sample ranges overlap. A gain on the preferred axis is unresolved.")
    out["scope"] = ("Fine DC probes. Changes vs input use all grids or saved geometry. "
                    "Plate and land screens cannot establish EMI or assembly yield.")
    if "layout_W" in base["samples"]:
        from .switching import measured
        out["switching"] = measured(result,limit=limit)
        out["scope"] += (" saved_uW is mean DC. Layout adds pulse and hard-edge board charging. "
                         "Clamped currents are displacement, not receiver voltage. "
                         "Device losses and package impedance are excluded. Verify edges and pickup.")
    if base.get("facing"):
        out["scope"] += " Raw overlap changes include curve approximation and rounding."
    out["step"] = ("Review the independent choices and verify this provisional pick." if "blank" in result else
                   "Keep the input and check the remaining trade-offs." if key==parent else
                   "Check other rails, returns, switching, heat, native refill, rules and assembly before accepting.")
    return out


def table(result, limit=0):
    """One row per measured choice, including blocked and dominated alternatives.

    Display the fine values for cost and the two-grid direction for confidence.
    No extra solves or changes to the ranking. Unknowns never become zeros.
    """
    baseline, best = result["baseline"], result["recommended"]
    records = result["records"]
    base = records[baseline]
    front = set(result["frontier"])
    order = dict.fromkeys([baseline, *([best] if best is not None else []), *sorted(front), *sorted(records)])
    rows = {}
    def rounded(x):
        return float(f"{x:.6g}")
    for name in list(order)[:limit or None]:
        if name in result["unresolved"]:
            rows[name] = dict(status="unresolved", issues=result["unresolved"][name])
            info = records[name].get("protected_changes")
            if info:
                rows[name]["protected_changes"] = dict(info,layers=info["layers"][:limit or None],
                                                       layer_count=len(info["layers"]))
            continue
        record = records[name]
        values = record["samples"]
        row = rows[name] = dict(status="frontier" if name in front else "dominated",
                                probe_uW=rounded(values["probe_W"][-1]*1e6),
                                worst_mV=rounded(values["max_drop_V"][-1]*1e3))
        row.update(_layout(values))
        from .readback import spoke_notice as notice
        notice(record,row)
        if "board_rise_K" in values:
            from .readback import show_heat
            show_heat(row,record,base)
        if "layout_W" in values:
            row["layout"] = direction(interval(record,"layout_W"),interval(base,"layout_W"))
            row["layout_range_uW"] = [rounded(v*1.e6) for v in interval(record,"layout_W")]
        if record.get("switching_evidence"):
            row["switching"] = {n:{m:v for m,v in r.items() if m!="witness"}
                                for n,r in record.get("switching_evidence",{}).items()}
            for prefix,label in (("magnetic_V/","magnetic_mV"),("shared_V/","shared_mV")):
                readings = {k[len(prefix):]:rounded(1.e3*v[-1])
                            for k,v in record["signed"].items() if k.startswith(prefix)}
                if readings:
                    row[label] = readings
        if name!=baseline:
            for key,label in (("probe_W","loss"),("max_drop_V","drop")):
                row[label] = direction(interval(record,key),interval(base,key))
        row["worst_rails"] = sorted(m[7:] for m,x in values.items()
                                    if m.startswith("drop_V/") and x[-1]==values["max_drop_V"][-1])
        for prefix,label in (("area_mm2/","switch_mm2"),("plate_pF/","plate_pF"),
                             ("node_pF/","node_pF"),("switching_W/","switching_W"),
                             ("coupled_pF/","coupled_pF"),("coupled_tracking_pF/","coupled_tracking_pF"),
                             ("drive_area_mm2/","drive_area_mm2"),
                             ("drive_copper_nH/","drive_copper_nH")):
            by_net = {k[len(prefix):]:rounded(v[-1]) for k,v in values.items() if k.startswith(prefix)}
            if by_net:
                row[label] = by_net
        drives = {k.split("/",1)[1]:rounded(1e3*v[-1]) for k,v in values.items()
                  if k.startswith("drive_resistance_ohm/")}
        if drives:
            row["drive_mohm"] = drives
        if "land_warnings" in values and "land_warnings" in base["samples"]:
            warnings = set(record["land_warnings"])
            row["new_land_warnings"] = sorted(warnings-set(base["land_warnings"]))
            if name==baseline or warnings:
                row["land_warnings"] = sorted(warnings)
        else:
            row["new_land_warnings"] = None
        if record.get("return_concerns"):
            row["check_returns"] = sorted(record["return_concerns"])
        if faces:=list(_faces(base,record)):
            row["check_facing"] = faces
        from .neighbors import annotate
        annotate(row,base.get("neighbors"),record.get("neighbors"),limit)
        if record.get("conditional_nets"):
            row["conditional_nets"] = record["conditional_nets"]
        polarity = _changed_signs(base,record)
        if polarity:
            row["sign_changes"] = polarity
        if record["missing"]:
            row["missing"] = record["missing"]
    out = dict(baseline=baseline,recommended=best,prefer=result["prefer"],total=len(records),
                rows=rows,scope="Fine DC probes and worst drop. Directions use all meshes against the input. "
                "Null land changes mean missing coverage. Plate estimates omit fringing. "
                "Check native refill, design rules and assembly before accepting.")
    _conditions(result,out,limit)
    return out


def _diagnostic(own,key):
    """Publish only independent evidence when a signed measurement blocks ranking.

    A polarity reversal in one pair is not a geometry change. Conversely, a
    missing sample, failed solve or changed project must never be hidden by
    diagnosing a polarity issue. Preserve the original block on all decisions.
    """
    ref=own["baseline"]
    base=own["records"][ref]
    record=own["records"][key]
    if not base.get("signature") or base["signature"]!=record.get("signature"):
        return None

    def signed(r):
        return {**r.get("signed",{}),**r.get("unresolved_signed",{})}

    def explains(r,reason):
        raw=signed(r)
        if reason.startswith(("sense polarity reversed on ","unresolved sense measurement or polarity on ")):
            name=reason.partition(" on ")[-1]
            axes=["sense_V/"+name]
        elif reason.startswith("contact polarity reversed on "):
            axes=[reason.partition(" on ")[-1]]
        elif reason.startswith("coupling polarity reversed on "):
            name=reason.partition(" on ")[-1]
            axes=[a+"/"+name for a in ("mutual_nH","shared_ohm","magnetic_V","shared_V")]
        else:
            return False
        for axis in axes:
            v=raw.get(axis,())
            if len(v)>=2 and min(v)<0<max(v):
                return True
        return False

    parent=own["unresolved"].get(ref,[])
    if any(not explains(base,r) for r in parent):
        return None
    reasons=own["unresolved"].get(key,[])
    if not reasons or any(not (r=="unchanged baseline unresolved" and parent) and not explains(record,r)
                          for r in reasons):
        return None
    if any(not explains(record,r) for r in record.get("issues",[])):
        return None
    def pair(v):
        return [float(f"{op(v):.6g}") for op in (min,max)]
    values={a:pair(interval(record,a)) for a in sorted(record.get("samples",{}))
            if a.startswith(("probe_W","max_drop_V","board_rise_K","layout_W","land_delta_K",
                             "drive_area_mm2/","drive_resistance_ohm/","drive_copper_nH/","charge_W/","pulse_W/"))}
    if not values:
        return None
    readings={a:pair(v) for a,v in sorted(signed(record).items()) if v}
    diag=dict(diagnostic_only=values,
              signed_samples=readings,
              unresolved_signed={a:v for a,v in readings.items() if min(v)<0<max(v)},
              missing=record.get("missing",[]))
    if record.get("contact_limits"):
        diag["inspect_contacts"]=True
    if record.get("fill_precision"):
        diag["check_joins"]=True
    if record.get("land_warnings"):
        diag["land_warnings"]=record["land_warnings"]
    return diag


def _diagnostic_view(result,limit):
    rows={}
    for name in result["unresolved"]:
        info=_diagnostic(result,name)
        if info:
            rows[name]=info
    if not rows:
        return None
    order=sorted(rows,key=lambda name:(name!=result["baseline"],name))
    return dict(count=len(rows),choices={k:rows[k] for k in order[:limit or None]},
        scope="Partial measurements only. Signed ranges spanning zero need additional resolution or excitation "
              "checks. Keep every blocked option and compare independent effects separately.")


def ranges(own):
    """Short multi-option view. Always keep signed evidence and missing coverage."""
    from .spectral_axes import MAGNETIC, LINKED, INJECTION
    names = ("via_count", "drill_sizes", "outer_imbalance_mm2", "layout_W", "probe_W", "max_drop_V", "j_eff_A_mm2", "land_delta_K", "land_warnings", "pulse_W/",
             "charge_W/", "drive_area_mm2/", "drive_resistance_ohm/", "drive_copper_nH/", "coupled_pF/", "magnetic_V/",
             "mutual_nH/", "copper_partial_nH/", "shared_ohm/", "shared_V/", "sense_V/", "board_rise_K", "uncovered_mm/", "coupled_tracking_pF/")
    rows = {}
    for k,record in own["records"].items():
        if k in own["unresolved"]:
            notes = own["unresolved"][k]
            row = rows[k] = dict(unresolved=notes[:2])
            if partial:=_diagnostic(own,k):
                row.update(partial)
            continue
        values = {}
        for a in sorted(record["samples"]):
            # Keep the compact view to the carrier. The frontier uses every requested order.
            harmonic = (a.startswith((MAGNETIC,LINKED,INJECTION)) and a.split("/")[3]=="1")
            if a==own["prefer"] or harmonic or a.startswith(names):
                x = [float(f"{n:.5g}") for n in interval(record,a)]
                values[a] = x[0] if x[0]==x[1] else x
        row = rows[k] = dict(absolute=values)
        if "through_contacts" in record:
            from .readback import compare_contacts as compare
            row["through_contacts"] = compare(record,own["records"][own["baseline"]])
        signed = {name:[float(f"{op(v):.5g}") for op in (min,max)]
                  for name,v in record.get("signed",{}).items() if name in values}
        if signed:
            row["signed"] = signed
        if record.get("contact_limits"):
            row["inspect_contacts"] = True
        if record.get("land_warnings"):
            row["land_warnings"] = record["land_warnings"]
        if record.get("missing"):
            row["missing"] = record["missing"]
        if record.get("return_concerns"):
            row["return_concerns"] = list(record["return_concerns"])
        if record.get("fill_precision"):
            row["check_joins"] = True
    return dict(choices=rows,baseline=own["baseline"],prefer=own["prefer"],
                recommended=own["recommended"],frontier=own["frontier"],missing=own.get("missing",[]),
                scope="Selected axes, rounded numerical samples only. Absolute values are magnitudes. "
                      "Inspect signed ranges and --summary before discarding alternatives.")


def compact(result, limit=5):
    key = result["recommended"]
    changes = result.get("compared_to_parent",{})
    metrics = {m:changes[m] for m in (result["prefer"],"probe_W","max_drop_V") if m in changes}
    remaining = [m for m in changes if m not in metrics and changes[m]["direction"]!="same"]
    remaining.sort(key=lambda m:(changes[m]["direction"]!="higher",changes[m]["direction"]=="lower",m))
    out = {k:v for k,v in result.items() if k not in ("records","compared_to_parent","dominated_on_common_axes","dominated_by","frontier")}
    out.update(primary=metrics,tradeoffs={m:changes[m] for m in remaining[:limit or None]},
               other_metrics=len(remaining),retained_count=len(result["frontier"]),
               alternatives=[k for k in result["frontier"] if k!=key][:limit or None])
    if "verification" in result:
        more = result["verification"]
        out["verification"] = dict(scope=more["scope"], extra_count=len(more["queue"]),
                                   next=more["queue"][0])
    if not limit:
        out["table"] = table(result)
    _conditions(result,out,limit)
    for name in dict.fromkeys((result["baseline"], key)):
        flags = result["records"].get(name, {}).get("return_concerns")
        if flags:
            out.setdefault("return_concerns", {})[name] = dict(list(flags.items())[:limit or None])
    if key is not None:
        out["readout"] = readout(result)
        from .neighbors import annotate
        annotate(out,result["records"][result["baseline"]].get("neighbors"),
                 result["records"][key].get("neighbors"),limit)
        if faces:=list(_faces(result["records"][result["baseline"]],result["records"][key])):
            out["check_facing"] = sorted(faces,key=lambda f:f["change"]!="new")[:limit or None]
            out["facing_count"] = len(faces)
        option = alternative(result)
        if option:
            if limit and len(option["avoids"])>limit:
                option["avoids_count"] = len(option["avoids"])
                option["avoids"] = option["avoids"][:limit]
            remaining = option.get("remaining_vs_input",{})
            if limit and len(remaining)>limit:
                option["remaining_count"] = len(remaining)
                option["remaining_vs_input"] = dict(list(remaining.items())[:limit])
            out["alternative"] = option
        out["conditional_nets"] = result["records"][key]["conditional_nets"]
        out["land_warnings"] = result["records"][key]["land_warnings"]
        out["lands_checked"] = result["records"][key]["lands_checked"]
        from .readback import spoke_notice as notice
        notice(result["records"][key],out,limit=limit)
    return out
