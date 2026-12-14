# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze an engineering load once, on the original circuit, before changing any geometry."""
from copy import deepcopy

from haslam.circuit.brief import build
from haslam.excite import loads, models
from haslam.intent.facts import check_facts
from haslam.stage import ledger


def project_fraction(board):
    """Independent of routing, transforms, job order and checkout path."""
    from hashlib import sha256
    import json
    terminals = sorted((f.ref, f.value or "", sorted((p.number or "", p.net or "") for p in f.pads))
                       for f in board.footprints)
    fingerprint = sha256(json.dumps(terminals).encode()).digest()
    return round(.30 + .65 * int.from_bytes(fingerprint[:8], "big") / (2**64-1), 8)


def define(board, facts, *, fraction=None, replace_evaluation=False, brief=None):
    """Preserve stated loads. Replacing generated corpus loads is an explicit import operation."""
    if fraction is None:
        fraction = project_fraction(board)
    if not .30 <= fraction <= .95:
        raise ValueError("design load fraction must be 0.30 to 0.95")
    result = deepcopy(facts or {})
    cells = result.setdefault("cells", {})
    brief = brief or build(board, facts=False)
    structures = [st for st in brief["structures"] if st["kind"] == "commutation_cell"]
    design, ctx = None, None
    records = {}
    targets = {}
    for st in structures:
        key = st["id"]
        spec = cells.setdefault(key, {})
        old = spec.get("I_out_A")
        generated = replace_evaluation and str(spec.get("why", "")).startswith("stated load for evaluation:")
        if "I_switch_A" in spec or "I_A" in spec or (old is not None and not generated):
            records[key] = dict(source="preserved", I_out_A=old)
            continue
        if generated:
            spec.pop("I_out_A", None)
            spec.pop("why")
        if design is None:
            design = models.build(board, brief)
            ctx = ledger._Ctx(board, brief)
        data = ledger.stage_facts(board, st, dict(brief=brief, intent=result))
        rail = data.get("out_net")
        stated = (result.get("nets", {}).get(rail) or {}).get("I_A")
        if stated is not None:
            spec["I_out_A"] = stated
            records[key] = dict(source="rail", I_out_A=stated)
            continue
        def value(k):
            return (data.get(k) or {}).get("value")
        ctrl = st.get("controller")
        d = loads.stage_default(key, dict(st, vout=rail), brief, design, result,
                                ctx.text(ctrl) if ctrl else "", data["topology"],
                                value("V_in_V"), value("V_out_V"), value("eta"))
        if d:
            rating, basis = d["R"], d["R_basis"]
            limits = d["ratings"]
            source = "model" if any(s in basis for s in ("prior", "est.", "connector")) else "component"
        else:
            # A motor leg has no DC-DC output ratio. Keep its current a scenario only.
            rec = data["I_out_A"]
            rating, basis = rec["interval"][1], rec["basis"]
            limits = []
            source = "class" if rec["source"] == "class prior" else "ledger"
        current = fraction * rating
        if not current > 0:
            raise ValueError(f"{key}: no positive output rating")
        if rail and generated:
            targets.setdefault(rail, []).append(current)
        spec.update(I_out_A=current, I_out_fraction=fraction,
                    why=f"Assumed design load {fraction:g} x {rating:g} A output equivalent ({source}, {basis})")
        records[key] = dict(source=source, I_out_A=current, fraction=fraction,
                            rating_A=rating, basis=basis, limits=limits, previous_A=old, rail=rail)
    if replace_evaluation:
        redistribute(result, targets)
    check_facts(result)
    return result, records

def redistribute(facts, targets):
    """Normalize synthetic rail sinks together. Never edit real part loads.

    Drop stale synthetic allocations where the circuit cannot identify a unique
    output, so the DC planner can infer the loads instead of counting them twice.
    """
    from collections import defaultdict
    by_rail = defaultdict(list)
    for part in facts.get("parts", {}).values():
        if not str(part.get("why","")).startswith("stated load for evaluation:"):
            continue
        for rail, current in part.get("I_A_by_rail", {}).items():
            by_rail[rail].append((part, current))
    for rail, shares in by_rail.items():
        total = sum(c for _, c in shares)
        loads = targets.get(rail, [])
        for part, current in shares:
            for field in ("I_A_by_rail", "I_sustained_A_by_rail"):
                if rail not in part.get(field, {}):
                    continue
                if len(loads) == 1 and total > 0:
                    part[field][rail] *= loads[0]/total
                else:
                    del part[field][rail]
                if not part[field]:
                    del part[field]
            part["why"] = "Assumed design allocation from generated rail shares"
