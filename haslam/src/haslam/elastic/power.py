# SPDX-License-Identifier: GPL-3.0-or-later
"""Cheap power estimates for placement and routing. Only the final sheet solve certifies a candidate."""
import math

from haslam import materials
from haslam.physics import operating_copper, width


def currents(board, brief, operating, policy, amps, pad_currents, notes):
    """Prefer prescribed net loads, otherwise retain the larger of the DC plan and part envelope."""
    from haslam.route.power_copper import classify, net_currents
    from haslam.route.copper_opt import parse_policy, validate_injections

    pins = {}
    refs = {}
    for fp in board.footprints:
        for p in fp.pads:
            if p.net:
                pins.setdefault(p.net, set()).add(f"{fp.ref}.{p.number}")
                refs.setdefault(fp.ref, set()).add(p.net)
    rails, returns, _, _ = classify(brief or {}, board.nets)
    cfg = parse_policy(policy, rails | returns) if policy is not None else None
    if cfg:
        cfg["nets"] = {n: dict(s) for n, s in cfg["nets"].items()}
    specs = cfg["nets"] if cfg else {}
    inferred = net_currents(operating, refs, rails, returns)
    for n in sorted(inferred.keys() | specs.keys()):
        spec = specs.get(n)
        a = spec["amps"] if spec else inferred[n]
        if not spec and a <= amps.get(n, 0):
            continue
        keys = sorted(pins.get(n, ()))
        inj = spec.get("injections") if spec else None
        if inj is not None:
            validate_injections(n, inj, keys)
        else:
            inj = {k: pad_currents.get(k, 0.) for k in keys}
            if not any(v > 0 for v in inj.values()) or abs(sum(inj.values())) > 1e-8:
                if len(keys) != 2:
                    if spec:
                        raise ValueError(f"Specify balanced pad injections for {n}")
                    notes.append(f"{n}: no balanced pad split for part envelope")
                    amps[n] = a
                    continue
                inj = {keys[0]: a, keys[1]: -a}
                notes.append(f"{n}: assumed two-terminal direction")
        if spec and len(keys) > 2:
            spec["injections"] = inj
        scale = a / sum(v for v in inj.values() if v > 0)
        pad_currents.update({k: scale * inj.get(k, 0.) for k in keys})
        amps[n] = a
    return cfg


def target(ns, length=0.):
    s = ns.power_limits or {}
    need = operating_copper.target(s, ns.current, ns.copper_mm, length)
    return min(need, s.get("max_width_mm", math.inf))


def row_need(ns, drill):
    """Minimum barrel count from the adiabatic density limit for a two-terminal series transition."""
    if len(ns.pins) != 2 or not ns.power_limits:
        return 1
    return max(1, math.ceil(ns.current / (materials.barrel_area_mm2(drill) * width.J_MAX * width.MARGIN)))


def via_equivalent(ns, height, drill):
    """Equivalent trace length from Rbarrel / R' plus the single-barrel density constraint."""
    s = ns.power_limits or {}
    trace = operating_copper.estimates(s, ns.copper_mm)[0]
    area = materials.barrel_area_mm2(drill)
    length = (height * ns.width * ns.copper_mm / area
              * operating_copper.estimates(s, materials.VIA_PLATING_MM)[0] / trace)
    if row_need(ns, drill) > 1:
        # A single barrel violates the gate. Price at least the entire allowable trace length.
        # a drop length: the RMS voltage multiplier, not the loss one (they differ only with harmonics)
        volt = operating_copper.estimates(s, ns.copper_mm)[1]
        length = max(length, s["drop_mv"] * 1e-3 * width.MARGIN * ns.width * ns.copper_mm
                     / (ns.current * materials.RHO_CU_OHM_MM * volt))
    return length


def marginal_cost(ns, cfg):
    """Tie-break equally constrained band searches by the cost of detouring one further mm."""
    if cfg["objective"] == "cheapest":
        if not any(k.startswith("price_per_") for k in cfg):
            return ns.width
        price = ns.width * cfg.get("price_per_mm2", 0.) + cfg.get("price_per_mm", 0.)
        if price:
            return price
    trace = operating_copper.estimates(ns.power_limits, ns.copper_mm)[0]
    return (ns.current ** 2 * materials.RHO_CU_OHM_MM * trace
            / (ns.width * ns.copper_mm))


def prepare(design):
    """Refresh drop estimates once after seeding, before the first plan, without pricing each A* edge."""
    from . import price
    pr = price.of(design)
    loads = {}
    for name in design.power_policy["nets"]:
        ns = design.nets[name]
        length = math.dist(*(design.pad_point(*p) for p in ns.pins)) if len(ns.pins) == 2 else 0.
        ns.width = max(ns.seed_width, target(ns, length))
        ns.marginal_cost = marginal_cost(ns, design.power_policy)
        pr._via.pop(name, None)
        drill = max(ns.via_drill, (getattr(design, "hole_rules", None) or {}).get("via_drill_min") or 0.)
        loads[name] = dict(amps=ns.current, target_mm=ns.width, seed_mm=ns.seed_width, via_mm=pr.via_mm(name),
                           density_min_barrels=row_need(ns, drill), marginal_cost=ns.marginal_cost)
    return loads


def finish(path, design, baseline, *, info=None, fills=None):
    """Only optimize named nets, after any bridge. Keep the original file until the candidate clears DRC."""
    import hashlib
    import tempfile
    from pathlib import Path
    from haslam.route import copper_opt, critical_write, power_copper
    from . import io

    path = Path(path)
    pc = power_copper.PowerCopper(path, dict(optimization=design.power_policy, neck="selective"),
                                  info=info, fills=fills, brief=design.brief)
    with critical_write.seeded_uuids(hashlib.sha256(path.read_bytes()).hexdigest()):
        pc.select_necks()
        copper_opt.optimize(pc, pc.o["optimization"])
    result = dict(objective=design.power_policy["objective"], nets=pc.stats["optimization"],
                  checked=baseline is not None, accepted=False)
    with tempfile.TemporaryDirectory(dir=path.parent) as td:
        candidate = Path(td) / path.name
        pc.write(candidate, kinds=("widen",))
        current = None
        if baseline is not None:
            current = io.judge(candidate, design=design)
            if (current.get("unconnected_count", len(current["unconnected"])) >
                    baseline.get("unconnected_count", len(baseline["unconnected"])) or
                    any(v > baseline["counts"].get(k, 0) for k, v in current["counts"].items())):
                result["reason"] = "DRC regression"
                return result, baseline
        from haslam.route.electrical import Gate
        gate = Gate(getattr(design, "source", None) or path, design.power_policy)
        result["electrical"] = gate.check(path, candidate)
        if not result["electrical"]["accepted"]:
            result["reason"] = "electrical verification rejected"
            return result, baseline
        candidate.replace(path)
    result["accepted"] = True
    return result, current
