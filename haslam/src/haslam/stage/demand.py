# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze an engineering load once, on the original circuit, before changing any geometry."""
from copy import deepcopy

from haslam.circuit.brief import build
from haslam.excite import loads, models
from haslam.intent.facts import check_facts
from haslam.stage import ledger


# where a facts dict records the values this module assumed (a structured field, never a string protocol): the
# provenance section the facts checker leaves to its readers (haslam.intent.facts.OTHER_SECTIONS)
ASSUMED = "assumed"


def assumed(facts):
    """{facts key: assumption row} of the values `define` assumed into these facts (empty when none)."""
    return ((facts or {}).get("provenance") or {}).get(ASSUMED) or {}


def _assume(facts, key, row):
    prov = facts.setdefault("provenance", {})
    prov.setdefault(ASSUMED, {})[key] = row


def define(board, facts, *, replace_evaluation=False, brief=None):
    """Preserve stated loads; give every other converter cell the load the brief's own estimate assumes.

    The estimate is haslam.excite.loads.stage_default (the evaluator's and the brief's: a role's share of the
    weakest output-equivalent rating of the cell's parts, with its interval), or, for a cell with no DC-DC output
    ratio (a motor leg), the ledger's I_out record (haslam.stage.ledger.stage_facts). Nothing is hashed or drawn:
    the same circuit always gets the same load, from its parts. Each assumed load is written as the cell's
    I_out_A (its typical) and recorded in provenance.assumed["cells.<id>.I_out_A"] with its interval, source,
    basis and the facts key that states it, so every reader can list it as an assumption (`assumed`).
    Replacing generated corpus loads is an explicit import operation (replace_evaluation)."""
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
        fact = f"cells.{key}.I_out_A"
        generated = replace_evaluation and (str(spec.get("why", "")).startswith("stated load for evaluation:")
                                            or fact in assumed(result))
        if "I_switch_A" in spec or "I_A" in spec or (old is not None and not generated):
            records[key] = dict(source="preserved", I_out_A=old)
            continue
        if generated:
            spec.pop("I_out_A", None)
            spec.pop("why", None)
            assumed(result).pop(fact, None)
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
            (current, lo, hi), source, basis = d["I_out"], d["source"], d["basis"]
            limits, ask = d["ratings"], d["ask"]
        else:
            # A motor leg has no DC-DC output ratio: the ledger's own I_out estimate, from its ratings or class
            rec = data["I_out_A"]
            current, (lo, hi), source, basis = rec["value"], rec["interval"], rec["source"], rec["basis"]
            limits, ask = [], f"State {fact} (A: a value or [lo, hi])."
        if not current > 0:
            raise ValueError(f"{key}: no positive output estimate")
        if rail and generated:
            targets.setdefault(rail, []).append(current)
        spec.update(I_out_A=current, why=f"assumed: {basis}")
        row = dict(subject=key, what="I_out_A", value=current, unit="A", interval=[lo, hi], source=source,
                   basis=basis, fact=fact, ask=ask, rail=rail)
        _assume(result, fact, row)
        records[key] = dict(row, I_out_A=current, limits=limits, previous_A=old, rail=rail)
    if replace_evaluation:
        redistribute(result, targets)
    check_facts(result)
    return result, records

def redistribute(facts, targets):
    """Normalize synthetic rail sinks together. Never edit real part loads.

    Drop stale synthetic allocations where the circuit cannot identify a unique
    output, so the DC planner can infer the loads instead of counting them twice.
    Each kept allocation is recorded in provenance.assumed (`assumed`) with the rail
    whose assumed load it shares, so a load sweep moves it with that load.
    """
    from collections import defaultdict
    by_rail = defaultdict(list)
    for ref, part in facts.get("parts", {}).items():
        if not str(part.get("why","")).startswith("stated load for evaluation:"):
            continue
        for rail, current in part.get("I_A_by_rail", {}).items():
            by_rail[rail].append((ref, part, current))
    for rail, shares in by_rail.items():
        total = sum(c for _, _, c in shares)
        loads = targets.get(rail, [])
        for ref, part, current in shares:
            for field in ("I_A_by_rail", "I_sustained_A_by_rail"):
                if rail not in part.get(field, {}):
                    continue
                if len(loads) == 1 and total > 0:
                    part[field][rail] *= loads[0]/total
                    _assume(facts, f"parts.{ref}.{field}.{rail}",
                            dict(subject=ref, what=field, rail=rail, value=part[field][rail], unit="A",
                                 source="derived", share_of=rail,
                                 basis=f"the generated share of {rail}'s assumed load {loads[0]:.4g} A",
                                 fact=f"parts.{ref}.{field}.{rail}"))
                else:
                    del part[field][rail]
                if not part[field]:
                    del part[field]
            part["why"] = "assumed: design allocation from generated rail shares"
