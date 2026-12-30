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
        staged=verify(checked.board,receipt,loads=loads,checks=checks,intent=intent,film=film)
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
    docs["status"]="held" if holds else "screen_only"
    return docs
