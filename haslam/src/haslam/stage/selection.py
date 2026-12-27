# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Select parents and recommendations without throwing away measured trade-offs.

All objectives are minimized. Work on small physical projections of a common
measurement set. The full archive and certification still use every observation.
"""
import math
from dataclasses import dataclass


def projections(keys):
    """Each physical outcome gets one vote in the default recommendation.

    Prefer a coupled outcome over its layout surrogate when both are present.
    Rotate the other questions through the search, including the original
    layout comparison when a full converter model is present.
    """
    def first(*names):
        return next((k for k in names if k in keys), None)

    energy = first("converter.battery_loss_W", "converter.battery_W", "converter.loss_W", "converter.inverse_hours",
                   "converter.cycle_copper_W", "loss.copper")
    pickup = first("converter.pickup_V", "pickup.peak")
    response = first("converter.ripple_V", "loop_nH", "overshoot.peak")
    thermal = first("converter.max_C", "temp.junction")
    groups = {}

    def add(label, *names):
        axes = tuple(k for k in names if k in keys)
        if axes and axes not in groups.values():
            groups[label] = axes

    add("balanced", energy, pickup, response)
    if "converter.return_W" in keys:
        add("return",energy,"converter.return_W","pickup.peak")
    add("thermal", energy, thermal, "converter.host_rise_K", "heat.track")
    add("interference", "pickup.peak", "cable_cm.v", "loss.swnode")
    add("regulation", "converter.negative_margin_deg", "converter.droop_V", "converter.ripple_V")
    add("supply", "supply.peak", first("converter.host_drop_V","drop.rail"), "overshoot.peak")
    add("layout", "loss.copper", "pickup.peak", "loop_nH")
    if not groups and keys:
        add("measured", *sorted(keys))
    return groups


@dataclass(frozen=True)
class Reference:
    best: float
    scale: float

    def distance(self, value):
        """Bounded monotone relative regret. No normalization by worst entrant."""
        delta = value - self.best
        return delta / (self.scale + abs(delta))


def references(rows, keys):
    """Scale by the best observed magnitude, with temperatures in kelvins.

    With a zero ideal, use the smallest observed nonzero magnitude. A new
    record may improve the ideal, but a poor outlier cannot expand the scale.
    """
    result = {}
    for k in keys:
        values = [v[k] for v in rows.values()]
        if not all(math.isfinite(x) for x in values):
            raise ValueError("non-finite objective " + k)
        low = min(values)
        scale = abs(low + 273.15) if k in ("temp.junction", "converter.max_C") else abs(low)
        if not scale:
            scale = min((abs(x) for x in values if x), default=1.)
        result[k] = Reference(low, scale)
    return result


def _scores(rows, keys):
    refs = references(rows, keys)
    scores = {}
    for tag, vector in rows.items():
        d = [ref.distance(vector[k]) for k, ref in refs.items()]
        scores[tag] = (max(d, default=0.), math.fsum(d), tag)
    return refs, scores


def _common(rows):
    return set.intersection(*(set(v) for v in rows.values())) if rows else set()


def directions(rows):
    """Keep individual extremes and the established refinement direction IDs."""
    keys = _common(rows)
    groups = list(projections(keys).values())
    for legacy in (("loss.copper_ac", "overshoot.peak", "supply.peak", "cable_cm.v"),
                   ("temp.junction", "heat.track", "signal_vias", "signal_mm")):
        group = tuple(k for k in legacy if k in keys)
        if group and group not in groups:
            groups.append(group)
    result = {}
    for group in groups:
        _, scores = _scores(rows, group)
        for k in group:
            result.setdefault(k, min(rows, key=lambda t: (rows[t][k], scores[t])))
        result["+".join(group)] = min(scores, key=scores.get)
    return result


def _rows(records):
    rows = {r["tag"]: r["axes"] for r in records}
    if len(rows) != len(records):
        raise ValueError("duplicate layout tag")
    return rows


def representative(records):
    """Return a member of a prefiltered archive, or None for an empty set."""
    rows = _rows(records)
    if not rows:
        return None
    groups = projections(_common(rows))
    if not groups:
        raise ValueError("no comparable objectives")
    _, scores = _scores(rows, next(iter(groups.values())))
    return min(records, key=lambda r: scores[r["tag"]])


def projected(records, keys):
    """Filter only a search turn. Overlapping intervals cannot prove domination."""
    intervals = []
    for row in records:
        uncertainty = row.get("uncertainty", {})
        gap = [uncertainty.get(k, 0.) for k in keys]
        point = [row["axes"][k] for k in keys]
        if not all(math.isfinite(x) for x in point) or not all(math.isfinite(x) and x >= 0 for x in gap):
            raise ValueError("invalid parent measurement interval")
        intervals.append((tuple(x-u for x,u in zip(point,gap)), tuple(x+u for x,u in zip(point,gap))))

    def dominates(a, b):
        return a != b and all(x <= y for x, y in zip(a, b))

    return [r for r,(lo,_) in zip(records,intervals)
            if not any(dominates(hi,lo) for _,hi in intervals)]


def parents(records):
    """Rotate physical questions. Reserve a turn for unsampled compromises.

    A coarse loser can reverse on a finer grid. Even a layout dominated in
    every projection can own a useful topology or an unmodeled trade-off.
    """
    groups = projections(_common(_rows(records)))
    pools = {}
    seen = set()
    for name, keys in groups.items():
        active = projected(records, keys)
        seen.update(r["tag"] for r in active)
        pools[name] = (keys, active)
    unseen = [r for r in records if r["tag"] not in seen]
    if unseen and groups:
        pools["explore"] = (next(iter(groups.values())), unseen)
    return pools


def delivery_preference(result):
    """Resolve an engineering-intent tie without pruning the search archive.

    One best-upper-bound sample is insufficient. Challenge the same two
    layouts on matched grids with the same normalization. Keep the clean
    reference if either layout failed a numerical check.
    """
    winner=result["representative"]
    parent="incumbent"
    def decision(tag,reason,**evidence):
        return dict(tag=tag,reason=reason,**evidence)
    if parent not in result["front"]:
        return decision(winner,"incumbent outside eligible frontier")
    if winner==parent:
        return decision(parent,"incumbent selected")
    pair=(parent,winner)
    if not all(k in result["confirmed"] for k in pair):
        return decision(parent,"missing paired confirmation")
    phases=result.get("phase_checks",{})
    if (parent in phases)!=(winner in phases):
        return decision(parent,"unmatched orthogonal probes")
    report_row=result["selection"]
    groups=report_row["groups"]
    group=groups[report_row.get("primary",next(iter(groups)))]
    axes=group["axes"]
    refs={k:Reference(**group["references"][k]) for k in axes}
    def cost(row):
        d=[refs[k].distance(row[k]) for k in axes]
        return max(d),math.fsum(d)
    def grids(k):
        rows=[*result["samples"][k],result["refined"][k],result["confirmed"][k]]
        if k in result["shifted"]:
            rows.append(result["shifted"][k]["values"])
        if k in phases:
            rows.extend(phases[k]["samples"])
        return rows
    a,b=map(grids,pair)
    if len(a)!=len(b):
        return decision(parent,"unmatched shifted probe")
    margins=[]
    for x,y in zip(a,b):
        old,new=cost(x),cost(y)
        margins.append(dict(parent=list(old),challenger=list(new),improved=new<old))
    issues=sorted(set(pair).intersection(result["unstable"]))
    evidence=dict(axes=axes,comparisons=margins,unstable=issues)
    if issues:
        return decision(parent,"unresolved numerical sensitivity",**evidence)
    if not all(x["improved"] for x in margins):
        return decision(parent,"grid-dependent preference",**evidence)
    return decision(winner,"consistent paired preference",**evidence)


def report(records):
    """Explain selection without mutating or trimming the certified archive."""
    rows = _rows(records)
    common = _common(rows)
    groups = parents(records)
    detail = {}
    for name, (keys, active) in groups.items():
        refs, scores = _scores(rows, keys)
        tags = [r["tag"] for r in active]
        detail[name] = dict(axes=list(keys), selected=min(tags, key=scores.get),
                            references={k:vars(v) for k,v in refs.items()},
                            projected=tags)
    return dict(balanced=representative(records)["tag"] if rows else None,
                retained=len(rows), groups=detail, primary=next(iter(detail),None),
                incomplete=sorted(set().union(*rows.values()) - common),
                diagnostics=sorted(common - set().union(*(keys for keys,_ in groups.values()))))
