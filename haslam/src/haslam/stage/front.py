# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fronts of objective vectors (arithmetic only): the archive, the reference-point pick, the knee, the trades.

A candidate is a dict {objective: value}, every objective minimised and in its own unit (watts; each limit's u apart;
mm^2 per layer). Nothing here weighs one objective against another:

- archive(points): the non-dominated candidates, strict dominance on the point estimates. The judge's noise ties
  nothing and protects nothing: a decision goes to the better estimate, and confidence(a, b) says how likely it is
  right (NOISE: the measured spread per objective as a relative standard deviation; 0.5 = cannot tell). An objective a candidate does not have counts as 0 (no such harm observed on it).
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

# The judge's noise, as a model and not a threshold: per objective the relative standard deviation of its value over
# sub-pitch shifts of the mesh under one unchanged stage (tools/research/power/judge_noise.py, 2026-12-04: 6 shifts on
# each of 4 stage-alone cells at the evaluator's 0.25 mm pitch, pooled as the root mean square of the cells' relative
# standard deviations, n = 4 x 6; per cell: total watts 1.6-2.0 %, stage watts at K_DEV 2 1.5-9.6 %, DC copper
# 1.0-2.1 %, overshoot u 3.4-13 %, supply u 4.9-13 %; the smallest loop, 0.19 nH, moves most). Pickup, junction
# temperature and cable CM were not on those boards: they take the pooled u figure until measured. Areas are geometry.
# Nothing is tied or kept because of it: decisions are on the point estimates, confidence() says how sure they are.
NOISE = {"W.stage": 0.050, "W.own": 0.018, "W.rest": 0.018, "W.total": 0.018, "u": 0.082, "area": 0.0, "displaced": 0.0}
NOISE_N = 24
RHO = 1e-3      # the augmentation of the Chebyshev form: a tie-break that keeps the pick Pareto-optimal, not a weight


def keys_of(points):
    ks = []
    for p in points:
        for k in p:
            if k not in ks and p[k] is not None:
                ks.append(k)
    return ks


def _v(p, k):
    """The value of objective k in a vector. One the vector does not name is a harm the member does not have (0). One it
    names as None was not judged: unknown, not 0 (the best value there is). It ranks after every judged one, so it
    dominates nothing on k and is not picked while a judged member exists."""
    v = p.get(k, 0.0)
    return math.inf if v is None else float(v)


def _d(a, b, k):
    """a's value of k minus b's, None where either was not judged."""
    x, y = a.get(k, 0.0), b.get(k, 0.0)
    return None if x is None or y is None else float(x) - float(y)


def judged(points, keys):
    """The indices of the points judged on every one of `keys`."""
    return [i for i, p in enumerate(points) if all(p.get(k, 0.0) is not None for k in keys)]


def sigma(noise, k):
    """The relative standard deviation of objective k under a noise model ({objective or its prefix: fraction})."""
    r = NOISE if noise is None else noise
    return r.get(k, r.get(k.split(".")[0], 0.0))


def dominates(q, p, keys, resolution=None):
    """Strict dominance on the point estimates (`resolution` is ignored: noise makes no ties, see confidence)."""
    return all(_v(q, k) <= _v(p, k) for k in keys) and any(_v(q, k) < _v(p, k) for k in keys)


def confidence(a, b, keys=None, noise=None, paired=False):
    """{objective: P(a is truly better (lower) than b)} from the point estimates under the noise model: independent
    Gaussian errors of relative standard deviation sigma(k) on each value, P = Phi((b - a) / sqrt(s_a^2 + s_b^2)).
    0.5 means the judge cannot tell; a decision still goes to the better estimate. paired=True: both were judged
    under the same mesh shift and averaged over shifts, so their errors largely cancel; the correlation is not
    measured yet, so paired is refused rather than guessed."""
    if paired:
        raise NotImplementedError("the correlation of two candidates' errors under one mesh shift is not measured")
    keys = keys or keys_of([a, b])
    out = {}
    for k in keys:
        x, y = _v(a, k), _v(b, k)
        if math.inf in (x, y):
            out[k] = 0.5 if x == y else float(x < y)
            continue
        sd = math.hypot(sigma(noise, k) * x, sigma(noise, k) * y)
        out[k] = (0.5 if x == y else float(x < y)) if sd == 0 else 0.5 * (1.0 + math.erf((y - x) / (sd * math.sqrt(2.0))))
    return out


def p_pick_holds(front, i, others, aspiration, keys, span, noise=None, n=4000, seed=0):
    """[P(member i's achievement value is truly no worse than each of `others`)]: Monte Carlo over the noise model
    (independent errors), the pick's own scales and aspirations held fixed."""
    import random
    rng = random.Random(seed)
    live = [k for k in keys if k in span]

    def val(p):
        s = [((_v(p, k) * (1.0 + rng.gauss(0.0, sigma(noise, k)))) - aspiration[k]) / span[k] for k in live]
        return (max(s) + RHO * sum(s)) if s else 0.0
    out = []
    for o in others:
        out.append(sum(1 for _ in range(n) if val(front[i]) <= val(o)) / n)
    return out


def _dominated(rows, block_size=4096):
    """Find strict dominators among distinct vectors using bounded bit sets.

    Each bit represents one possible dominator in the current block.
    Sweep each axis in increasing order, intersecting the sets of vectors
    no worse on that axis. Exclude self. Distinct vectors that survive
    every comparison must be strictly better on at least one axis.
    """
    size = len(rows)
    rejected = set()
    axes = [(col, sorted(range(size), key=col.__getitem__)) for col in zip(*rows)
            if min(col) != max(col)]
    for start in range(0, size, block_size):
        stop = min(start + block_size, size)
        full = (1 << (stop - start)) - 1
        masks = [full] * size
        for i in range(start, stop):
            masks[i] ^= 1 << (i - start)
        for col, order in axes:
            block = [j for j in order if start <= j < stop]
            eligible = cursor = 0
            for i in order:
                if not masks[i] or i in rejected:
                    continue
                while cursor < len(block) and col[block[cursor]] <= col[i]:
                    eligible |= 1 << (block[cursor] - start)
                    cursor += 1
                masks[i] &= eligible
        rejected.update(i for i, mask in enumerate(masks) if mask)
    return rejected


def archive(points, resolution=None, keys=None):
    """Indices of all non-dominated points, retaining ties in input order."""
    keys = keys or keys_of(points)
    unique, indices = {}, []
    for point in points:
        row = tuple(_v(point, k) for k in keys)
        # A NaN makes both directions of the scalar <= comparison false.
        indices.append(None if any(map(math.isnan, row)) else unique.setdefault(row, len(unique)))
    rejected = _dominated(list(unique))
    return [i for i, index in enumerate(indices) if index not in rejected]


def scales(front, keys):
    ideal = {k: min(_v(p, k) for p in front) for k in keys}
    nadir = {k: max((_v(p, k) for p in front if p.get(k, 0.0) is not None), default=ideal[k]) for k in keys}
    return ideal, nadir


def spans(front, keys, disagreement=None):
    """({axis: span}, {axis: which scale}) the pick divides each axis by. A limit ratio u.<limit> has a physical scale
    of its own, its bound: span 1 (one whole bound), whatever the front's spread of it. An axis without one relative
    to the others (watts, area, displaced routing) takes the disagreement point's distance from the front's ideal when
    one is given, else the front's own ideal-to-nadir range; an axis with no span takes no part."""
    ideal, nadir = scales(front, keys)
    sp, why = {}, {}
    for k in keys:
        if k.startswith("u."):
            sp[k], why[k] = 1.0, "its bound"
        elif disagreement is not None and disagreement.get(k, 0.0) is not None:
            sp[k], why[k] = _v(disagreement, k) - ideal[k], "disagreement point - front ideal"
        else:
            sp[k], why[k] = nadir[k] - ideal[k], "front nadir - front ideal"
    return {k: v for k, v in sp.items() if v > 0}, why


def limit_aspirations(front, keys):
    """({u axis: aspiration}, {u axis: best u any member reaches}) for a front: a limit's aspiration is its bound
    (u = 1) where a member reaches it, else the best value any member reaches. An excess every member shares cannot be
    a reason to choose among them: it is sunk for the choice (and listed in the second dict, to be said loudly: no
    candidate is inside that limit), and only what a member adds beyond the best reachable counts, on the bound's
    scale."""
    asp, un = {}, {}
    for k in keys:
        if k.startswith("u."):
            best = min(_v(p, k) for p in front)
            asp[k] = max(1.0, best)
            if best > 1.0:
                un[k] = best
    return asp, un


def pick(front, aspiration=None, keys=None, disagreement=None):
    """(index, detail) of the reference-point pick among `front` (a list of vectors, normally an archive in the
    pick's space: pick_space).

    s_i = (f_i - a_i) / span_i, value = max s + RHO sum s (augmented Chebyshev). Aspirations: a limit at its bound
    (u = 1) or what `aspiration` gives, everything else at the front's ideal. Spans: spans() (a limit's bound; else
    the disagreement point's distance, Kalai-Smorodinsky form, or the front's range). disagreement: a vector judged
    the same way (the default flow's stage, a stated baseline); a member worse than it on an axis is allowed.
    detail["nash"] is then the Nash-product pick: the member maximising prod(d_i - f_i) among those better than d on
    every axis d is worse than the ideal on (None if there is none). Point estimates decide; p_pick_holds gives the
    confidence. detail["scale_of"] says which scale each axis used."""
    keys = keys or keys_of(front + ([disagreement] if disagreement else []))
    if not judged(front, keys):          # no member judged on all of them: only what every member was judged on compares
        keys = [k for k in keys if all(p.get(k, 0.0) is not None for p in front)]
    ideal, nadir = scales(front, keys)
    sp, why = spans(front, keys, disagreement)
    asp = {k: (aspiration or {}).get(k, ideal[k]) for k in keys}
    live = [k for k in keys if k in sp]
    best, detail = None, None
    known = set(judged(front, keys))
    for i, p in enumerate(front):
        if i not in known:
            continue                     # not judged on an axis of the choice: never ahead of one that was
        s = {k: (_v(p, k) - asp[k]) / sp[k] for k in live}
        val = (max(s.values()) + RHO * sum(s.values())) if s else 0.0
        if best is None or val < best[1]:
            best = (i, val)
            detail = dict(value=val, binding=max(s, key=s.get) if s else None, scaled=s)
    nash = None
    if disagreement:
        dk = [k for k in keys if disagreement.get(k, 0.0) is not None and _v(disagreement, k) > ideal[k]]
        gains = [(math.prod(_v(disagreement, k) - _v(p, k) for k in dk), i) for i, p in enumerate(front)
                 if all(_v(p, k) < _v(disagreement, k) for k in dk)] if dk else []
        nash = max(gains)[1] if gains else None
    return best[0], dict(detail, aspiration=asp, ideal=ideal, nadir=nadir, flat=[k for k in keys if k not in live],
                         span=sp, scale_of={k: why[k] for k in live},
                         scale="disagreement point" if disagreement else "front nadir",
                         disagreement={k: disagreement.get(k, 0.0) for k in keys} if disagreement else None, nash=nash)


def _ach(p, det, keys):
    """The achievement value of p under a pick's detail (its aspirations and scales)."""
    s = [(_v(p, k) - det["aspiration"][k]) / det["span"][k] for k in keys if k in det["span"]]
    return (max(s) + RHO * sum(s)) if s else 0.0


def knee(front, keys=None):
    """Index of the knee member; None with fewer than 3 members or a degenerate front."""
    import numpy as np
    keys = keys or keys_of(front)
    ideal, nadir = scales(front, keys)
    live = [k for k in keys if nadir[k] > ideal[k]]
    idx = judged(front, live)
    if len(idx) < 3 or len(live) < 2:
        return None
    X = np.array([[(_v(p, k) - ideal[k]) / (nadir[k] - ideal[k]) for k in live] for p in (front[i] for i in idx)])
    ext = X[[int(np.argmin(X[:, j])) for j in range(len(live))]]
    c = ext.mean(axis=0)
    _u, _s, vt = np.linalg.svd(ext - c)
    n = vt[-1]
    if n.sum() < 0:
        n = -n                                   # pointing away from the ideal (the origin of the scaled space)
    d = (c - X) @ n                              # > 0: on the ideal's side of the extremes' hyperplane
    return idx[int(np.argmax(d))] if float(d.max()) > 1e-9 else None


def neighbours(front, i, keys=None):
    """{objective: dict(member, delta={objective: its value - the pick's}, per_unit={other: d other / -d this})}"""
    keys = keys or keys_of(front)
    out = {}
    for k in keys:
        better = [(j, p) for j, p in enumerate(front) if j != i and _v(p, k) < _v(front[i], k)]
        if not better:
            continue
        j, p = max(better, key=lambda jp: _v(jp[1], k))             # the next better one on k
        d = {o: _d(p, front[i], o) for o in keys}
        out[k] = dict(member=j, delta=d, per_unit={o: d[o] / -d[k] for o in keys if o != k and d[k] and (d[o] or 0) > 0})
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


def one_area(v):
    """The vector with its per-layer areas as one axis, "area" = their sum: the space the default pick works in (a
    layer's area is not a separate thing to trade until a board prices the layers differently; the records and the
    archive keep them apart)."""
    out = {k: x for k, x in v.items() if not k.startswith("area.")}
    a = [x for k, x in v.items() if k.startswith("area.") and x is not None]
    if a:
        out["area"] = sum(a)
    return out


def pick_space(v):
    """The vector the default pick works in: what physics already makes commensurable is one axis. Watts are watts:
    W.stage + W.own + W.rest (or W.total) enter as "W" (a microwatt span on one part can then never decide); the
    layers' areas as "area" (one_area). Limits stay apart, each on its own bound. Records and archives keep the full
    vector."""
    out = one_area({k: x for k, x in v.items() if not k.startswith("W.")})
    w = [x for k, x in v.items() if k.startswith("W.")]
    if w:       # a sum with an unjudged term is unknown: the rest of it read as the stage of least watts
        out = dict(W=None if None in w else sum(w), **out)
    return out


def summarize(recs, yard=None, k_dev=None, batch=2, resolution=None, layers=True, disagreement=None):  # noqa: ARG001
    """The front of judged, legal records with its pick, knee, neighbours, growth and the yardstick's relation.
    recs: [(name, record)] in judged order; yard: a record or None (a point only, never the pick's scale);
    disagreement: a record judged the same way, passed to pick as its disagreement point."""
    names = [n for n, _ in recs]
    vecs = [clean(vector(r, k_dev, layers)) for _, r in recs]
    if not vecs:
        return dict(members=[], note="no judged legal trial")
    keys = keys_of(vecs + ([clean(vector(yard, k_dev, layers))] if yard else []))
    idx = archive(vecs, resolution, keys)
    full_front = [vecs[i] for i in idx]
    # dominance in the full space (every layer its own axis); the pick, the knee and the trades with area as one axis
    front = [pick_space(v) for v in full_front]
    full_keys, keys = keys, keys_of(front + ([pick_space(clean(vector(yard, k_dev, layers)))] if yard else []))
    asp, unreachable = limit_aspirations(front, keys)
    dv = pick_space(clean(vector(disagreement, k_dev, layers))) if disagreement else None
    pi, det = pick(front, asp, keys, dv)
    ki = knee(front, keys)
    nb = neighbours(front, pi, keys)
    others = sorted({v["member"] for v in nb.values()})
    hold = dict(zip(others, p_pick_holds(front, pi, [front[j] for j in others], det["aspiration"], keys, det["span"])))
    runner = min((j for j in range(len(front)) if j != pi), default=None, key=lambda j: _ach(front[j], det, keys))
    out = dict(objectives=full_keys, pick_objectives=keys, basis=vector(recs[0][1], k_dev)["_basis"], judged=len(vecs),
               members=[dict(name=names[i], vector=vecs[i]) for i in idx],
               pick=dict(name=names[idx[pi]], vector=front[pi], binding=det["binding"], value=det["value"],
                         aspiration=det["aspiration"], ideal=det["ideal"], nadir=det["nadir"], flat=det["flat"],
                         scale=det["scale"], scale_of=det["scale_of"], scaled=det["scaled"],
                         disagreement=det["disagreement"],
                         nash=None if det["nash"] is None else names[idx[det["nash"]]],
                         exceeds={k: front[pi][k] for k in keys if k.startswith("u.") and _v(front[pi], k) > 1.0},
                         no_candidate_inside=unreachable),
               knee=None if ki is None else dict(name=names[idx[ki]], vector=front[ki]),
               neighbours={k: dict(name=names[idx[v["member"]]], delta=v["delta"], per_unit=v["per_unit"],
                                   p_pick_better_per_objective=confidence(front[pi], front[v["member"]], keys),
                                   p_pick_holds=hold[v["member"]])
                           for k, v in nb.items()},
               growth_per_batch=growth(vecs, batch, resolution, full_keys),
               noise=dict(model="independent Gaussian errors, relative standard deviation per objective",
                          sigma={k: sigma(None, k) for k in keys}, n=NOISE_N),
               dominance="strict, on the point estimates")
    if runner is not None:
        out["pick"]["runner_up"] = dict(name=names[idx[runner]], p_pick_holds=p_pick_holds(
            front, pi, [front[runner]], det["aspiration"], keys, det["span"])[0])
    if dv is not None:
        out["pick"]["vs_disagreement"] = dict(per_objective=confidence(front[pi], dv, keys), p_pick_holds=p_pick_holds(
            front, pi, [dv], det["aspiration"], keys, det["span"])[0])
    if yard:
        yv_full = clean(vector(yard, k_dev, layers))
        rel = relation(yv_full, full_front, full_keys, resolution)
        yv = pick_space(yv_full)
        out["yardstick"] = dict(vector=yv, state=rel["state"], best_on=rel["best_on"], worst_on=rel["worst_on"],
                                p_pick_better_per_objective=confidence(front[pi], yv, keys),
                                p_pick_holds=p_pick_holds(front, pi, [yv], det["aspiration"], keys, det["span"])[0],
                                dominated_by=[names[idx[j]] for j in rel["dominated_by"]],
                                dominates=[names[idx[j]] for j in rel["dominates"]])
    return out
