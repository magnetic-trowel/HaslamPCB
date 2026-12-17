# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bound signed span RMS and simultaneous reference loss as external series inductance varies."""
import heapq
import numpy as np

from . import cycle_energy, cycle_supply
from .cycle_supply import HARMONICS_START, converge_harmonics

# Numerical tolerances of the band bounds: span utilization to 0.1 % of a span's current rating, board loss to 0.1 mW
# (three orders below the watt-scale stage losses). Each search bisects until it meets its tolerance and
# converge_harmonics adds harmonics until the omitted tail does too.
TOLERANCE = 1e-3
TOLERANCE_W = 1e-4


def _stationary(a, b, g, combine):
    """Stationary points of |(a + bt)/(1 + gt)|² on the normalized band."""
    n0, n1, n2 = abs(a)**2, 2*(a.conj()*b).real, abs(b)**2
    n0, n1, n2 = map(combine, (n0, n1, n2))
    d1, d2 = 2*g.real, abs(g)**2
    c0, c1, c2 = n1-n0*d1, 2*(n2-n0*d2), n2*d1-n1*d2
    disc = c1*c1-4*c2*c0
    q = -.5*(c1+np.copysign(np.sqrt(np.maximum(disc, 0.)), c1))
    for x, y in ((q, c2), (c0, q)):
        t = np.divide(x, y, out=np.zeros_like(x), where=y != 0)
        # Extra evaluations of non-stationary points are harmless.
        yield np.clip(t, 0., 1.)


def sections(table, *, additional_H, tolerance=TOLERANCE, count=HARMONICS_START, **case):
    """Bound the maximum utilization over all modeled spans and one L band.

    Lower bounds always come from a single common inductance. The upper
    bound lets each harmonic peak independently within a subinterval.
    """
    rows = table["sections"]
    if not rows:
        raise ValueError("missing sections")
    limits = np.array([row["capacity_A"] for row in rows])
    transfer = np.array([row["response"] for row in rows])
    if (np.iscomplexobj(transfer) or np.iscomplexobj(limits) or limits.shape != (len(rows),)
            or transfer.shape != (len(rows), len(table["patterns"])) or not np.isfinite(transfer).all()
            or not np.all(np.isfinite(limits) & (limits > 0))):
        raise ValueError("invalid section basis")
    obs = transfer/limits[:, None]
    report, low, high, j = _search(table, case, obs, False, additional_H, tolerance, count)
    return dict(report, worst_utilization=[low, high], section_index=j,
                state="over_limit" if low > 1 else "unresolved" if high > 1 else "screened")


def board_loss(table, *, additional_H, tolerance_W=TOLERANCE_W, count=HARMONICS_START, **case):
    """Bound simultaneous reference sheet and local ESR watts at fixed drive.

    Excludes winding and external losses. Not a temperature bound.
    """
    n = len(table["patterns"])
    matrix = sum(cycle_supply.passive(x, n) for x in table["sheets"].values())
    local = cycle_supply.passive(case["resistance_ohm"], n).diagonal()[2:]
    matrix[2:, 2:] += np.diag(local)
    vals, vec = np.linalg.eigh(matrix)
    obs = np.sqrt(np.maximum(vals, 0.))[:, None]*vec.T
    report, low, high, _ = _search(table, case, obs, True, additional_H, tolerance_W, count)
    return dict(report, worst_board_W=[low, high])


def _search(table, case, obs, watts, additional_H, tolerance, count):
    """Branch and bound over the added inductance t in [0, additional_H]: an interval is bisected until it is
    pruned (its upper bound within tolerance of the best lower witness) or resolves its own bound to tolerance/2
    (the bound tends to the point value as the interval shrinks); what then remains open is the omitted harmonics'
    share ("truncation"), which converge_harmonics closes. An interval at float resolution that is still open is a
    failure, never a stop."""
    if not 0 <= additional_H < np.inf or not 0 < tolerance < np.inf:
        raise ValueError("need a finite band and a positive tolerance")
    if type(count) is not int or count < 1:
        raise ValueError("invalid harmonic count")
    # the search's (rows, count) arrays: two complex transfers, four float stationary-point arrays, three complex
    # temporaries per sample
    cycle_supply._fits(len(obs)*count*(2*16 + 4*8 + 3*16), f"the band search at {count} harmonics")
    full = cycle_energy.partition(table, **case)
    s = cycle_supply._solve(table, **case, count=count)

    def combine(x):
        return x.sum(axis=0, keepdims=True) if watts else x

    def metric(squares):
        return squares if watts else np.sqrt(squares)

    d = s.d
    h = d[1]
    y = np.linalg.solve(s.loop @ d, h[:, None])[:, :, 0]
    delta = 1j*s.w[:, 0, 0]*additional_H
    gain = delta*(y @ h)
    a = obs @ s.current.T
    b = a*gain - ((obs @ d) @ y.T)*(delta*s.current[:, 1])
    if not all(np.isfinite(x).all() for x in (a, b, gain)):
        raise ArithmeticError("nonfinite transfer")

    def power(t):
        return combine(abs((a+b*t)/(1+gain*t))**2)

    critical = [(t, power(t)) for t in _stationary(a, b, gain, combine)]
    dc = combine((obs @ full["mean_A"])**2)
    residual = np.asarray(full["total_A2"])-s.known
    vals, vec = np.linalg.eigh(residual)
    if vals[0] < -1e-8*np.linalg.norm(s.known):
        raise ArithmeticError("invalid periodic residual")
    root = vec*np.sqrt(np.maximum(vals, 0.))
    # High-frequency rank-one transfer. Beyond the explicit harmonics
    # the correction to the inductive inverse is bounded by the residual
    # of that inverse divided by the smallest projected reactance / omega.
    l = d.T @ np.asarray(case["inductance_H"]) @ d
    r = d.T @ (np.asarray(case["resistance_ohm"])+sum(s.sheets.values())) @ d
    c = np.diag(1/np.asarray(case["capacitance_F"]))
    w = 2*np.pi*case["frequency_Hz"]*(count+1)
    gap = np.linalg.eigvalsh(l-c/w**2)[0]
    if gap <= 0:
        raise ValueError("insufficient harmonic count")
    v = np.linalg.solve(l, h)
    gamma = h @ v
    magnitude = np.sqrt(combine(((obs @ d)**2).sum(1)))*np.linalg.norm(root[1])
    error = magnitude*(np.linalg.norm(r @ v)/w+np.linalg.norm(c @ v)/w**2)/gap
    base = obs @ root
    change = np.outer(obs @ d @ v, root[1])

    def sample(t):
        scale = t*additional_H/(1+t*additional_H*gamma)
        tail = np.sqrt(combine(((base-scale*change)**2).sum(1)))
        p = power(t)
        low = metric(dc+p.sum(1)+np.maximum(0., tail-scale*error)**2)
        j = int(np.argmax(low))
        return (float(low[j]), t, j), p, tail, scale

    def point(x, slack):
        """Value at a sample with the interval's own tail allowance: what the interval bound tends to."""
        return metric(dc+x[1].sum(1)+(x[2]+slack)**2)

    queue, settled = [], []
    left, right = sample(0.), sample(1.)
    best = max(left[0], right[0])

    def push(lo, hi, x, z):
        nonlocal best
        y = sample((lo+hi)/2)
        best = max(best, y[0])
        peak = np.maximum(x[1], z[1])
        for t, p in critical:
            peak = np.maximum(peak, np.where((t >= lo) & (t <= hi), p, 0.))
        # Norm of an affine function of monotone scale is convex in scale.
        slack = z[3]*error
        upper = metric(dc+peak.sum(1)+(np.maximum(x[2], z[2])+slack)**2)
        if not np.isfinite(upper).all():
            raise ArithmeticError("nonfinite band bound")
        spread = float(upper.max()-max(point(v, slack).max() for v in (x, y, z)))
        heapq.heappush(queue, (-float(upper.max()), lo, hi, spread))

    push(0., 1., left, right)
    while queue and -queue[0][0] > best[0]+tolerance:
        item = heapq.heappop(queue)
        _, lo, hi, spread = item
        if spread <= tolerance/2:
            settled.append(item)
            continue
        mid = (lo+hi)/2
        if mid in (lo, hi):
            raise ArithmeticError(f"band search made no progress: an interval at float resolution still spans "
                                  f"{spread:.3g}")
        x, y, z = sample(lo), sample(mid), sample(hi)
        push(lo, mid, x, y)
        push(mid, hi, y, z)
    low, t, j = best
    high = max([low] + [-x[0] for x in queue + settled])
    # Re-evaluate the lower witness using an independent periodic solution.
    inductance = np.array(case["inductance_H"], dtype=float, copy=True)
    inductance[1, 1] += t*additional_H
    point = cycle_energy.partition(table, **(case | {"inductance_H": inductance}))
    actual = metric(combine(((obs @ np.array(point["states_A"]).T)**2).sum(1)))
    if watts:
        owned = sum(point["sheet_W"].values())+sum(point["local_esr_W"])
        if not np.isclose(owned, actual[0], atol=1e-11, rtol=1e-9):
            raise ArithmeticError("inconsistent loss allocation")
    j = int(actual.argmax())
    if actual[j] < low-1e-8 or actual[j] > high+1e-8:
        raise ArithmeticError("inconsistent periodic witness")
    low = float(actual[j])
    high = max(low, high)
    report = dict(verified=False, witness=point, witness_added_H=t*additional_H,
                  intervals=len(queue)+len(settled), converged=high-low <= tolerance,
                  truncation=float(np.max(error)), omitted_cell_caps=table.get("omitted_cell_caps"),
                  harmonics=count)
    return report, low, high, j


def envelope(table, scenarios, *, count=HARMONICS_START, tolerance=TOLERANCE):
    """Compete all signed sections and optional branch limits in each case.

    branch_limits_A maps pattern indices (integer or decimal string) to
    RMS current limits. source_limit_A is shorthand for index 1.
    Missing entries are outside this screen's scope.
    """
    if not scenarios or type(count) is not int or count < 1:
        raise ValueError("missing cases or invalid harmonic count")
    rows = []
    for name, spec in scenarios.items():
        label, evidence = spec.get("category"), spec.get("evidence")
        if (not isinstance(name, str) or not name.strip() or label not in ("required", "probe")
                or not isinstance(evidence, str) or not evidence.strip()):
            raise ValueError("unlabeled operating case")
        row = dict(name=name, category=label, evidence=evidence)
        rows.append(row)
        try:
            spans = list(table["sections"])
            if not spans:
                raise ValueError("no signed sections")
            identity = np.eye(len(table["patterns"]))
            seen = set()
            if set(spec)-{"evidence", "category", "case", "additional_H",
                          "source_limit_A", "branch_limits_A"}:
                raise ValueError("unknown scenario field")
            limits = spec.get("branch_limits_A", {})
            if not isinstance(limits, dict):
                raise ValueError("expected branch limit map")
            entries = list(limits.items())
            if spec.get("source_limit_A") is not None:
                entries.append((1, spec["source_limit_A"]))
            row["limits_A"] = {}
            for key, limit in entries:
                i = int(key)
                if str(i) != str(key) or i in seen or not 0 <= i < len(identity):
                    raise ValueError("invalid branch index")
                if isinstance(limit, bool) or not 0 < limit < np.inf:
                    raise ValueError("invalid RMS limit")
                row["limits_A"][str(i)] = float(limit)
                spans.append(dict(response=identity[i], capacity_A=limit, branch=i))
                seen.add(i)
            result, resolution = converge_harmonics(
                lambda n: sections(table | {"sections": spans}, **spec["case"],
                                   additional_H=spec["additional_H"], tolerance=tolerance, count=n), count=count)
            result["resolution"] = resolution
            index = result.pop("section_index")
            control = (dict(section=index) if index < len(table["sections"])
                       else dict(branch=spans[index]["branch"]))
            row.update(result, control=control)
        except (ArithmeticError, ValueError, KeyError, TypeError, np.linalg.LinAlgError) as exc:
            row.update(state="unsupported", reason=str(exc))
    groups = {}
    for category in ("required", "probe"):
        cases = [r for r in rows if r["category"] == category]
        group = groups[category] = dict(state="absent")
        if not cases:
            continue
        group["violations"] = [r["name"] for r in cases if r["state"] == "over_limit"]
        if any(r["state"] == "unsupported" for r in cases):
            group.update(state="incomplete")
            continue
        lo, hi = [max(r["worst_utilization"][i] for r in cases) for i in range(2)]
        group.update(state=("unknown_bank" if table.get("omitted_cell_caps") is None else
                           "partial_bank" if table["omitted_cell_caps"] else
                           "over_limit" if lo > 1 else "unresolved" if hi > 1 else "screened"),
                     worst_utilization=[lo, hi], margin=[1-hi, 1-lo],
                     contenders=[r["name"] for r in cases if r["worst_utilization"][1] >= lo])
    return dict(verified=False, cases=rows, groups=groups,
                scope="modeled signed sections and explicitly limited RMS currents only")


def thermal_cases(table, scenarios, *, count=HARMONICS_START):
    """Freeze span and loss challenges for matched thermal replays.

    Takes the fully excited output of source_veto.scenarios. Return the
    original supply_cases bands plus extra point cases in that input
    schema. Preserve labels and report missing or unresolved challenges.
    """
    cases, extra, errors = {}, {}, []
    if not scenarios or table.get("omitted_cell_caps") != []:
        raise ValueError("need cases and a declared complete bank")
    for name, request in scenarios.items():
        case = request["case"]
        width = request["additional_H"]
        category = request["category"]
        evidence = request["evidence"]
        if (not isinstance(name, str) or not name.strip() or category not in ("required", "probe")
                or not isinstance(evidence, str) or not evidence.strip()
                or set(request)-{"case", "category", "evidence", "additional_H", "source_limit_A"}):
            raise ValueError("expected labeled source scenarios")
        inputs = {k: np.asarray(case[k]).tolist()
                  for k in ("resistance_ohm", "inductance_H", "capacitance_F")}
        cases[name] = request | dict(case=inputs)
        seen = {}
        for target, solve in (("spans", sections), ("loss", board_loss)):
            try:
                result, resolution = converge_harmonics(
                    lambda n: solve(table, additional_H=width, count=n, **case), count=count)
                if not result["converged"]:
                    errors.append(dict(name=name, target=target,
                                       reason=f"band not converged ({resolution['state']} at "
                                              f"{resolution['harmonics']} harmonics)"))
                delta = result["witness_added_H"]
                if width == 0:
                    continue
                if delta in seen:
                    extra[seen[delta]]["targets"].append(target)
                    continue
                key = name + "/" + target
                if key in scenarios or key in extra:
                    raise KeyError("thermal challenge name collision")
                matrix = np.array(inputs["inductance_H"], dtype=float, copy=True)
                matrix[1, 1] += delta
                seen[delta] = key
                extra[key] = dict(parent=name, targets=[target], added_H=delta)
                cases[key] = cases[name] | dict(
                    additional_H=0., case=inputs | dict(inductance_H=matrix.tolist()))
            except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
                errors.append(dict(name=name, target=target, reason=str(exc)))
    return dict(verified=False, supply_cases=cases, challenges=extra, incomplete=errors)
