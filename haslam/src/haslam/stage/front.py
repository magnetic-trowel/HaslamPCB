# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fronts of objective vectors (arithmetic only): the archive, the reference-point pick, the knee, the trades.

A candidate is a dict {objective: value}, every objective minimised and in its own unit (watts; each limit's u apart;
mm^2 per layer). Nothing here weighs one objective against another:

- archive(points, resolution): the non-dominated candidates. Only dominance prunes: q drops p when q is no worse on
  every objective and better on one by more than that objective's resolution: the judge's measured noise as a
  fraction of the value, {objective or its prefix before the first dot: fraction} (RESOLUTION; 0 where not measured). An objective a candidate does not have counts as 0 (no such harm observed on it).
- pick(front, aspiration): the reference-point choice (achievement scalarizing function, Wierzbicki 1980, augmented
  Chebyshev form: Miettinen 1999): each objective's distance past its aspiration level, in units of the front's own
  ideal-to-nadir range, the largest of them decides, plus RHO times their sum so the choice is Pareto-optimal. The
  aspirations are facts (a limit at its bound, u = 1) or, where none is given, the front's ideal; the scales come
  from the front. A separate, visible step: the report prints it beside the knee and the pick's neighbours.
- knee(front): the member farthest (toward the ideal) from the hyperplane through the front's extreme members
  (normal-boundary intersection, Das 1999), in the same scaled space.
- neighbours(front, i): per objective, the front member next better than member i on it, with what every other
  objective pays: the marginal trades (mW per unit of u, per mm^2, ...), for a pairwise answer instead of weights.
- growth(points_in_order, batch, resolution): archive members added per batch of judged trials.
- relation(point, front): a yardstick as a point: dominated by the archive, dominating members of it, or neither,
  and the objectives on which it is better than every member.
"""
import math

# The judge's measured resolution per objective, as a fraction of the value: the largest half-range over 6 sub-pitch
# shifts of the mesh under one unchanged stage, on 4 stage-alone cells at the evaluator's 0.25 mm pitch
# (tools/research/power/judge_noise.py, 2026-12-04): total watts 2.0-3.1 %, stage watts (K_DEV 2) 1.6-10.6 %, DC copper
# 1.4-2.5 %, overshoot and supply u 3.9-14.6 % (the smallest loop, 0.19 nH, moves most). Pickup, junction temperature
# and cable CM were not on those boards: they take the measured u figure until measured. Areas are geometry: exact.
RESOLUTION = {"W.stage": 0.106, "W.own": 0.025, "W.rest": 0.025, "W.total": 0.031, "u": 0.146}
RHO = 1e-3      # the augmentation of the Chebyshev form: a tie-break that keeps the pick Pareto-optimal, not a weight


def keys_of(points):
    ks = []
    for p in points:
        for k in p:
            if k not in ks and p[k] is not None:
                ks.append(k)
    return ks


def _v(p, k):
    v = p.get(k)
    return 0.0 if v is None else float(v)


def _res(resolution, k):
    r = resolution or {}
    return r.get(k, r.get(k.split(".")[0], 0.0))


def dominates(q, p, keys, resolution=None):
    return all(_v(q, k) <= _v(p, k) for k in keys) and \
        any(_v(q, k) < _v(p, k) * (1.0 - _res(resolution, k)) for k in keys)


def archive(points, resolution=None, keys=None):
    """Indices of the non-dominated points."""
    keys = keys or keys_of(points)
    return [i for i, p in enumerate(points)
            if not any(dominates(q, p, keys, resolution) for j, q in enumerate(points) if j != i)]


def scales(front, keys):
    ideal = {k: min(_v(p, k) for p in front) for k in keys}
    nadir = {k: max(_v(p, k) for p in front) for k in keys}
    return ideal, nadir


def pick(front, aspiration=None, keys=None, disagreement=None, resolution=None):
    """(index, detail) of the reference-point pick among `front` (a list of vectors, normally an archive).

    disagreement: a vector judged the same way (the default flow's stage, a stated baseline). Given, each objective
    is scaled by (d_i - ideal_i) instead of the front's sampled (nadir_i - ideal_i) (Kalai-Smorodinsky form: one
    absurd trial cannot move the pick); a member worse than d on an axis is allowed (its scaled value exceeds 1 past
    the aspiration), an axis on which d is not worse than the ideal has no scale and takes no part. detail["nash"] is
    then the Nash-product pick: the member maximising prod(d_i - f_i) among those better than d on every scaled axis
    (None if there is none). resolution (as archive's): an axis whose whole span (far - ideal) is within the judge's
    resolution of its values carries no information the judge can tell apart and takes no part (it is "flat"):
    scaled by its own span, a difference of noise size would count as much as a real one on another axis."""
    keys = keys or keys_of(front + ([disagreement] if disagreement else []))
    ideal, nadir = scales(front, keys)
    far = {k: _v(disagreement, k) for k in keys} if disagreement else nadir
    asp = {k: (aspiration or {}).get(k, ideal[k]) for k in keys}
    live = [k for k in keys if far[k] - ideal[k] > _res(resolution, k) * max(abs(far[k]), abs(ideal[k]))]
    best, detail = None, None
    for i, p in enumerate(front):
        s = {k: (_v(p, k) - asp[k]) / (far[k] - ideal[k]) for k in live}
        val = (max(s.values()) + RHO * sum(s.values())) if s else 0.0
        if best is None or val < best[1]:
            best = (i, val)
            detail = dict(value=val, binding=max(s, key=s.get) if s else None, scaled=s)
    nash = None
    if disagreement and live:
        gains = [(math.prod(far[k] - _v(p, k) for k in live), i) for i, p in enumerate(front)
                 if all(_v(p, k) < far[k] for k in live)]
        nash = max(gains)[1] if gains else None
    return best[0], dict(detail, aspiration=asp, ideal=ideal, nadir=nadir, flat=[k for k in keys if k not in live],
                         scale="disagreement point" if disagreement else "front nadir",
                         disagreement=far if disagreement else None, nash=nash)


def knee(front, keys=None):
    """Index of the knee member; None with fewer than 3 members or a degenerate front."""
    import numpy as np
    keys = keys or keys_of(front)
    ideal, nadir = scales(front, keys)
    live = [k for k in keys if nadir[k] > ideal[k]]
    if len(front) < 3 or len(live) < 2:
        return None
    X = np.array([[(_v(p, k) - ideal[k]) / (nadir[k] - ideal[k]) for k in live] for p in front])
    ext = X[[int(np.argmin(X[:, j])) for j in range(len(live))]]
    c = ext.mean(axis=0)
    _u, _s, vt = np.linalg.svd(ext - c)
    n = vt[-1]
    if n.sum() < 0:
        n = -n                                   # pointing away from the ideal (the origin of the scaled space)
    d = (c - X) @ n                              # > 0: on the ideal's side of the extremes' hyperplane
    return int(np.argmax(d)) if float(d.max()) > 1e-9 else None


def neighbours(front, i, keys=None):
    """{objective: dict(member, delta={objective: its value - the pick's}, per_unit={other: d other / -d this})}"""
    keys = keys or keys_of(front)
    out = {}
    for k in keys:
        better = [(j, p) for j, p in enumerate(front) if j != i and _v(p, k) < _v(front[i], k)]
        if not better:
            continue
        j, p = max(better, key=lambda jp: _v(jp[1], k))             # the next better one on k
        d = {o: _v(p, o) - _v(front[i], o) for o in keys}
        out[k] = dict(member=j, delta=d, per_unit={o: d[o] / -d[k] for o in keys if o != k and d[o] > 0})
    return out


def growth(points, batch, resolution=None, keys=None):
    """Archive members added by each batch of `batch` points, in the order given."""
    keys = keys or keys_of(points)
    out, arch = [], []
    for a in range(0, len(points), batch):
        new = points[a:a + batch]
        pool = arch + new
        keep = [pool[i] for i in archive(pool, resolution, keys)]
        out.append(sum(1 for p in new if any(p is q for q in keep)))
        arch = keep
    return out


def relation(point, front, keys=None, resolution=None):
    keys = keys or keys_of(front + [point])
    by = [j for j, q in enumerate(front) if dominates(q, point, keys, resolution)]
    over = [j for j, q in enumerate(front) if dominates(point, q, keys, resolution)]
    return dict(dominated_by=by, dominates=over,
                state="dominated" if by else ("dominating" if over else "non-dominated"),
                best_on=[k for k in keys if all(_v(point, k) < _v(q, k) for q in front)],
                worst_on=[k for k in keys if all(_v(point, k) > _v(q, k) for q in front)])


def vector(rec, k_dev=None, layers=True):
    """The objective vector of a judged record (a search trial, a re-judged trial, a compact scoreboard cell), in
    physical units, every entry minimised:

    W.stage, W.own, W.rest (terms.cost_split; W.total alone where the record has no split by net); u.<limit> for
    every limit apart: CVaR 20 % of u over that limit's own corners where the record has u per corner (limit_us),
    else the stored worst-corner u (basis in "_basis"); area.<layer> mm^2 taken; displaced mm^2 (routing displaced by
    the board's demand) where the record has it."""
    from haslam.excite import harm as HA
    from haslam.stage import terms as T
    terms = rec.get("terms") or (T.compact_terms(rec) if rec.get("cost_terms") else None)
    out, basis = {}, {}
    sp = rec.get("split_W") or {}
    if terms:
        stage = T.cost_from_terms({t: v for t, v in terms.items() if t != "loss.copper"}, k_dev)
        if sp.get("feed_W") is not None and sp.get("rest_W") is not None:
            out.update({"W.stage": stage, "W.own": sp["feed_W"], "W.rest": sp["rest_W"]})
        else:
            out["W.total"] = T.cost_from_terms(terms, k_dev)
    us = rec.get("limit_us")
    if us:
        for lim, obs in us.items():
            obs = [o for o in obs if o]
            if obs:
                nc = min(len(o) for o in obs)
                out[f"u.{lim}"] = HA.robust([max(o[c] for o in obs) for c in range(nc)])[0]
        basis["u"] = "CVaR 20 % of u over the limit's own corners"
    else:
        for lim, u in (rec.get("limit_u") or {}).items():
            out[f"u.{lim}"] = u
        basis["u"] = "worst-corner u as stored (u per corner not kept)"
    res = rec.get("resources") or {}
    if layers:
        for layer, a in (res.get("taken_mm2") or {}).items():
            out[f"area.{layer}"] = a
    if res.get("objective_mm2") is not None and res.get("objective_kind", "").startswith("area") is False:
        out["displaced"] = res["objective_mm2"]
    out["_basis"] = basis
    return out


def clean(v):
    return {k: x for k, x in v.items() if not k.startswith("_")}


def summarize(recs, yard=None, k_dev=None, batch=2, resolution=None, layers=True, disagreement=None):
    """The front of judged, legal records with its pick, knee, neighbours, growth and the yardstick's relation.
    recs: [(name, record)] in judged order; yard: a record or None (a point only, never the pick's scale);
    disagreement: a record judged the same way, passed to pick as its disagreement point."""
    names = [n for n, _ in recs]
    vecs = [clean(vector(r, k_dev, layers)) for _, r in recs]
    if not vecs:
        return dict(members=[], note="no judged legal trial")
    keys = keys_of(vecs + ([clean(vector(yard, k_dev, layers))] if yard else []))
    idx = archive(vecs, resolution, keys)
    front = [vecs[i] for i in idx]
    asp = {k: 1.0 for k in keys if k.startswith("u.")}                      # each limit at its bound
    dv = clean(vector(disagreement, k_dev, layers)) if disagreement else None
    pi, det = pick(front, asp, keys, dv, resolution)
    ki = knee(front, keys)
    nb = neighbours(front, pi, keys)
    out = dict(objectives=keys, basis=vector(recs[0][1], k_dev)["_basis"], judged=len(vecs),
               members=[dict(name=names[i], vector=vecs[i]) for i in idx],
               pick=dict(name=names[idx[pi]], vector=front[pi], binding=det["binding"], value=det["value"],
                         aspiration=det["aspiration"], ideal=det["ideal"], nadir=det["nadir"], flat=det["flat"],
                         scale=det["scale"], disagreement=det["disagreement"],
                         nash=None if det["nash"] is None else names[idx[det["nash"]]],
                         exceeds={k: front[pi][k] for k in keys if k.startswith("u.") and _v(front[pi], k) > 1.0}),
               knee=None if ki is None else dict(name=names[idx[ki]], vector=front[ki]),
               neighbours={k: dict(name=names[idx[v["member"]]], delta=v["delta"], per_unit=v["per_unit"])
                           for k, v in nb.items()},
               growth_per_batch=growth(vecs, batch, resolution, keys),
               resolution=resolution or "not measured: strict dominance")
    if yard:
        yv = clean(vector(yard, k_dev, layers))
        rel = relation(yv, front, keys, resolution)
        out["yardstick"] = dict(vector=yv, state=rel["state"], best_on=rel["best_on"], worst_on=rel["worst_on"],
                                dominated_by=[names[idx[j]] for j in rel["dominated_by"]],
                                dominates=[names[idx[j]] for j in rel["dominates"]])
    return out
