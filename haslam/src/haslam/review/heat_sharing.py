# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional second hypothesis for heat entering unspecified package pins.

Both hypotheses own the same copper heating, input watts, board and mesh.
An explicit user fraction always wins. Never let a single large exposed
land turn an assumption about package heat flow into a ranking decision.
"""
import math

import numpy as np
from scipy.sparse.linalg import splu

from .readback import contact_probes


def equal_fractions(spec, support):
    """Divide by independent numbered pins, never by repeated pad shapes."""
    fractions = {}
    assigned = spec.get("contacts", {})
    for ref, contact in support.items():
        if ref in assigned or not spec["part_W"][ref]:
            continue
        pins = sorted({item["pin"] for item in contact["lands"]})
        if len(pins) < 2:
            continue
        if any(not pin for pin in pins):
            raise ValueError(f"{ref} needs identifiable heat pins or explicit contacts")
        fractions[ref] = dict.fromkeys(pins, 1. / len(pins))
    return fractions


def temperatures(theta, sources):
    return {k:float(theta[layer,ids] @ weights) for k,(layer,ids,weights) in sources.items()}


def study(s, mesh, spec, sources, support, copper):
    """Share the factors for two source vectors. Keep through-pin scenarios intact."""
    from .heat import contacts
    from .heat_contacts import solve

    plated = "through_contacts" in spec
    factor = None

    def evaluate(request, loads):
        if plated:
            return solve(s, mesh, request, loads)
        return mesh.solve(factor=factor)

    info = {"status":"unavailable"}
    try:
        fractions = equal_fractions(spec, support)
        if fractions and not plated:
            factor = mesh.layered if mesh.layered is not None else splu(mesh.matrix)
    except (ValueError, RuntimeError) as exc:
        fractions = None
        info["reason"] = str(exc)
    nominal = mesh.power
    theta, data = evaluate(spec, sources)
    data["pin_sharing"] = info
    if fractions is None:
        return theta, data
    if not fractions:
        info.update(status="fixed", reason="all powered packages fixed or single-pin")
        return theta, data
    other = dict(spec, contacts={**spec.get("contacts",{}), **fractions})
    info["parts"] = sorted(fractions)
    try:
        # Start from copper alone. Subtracting the nominal watts from a
        # combined nodal source can create tiny negative source terms.
        mesh.power = copper
        loads = contacts(s,mesh,other)
        temperature, response = evaluate(other, loads)
        if not math.isclose(data["board_W"], response["board_W"], rel_tol=1.e-10, abs_tol=1.e-12):
            raise ValueError("different total heat for equal-pin case")
        response["contact_rise_K"] = temperatures(temperature, loads)
        if plated:
            probe = contact_probes(response)
            if probe["status"] == "unavailable":
                raise ValueError(probe["reason"])
        info.update(status="ok", equal=response)
    except (ValueError, RuntimeError, ArithmeticError, np.linalg.LinAlgError) as exc:
        info["reason"] = str(exc)
    finally:
        mesh.power = nominal
    return theta, data


def enclose(levels, envelope, issues):
    """Keep nominal samples in order and widen only comparable heat axes."""
    from .heat import readings
    states = [level.get("pin_sharing") for level in levels]
    if not any(x is not None for x in states):
        return
    if all(x and x.get("status")=="fixed" for x in states):
        return
    if any(not x or x.get("status")!="ok" for x in states):
        why = next((x["reason"] for x in states if x and "reason" in x),"missing sample")
        issues.append("unresolved pin heat sharing — "+why)
        return
    intervals = {}
    for level, item in zip(levels,states):
        equal = item["equal"]
        if (not item["parts"] or item["parts"] != states[0]["parts"]
                or level["mesh_sha256"] != equal["mesh_sha256"]
                or not math.isclose(level["board_W"], equal["board_W"], rel_tol=1.e-10, abs_tol=1.e-12)
                or equal["contact_rise_K"].keys() != level["contact_rise_K"].keys()):
            issues.append("unmatched pin heat hypotheses")
            return
        for key, value in readings(equal):
            intervals.setdefault(key, []).append(value)
        # With through-pin sensitivity active, keep all supported combinations
        # of mounting shares, opposite lands and optional solid lead cases.
        if "through_contacts" in level:
            for scenario in (level, equal):
                pins = contact_probes({k:v for k,v in scenario.items() if k!="refinement"})
                if not pins or pins["status"] == "unavailable":
                    issues.append("unmatched through-pin heat hypotheses")
                    return
                for sample in pins.get("samples", {}).values():
                    for key, values in sample.items():
                        intervals.setdefault(key, []).extend(values)
    for key, values in intervals.items():
        if not all(math.isfinite(v) for v in values):
            issues.append("nonfinite pin heat interval")
            return
        envelope.setdefault(key, []).extend(values)
