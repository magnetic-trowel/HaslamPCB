# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired replay. Track all samples, even if a mesh budget stalls refinement."""
from .frontier import axis_row, compare, _dominates
from .summary import digest, read_json
import math


def _present(rank):
    # An extreme per objective is a navigation aid. No weighted score.
    choices = {}
    for signature, group in rank["groups"].items():
        live = {k: r for k, r in group.items() if not r["dominated_by"]}
        choices[signature] = {
            "retained": sorted(live),
            "extremes": [min(live, key=lambda k: (live[k]["ranges"][i][1], k))
                         for i in range(len(rank["axes"]))] if live else [],
        }
    return choices


def _sample(row, metric):
    """Keep the sign and node counts even when ranking uses only magnitudes."""
    sample = {k:row[k] for k in ("pitch_mm", "nodes", "error", "sign_reversal", "same_node_counts") if k in row}
    value = row.get(metric)
    if type(value) in (float, int) and math.isfinite(value):
        sample["value"] = value
        if metric in row.get("kernel_intervals",{}):
            sample["kernel_interval"] = row["kernel_intervals"][metric]
        if metric in row.get("grid_check",{}):
            sample["grid_check"] = row["grid_check"][metric]
    else:
        sample.setdefault("error", "missing or invalid sample")
    for path in ("drive", "receiver"):
        if path in row:
            sample[path+"_nodes"] = {leg["net"]:leg["nodes"] for leg in row[path]["legs"]}
    return sample


def replay(keys, evaluate, axes, *, pitch=.125, attempts=4):
    """evaluate(key,pitch) must return a full report with refinement on a fixed board.

    Retry whole cohorts when the fine mesh repeats. Enlarge ranges with every
    matched observation so a coarser rerun cannot erase finer measurements.
    """
    keys = list(keys)
    if (len(set(keys)) != len(keys) or len(keys) < 2 or type(pitch) not in (int, float)
            or not math.isfinite(pitch) or pitch <= 0 or type(attempts) is not int or attempts < 1):
        raise ValueError("invalid comparison cohort or mesh budget")
    history, signatures, samples, blocked = [], {}, {}, {}
    for step in range(attempts):
        h = math.ldexp(pitch, step)
        reports = {key: evaluate(key, h) for key in keys}
        rank = compare(reports, axes)
        for key, reason in rank["unresolved"].items():
            if key not in rank["retryable"]:
                blocked[key] = reason
        trace = {}
        for key, report in reports.items():
            signature = digest([report.get(x) for x in (
                "solver_version", "loads_sha256", "checks_sha256", "assumptions", "intent",
                "design_sha256", "preserved_sha256", "board_sha256", "fill_inputs_sha256", "connectivity")])
            if signatures.setdefault(key, signature) != signature:
                raise ValueError("changed geometry or operating assumptions during replay")
            trace[key] = dict(board_sha256=report["board_sha256"], samples=[])
            for i, (section, name, metric) in enumerate(axes):
                row = axis_row(report,section,name,metric)
                values = samples.setdefault((key, i), [])
                pair = [_sample(row, metric)]
                if section != "returns":
                    pair.append(_sample(row.get("refinement", {}), metric))
                trace[key]["samples"].append(pair)
                for sample, expected in zip(pair, (h, h/2)):
                    if sample.get("pitch_mm", expected) != expected:
                        raise ValueError(f"{key} inconsistent replay pitch on {name}")
                    if "value" in sample:
                        values.append(sample["value"])
                        values.extend(sample.get("kernel_interval",()))
                        if "grid_check" in sample:
                            values.append(sample["grid_check"])
                if values and min(values) < 0 < max(values):
                    blocked[key] = "sign reversal across samples"
        history.append(dict(pitch_mm=h, unresolved={**rank["unresolved"], **blocked}, trace=trace))
        if not set(rank["retryable"])-blocked.keys():
            break
    rank["unresolved"].update(blocked)
    rank["retryable"] = [key for key in rank["retryable"] if key not in blocked]
    for group in rank["groups"].values():
        for key in blocked:
            group.pop(key, None)
        for key, row in group.items():
            for i in range(len(axes)):
                v = list(map(abs, samples[key, i]))
                row["ranges"][i] = [min(v), max(v)]
        for key, row in group.items():
            row["dominated_by"] = [k for k, other in group.items() if k != key and
                                   not (other.get("fill_precision") or row.get("fill_precision")) and
                                   _dominates(other["ranges"], row["ranges"])]
    evidence = {k:r["refill_evidence"] for k,r in reports.items() if "refill_evidence" in r}
    return dict(history=history, ranking=rank, choices=_present(rank),
                **({"refill_evidence":evidence} if evidence else {}),
                scope="Observed sample ranges only. Signed trace follows axis order, coarse then fine. "
                      "Pitches are requested spacings. Confirm convergence and independent eligibility.")


def confirm(snapshot,report,row,loads,checks,pitch,film):
    """Extend a valid mesh pair. A capped plane cannot erase that pair.

    Keep every prior sample in the ranking. Repeated DC meshes add no
    sample. A loop can have both repeated and refined legs, so retain
    observed changes in its range and flag it as only partially refined.
    A new numerical failure or a polarity reversal blocks the revision.
    """
    from . import loops
    from .checks import offset
    from .summary import mesh_stalled
    h = pitch/4
    row["signature"] = digest([row["signature"],h])
    if row["issues"]:
        return
    axes = row["samples"]
    extra = row["confirmation"] = dict(requested_mm=[pitch,pitch/2,h],repeated=[],limited_loops={})
    refined = {}
    for name,injection in loads.items():
        prior = report["results"][name]["refinement"]
        sample = snapshot.solve(name,injection,pitch=h,film=film)
        if "error" in sample:
            row["issues"].append(f"finer solve on {name} failed: {sample['error']}")
            continue
        if sample["pitch_mm"]!=h:
            row["issues"].append("different requested pitch on "+name)
            continue
        if sample["mesh_sha256"]==prior["mesh_sha256"]:
            extra["repeated"].append(name)
            continue
        if sample["sample_count"]<=prior["sample_count"]:
            row["issues"].append("finer mesh did not resolve more elements on "+name)
            continue
        if name in getattr(snapshot,"grid_variants",{}):
            from .fill_precision import measure
            sample["grid_check"]=measure(snapshot,name,injection,h,film)
            for metric in ("loss_W","drop_V","rise_K"):
                if metric in sample["grid_check"]:
                    row.setdefault("grid_samples",{}).setdefault(metric+"/"+name,[]).append(sample["grid_check"][metric])
        refined[name]=sample
        for label,spec in row.get("sense",{}).items():
            if spec["net"]!=name:
                continue
            key = "sense_V/"+label
            try:
                v = offset(sample,spec)
            except ValueError as exc:
                row["issues"].append(f"finer sense check on {label} failed — {exc}")
                continue
            values = row["signed"][key]
            values.append(v)
            axes[key].append(abs(v))
            if min(values)<0<max(values):
                row["issues"].append("sense polarity reversed on "+label)
        for metric in ("loss_W","drop_V","rise_K"):
            key = metric+"/"+name
            if key not in axes:
                continue
            v = sample.get(metric)
            if type(v) not in (int,float) or not math.isfinite(v) or v<0:
                row["issues"].append("invalid finer sample on "+key)
            else:
                axes[key].append(v)
    if not row["issues"] and len(extra["repeated"])<len(loads):
        # For a repeated rail the previous value is on exactly the same mesh.
        axes["probe_W"].append(math.fsum(axes["loss_W/"+n][-1] for n in loads))
        axes["max_drop_V"].append(max(axes["drop_V/"+n][-1] for n in loads))
        from .crowding import attach
        attach(row,report["results"],refined)
    if "contacts" in checks and not row["issues"]:
        from .contacts import confirm as check_contacts
        check_contacts(snapshot,report,row,checks,h)
    if not checks.get("loops"):
        if "heat" in checks and not row["issues"]:
            from .heat import confirm as check_heat
            check_heat(snapshot,report,row,checks["heat"],{},h)
        return
    from .switching import drives as ac_drives
    drives = ac_drives(checks.get("switching",{}))
    readings = loops.analyze(snapshot,checks["loops"],pitch=h,ac_drives=drives,passive=loads)
    for name,fine in readings.items():
        previous = report["checks"]["loops"][name].get("refinement",{})
        if "error" in previous or "error" in fine or fine.get("pitch_mm")!=h:
            row["issues"].append("unavailable finer loop on "+name)
            continue
        loops.compare_meshes(previous,fine)
        if mesh_stalled(fine):
            extra["limited_loops"][name] = fine["unrefined_legs"]
        reversed_sign = bool(fine["sign_reversal"])
        if fine.get("closure_sensitive") and name not in row.get("closure_sensitive",()):
            row.setdefault("closure_sensitive",[]).append(name)
        for m in ("drive_area_mm2","drive_resistance_ohm","drive_copper_nH","mutual_nH","copper_partial_nH","magnetic_V","shared_ohm","shared_V"):
            key = m+"/"+name
            if key not in axes:
                continue
            v = fine.get(m)
            if m=="copper_partial_nH":
                # A disputed partial term cannot invalidate the closed circuit
                # or silently support dominance on the remaining quantities.
                raw = row["signed"][key]+fine.get("kernel_intervals",{}).get(m,[] if v is None else [v])
                if v is None or min(raw)<0<max(raw):
                    axes.pop(key)
                    row["signed"].pop(key)
                    row.get("grid_samples",{}).pop(key,None)
                    row["missing"].append(key)
                    row.setdefault("unresolved_signed",{})[key] = raw
                    continue
            if type(v) not in (int,float) or not math.isfinite(v):
                row["issues"].append("invalid finer sample on "+key)
                continue
            axes[key].append(abs(v))
            if m in fine.get("kernel_intervals",{}):
                row.setdefault("grid_samples",{}).setdefault(key,[]).extend(map(abs,fine["kernel_intervals"][m]))
            if key in row["signed"]:
                values = row["signed"][key]
                values.append(v)
                reversed_sign |= min(values)<0<max(values)
        if reversed_sign:
            row["issues"].append("coupling polarity reversed on "+name)
    cases = {}
    if "switching" in checks and not row["issues"]:
        from .switching import extend
        cases = extend(snapshot, report, row, checks, readings)
    if "heat" in checks and not row["issues"]:
        from .heat import confirm as check_heat
        check_heat(snapshot,report,row,checks["heat"],cases,h)


def load(path, *, refine=False):
    """Trusted local manifest. Keep editor eligibility separate from numerical ranking."""
    return evaluate(read_json(path),manifest=path,refine=refine)


def _lock_changes(source, candidate):
    """Explain missing protection separately from actual component motion."""
    def poses(board):
        refs={}
        for f in board.footprints:
            if f.ref in refs:
                return None
            refs[f.ref]=((f.x,f.y,f.rot,f.side),bool(f.locked))
        return refs
    a,b=poses(source),poses(candidate)
    if a is None or b is None:
        return {"ambiguous_references":True}
    own={r for r,(_,locked) in a.items() if locked}
    peer={r for r,(_,locked) in b.items() if locked}
    changed=(own|peer)&a.keys()&b.keys()
    return {k:sorted(v) for k,v in (
            ("missing",own-b.keys()),("added_part",peer-a.keys()),
            ("removed",(own-peer)&b.keys()),("added",(peer-own)&a.keys()),
            ("moved",{r for r in changed if a[r][0]!=b[r][0]})) if v}


def _context(spec,open_board,source,fixed,charge_request):
    from .__main__ import _design
    from .trade import preserved
    from . import __version__
    independent="blank" in spec
    if not independent:
        source=open_board(spec["baseline"])
    design=_design(source.board)
    stamp=preserved(source,fixed)
    hashes,holds={},{}
    for name in spec["boards"]:
        drawing=source if not independent and name==spec["baseline"] else open_board(name)
        hashes[name]=drawing.saved.board_sha256
        changes={}
        if _design(drawing.board)!=design:
            changes["design_changed"]=True
        if preserved(drawing,fixed,from_blank=independent)!=stamp:
            changes["protection_changed"]=True
            if diff:=_lock_changes(source.board,drawing.board):
                changes["locks"]=diff
        if changes:
            holds[name]=changes
    return dict(schema="haslam.review.portfolio-context/1",solver_version=__version__,
                case_sha256=digest(dict(portfolio=spec,sources=charge_request)),
                anchor="blank" if independent else spec["baseline"],
                anchor_sha256=source.saved.board_sha256,board_sha256=hashes,
                status="held" if holds else "context_only",holds=holds,
                same_context=sorted(set(hashes)-set(holds)),native="unchecked",
                scope="Drawing identity and protected geometry only. Verify loads, routes, "
                      "electrical and mechanical checks, native DRC and physics separately.",
                step=("Keep every file. Confirm the changed parts, rules and locks. "
                      "Compare matching drawings separately under unchanged inputs."
                      if holds else "Run the requested checks and field comparisons."))


def evaluate(spec, *, manifest=None, refine=False, session=None, observed=None, charge_request=None,
             preflight=False):
    """One portfolio implementation for local manifests and direct comparisons."""
    from pathlib import Path
    from .__main__ import inspect
    from .checks import analyze, protected, sense_ports
    from .session import Session
    from haslam.physics.incremental import quadratures

    root = manifest.parent if manifest is not None else Path.cwd()
    if not isinstance(spec, dict) or spec.keys() - {
            "boards", "axes", "loads", "checks", "pitch_mm", "attempts", "film", "baseline", "prefer",
            "intent", "routes", "refill_records", "observe_nets", "blank", "priorities", "independent", "proposals"}:
        raise ValueError("expected boards, axes, baseline or blank, loads, checks, pitch_mm, attempts, film, prefer, intent, observe_nets, refill_records or routes")
    if preflight:
        if not ("blank" in spec or "baseline" in spec):
            raise ValueError("portfolio preflight needs a blank or baseline")
        if "independent" in spec:
            raise ValueError("independent receipt checks require the full assessment")
        if refine or observed is not None:
            raise ValueError("preflight reads geometry without numerical refinement")
    if "independent" in spec and "priorities" not in spec:
        raise ValueError("an independent receipt requires priorities")
    if "independent" in spec and manifest is None:
        raise ValueError("attach independent evidence through the portfolio manifest")
    if "priorities" in spec:
        from .concepts import priorities
        priorities(spec["priorities"])
        if "blank" not in spec and "baseline" not in spec:
            raise ValueError("priorities require blank or baseline")
    observe_nets = spec.get("observe_nets",[])
    if "observe_nets" in spec and (not ("baseline" in spec or "blank" in spec) or not isinstance(observe_nets,list)
            or not observe_nets or not all(isinstance(n,str) and n for n in observe_nets)
            or len(observe_nets)!=len(set(observe_nets))):
        raise ValueError("observe_nets requires distinct net names and a baseline or blank")
    request = spec.get("intent")
    if "intent" in spec and not isinstance(request,dict):
        raise ValueError("intent must be an inline JSON object")
    files = spec["boards"]
    minimum = 1 if "priorities" in spec and "blank" in spec else 2
    if not isinstance(files, dict) or len(files) < minimum or not all(
            k and isinstance(v, str) and v for k,v in files.items()):
        raise ValueError("provide at least two named board paths or one nominee with blank and priorities")
    loads = spec.get("loads", {})
    proposals = spec.get("proposals")
    if "proposals" in spec:
        if (not isinstance(proposals,dict) or proposals.keys()!=files.keys()
                or spec.get("baseline") not in files):
            raise ValueError("proposals require an explicit baseline and one record for each board")
        for name,item in proposals.items():
            if (not isinstance(item,dict) or set(item)!={"role","board_sha256"} or
                    item["role"] not in ("original","model","software","hybrid") or
                    (item["role"]=="original")!=(name==spec["baseline"])):
                raise ValueError("mark only the baseline original and each proposal model, software or hybrid with board_sha256")
    checks = spec.get("checks", {})
    if not isinstance(loads, dict) or not isinstance(checks, dict):
        raise ValueError("expected named loads and checks")
    if session is None:
        session = Session()
    refills = spec.get("refill_records",{})
    if "refill_records" in spec and (not isinstance(refills,dict) or not refills or not refills.keys()<=files.keys()):
        raise ValueError("provide trusted refill records by board name")
    routes = spec.get("routes",{})
    if "routes" in spec and (not isinstance(routes,dict) or not routes or not routes.keys()<=files.keys()):
        raise ValueError("provide route receipts by board name")

    def open_board(key, previous=None):
        item = session.snapshot(root/Path(files[key]), previous=None if key in refills else previous)
        if proposals and proposals[key]["board_sha256"]!=item.saved.board_sha256:
            raise ValueError("saved proposal changed since registration: "+key)
        if key in routes:
            from . import realization
            row = routes[key]
            if isinstance(row,dict) and row.get("schema")==realization.SCHEMA:
                realization.require(item.board,row)
            else:
                realization.verify(item.board,row,loads=loads,checks=checks,intent=request,
                                   film=spec.get("film"),charge=charge_request)
        return item.with_refill(refills[key]) if key in refills else item

    independent = "blank" in spec
    if "baseline" in spec or independent:
        from .trade import measure as assess, copper_identity, rank, record, verification
        if "axes" in spec or "attempts" in spec:
            raise ValueError("baseline comparison uses all available axes and one paired mesh check")
        if independent and "baseline" in spec:
            raise ValueError("use blank for independent designs or baseline for edits, never both")
        if not loads or (not independent and spec["baseline"] not in files):
            raise ValueError("provide explicit loads and name the unchanged baseline in boards")
        pitch = spec.get("pitch_mm",.125)
        if type(pitch) not in (int,float) or not math.isfinite(pitch) or pitch<=0:
            raise ValueError("provide a positive finite pitch")
        records, identities = {}, {}
        baseline = spec.get("baseline")
        fixed = protected(checks)
        from .spokes import changes, observe
        from .trade import changed_metal
        from .checks import compact_nets
        monitor = compact_nets(checks) | set(observe_nets)
        # The blank is only a design anchor. It has no comparable electrical
        # state. Independent drawings are never edits of one another.
        if independent:
            if not isinstance(spec["blank"],str) or not spec["blank"]:
                raise ValueError("blank must name the common unrouted board")
            from .__main__ import _design
            from .trade import preserved
            source = session.snapshot(root/Path(spec["blank"]))
            board = source.board
            if (board.tracks or board.vias or board.copper or source.fills
                    or any(z.locked for z in board.zones)):
                raise ValueError("blank contains copper, fills or locked pours. Compare edits with baseline")
        if preflight:
            return _context(spec,open_board,source if independent else None,fixed,charge_request)
        if independent:
            design, stamp = _design(board), preserved(source,fixed)
            geometry = {}
        prior = None
        with quadratures():
            for key in (files if independent else dict.fromkeys([baseline,*files])):
                snapshot=open_board(key, None if independent or key==baseline else parent.saved)
                if observed is not None:
                    observed[key]=snapshot
                report=assess(snapshot,loads,checks,pitch,spec.get("film"),request=request)
                if independent:
                    # Compare only protection present on the common blank.
                    # Keep the actual lock state on disk and in the audit.
                    report["preserved_sha256"] = preserved(snapshot,fixed,from_blank=True)
                records[key]=record(report)
                if independent:
                    b = snapshot.board
                    locks = sorted({p.net for parts in (b.tracks,b.vias,b.zones) for p in parts if p.locked})
                    if locks:
                        records[key]["added_route_locks"] = locks
                if "priorities" in spec:
                    from .choices import fabrication
                    fabrication(snapshot,records[key])
                current = observe(snapshot)
                if independent:
                    if report["design_sha256"]!=design:
                        records[key]["issues"].append("electrical design, pads, rules or outline differ from blank")
                    if report["preserved_sha256"]!=stamp:
                        records[key]["issues"].append("protected geometry differs from blank")
                        if diff:=_lock_changes(board,b):
                            records[key]["placement_locks"]=diff
                else:
                    records[key]["thermal_relief"] = changes(current,prior,limit=0)
                    if key==baseline:
                        prior, parent, stamp = current, snapshot, report["preserved_sha256"]
                    elif report["preserved_sha256"]!=stamp:
                        from .access_guard import protected_changes
                        records[key]["protected_changes"]=protected_changes(parent,snapshot,fixed)
                if refine:
                    confirm(snapshot,report,records[key],loads,checks,pitch,spec.get("film"))
                # Compare actual metal on each layer after refill. An extra
                # pour primitive can have no effect. Equal total area can
                # also hide a move right across a victim.
                if set(observe_nets)-snapshot.board.nets.keys():
                    raise ValueError("unknown net in observe_nets")
                surfaces = {n:{} for n in monitor}
                identities[key]=copper_identity(snapshot,collect=surfaces)
                if independent:
                    geometry[key] = current,surfaces
                elif key==baseline:
                    originals = surfaces
                elif monitor:
                    records[key]["metal_change"] = changed_metal(originals,surfaces)
        from .switching import default_axis
        if independent:
            # The most complete eligible record anchors descriptions and
            # compatibility. Ordering or renaming a drawing carries no vote.
            def coverage(k):
                r = records[k]
                return bool(r["issues"]),len(r["missing"]),-len(r["samples"]),r["board_sha256"],k
            baseline = min(records,key=coverage)
            prior,originals = geometry[baseline]
            for key,(current,surfaces) in geometry.items():
                records[key]["thermal_relief"] = changes(current,None if key==baseline else prior,limit=0)
                if key!=baseline and monitor:
                    records[key]["metal_change"] = changed_metal(originals,surfaces)
        if "priorities" in spec:
            from .choices import choose
            result = choose(records,baseline,spec["priorities"],independent=independent,prefer=spec.get("prefer"))
            if "independent" in spec:
                from .referee import attach
                nominee = result.get("recommended")
                if not nominee:
                    raise ValueError("no eligible nominee to verify")
                attach(result,manifest,spec["independent"],root/files[nominee],loads,checks)
        else:
            result = rank(records,baseline,prefer=spec.get("prefer",default_axis(checks)),
                          independent=independent)
        if independent:
            result["blank"] = dict(board_sha256=source.saved.board_sha256,design_sha256=design,
                    preserved_sha256=stamp,reference=baseline,
                    scope="Input refers to the comparison column only. No incumbent or edit authorization.")
        if result.get("prefer"):
            verification(result,identities)
        if proposals:
            result["proposals"] = proposals
        if "menu" in result:
            result["nominee"] = result["recommended"]
            if result["verification_status"]!="verified":
                result["recommended"] = None
        return result
    if refine:
        raise ValueError("portfolio --refine requires a baseline, use attempts for explicit axes")
    if "prefer" in spec:
        raise ValueError("prefer requires an explicit baseline")
    fixed = protected(checks)
    taps = sense_ports(checks)

    def measure(key, pitch):
        snapshot = open_board(key)
        report = inspect(snapshot, loads, pitch=pitch, refine=True, film=spec.get("film"), fixed=fixed,taps=taps)
        if request is not None:
            from .access_guard import conflicts
            report["intent"] = request
            report["intent_conflicts"] = conflicts(snapshot,request,loads=loads)
        if checks:
            report["checks"] = analyze(snapshot, checks, pitch, True,results=report["results"])
            report["checks_sha256"] = digest(checks)
        return report

    with quadratures():
        return replay(files, measure, spec["axes"], pitch=spec.get("pitch_mm", .125),
                      attempts=spec.get("attempts", 4))
