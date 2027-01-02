# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read a saved charged comparison. Never select, regrade or discard a layout."""

from math import isfinite
from re import fullmatch

from .contrast import caption
from .summary import digest


def _indices(order, expected):
    if (not isinstance(order,list) or len(order)<2 or len(order)!=len(expected)
            or any(not isinstance(k,str) or not k for k in order) or set(order)!=set(expected)):
        raise ValueError("unmatched or duplicate board columns")
    return {k:i for i,k in enumerate(order)}


def _span(raw):
    v=raw if isinstance(raw,list) else [raw,raw]
    if (len(v)!=2 or any(type(x) not in (int,float) or x<0 or (type(x) is float and not isfinite(x)) for x in v)
            or v[0]>v[1]):
        raise ValueError("invalid saved magnitude")
    return v


def magnetic_scope(table,base):
    """Keep partial and closed comparisons separate even if the ranks agree."""
    out = {}
    for key,values in table.items():
        kind,_,loop = key.partition("/")
        if kind not in ("drive_copper_nH","copper_partial_pH","mutual_pH","magnetic_uV"):
            continue
        row = out.setdefault(loop,{})
        scope = {"drive_copper_nH":"drive_self","copper_partial_pH":"copper_transfer",
                 "mutual_pH":"closed_transfer","magnetic_uV":"closed_voltage"}[kind]
        row[scope] = key
        if scope=="copper_transfer" and (closed:=table.get("mutual_pH/"+loop)):
            def direction(data,name):
                if data[name] is None or data[base] is None:
                    return 0
                a,b = _span(data[name]),_span(data[base])
                return int(a[0]>b[1])-int(b[0]>a[1])
            row["closure_reversals"] = [n for n in values if direction(values,n)*direction(closed,n)<0]
    return out


def _columns(axes,index):
    if not isinstance(axes,dict):
        raise ValueError("invalid saved measurements")
    table={}
    for name,samples in axes.items():
        if not isinstance(samples,list) or len(samples)!=len(index):
            raise ValueError("missing saved measurement column")
        table[name]={k:samples[i] for k,i in index.items()}
        for v in samples:
            if v is not None:
                _span(v)
    return table


def _leads(leader,values):
    if leader not in values or any(x is None for x in values.values()):
        raise ValueError("minimum has missing input")
    lo,hi=_span(values[leader])
    others=[_span(x) for k,x in values.items() if k!=leader]
    if any(x[1]<lo for x in others):
        raise ValueError("contradictory saved minimum")
    # A separated unrounded reading can become a tie on display.
    return all(hi<x[0] for x in others)


def _higher(axes,base,choice):
    return sorted(k for k,v in axes.items() if v[base] is not None and v[choice] is not None
                  and _span(v[choice])[0]>_span(v[base])[1])


def _risk(name):
    return name in ("source_pF","world_pF") or name.startswith("victim_pF/")


def _overview(out,report,ordinary,electric):
    inspect={}
    polarity={caption(p)[0] for flags in report["flags"].values()
              for p in flags.get("polarity_changed",())}
    unresolved=set(ordinary)
    unknown={s:{k for k in axes if _risk(k)} for s,axes in electric.items()}
    for k,leader in report["only_separated_minimum"].items():
        if k not in ordinary:
            raise ValueError("unknown measurement")
        if k not in polarity and _leads(leader,ordinary[k]):
            inspect.setdefault(leader,{}).setdefault("low",{})[k]=ordinary[k][leader]
            unresolved.remove(k)
    for r in report["charge"]["only_separated_minimum"]:
        s,k,leader=r["source"],r["axis"],r["id"]
        if k not in unknown.get(s,()):
            raise ValueError("unknown or repeated charge minimum")
        if _leads(leader,electric[s][k]):
            low=inspect.setdefault(leader,{}).setdefault("low_charge",{})
            low.setdefault(s,{})[k]=electric[s][k][leader]
            unknown[s].remove(k)
    base=report["baseline"]
    other={k:{} for k in report["retained"] if k not in inspect}
    for name,item in {**inspect,**other}.items():
        if name==base:
            continue
        if worse:=_higher(ordinary,base,name):
            item["higher"]=worse
        # An option can have useful tradeoffs without a global minimum.
        # Include it even if every displayed range overlaps the baseline.
        if name in other and (better:=_higher(ordinary,name,base)):
            item["lower"]=better
        for net,inputs in electric.items():
            if risk:=[k for k in _higher(inputs,base,name) if _risk(k)]:
                item.setdefault("higher_charge",{})[net]=risk
            if name in other and (gain:=[k for k in _higher(inputs,name,base) if _risk(k)]):
                item.setdefault("lower_charge",{})[net]=gain
    out.update(inspect=inspect,also_retained=other,unresolved=sorted(unresolved),
               unresolved_charge={s:sorted(axes) for s,axes in unknown.items() if axes},
               scope="Low is a separated minimum on one displayed axis. Also retained lists options "
                     "without a minimum. Higher and lower compare magnitudes to baseline only. "
                     "Check polarity. Mesh ranges are not error bounds. Use --variant ID for values.")


def _pair(out,report,ordinary,electric,choice):
    base=report["baseline"]
    order=[base,choice] if base!=choice else [base]
    def subset(rows):
        return {axis:[values[k] for k in order] for axis,values in rows.items()}
    out.update(order=order,board_sha256={k:report["board_sha256"][k] for k in order},
               measurements=subset(ordinary),charge={s:subset(rows) for s,rows in electric.items()},
               signed={a:{k:v[k] for k in order if k in v} for a,v in report["signed"].items()
                       if any(k in v for k in order)},
               flags={k:_display_flags(report["flags"][k]) for k in order if k in report["flags"]},
               scope="Ranges in order, including clamped pF per source. Reference charge is descriptive. "
                     "Check signs, closure and other retained layouts in the full file. "
                     "No native clearance or operating-limit decision.")


def _display_flags(flags):
    if "polarity_changed" not in flags:
        return flags
    return dict(flags,polarity_changed=[caption(k)[0] for k in flags["polarity_changed"]])


def brief(report,choice=None):
    """Compress a charged menu or extract a pair in unambiguous column order."""
    if report.get("schema")!="haslam.review.alternatives/1" or report["native"]!="unchecked":
        raise ValueError("expected a saved alternatives screen")
    order=report["order"]
    hashes=report["board_sha256"]
    columns=_indices(order,hashes)
    if (report["baseline"]!=order[0] or choice is not None and choice not in columns
            or not all(fullmatch("[a-f0-9]{64}",h) for h in [*hashes.values(),report["case_sha256"]])):
        raise ValueError("invalid baseline, case, board or variant ID")
    held=bool(report["holds"])
    charge=report.get("charge")
    if not isinstance(charge,dict) or type(charge.get("diagnostic_only")) is not bool:
        raise ValueError("missing charge.diagnostic_only evidence. Regenerate the saved comparison "
                         "with --portfolio, --tradeoffs and --charge before requesting a handoff")
    if (report["status"]!=("held" if held else "screen_only") or charge["diagnostic_only"]!=held
            or not held and (report["pending_review"] or report["missing"] or not report["retained"])
            or set(report["retained"])-columns.keys() or set(report["flags"])-columns.keys()
            or any(v.get("withheld") for v in report["flags"].values()) and not held):
        raise ValueError("inconsistent comparison status")
    out=dict(schema="haslam.review.alternatives-brief/1",solver_version=report["solver_version"],
             case_sha256=report["case_sha256"],report_digest=digest(report),baseline=order[0],
             native="unchecked",status=report["status"],recommended=None,not_shown=report["not_shown"])
    if "verification" in report:
        out["verification"]=report["verification"]
    out.update(build=report.get("build"),heat_coverage=report.get("heat_coverage"))
    if out["build"] is None or out["heat_coverage"] is None or out["not_shown"]:
        out["coverage_note"]="Check the full records for omitted quantities and unreported assumptions."
    if held:
        _indices(report["pending_review"],columns)
        out.update(holds=report["holds"],pending_review=order,
                   step="Keep all copies. Resolve holds and remeasure before comparing.")
        # Older reports mislabeled withdrawn leaders as conflicts when
        # refinement was held for an unrelated reason. Preserve the source.
        fine=report.get("refined_subset",{})
        audit=report.get("verification",{})
        if fine.get("holds") and audit.get("state")=="held":
            if digest(fine)!=audit["refinement_sha256"]:
                raise ValueError("changed refinement evidence")
            out["verification"]=dict(audit,conflicts=[],refinement_holds=fine["holds"],
                                     withdrawn=[k for k,v in audit["original"].items() if v is not None])
            out["holds"]=dict(report["holds"],verification=["refinement held"])
            out["step"]="Check verification.refinement_holds. Withdrawn leaders are unverified. Keep all copies."
        return out,True
    electric_order=_indices(charge["order"],columns)
    ordinary=_columns(report["measurements"],columns)
    electric={s:_columns(row["axes"],electric_order) for s,row in charge["sources"].items()}
    if not electric or not ordinary or not all(any(_risk(k) for k in r) for r in electric.values()):
        raise ValueError("incomplete saved comparison")
    out["retained"]=report["retained"]
    if fields:=magnetic_scope(ordinary,order[0]):
        out["magnetic_scope"] = fields
        out["magnetic_note"] = ("Compare drive self and copper transfer with matching copper-only ports. "
                                "Closed transfer includes assumed links. Check actual closure on a reversal.")
    if report["flags"]:
        out["inspect_flags"]={k:sorted(row) for k,row in report["flags"].items()}
        if choice is None:
            changed={k:_display_flags(row)["polarity_changed"] for k,row in report["flags"].items()
                     if row.get("polarity_changed")}
            if changed:
                out["polarity_changed"]=changed
    if cautions:={k:sorted(report[k]) for k in ("land_warnings","conditional_nets","warnings")
                  if report.get(k)}:
        out["check_full_report"]=cautions
    if choice is None:
        _overview(out,report,ordinary,electric)
        from .selection import queue
        if plan:=queue(report,ordinary,electric):
            out["inspection_queue"]=plan
    else:
        _pair(out,report,ordinary,electric,choice)
    return out,False
