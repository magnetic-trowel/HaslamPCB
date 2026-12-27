# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional headroom screens for linear regulators outside the DC model.

Only a unique resistive feed from a known rail is considered. The record
describes an operating-point assumption, never a rating or a routing veto.
"""
from __future__ import annotations

import math
from collections import defaultdict


def _voltage(facts, net):
    v = facts.get(net, {}).get("V_V")
    return v if type(v) in (int, float) and math.isfinite(v) and v != 0 else None


def _series(net, supply, pl, parts, attached):
    """Walk toward a feed, stopping at branches or unknown conducting parts."""
    seen = set()
    path = []
    while net not in pl.feeds:
        if net in seen or net in pl.grounds:
            return None
        seen.add(net)
        links = []
        for ref in sorted(attached[net] - {supply}):
            item = parts.get(ref, {})
            nets = {n for _, n, _, _ in pl.pads[ref] if n} - {net}
            if nets and nets <= pl.grounds and item.get("kind") in ("capacitor", "diode", "resistor"):
                continue  # A local bypass, clamp or bleeder cannot increase headroom.
            if item.get("kind") != "resistor" or len(nets) != 1:
                return None
            links.append((ref, next(iter(nets))))
        if len(links) != 1:
            return None
        supply, net = links[0]
        path.append(supply)
    return (net, path) if path else None


def inspect(pl, brief_parts, facts, typical):
    """Return conditional limits. Do not synthesize an intermediate voltage."""
    from . import dc
    parts = {p["ref"]: p for p in brief_parts.values()}
    attached = defaultdict(set)
    for ref, pins in pl.pads.items():
        for _, net, _, _ in pins:
            attached[net].add(ref)
    limits = []
    for rail, feed in pl.feeds.items():
        ref = feed.get("ref")
        fact = facts.get(rail, {})
        reg = parts.get(ref, {})
        if (feed["kind"] != "external" or reg.get("kind") not in ("ic", "module")
                or fact.get("kind") not in (None, "linear")
                or (reg.get("subtype") != "regulator_linear" and fact.get("kind") != "linear")):
            continue
        inputs = {net for _, net, pt, fn in pl.pads.get(ref, ())
                  if net and net != rail and net not in pl.grounds and
                  (pt == "power_in" or dc.SUPPLY_PIN.fullmatch((fn or "").strip("~{}")))}
        if len(inputs) != 1:
            continue
        node, = inputs
        trace = _series(node, ref, pl, parts, attached)
        if not trace:
            continue
        upstream, path = trace
        if upstream == rail or fact.get("from") not in (None, upstream):
            continue
        values = [(parts[r].get("attrs") or {}).get("ohms") for r in path]
        resistance = (sum(values) if all(type(v) in (int, float) and math.isfinite(v) and v >= 0
                                          for v in values) else None)
        if resistance == 0:
            continue
        vin, vout = _voltage(facts, upstream), _voltage(facts, rail)
        row = dict(rail=rail, regulator=ref, input_net=node, upstream=upstream,
                   resistors=path, series_ohm=resistance, vin_V=vin, vout_V=vout)
        note = (f"{rail}: {ref} input {node} appears fed by {upstream} through {', '.join(path)}; "
                "series feed and regulator heat unmodelled")
        if resistance and vin and vout and vin * vout > 0:
            limit = max(0., abs(vin) - abs(vout)) / resistance
            # Use the same load caps, conversion ratios and fractions as the
            # DC solve. Record the estimate's provenance, including priors.
            demand = 0.
            provenance = {(p.subject, p.name): p.source for p in pl.params}
            sources = set()
            for load, amps in zip(pl.loads, dc.load_currents(pl, typical)):
                for initial in (load["rail"], load.get("ret")):
                    if initial is None:
                        continue
                    ratio = dc._up_to(pl, initial, rail, typical)
                    if ratio is not None:
                        demand += ratio * amps
                        sources.add(provenance.get(load.get("key"), "model"))
            row.update(ideal_limit_A=limit, planned_A=demand, load_sources=sorted(sources),
                       exceeds_ideal_limit=demand > limit + dc.EPS * max(demand, limit))
            status = "exceeds" if row["exceeds_ideal_limit"] else "compared with"
            note += (f"; planned {demand*1000:.5g} mA ({', '.join(sorted(sources)) or 'no loads'}) "
                     f"{status} ideal {limit*1000:.5g} mA ceiling at {vin:g} V to {vout:g} V "
                     f"through {resistance:g} ohm, assuming zero dropout, bias and shunt current")
        else:
            note += "; numerical limit unavailable without nominal same-polarity voltages and resistance"
        row["note"] = note + ". Verify supply path, load assumptions and dropout."
        limits.append(row)
    return limits
