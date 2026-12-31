# SPDX-License-Identifier: GPL-3.0-or-later
"""Choose distinct physical hypotheses to draw. Never score unbuilt copper as a win."""
import math


def order(options, *, edits=None):
    """Use an authored route, an independent candidate, a joint option and a counterexample.

    Projections can fail. A plan only allocates test effort. Always retain the
    input, then compare the real refilled copies independently of this order.
    """
    rows = list(options)
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("expected unique candidate IDs")
    pending = {r["id"]:r for r in rows if r.get("source")!="contact-layers"}
    result = []
    power = ("estimated_layout_uW" if any("estimated_layout_uW" in r for r in rows)
             else "estimated_total_uW")

    def estimate(r):
        x = r.get(power)
        # An unpriced alternative still has a slot. Never assume zero cost.
        if type(x) in (float,int) and math.isfinite(x) and x>=0:
            return x
        return math.inf

    def take(reason,select,*,key=estimate):
        available = [r for r in pending.values() if select(r)]
        if not available:
            return
        selected = min(available,key=key)
        pending.pop(selected["id"])
        result.append(dict(id=selected["id"],purpose=reason))

    def independent(r):
        return r.get("origin")=="automatic"

    def protects(r):
        return bool("reference_forecast" in r or r.get("source")=="contact-compact"
                    or r.get("taper_forecast",{}).get("profile")=="quiet")

    take("authored",lambda r:r["kind"]=="projected")
    take("independent",independent)
    take("combined width",lambda r:r["kind"]=="compact-extension" and r["profile"]=="terminal")
    take("width opportunity",lambda r:r["kind"]=="compact-width" and r["profile"]=="terminal")
    take("extended",lambda r:r.get("relation")=="preserves_projection")
    take("reference",protects)
    take("density",lambda r:"taper_forecast" in r)
    take("combined",lambda r:r.get("origin")=="derived")
    take("compact",lambda r:r.get("switch_trade") or r["kind"].startswith("switch-"))
    take("transfer",lambda r:r["kind"]=="transfer")
    take("assembly",lambda r:r.get("thermal_reserve") or r.get("source")=="contact-reflow")
    take("drop",lambda r:"estimated_worst_mV" in r,key=lambda r:r["estimated_worst_mV"])
    for r in pending.values():
        result.append(dict(id=r["id"],purpose="other"))
    return result if edits is None else _path_order(result,rows,edits)


def _path_order(planned, rows, edits):
    """Try a complete path in the parent's slot and keep the parent as a backup."""
    positions = {slot["id"]:i for i,slot in enumerate(planned)}
    for row in rows:
        if row["kind"] not in ("refill-width","refill-links"):
            continue
        parent = row.get("parent_id")
        i,j = positions.get(parent,-1),positions.get(row["id"],-1)
        if 2<=i<j:
            planned[i] = dict(id=row["id"],purpose="complete path")
            planned[j] = dict(id=parent,purpose="earlier geometry")
            positions[parent],positions[row["id"]] = j,i

    # A pour's starting vertex is arbitrary. Preserve winding, priority,
    # layer, settings and exact coordinates. Never merge by similar area.
    from .summary import digest

    seen, unique, later = set(), [], []
    for slot in planned:
        edit = edits.get(slot["id"],{})
        geometry = edit.get("geometry",{})
        pours = []
        for zone in geometry.get("pours",[]):
            points = zone["ring"]
            i = points.index(min(points))
            pours.append(dict(zone,ring=points[i:]+points[:i]))
        if pours:
            key = digest(dict(edit,geometry=dict(geometry,pours=pours)))
            if key in seen:
                later.append(slot)
                continue
            seen.add(key)
        unique.append(slot)
    return unique+later


def independent_offers(rows):
    """Return a small routing experiment without promoting an estimated winner."""
    options = [r for r in rows if r.get("origin")=="automatic" and r["kind"]!="exposure-width"]
    if not options:
        return {}
    result = {"first":options[0]}
    predicted = [r for r in options if r.get("estimated_total_uW") is not None]
    if predicted:
        result["forecast"] = min(predicted,key=lambda r:r["estimated_total_uW"])
    quiet = next((r for r in options if r["kind"]=="switch-held"),None)
    if quiet:
        result["compact"] = quiet
    if len({r["id"] for r in result.values()})<2:
        other = next((r for r in options if r["kind"]!=options[0]["kind"]),None)
        if other:
            result["contrast"] = other
    for row in rows:
        if row.get("origin")=="automatic" and row["kind"]=="exposure-width":
            result.setdefault(row["coupling_forecast"]["profile"], row)
    return {k:r["id"] for k,r in result.items()}
