# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimum-cost drill proposals on an unchanged DC cut basis."""

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from haslam.route.critical_physics import via_current


def plans(screen, options, *, mode, rise=10.0, limit=1, escalate=False):
    """options maps editable physical UUID to (old drill, [(new drill,cost)]).

    'all' covers every column, 'some' admits a single common convex split.
    One choice changes every span on that via.
    Set escalate=True to retain supersets after downstream vetoes. Rebuild the
    physical basis after each proposal. Never use the split as a prediction.
    """
    if (
        mode not in ("all", "some")
        or type(limit) is not int
        or limit < 1
        or not 0 < rise < np.inf
    ):
        raise ValueError("invalid plan settings")
    if "spans" not in screen:
        if screen.get("reason") == "no forced cuts":
            return
        raise ValueError("missing basis")
    if screen["rise_K"] != rise:
        raise ValueError("changed rise budget")
    groups = screen["spans"]
    if np.iscomplexobj(screen["transfer_A"]) or np.iscomplexobj(screen["capacity_A"]):
        raise ValueError("real DC data required")
    a = np.asarray(screen["transfer_A"], float)
    cap = np.asarray(screen["capacity_A"], float)
    n = len(groups)
    if (
        a.ndim != 2
        or not a.size
        or len(a) != n
        or cap.shape != (n,)
        or not np.isfinite(a).all()
        or not np.isfinite(cap).all()
        or min(cap) <= 0
    ):
        raise ValueError("invalid cut matrix")
    ids = [[key[0] for key in g] for g in groups]
    if any(not row or len(row) != len(set(row)) for row in ids):
        raise ValueError("ambiguous physical group")
    peak = np.max(abs(a), axis=1)
    if (peak <= cap).all() and not escalate:
        return
    # A singleton row directly fixes the minimum drill of its physical
    # via, even when that via crosses several successive layer pairs.
    if (
        not escalate
        and mode == "all"
        and limit == 1
        and all(len(row) == 1 for row in ids)
    ):
        need = {}
        for (uid,), load, capacity in zip(ids, peak, cap):
            if load > capacity:
                need[uid] = max(need.get(uid, 0.0), load - capacity)
        chosen = {}
        for uid, delta in sorted(need.items()):
            if uid not in options:
                return
            old, menu = options[uid]
            if old != screen["original_mm"][uid]:
                raise ValueError("stale drill")
            valid = []
            for drill, cost in menu:
                if not 0 < old < drill < np.inf or not 0 < cost < np.inf:
                    raise ValueError("invalid upgrade")
                if via_current(drill, dT=rise) - via_current(old, dT=rise) >= delta:
                    valid.append((cost, drill))
            if not valid:
                return
            chosen[uid] = min(valid)
        yield dict(
            drills={k: v[1] for k, v in chosen.items()},
            cost=sum(v[0] for v in chosen.values()),
            split=None,
            verified=False,
        )
        return
    choices = []
    for uid, (old, menu) in sorted(options.items()):
        if not any(uid in row for row in ids):
            continue
        if old != screen["original_mm"][uid]:
            raise ValueError("stale drill")
        seen = set()
        for drill, cost in menu:
            if not 0 < old < drill < np.inf or not 0 < cost < np.inf or drill in seen:
                raise ValueError("invalid upgrade")
            seen.add(drill)
            delta = via_current(drill, dT=rise) - via_current(old, dT=rise)
            choices.append(
                (uid, drill, cost, [delta if uid in row else 0.0 for row in ids])
            )
    if not choices:
        return
    m = len(choices)
    k = a.shape[1] if mode == "some" else 0
    gain = np.array([c[3] for c in choices]).T
    constraints = []
    for uid in sorted(set(c[0] for c in choices)):
        constraints.append(
            LinearConstraint(np.r_[[c[0] == uid for c in choices], np.zeros(k)], 0, 1)
        )
    peak = np.max(abs(a), axis=1)
    if k:
        constraints.append(LinearConstraint(np.r_[np.zeros(m), np.ones(k)], 1, 1))
        for sign in (1, -1):
            constraints.append(LinearConstraint(np.c_[-gain, sign * a], -np.inf, cap))
    else:
        constraints.append(LinearConstraint(gain, peak - cap, np.inf))
    emitted = 0
    for _ in range(limit + int(escalate)):
        r = milp(
            np.r_[[c[2] for c in choices], np.zeros(k)],
            integrality=np.r_[np.ones(m), np.zeros(k)],
            bounds=Bounds(0, 1),
            constraints=constraints,
            options={"mip_rel_gap": 0.0},
        )
        if r.status == 2:
            return
        if not r.success:
            raise ValueError("unresolved upgrade search")
        take = np.rint(r.x[:m])
        if not take.any():
            if not escalate:
                return
            constraints.append(
                LinearConstraint(np.r_[np.ones(m), np.zeros(k)], 1, np.inf)
            )
            continue
        x = r.x[m:]
        demand = abs(a @ x) if k else peak
        if np.any(demand > cap + gain @ take + 1e-9) or (k and abs(x.sum() - 1) > 1e-9):
            raise ValueError("uncertain capacity margin")
        yield dict(
            drills={c[0]: c[1] for c, on in zip(choices, take) if on},
            cost=float(r.fun),
            split=x.tolist() if k else None,
            verified=False,
        )
        emitted += 1
        if emitted >= limit:
            return
        constraints.append(
            LinearConstraint(
                np.r_[2 * take - 1 if escalate else take, np.zeros(k)],
                -np.inf,
                take.sum() - 1,
            )
        )


def catalog(board, net, editable, drills, *, annulus):
    """Only explicitly editable through vias. Cost is added drilled area / (pi/4)."""
    if not net or not 0 < annulus < np.inf:
        raise ValueError("missing net or annular rule")
    drills = sorted(set(drills))
    if any(not 0 < d < np.inf for d in drills):
        raise ValueError("invalid catalog")
    out = {}
    for v in board.vias:
        if v.uuid in editable and v.net == net and not v.locked and v.type == "through":
            if v.uuid in out:
                raise ValueError("ambiguous via")
            out[v.uuid] = (
                v.drill,
                [
                    (d, d * d - v.drill * v.drill)
                    for d in drills
                    if v.drill < d and d + 2 * annulus <= v.size + 1.0e-12
                ],
            )
    return out


def trial_text(text, screen, proposal, editable, drills, *, annulus):
    """Produce a disposable KiCad text candidate. Preserve UUID and outer copper.

    Only handles standard through vias with scalar drill entries. Recheck
    the same source digest, refill, geometry, assembly and all host gates.
    """
    import re
    from haslam.board import sexpr

    tree = sexpr.parse(text)
    if tree[0] != "kicad_pcb":
        raise ValueError("missing board")
    wanted = proposal["drills"]
    if not wanted or not 0 < annulus < np.inf:
        raise ValueError("empty proposal or invalid annulus")
    spans = []
    found = set()
    for via in sexpr.kids(tree, "via"):
        uid = sexpr.value(via, "uuid")
        if uid not in wanted:
            continue
        new = wanted[uid]
        old = float(sexpr.value(via, "drill"))
        if (
            uid in found
            or uid not in editable
            or new not in drills
            or not 0 < old < new < np.inf
            or screen["original_mm"].get(uid) != old
            or not all(isinstance(field, list) for field in via[1:])
            or sexpr.first(via, "locked") is not None
            or sexpr.value(via, "net") != screen["net"]
            or not float(sexpr.value(via, "size")) + 1.0e-12 >= new + 2 * annulus
        ):
            raise ValueError("ineligible via")
        marker = '(uuid "' + uid + '")'
        if text.count(marker) != 1:
            raise ValueError("ambiguous uuid")
        start = text.rfind("(via", 0, text.index(marker))
        if start < 0:
            raise ValueError("missing via")
        end = sexpr.block_end(text, start)
        raw = text[start:end]
        if sexpr.parse(raw) != via:
            raise ValueError("unsupported via encoding")
        updated, n = re.subn(r"\(drill\s+[0-9.]+\)", f"(drill {new})", raw)
        if n != 1:
            raise ValueError("unsupported drill")
        spans.append((start, end, updated))
        found.add(uid)
    if set(wanted) != found:
        raise ValueError("missing physical via")
    for i, j, raw in sorted(spans, reverse=True):
        text = text[:i] + raw + text[j:]
    return text


def recheck(before, after, proposal):
    """Veto stale edits or residual corner overloads after independent refill.

    This checks only invariant-topology upgrades. New topology needs its own
    experiment. A None result cannot certify current distribution or heat.
    """
    if not proposal.get("drills"):
        return "missing proposal"
    for field in ("net", "rise_K", "spans", "corners", "transfer_A"):
        if field not in before or before[field] != after.get(field):
            return "changed or missing " + field
    if not before["spans"] or not before["corners"]:
        return "empty basis"
    expected = dict(before["original_mm"])
    for uid, d in proposal["drills"].items():
        if uid not in expected or not expected[uid] < d < np.inf:
            return "invalid upgrade"
        expected[uid] = d
    if after.get("original_mm") != expected:
        return "unexpected drill inventory"
    for row, group in zip(after["transfer_A"], after["spans"], strict=True):
        cap = sum(via_current(expected[k[0]], dT=before["rise_K"]) for k in group)
        if not row or not np.isfinite(row).all() or max(map(abs, row)) > cap:
            return "remaining corner overload"
    return None
