# SPDX-License-Identifier: GPL-3.0-or-later
"""Local evidence on the requested edit, independent of scoring and eligibility."""
from collections import Counter, defaultdict
from functools import lru_cache

from .summary import digest


_SCOPE = ("Reserved widths and provisional fills. Recheck returns and victims after refill. "
          "Gaps and adjacent faces cannot predict coupling, shielding or EMC.")


def forecast(snapshot, view, request, exposed, *, report=None, policy=None, declarations=None):
    """Use the view returned by copper_overlay.build for this exact request."""
    import shapely as sh
    from .focus_probe import _roles

    out = dict(available=False, source="copper_overlay", scope=_SCOPE,
               board_sha256=snapshot.saved.board_sha256, edit_sha256=digest(request))
    report = report or {}
    policy = policy or report.get("assist", {}).get("policy", {})
    if (report.get("board_sha256", out["board_sha256"]) != out["board_sha256"] or
            view.saved.board_sha256 != out["board_sha256"]):
        return dict(out, reason="Different parent board")
    if "checks_sha256" in report and policy.get("checks_sha256", report["checks_sha256"]) != report["checks_sha256"]:
        return dict(out, reason="Different check requests")
    if getattr(view,"_overlay_identity",None) != (out["edit_sha256"], frozenset(exposed)):
        return dict(out, reason="Different or unverified edit or displaced fills")
    if any(t.mid is not None for t in view._broad.values()):
        return dict(out, reason="Curved track reservation cannot represent the widened arc")
    try:
        if declarations is not None:
            if "checks_sha256" in policy and digest(declarations) != policy["checks_sha256"]:
                return dict(out, reason="Different declared checks")
            roles = _declared(declarations, policy)
            out["roles_from"] = "declarations only"
        else:
            roles = _roles(report, policy)
            out["roles_from"] = "review and policy" if report.get("checks") else "policy only"
        data = _changes(snapshot, view, request, exposed, roles)
    except (ArithmeticError, ValueError, sh.errors.GEOSException) as exc:
        return dict(out, reason=str(exc))
    warnings = []
    if not report.get("checks"):
        warnings.append("No solved receiver or return checks")
    missing = sorted({row.net for row in snapshot.saved.layers
                      if row.status in ("absent", "refill_required", "unavailable")})
    if missing:
        warnings.append("Incomplete saved fills on " + ", ".join(missing))
    geometry = request.get("geometry", {})
    drills = Counter(v["net"] for v in geometry.get("vias", ()))
    out.update(data, available=True, warnings=warnings, drills=dict(drills), cut_fills=sorted(exposed),
               pours=sorted({p["net"] for p in geometry.get("pours", ())}))
    return out


def _declared(spec, policy):
    """Give authored receivers the same visibility before and after a solve.

    Only extract net names. No declaration can certify the listed terminals,
    a return reference, a complete current path or a solved field.
    """
    from .checks import sense_ports

    from .focus_probe import _roles

    roles = _roles({}, policy)
    def named(key):
        rows = spec.get(key, {})
        if not isinstance(rows, dict) or any(not isinstance(r, dict) for r in rows.values()):
            raise ValueError("Expected named " + key + " requests")
        return rows

    for case in named("loops").values():
        for kind in ("drive", "receiver"):
            if kind == "receiver" and kind not in case:
                continue
            legs = case.get(kind)
            if not isinstance(legs, list) or not legs:
                raise ValueError("Expected ordered " + kind + " legs")
            for leg in legs:
                if not (isinstance(leg, list) and len(leg) == 3 and
                        all(isinstance(n, str) and n for n in leg)):
                    raise ValueError("Each leg needs a net and two terminals")
                roles[leg[0]].add(kind)
    for n in sense_ports(spec):
        roles[n].add("sense")
    for n,row in named("returns").items():
        ref = row.get("reference")
        if not isinstance(ref, str) or not ref:
            raise ValueError("Missing reference net")
        roles[n].add("signal")
        roles[ref].add("return")
    # checks.roles has already validated the switching declaration.
    for n,node in spec.get("switching", {}).get("nodes", {}).items():
        roles[n].add("switching")
        for kind in ("victims", "followers"):
            for other in node.get("observations", {}).get(kind, ()):
                roles[other].add(kind)
    return roles


def _changes(s, view, request, exposed, roles):
    import shapely as sh
    from .copper_overlay import affected
    from .fills import drill_mask

    layers = s.board.stackup.copper
    metal = defaultdict(list)
    masks = [drill_mask(s), drill_mask(view)]
    # Reservation capsules are circumscribed. Do not manufacture changes from
    # the reservation margin on a track whose requested width is unchanged.
    same = {id(a) for a,b in zip(s.board.tracks, view.board.tracks) if a.width == b.width}
    for i,board in enumerate((s, view)):
        for layer,items in board._shapes.items():
            for n,g,_ in items:
                if i and id(view._broad.get(id(g))) in same:
                    continue
                metal[i,n,layer].append(g)

    @lru_cache(None)
    def face(i, n, layer):
        return masks[i](layer, sh.union_all(metal[i,n,layer]))

    @lru_cache(None)
    def index(i, layer):
        rows = [(n,g) for (a,n,l),parts in metal.items() if a == i and l == layer for g in parts]
        return sh.STRtree([g for _,g in rows]), [n for n,_ in rows]

    areas, gaps = [], []
    hits = defaultdict(lambda:[[], []])
    authored = affected(view, request, ())
    for net in sorted(authored | set(exposed)):
        for j,layer in enumerate(layers):
            if not (metal.get((0,net,layer)) or metal.get((1,net,layer))):
                continue
            a,b = face(0,net,layer), face(1,net,layer)
            gain,loss = b.difference(a), a.difference(b)
            if not gain.area and not loss.area:
                continue
            main = dict(net=net, layer=layer, roles=sorted(roles.get(net, ())))
            areas.append(dict(main, added_mm2=gain.area, removed_mm2=loss.area))
            # Compare added material locally even if an unchanged bottleneck
            # elsewhere still sets the whole net's minimum gap.
            if gain.area:
                others = [(n,g) for (i,n,l),parts in metal.items()
                          if i and l==layer and n!=net for g in parts]
                distances = {}
                for (n,_),d in zip(others, sh.distance(gain,[g for _,g in others])):
                    distances[n] = min(float(d), distances.get(n, float("inf")))
                near = set(distances).intersection(roles)
                if others:
                    near.add(min(distances, key=lambda n:(distances[n],n)))
                for n in sorted(near):
                    x,y = face(0,n,layer), face(1,n,layer)
                    if not y.is_empty:
                        gaps.append(dict(main, other=n, other_roles=sorted(roles.get(n, ())),
                                         before_mm=None if a.is_empty or x.is_empty else a.distance(x),
                                         after_mm=b.distance(y), added_gap_mm=distances[n] or gain.distance(y)))
            for k in (j-1, j+1):
                if not 0 <= k < len(layers):
                    continue
                other = layers[k]
                for i,patch in enumerate((loss,gain)):
                    if not patch.area:
                        continue
                    tree,names = index(i,other)
                    sh.prepare(patch)
                    near = defaultdict(list)
                    for t in tree.query(patch, predicate="intersects"):
                        if names[t] != net:
                            near[names[t]].append(tree.geometries[t])
                    for n,parts in near.items():
                        key = tuple(sorted(((net,layer),(n,other)), key=lambda p:(p[0] not in authored,p)))
                        # A change on either side can expose the same footprint.
                        # Merge the local intersections once, never sum both.
                        region = masks[i](other,patch.intersection(sh.union_all(parts)))
                        if region.area:
                            hits[key][i].append(region)
    overlaps = []
    for ((n,l),(m,k)), (cut,add) in sorted(hits.items()):
        overlaps.append(dict(net=n,layer=l,roles=sorted(roles.get(n, ())),
                             other=m,opposite=k,other_roles=sorted(roles.get(m, ())),
                             added_mm2=sh.union_all(add).area, removed_mm2=sh.union_all(cut).area))
    return dict(metal=areas, gaps=sorted(gaps, key=lambda g:g["added_gap_mm"]), facing=overlaps)


def compact(result):
    """Show the nearest, named and facing changes. Keep full detail separately."""
    keys = ("available", "source", "roles_from", "scope", "reason", "warnings", "drills", "pours", "cut_fills")
    out = {k:result[k] for k in keys if k in result and (k=="available" or result[k])}
    if not out["available"]:
        return out
    gaps, faces = result["gaps"], result["facing"]
    accents = gaps[:1]
    for targets in ({"receiver","sense","victims"}, {"preserve","compact","switching"}, {"return"}):
        hit = next((r for r in gaps if targets.intersection(r["other_roles"]) and
                    r["before_mm"] != r["after_mm"]), None)
        if hit and hit not in accents:
            accents.append(hit)
    shown = []
    for field in ("removed_mm2", "added_mm2"):
        hit = max(faces, key=lambda r:r[field], default=None)
        if hit and hit[field] and hit not in shown:
            shown.append(hit)
    for targets in ({"receiver","sense","victims","preserve"}, {"return"}):
        relevant = [r for r in faces if targets.intersection(r["roles"] + r["other_roles"])]
        if relevant and not any(r in shown for r in relevant):
            shown.append(max(relevant, key=lambda r:r["added_mm2"] + r["removed_mm2"]))

    def short(rows):
        return [{k:round(v,6) if isinstance(v,float) else v for k,v in r.items() if v != []} for r in rows]
    return dict(out, gaps=short(accents), facing=short(shown),
                omitted=dict(gaps=len(gaps)-len(accents), facing=len(faces)-len(shown)))
