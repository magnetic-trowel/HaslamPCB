#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Can the connection that ends open be read from the placement, and does pin order explain it?

Reads the rows of open_links_extract.py and the per-start signals of starts-16 (signals.py there: opens, errors, CPU).
usage: open_links.py ROWS_DIR SIGNALS_DIR CORPUS_BOARDS [--label end|routed] [--drop BOARD,...] [--quick]

  predict   within-board AUC of open against closed connections, folds by repository: length alone, single features, all, all minus one group
  starts    the starts of a board ranked by summed predicted risk: pair accuracy on completion; place n, route m at equal CPU
  order     odds ratio of open for connections inverted against another connection of the same two parts
"""
import argparse
import glob
import gzip
import itertools
import json
import math
import random
import warnings

import numpy as np

GROUPS = {"length": ["len", "tree"], "net": ["deg", "width"], "pin pitch": ["pitch", "pins"], "density": ["dens", "chan", "edge"],
          "crossings": ["cross", "cross_same", "change"], "demand": ["rudy_max", "rudy_mean"], "cover": ["cover"], "escape cut": ["cut1", "cut2", "cut4", "exits"],
          "via spots": ["vias"], "no-track area": ["trapped"], "pin order": ["ninv", "npair"]}
FEATS = [f for g in GROUPS.values() for f in g]
PLACER = ["len", "cross", "chan"]                    # what the placer prices today, per connection
KEEP = {"trapped", "side", "change", "exits", "cover"}   # used as they are; the others as log(1 + x)


class Board:
    def __init__(self, path, corpus, label):
        d = json.load(gzip.open(path))
        self.name, self.check = d["board"], d["check"]
        c = {k: i for i, k in enumerate(d["cols"])}
        R = d["rows"]
        col = lambda k: np.array([r[c[k]] for r in R], float)
        self.start, self.zone, self.y = col("start").astype(int), col("zone") > 0, col(label) > 0
        raw = {f: col("side" if f == "change" else f) for f in FEATS}
        self.raw = raw
        self.X = np.array([raw[f] if f in KEEP else np.log1p(np.maximum(raw[f], 0) * (10 if f in ("len", "pitch", "edge", "width") else 1)) for f in FEATS]).T
        self.key = np.array([hash((r[c["net"]], *sorted((r[c["a"]], r[c["b"]])))) for r in R])
        self.xpair = col("xpair")
        try:
            self.repo = json.load(open(f"{corpus}/{self.name}/row.json")).get("repo") or self.name
        except OSError:
            self.repo = self.name


def auc(s, y):
    """Chance that an open connection scores above a closed one, ties half."""
    from scipy.stats import rankdata
    n1 = int(y.sum())
    n0 = len(y) - n1
    return (rankdata(s)[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else np.nan


def conn_auc(s, y, key):
    """The same over pairs of starts of one connection: pairs (open in one start, closed in another) scored right, and their number."""
    o = np.argsort(key, kind="stable")
    hit = n = 0.
    for ix in np.split(o, np.flatnonzero(np.diff(key[o])) + 1):
        a, b = s[ix][y[ix]], s[ix][~y[ix]]
        if len(a) and len(b):
            d = a[:, None] - b[None]
            hit += (d > 0).sum() + .5 * (d == 0).sum()
            n += d.size
    return (hit / n if n else np.nan), n


def boot(v, repo, n=4000, seed=5):
    """Mean of v and its 95 % interval, repositories drawn with replacement."""
    v = np.asarray(v, float)
    ok = ~np.isnan(v)
    v, repo = v[ok], np.array(repo)[ok]
    u, ix = np.unique(repo, return_inverse=True)
    S, N = np.bincount(ix, v), np.bincount(ix)
    d = np.random.default_rng(seed).integers(0, len(u), (n, len(u)))
    return v.mean(), *np.percentile(S[d].sum(1) / N[d].sum(1), [2.5, 97.5]), len(v)


def txt(b, pct=False):
    return f"{b[0]:.3f} [{b[1]:.3f}, {b[2]:.3f}] n={b[3]}"


def fit(D, W, lam):
    """Weights w that put the open one of each pair above: logistic on differences D."""
    w = np.zeros(D.shape[1])
    for _ in range(40):
        p = 1 / (1 + np.exp(-np.clip(D @ w, -30, 30)))
        g = D.T @ (W * (p - 1)) + lam * w
        d = np.linalg.solve((D * (W * p * (1 - p))[:, None]).T @ D + lam * np.eye(len(w)), g)
        w -= d
        if abs(d).max() < 1e-7:
            break
    return w


def pairs(b, sel, rng, zone=False, same=False, per=20):
    """Differences open - closed within a board (same: within one connection over the starts), `per` closed ones for each open one."""
    m = b.zone == zone
    X, y, key = b.X[m][:, sel], b.y[m], b.key[m]
    o, c = np.flatnonzero(y), np.flatnonzero(~y)
    if not len(o) or not len(c):
        return np.zeros((0, len(sel)))
    if not same:
        o = np.repeat(o, per)
        return X[o] - X[rng.choice(c, len(o))]
    by, out = {}, []
    for i in c:
        by.setdefault(key[i], []).append(i)
    for i in o:
        if key[i] in by:
            out += [X[i] - X[j] for j in rng.choice(by[key[i]], per)]
    return np.array(out) if out else np.zeros((0, len(sel)))


class Model:
    def __init__(self, B, names, folds, zone=False, same=False, lam=.3):
        sel = [FEATS.index(f) for f in names]
        self.sel, self.w = sel, {}
        rng = np.random.default_rng(3)
        P = {b.name: pairs(b, sel, rng, zone, same) for b in B}
        for k in sorted(set(folds.values())):
            T = [b for b in B if folds[b.repo] != k and len(P[b.name])]
            D = np.concatenate([P[b.name] for b in T])
            W = np.concatenate([np.full(len(P[b.name]), 1 / len(P[b.name])) for b in T])
            sd = np.sqrt((D ** 2).mean(0)) + 1e-9
            self.w[k] = fit(D / sd, W, lam) / sd, sd
        self.folds = folds

    def score(self, b):
        return b.X[:, self.sel] @ self.w[self.folds[b.repo]][0]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("rows")
    ap.add_argument("signals")
    ap.add_argument("corpus")
    ap.add_argument("--label", default="end")
    ap.add_argument("--drop", default="")
    ap.add_argument("--errors", help="JSON board -> {F: [[start, opens, {error type: count not in the input}, physics]]}: errors for the clean flag")
    a = ap.parse_args()
    B = [Board(f, a.corpus, a.label) for f in sorted(glob.glob(a.rows + "/*.json.gz"))]
    B = [b for b in B if b.name not in a.drop.split(",") and len(b.y)]
    chk = [c for b in B for c in b.check]
    print(f"label {a.label}: {len(B)} boards, {len(chk)} starts, {len({b.repo for b in B})} repositories; connections {sum((~b.zone).sum() for b in B)}, open {sum((b.y & ~b.zone).sum() for b in B)};"
          f" pads of zone nets {sum(b.zone.sum() for b in B)}, open {sum((b.y & b.zone).sum() for b in B)}")
    print(f"KiCad opens {sum(c['un'] for c in chk)}; ours (pieces - 1, plus diagnosed on zone nets) {sum(c['pieces'] + c['diag_zone'] for c in chk)}; starts where they are equal {sum(c['un'] == c['pieces'] + c['diag_zone'] for c in chk)}")
    repos = sorted({b.repo for b in B})
    folds = {r: i % 10 for i, r in enumerate(random.Random(7).sample(repos, len(repos)))}
    M = lambda names, **k: Model(B, names, folds, **k)

    def table(sc, y=None):
        """Within-board and within-connection AUC per board of a score function."""
        r, w = [], []
        for b in B:
            m = ~b.zone
            if b.y[m].sum() < 5:
                r.append(np.nan); w.append(np.nan); continue
            s = sc(b)[m]
            r.append(auc(s, b.y[m]))
            v, n = conn_auc(s, b.y[m], b.key[m])
            w.append(v if n >= 20 else np.nan)
        return np.array(r), np.array(w)
    rp = [b.repo for b in B]
    base = table(M(["len"]).score)
    print("\n== PREDICT: AUC within a board (boards with >= 5 open) | the same connection over starts\n" + f"{'length alone':34s}{txt(boot(base[0], rp))} | {txt(boot(base[1], rp))}")

    def line(n, t):
        print(f"{n:34s}{txt(boot(t[0], rp))} | {txt(boot(t[1], rp))}   minus length {txt(boot(t[0] - base[0], rp))} | {txt(boot(t[1] - base[1], rp))}")
    for f in FEATS[1:]:
        line(f, table(M([f]).score))
    line("placer terms: " + "+".join(PLACER), table(M(PLACER).score))
    full = M(FEATS)
    tf = table(full.score)
    line("all", tf)
    line("all, fitted within connections", table(M(FEATS, same=True).score))
    for g, fs in GROUPS.items():
        t = table(M(["len"] + [f for f in fs if f != "len"]).score)
        line("length + " + g, t)
    print("-- what leaving a group out costs (all minus the rest)")
    for g, fs in GROUPS.items():
        t = table(M([f for f in FEATS if f not in fs]).score)
        print(f"{g:34s}{txt(boot(tf[0] - t[0], rp))} | {txt(boot(tf[1] - t[1], rp))}")
    print("-- weights per spread of a pair, mean over folds")
    print("  " + "  ".join(f"{f} {np.mean([w[0][i] * w[1][i] for w in full.w.values()]):+.2f}" for i, f in enumerate(FEATS)))

    # starts
    D = {}
    for f in glob.glob(a.signals + "/*.json"):
        r = json.load(open(f))
        D[r[0]["board"]] = {x["start"]: x for x in r}
    new = {b: {x[0]: sum(x[2].values()) for x in o["F"]} for b, o in json.load(open(a.errors)).items()} if a.errors else {}

    def risk(mod, zmod):
        """Summed exp(score): the expected number of opens up to a factor per board when each is unlikely."""
        out = {}
        for b in B:
            s = mod.score(b)
            z = zmod.score(b) if zmod else None
            v = {}
            for k in np.unique(b.start):
                m = (b.start == k) & ~b.zone
                v[k] = np.exp(np.clip(s[m] - np.median(s[~b.zone]) if m.any() else np.zeros(0), -30, 30)).sum()
                if z is not None and b.zone.any():
                    m = (b.start == k) & b.zone
                    v[k] += np.exp(np.clip(z[m] - np.median(z[b.zone]), -30, 30)).sum()
            out[b.name] = v
        return out

    def stored(keys=None):
        """The whole-placement signals stored with the run, combined by the same pairwise fit over the same folds (keys: these alone, unfitted)."""
        ks = sorted({k for r in D.values() for x in r.values() for k in x["place"] if k[0] != "_"})
        if keys:
            return {b.name: {k: x["place"].get(keys) or 0. for k, x in D.get(b.name, {}).items()} for b in B}
        Z, pr = {}, {}
        for b in B:
            r = D.get(b.name, {})
            A = np.array([[np.nan if x["place"].get(k) is None else float(x["place"][k]) for k in ks] for x in r.values()])
            A = np.sign(A) * np.log1p(abs(A))
            with np.errstate(all="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                A = (A - np.nanmean(A, 0)) / (np.nanstd(A, 0) + 1e-9)
            A = np.clip(np.nan_to_num(A), -3, 3)
            Z[b.name] = dict(zip(r, A))
            q = [(x, y) for x, y in itertools.permutations(r.values(), 2) if (x["un"], x["er"]) < (y["un"], y["er"])]
            pr[b.name] = np.array([Z[b.name][y["start"]] - Z[b.name][x["start"]] for x, y in q])
        out = {}
        for f in set(folds.values()):
            T = [b.name for b in B if folds[b.repo] != f and len(pr[b.name])]
            w = fit(np.concatenate([pr[n] for n in T]), np.concatenate([np.full(len(pr[n]), 1 / len(pr[n])) for n in T]), 3.)
            out.update({b.name: {k: z @ w for k, z in Z[b.name].items()} for b in B if folds[b.repo] == f})
        return out

    def rank_acc(R):
        v = []
        for b in B:
            P = [(x, y) for x, y in itertools.permutations(D.get(b.name, {}).values(), 2) if (x["un"], x["er"]) < (y["un"], y["er"])]
            P = [(x, y) for x, y in P if x["start"] in R[b.name] and y["start"] in R[b.name]]
            v.append(np.mean([.5 * (R[b.name][x["start"]] == R[b.name][y["start"]]) + (R[b.name][x["start"]] < R[b.name][y["start"]]) for x, y in P]) if len(P) >= 3 else np.nan)
        return v
    print("\n== STARTS ranked by summed predicted risk: pair accuracy on completion")
    zfull = M(FEATS, zone=True)
    RK = {"length alone": risk(M(["len"]), None), "all, connections only": risk(full, None), "all, with zone pads": risk(full, zfull),
          "fitted within connections": risk(M(FEATS, same=True), None), "fitted within, with zone pads": risk(M(FEATS, same=True), M(FEATS, zone=True, same=True)),
          "tree length": {b.name: {k: b.raw["len"][(b.start == k) & ~b.zone].sum() for k in np.unique(b.start)} for b in B},
          "crossings": {b.name: {k: b.raw["cross"][(b.start == k) & ~b.zone].sum() for k in np.unique(b.start)} for b in B}}
    RK["length + via spots, with pads"] = risk(M(["len", "vias"]), M(["vias"], zone=True))
    RK["stored signals combined"] = stored()
    RK["stored: pads without via spot"] = stored("pads without via spot")
    ref, one = np.array(rank_acc(RK["stored signals combined"])), np.array(rank_acc(RK["stored: pads without via spot"]))
    for n, R in RK.items():
        v = np.array(rank_acc(R))
        print(f"{n:34s}{txt(boot(v, rp))}   minus stored combined {txt(boot(v - ref, rp))}   minus stored via-spot count {txt(boot(v - one, rp))}")

    print("\n== PLACE n, ROUTE m (stored CPU per stage; mean over boards; clean = no opens, no errors)")
    best = lambda S: min(S, key=lambda x: (x["un"], x["er"], x["ph"] or 0))

    def sim(n, m, R=None, reps=300):
        out = []
        for b in B:
            S0 = [x for x in D.get(b.name, {}).values()]
            if len(S0) < n:
                continue
            rng, mean, q = random.Random(11), np.mean([x["cpu"] for x in S0]), []
            for _ in range(reps):
                S = rng.sample(S0, n)
                if R is not None:
                    S.sort(key=lambda x: R[b.name].get(x["start"], 0))
                x = best(S[:m])
                q.append((x["un"] == 0 and new.get(b.name, {}).get(x["start"], x["er"]) == 0, x["un"], (sum(y["cpu"] for y in S[:m]) + sum(y["cpu_place"] for y in S[m:])) / mean))
            out.append(np.mean(q, 0))
        return np.array(out)
    inrun = [b.repo for b in B if D.get(b.name)]
    fixed = {m: sim(m, m) for m in range(1, 7)}
    for m, r in fixed.items():
        r = r.mean(0)
        print(f"route all of {m}: CPU {r[2]:.2f}  clean {r[0]:.3f}  opens {r[1]:.2f}")
    print("-- against routing all at the same CPU of each board (linear between whole numbers of starts); + clean and - opens are gains")
    for n, m in ((2, 1), (3, 1), (4, 1), (4, 2), (6, 2), (8, 2), (8, 3), (8, 4)):
        for w in ("all, with zone pads", "length + via spots, with pads", "stored signals combined"):
            r = sim(n, m, RK[w])
            c = np.clip(r[:, 2], 1, 6)
            lo = np.minimum(c.astype(int), 5)
            F = np.stack([fixed[k] for k in range(1, 7)])
            ix = np.arange(len(r))
            eq = F[lo - 1, ix] * (1 - (c - lo))[:, None] + F[lo, ix] * (c - lo)[:, None]
            print(f"place {n}, route {m}, {w:30s} CPU {r[:, 2].mean():.2f}  clean {r[:, 0].mean():.3f}  opens {r[:, 1].mean():.2f}   clean {txt(boot(r[:, 0] - eq[:, 0], inrun))}   opens {txt(boot(r[:, 1] - eq[:, 1], inrun))}")

    # pin order
    print("\n== PIN ORDER: connections of part pairs with >= 2 connections")

    def mh(sel, strat, expo):
        """Per board: Mantel-Haenszel sums over strata."""
        out = []
        for b in B:
            m = ~b.zone & sel(b)
            y, e, s = b.y[m], expo(b)[m], strat(b)[m]
            num = den = 0.
            for ix in np.split(np.argsort(s, kind="stable"), np.flatnonzero(np.diff(np.sort(s))) + 1):
                yy, ee, n = y[ix], e[ix], len(ix)
                if n:
                    num += (yy & ee).sum() * (~yy & ~ee).sum() / n
                    den += (yy & ~ee).sum() * (~yy & ee).sum() / n
            out.append((num, den))
        out = np.array(out)
        u, ix = np.unique(rp, return_inverse=True)
        A, C = np.bincount(ix, out[:, 0]), np.bincount(ix, out[:, 1])
        d = np.random.default_rng(5).integers(0, len(u), (4000, len(u)))
        with np.errstate(all="ignore"):
            q = np.nanpercentile(A[d].sum(1) / C[d].sum(1), [2.5, 97.5])
            # each board equal: mean log odds ratio
            lo = np.log((out[:, 0] + .5) / (out[:, 1] + .5))
            lo[(out.sum(1) == 0)] = np.nan
        e = boot(lo, rp)
        share = sum((b.y & ~b.zone & sel(b) & expo(b)).sum() for b in B) / sum(b.y.sum() for b in B)
        por = lambda o: 100 * share * (1 - 1 / o)          # share of all opens that would go if the odds ratio were causal
        return f"explains {por(out[:, 0].sum() / max(out[:, 1].sum(), 1e-9)):.1f} % [{por(q[0]):.1f}, {por(q[1]):.1f}] of all opens; OR {out[:, 0].sum() / max(out[:, 1].sum(), 1e-9):.2f} [{q[0]:.2f}, {q[1]:.2f}]; boards equal {math.exp(e[0]):.2f} [{math.exp(e[1]):.2f}, {math.exp(e[2]):.2f}] n={e[3]}"

    def quint(b):
        m = b.raw["len"]
        return np.searchsorted(np.quantile(m[~b.zone], [.2, .4, .6, .8]) if (~b.zone).any() else [0], m)
    conn = lambda b: np.unique(b.key, return_inverse=True)[1]
    npq = lambda b: np.minimum(b.raw["npair"], 32) // 1
    grp = lambda b: b.raw["npair"] > 0
    inv = lambda b: b.raw["ninv"] > 0
    most = lambda b: b.raw["ninv"] > .5 * np.maximum(b.raw["npair"], 1)
    xp = lambda b: b.xpair > 0
    xo = lambda b: b.raw["cross"] - b.xpair > 0
    for n, ex in (("inverted against any", inv), ("against more than half", most), ("drawn crossing within the pair", xp)):
        print(f"{n:32s} length strata:        {mh(grp, quint, ex)}")
        print(f"{'':32s} length x bundle size: {mh(grp, lambda b: quint(b) * 100 + npq(b), ex)}")
        print(f"{'':32s} same connection:      {mh(grp, conn, ex)}")
        print(f"{'':32s} same conn. x length:  {mh(grp, lambda b: conn(b) * 10 + quint(b), ex)}")
    print(f"{'crossing with other pairs':32s} length strata:        {mh(lambda b: np.ones(len(b.y), bool), quint, xo)}")
    print(f"{'':32s} same connection:      {mh(lambda b: np.ones(len(b.y), bool), conn, xo)}")
    print(f"{'':32s} same conn. x length:  {mh(lambda b: np.ones(len(b.y), bool), lambda b: conn(b) * 10 + quint(b), xo)}")
    tot = sum(b.y.sum() for b in B)
    for n, ex in (("inverted", inv), ("drawn crossing within the pair", xp)):
        k = [(b.y & ~b.zone & ex(b)).sum() for b in B]
        q = [np.mean((ex(b) & grp(b))[~b.zone & ~b.y & grp(b)]) if (~b.zone & grp(b)).any() else np.nan for b in B]
        print(f"opens {n}: {sum(k)} of {tot} = {sum(k) / tot:.1%} (largest board {max(k)}); boards equal {np.nanmean([x / b.y.sum() if b.y.sum() else np.nan for x, b in zip(k, B)]):.1%}; closed links of pairs {n}: {np.nanmean(q):.1%}")


if __name__ == "__main__":
    main()
