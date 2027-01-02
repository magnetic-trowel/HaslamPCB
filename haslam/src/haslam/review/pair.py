# SPDX-License-Identifier: GPL-3.0-or-later
"""A costed edit and its competing risks, in one model-facing response."""

from . import __version__, charge
from .contrast import contrasts
from .dc import pitch_plan
from .edit_screen import preflight
from .portfolio import evaluate
from .session import Session
from .summary import digest


def _electric(report):
    """Preserve source identity, intervals and withheld probes. No synthetic slew."""
    out={}
    for net,test in report["tests"].items():
        levels=test["levels"]
        axes={}
        for name,values in test["axes"].items():
            intervals=[]
            for key in ("before","after"):
                intervals.append([values[key][end] for end in ("low","high")])
            axes[name]=dict(ranges=intervals,direction=values["direction"])
        out[net]=dict(axes=axes,pitch_mm=[v["pitch_mm"] for v in levels],
                      displaced_check=len(levels)>2,held=test["held"])
        if test.get("expanded_panel_budget"):
            out[net]["expanded_panel_budget"]=True
    return dict(sources=out,warnings=report["warnings"],scope=(
        "One source at 1 V, others clamped to zero. world_pF measures exterior charge per volt. "
        "No receiver voltage, leakage current or radiation prediction."))


def review(board,before,loads,*,checks=None,film=None,intent=None,pitch=None,refill=None,
           sources=None,refine=False,session=None,receipt=None):
    """Use the exact portfolio and charge paths on a single pair of saved inputs."""
    if not isinstance(loads,dict) or not loads:
        raise ValueError("supply nonempty balanced --loads")
    if checks is None:
        checks={}
    if not isinstance(checks,dict) or film is not None and (not isinstance(film,dict) or not film):
        raise ValueError("use named checks and a nonempty film object when supplied")
    if sources is not None:
        charge.validate(sources)
    if session is None:
        session=Session()
    parent=session.snapshot(before)
    previous=parent.saved if refill is None else None
    current=session.snapshot(board,previous=previous)
    checked=current.with_refill(refill) if refill is not None else current
    if receipt is not None:
        from .realization import verify
        staged=verify(checked.board,receipt,loads=loads,checks=checks,intent=intent,film=film,charge=sources)
        if "parent_sha256" in receipt:
            staged["relative_to_before"]=receipt["parent_sha256"]==parent.saved.board_sha256
    pins=preflight(checked,before=parent)
    holds={}
    if pins["count"]:
        holds["terminal_changes"]=pins["count"]
    if any(pins["unresolved_fill"].values()):
        holds["fill"]=pins["unresolved_fill"]
    auto=None
    if pitch=="auto":
        auto=pitch_plan(checked,parent,heat=bool(checks.get("heat")))
        pitch=auto["first_mm"]
    if pitch is None:
        pitch=.125
    spec=dict(boards=dict(before=str(before),after=str(board)),baseline="before",loads=loads,
              checks=checks,pitch_mm=pitch)
    if intent is not None:
        spec["intent"]=intent
    if film is not None:
        spec["film"]=film
    if refill is not None:
        spec["refill_records"]={"after":refill}
    replay=evaluate(spec,refine=refine,session=session)
    rows=replay["records"]
    if replay["unresolved"]:
        holds["paired"]=replay["unresolved"]
    if replay["missing"]:
        holds["missing"]=replay["missing"]
    # Do not issue a single-axis nomination or prune based on a subset of
    # the declared risks. The charge test has a different physical scope.
    table=contrasts(replay)
    keys=table["order"]
    docs=dict(schema="haslam.review.pair/1",solver_version=__version__,
              board_sha256={k:rows[k]["board_sha256"] for k in keys},
              case_sha256=digest(dict(loads=loads,checks=checks,film=film,intent=intent,sources=sources)),
              order=keys,terminal_changes=dict(count=pins["count"],examples=pins["changes"]),
              requested_mm=[pitch,pitch/2]+([pitch/4] if refine else []),
              holds=holds,native="unchecked",recommended=None,
              scope="Saved copper only. Compare intervals by column. Ranges span numerical samples. "
                    "Keep both on overlap, missing evidence or competing objectives. "
                    "Verify schematic, access, refill, native rules, opens and assembly separately.")
    if auto:
        docs["pitch_plan"]=auto
    if receipt is not None:
        docs["staged"]=staged
    for field in ("measurements","vs_input","signed","not_shown","flags","tap_roles",
                  "metal_vs_input","magnetic_scope"):
        if table.get(field):
            docs[field]=table[field]
    # Land balance is a per-device warning. Equal counts can hide a new
    # problem on another device. A saved pour can also change tie geometry.
    for field in ("land_warnings","conditional_nets","refill_evidence","confirmation"):
        vals={k:rows[k][field] for k in keys if rows[k].get(field)}
        if vals:
            docs[field]=vals
    relief=pins["thermal_relief"]
    if any(relief[k] for k in ("advisory_count","unverified_count","other_reductions","skipped")):
        docs["thermal_relief"]=relief
    if sources is not None:
        extra=charge.run(checked,sources,before=parent,shift=refine)
        docs["charge"]=_electric(extra)
        if extra["holds"]:
            holds["charge"]=extra["holds"]
    if (session.snapshot(before) is not parent or
            session.snapshot(board,previous=previous) is not current):
        raise ValueError("board or project rules changed during paired review")
    if receipt is not None and receipt.get("schema")=="haslam.review.staged/1":
        from . import copper_followup
        copper_followup.measured(parent, receipt, docs)
    docs["status"]="held" if holds else "screen_only"
    return docs


def _common_electric(drawings,sources,refine):
    """Every apparent minimum uses the same two grids and every eligible peer."""
    from math import isfinite
    from shapely.errors import GEOSException
    # Charge can solve a drawing which failed a different field test. Bind
    # the results at the source, before any ranking exclusions are applied.
    names=tuple(drawings)
    copies=[drawings[k] for k in names]
    result,missing={},{}
    objectives=[]
    for test in sources:
        net=test["net"]
        try:
            depth,er,panels=charge.columns(copies,test,refine)
            if any(len(group)!=len(names) for _,_,group in panels):
                raise ValueError("unmatched drawing in charge mesh")
            bad={label for _,_,variants in panels for r in variants for label in r["invalid_sign"]}
            axes={}
            current=dict(pitch_mm=[h for h,_,_ in panels],origin_mm=[c for _,c,_ in panels],
                         dielectric_mm=depth,effective_er=er,axes=axes)
            if charge.expanded(panels):
                current["expanded_panel_budget"]=True
            keys=sorted({label for _,_,variants in panels for r in variants for label in r["values"]}-bad)
            fronts=[]
            for name in keys:
                spans=[]
                for index in range(len(copies)):
                    values=[x for _,_,group in panels for x in group[index]["values"][name]]
                    if not all(isfinite(x) and x>0 for x in values):
                        raise ValueError("unresolved electrode charge")
                    spans.append([min(values),max(values)])
                axes[name]=spans
                # A reference's share can increase when its clamping improves.
                # Keep it descriptive. Slew is common, not a separate vote.
                if name!="reference_pF":
                    fronts.append((net,name,spans))
                if name.startswith("victim_pF/") and "dv_dt_V_s" in test:
                    scale=test["dv_dt_V_s"]*1e-12
                    currents=[[z*scale for z in span] for span in spans]
                    if any(not isfinite(v) or v<=0 for item in currents for v in item):
                        raise ValueError("unrepresentable displacement current")
                    axes[name.replace("victim_pF/","clamped_A/",1)]=currents
            result[net]=current
            objectives.extend(fronts)
            if bad:
                missing[net]=sorted(bad)
                # A common-grid refusal can originate on a single variant.
                # Name the implicated copies without disclosing invalid values
                # or dropping a peer in order to obtain a favorable range.
                current["unresolved"]=[
                    dict(id=name,level=j,axes=sorted(set(r["invalid_sign"])))
                    for j,(_,_,group) in enumerate(panels)
                    for name,r in zip(names,group,strict=True) if r["invalid_sign"]]
        except (ValueError,GEOSException) as err:
            missing[net]=[str(err)]
    return result,missing,objectives


def _retain(order,original,probes,holds):
    """A risk can veto removal. Never promote a partial measurement to a winner."""
    if holds or len(order)<2 or not probes:
        return list(order),[]
    leaders=[]
    for source,axis,ranges in probes:
        for i,key in enumerate(order):
            if all(i==j or ranges[i][1]<v[0] for j,v in enumerate(ranges)):
                leaders.append(dict(source=source,axis=axis,id=key))
    index={key:i for i,key in enumerate(order)}
    def survives(key):
        for peer in original.get(key,[]):
            if peer in index and all(v[index[peer]][1]<=v[index[key]][0] for _,_,v in probes):
                return False
        return True
    return [k for k in order if survives(k)],leaders


def _offers(comparison, active, kept, risks, holds):
    """Explain saved changes against the registered input on unrounded common axes."""
    from .trade import _changed_signs, direction, interval
    base = comparison["baseline"]
    records = comparison["records"]
    proposals = comparison["proposals"]
    result = dict(original=base, proposals=proposals, changes={}, withheld=sorted(set(proposals)-set(active)),
                  scope="Declared authorship, checked file digests. Keep the original. "
                        "Ranges are sample envelopes. No native signoff or overall winner.")
    if holds or base not in active:
        result["suspended"] = True
        return result
    original = records[base]
    j = active.index(base)
    for i,key in enumerate(active):
        if key==base:
            continue
        row = records[key]
        signs = _changed_signs(row,original)
        entry = dict(retained=key in kept, polarity_changes=signs, lower=[], higher=[], overlap=[])
        for axis in sorted(row["samples"].keys() & original["samples"].keys()):
            change = direction(interval(row,axis),interval(original,axis))
            if change!="same" and axis not in signs:
                entry[change].append(axis)
        for net,axis,spans in risks:
            change = direction(spans[i],spans[j])
            if change!="same":
                entry[change].append(dict(source=net,axis=axis))
        result["changes"][key] = entry
    return result


def alternatives(path,request,*,refine=False):
    """Screen the union of independently proposed copies without choosing for the designer."""
    from .summary import read_json
    return screen_manifest(path,request,read_json(path),refine)


def screen_manifest(path,request,manifest,refine):
    if isinstance(manifest,dict) and "verify_axes" in manifest:
        from .selective import verify
        if not refine:
            raise ValueError("verify_axes requires --refine")
        spec=dict(manifest)
        axes=spec.pop("verify_axes")
        view=_alternatives(path,request,spec,False)
        verify(view,spec,axes,lambda subset:_alternatives(path,request,subset,True))
        view["case_sha256"]=digest(dict(portfolio=manifest,sources=request))
        return view
    return _alternatives(path,request,manifest,refine)


def _alternatives(path,request,manifest,refine):
    if (not isinstance(manifest,dict) or not ("blank" in manifest or "baseline" in manifest)
            or len(manifest.get("boards",{}))<2 or "independent" in manifest):
        raise ValueError("use two or more saved boards with baseline or blank. Verify the final choice separately")
    tests=charge.validate(request)
    saved={}
    comparison=evaluate(manifest,manifest=path,refine=refine,observed=saved,charge_request=request)
    rows=comparison["records"]
    view=contrasts(comparison)
    keys=view["order"]
    holds={}
    if comparison["unresolved"]:
        holds["paired"]=comparison["unresolved"]
    if comparison["missing"]:
        holds["missing"]=comparison["missing"]
    active=[k for k in keys if k not in comparison["unresolved"]]
    # A magnetic sign disagreement blocks joint ranking but need not
    # suppress an independent measurement of clean conductor surfaces.
    # Charge has its own connectivity, fill, dielectric and sign checks.
    problems={k:charge.issues(saved[k]) for k in keys}
    problems={k:v for k,v in problems.items() if v}
    if problems:
        holds["copper"]=problems
    electric_keys=[k for k in keys if k not in problems]
    grids,miss,risks={}, {}, []
    if len(electric_keys)<2:
        holds["charge"]="need two comparable layouts"
    else:
        grids,miss,risks=_common_electric({k:saved[k] for k in electric_keys},tests,refine)
        if miss:
            holds["charge"]=miss
    if any(rows[k].get("fill_precision") for k in keys):
        holds["fill_precision"]="inspect reported joins"
    kept,leaders=_retain(active,comparison["dominated_by"],risks,holds)
    if "proposals" in comparison:
        view["offers"] = _offers(comparison,active,kept,risks,holds)
    # The underlying proposal and its complement list do not see the new
    # field probes. Do not expose those as a decision on jointly measured axes.
    view.pop("preferred",None)
    view.pop("complements",None)
    if holds:
        view["only_separated_minimum"]={}
    view.update(schema="haslam.review.alternatives/1",solver_version=__version__,
          board_sha256={k:rows[k]["board_sha256"] for k in keys},
          case_sha256=digest(dict(portfolio=manifest,sources=request)),
          holds=holds,native="unchecked",recommended=None,status="held" if holds else "screen_only",
          land_warnings={k:rows[k]["land_warnings"] for k in keys if rows[k].get("land_warnings")},
          conditional_nets={k:rows[k]["conditional_nets"] for k in keys if rows[k].get("conditional_nets")},
          refill_evidence={k:rows[k]["refill_evidence"] for k in keys if rows[k].get("refill_evidence")},
          confirmation={k:rows[k]["confirmation"] for k in keys if rows[k].get("confirmation")},
          warnings={k:saved[k].warnings for k in keys if saved[k].warnings},
          retained=kept,pending_review=list(keys) if holds else [],
          charge=dict(order=electric_keys,sources=grids,only_separated_minimum=leaders,
            diagnostic_only=bool(holds),
            scope="Ranges per named axis in charge.order. One volt with all other conductors clamped. "
                  "Reference charge is descriptive. No receiver voltage, radiation or insulation model."),
          retention="On a hold keep every copy in pending_review. Retained alone excludes "
                    "unresolved copies. Otherwise electric pickup, exterior "
                    "and drive charge can veto ordinary portfolio dominance. Check withheld cases separately.")
    return view
