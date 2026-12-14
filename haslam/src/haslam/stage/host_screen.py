# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional pre-route cooling bound for independent host operating cases."""


def screen(board, facts, *, hot=False):
    """Use the Stage 12 CCM adapter when installed. Never infer simultaneous loads."""
    from . import cells, thermal
    from . import cycle, cycle_export, operating_cases

    scenario = operating_cases.probe(facts, hot=hot)
    plan = thermal.package_plan(board, scenario)
    results = []
    for cell in plan["cells"]:
        row = dict(cell=cell["id"], kind=cell["class"], state="unresolved")
        results.append(row)
        try:
            kind = cell["class"]
            if kind not in ("buck", "boost") or cell.get("topology") not in (None, kind):
                raise ValueError("requires a plain buck or boost")
            op = cells._operating_point(board, cell, scenario)
            dev = cycle.device(board, scenario, cell, plan)
            row.update(cycle_export.cooling_floor(plan, kind, op, dev))
        except (KeyError, ValueError, ArithmeticError, TypeError) as exc:
            row["reason"] = str(exc)
    return dict(hot=hot, verified=False, cells=results, state=decision(results))


def decision(rows):
    """A single impossible required scenario vetoes the entire host under this model."""
    if any(r["state"] == "additional_cooling" for r in rows):
        return "additional_cooling"
    if not rows or any(r["state"] != "not_ruled_out" for r in rows):
        return "unresolved"
    return "not_ruled_out"


def switch_case(board, cell, feed, load, amps_in, amps_out, shares):
    """Mean signed switch excitation for an explicitly identified CCM topology.

    Stage 12 resolves the actual contacts by UUID on a private board copy.
    Feed and load maps each contain unit fractions per power and return rail.
    """
    from math import isfinite, fsum
    from . import cycle_export
    if not all(not isinstance(v, bool) and isfinite(v) and v > 0 for v in (amps_in, amps_out)):
        raise ValueError("invalid mean operating currents")
    kind = cell["class"]
    if cell.get("topology") not in (None, kind):
        raise ValueError("unsupported switch topology")
    if kind == "buck" and amps_out > amps_in:
        winding, port = amps_out, amps_in
    elif kind == "boost" and amps_in > amps_out:
        winding, port = amps_in, amps_out
    else:
        raise ValueError("unsupported switch duty")
    clone, (a, b, _) = cycle_export.bind(board, cell, feed, load, split=shares)
    pins = {f"{f.ref}.{p.number}" for f in clone.footprints for p in f.pads if p.net == cell["sw"]}
    flow = {pin: winding*a.get(pin, 0.) + port*b.get(pin, 0.)
            for pin in sorted((a.keys() | b.keys()) & pins)}
    if abs(fsum(flow.values())) > 1e-9 or not any(x > 0 for x in flow.values()):
        raise ValueError("unbalanced switch contacts")
    return clone, flow


def switch_checks(board, fills, cell, case):
    """A DC switch screen can veto a trial. It cannot clear pulse or RMS limits."""
    from . import dc_screen
    if not case["splits"]:
        raise ValueError("explicit switch splits required")
    rows = []
    for split in case["splits"]:
        clone, flow = switch_case(board, cell, case["feed"], case["load"],
                                  case["input_A"], case["output_A"], split)
        for pitch in (.125, .0625):
            result, = dc_screen.screen(clone, fills, [], flow, pitch=pitch)
            if result["net"] != cell["sw"]:
                raise ValueError("unexpected switch rail")
            rows.append(dict(result, split=split, pitch_mm=pitch, flow=flow))
    return rows


def validate(switches, drives, facts):
    """Keep each switch excitation tied to the original independent drive."""
    from haslam.intent.facts import typical
    if not switches or set(switches) != {c["cell"] for c in drives}:
        raise ValueError("switch scenarios required for every driven cell")
    for key, case in switches.items():
        group = [c for c in drives if c["cell"] == key]
        rails = {c["rail"]: c for c in group}
        if (len(group) != 3 or set(rails) != {"vin", "vout", "gnd"}
                or case["input_A"] != rails["vin"]["current_A"]
                or case["output_A"] != typical(facts["cells"][key]["I_out_A"])
                or not case["splits"] or not isinstance(case["splits"], list)
                or not all(isinstance(s, dict) for s in case["splits"])):
            raise ValueError("inconsistent switch excitation")
        if (case["feed"].get(rails["vin"]["from"]) != 1.
                or case["load"] != {rails["vout"]["to"]: 1., rails["gnd"]["from"]: 1.}):
            raise ValueError("switch sources or sinks disagree with path checks")
    try:
        from .cycle_export import bind
        if not callable(bind):
            raise ValueError("invalid contact adapter")
    except ImportError as exc:
        raise ValueError("switch checks require Stage 12 cycle_export.bind") from exc
