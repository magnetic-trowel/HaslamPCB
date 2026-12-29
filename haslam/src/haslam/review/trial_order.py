# SPDX-License-Identifier: GPL-3.0-or-later
"""Choose distinct physical hypotheses to draw. Never score unbuilt copper as a win."""
import math


def order(options):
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
    return result
