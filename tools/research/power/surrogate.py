# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PST17 learned screen: a ranker of power-stage candidates trained on the judge log (judge_log.py), evaluated
leave-one-board-out against the raw cell quote. A screen only: it orders and filters what the full judge sees next and
never chooses the delivered stage.

    surrogate.py eval LOG_DIR [--targets cost_W,L_loop_nH,R_loop_mohm] [--json OUT]

Ranking is within a group (run|board|cell: one human reference, one evaluator), so models learn group-relative values:
features and log targets are centred per group before fitting (a candidate's offset from its group's mean), which is
all a ranker needs and lets boards of different size and current share one model. Models (numpy only; torch and
scikit-learn are absent on the host): ridge on standardised centred features, a small gradient-boosted tree ensemble
(depth 2), the quote's slope plus trees on its residual ("qres"), and a bootstrap ridge ensemble whose spread is the disagreement used to choose judge calls. A CNN on the
rasters waits for torch and for more rows (each group shares one frame, so rasters only compare within a group).

Interface:
    m = fit(rows, target, kind="ridge"|"gbm"|"bag"|"qres")  # rows: judge_log rows (judged candidates)
    m.predict(rows) -> np.ndarray                         # group-relative log target (lower = better)
    m.spread(rows) -> np.ndarray                          # "bag" only: ensemble std (disagreement)
    screen(m, rows, k) -> [key]                           # the k most promising rows of one group
    lobo(rows, target) -> dict                            # leave-one-board-out Spearman table
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge_log as JL  # noqa: E402

LOG_FEATURES = ("synth.region_mm2", "synth.area.", "ras.area.", "ras.vias.", "ras.gnd_under", "ras.parts_own")
QUOTE_COLS = {"cost_W": ("log_quote_R", "log_quote_L"), "L_loop_nH": ("log_quote_L",), "R_loop_mohm": ("log_quote_R",)}
QUOTE_FOR = {"cost_W": "log_quote_R", "L_loop_nH": "log_quote_L", "R_loop_mohm": "log_quote_R"}


def feature_names(rows):
    names = sorted({k for r in rows for k, v in r["x"].items() if not k.endswith(("_nH", "_mohm"))})
    return [n for n in names if any(r["x"].get(n) is not None for r in rows)]


def _matrix(rows, names):
    """Features, log1p on areas, missing -> group mean (0 after centring), centred per group."""
    X = np.full((len(rows), len(names)), np.nan)
    for i, r in enumerate(rows):
        for j, n in enumerate(names):
            v = r["x"].get(n)
            if v is not None:
                X[i, j] = math.log1p(max(v, 0.0)) if n.startswith(LOG_FEATURES) else float(v)
    return _centre(X, [r["group"] for r in rows])


def _centre(X, groups):
    X = np.array(X, float)
    out = np.zeros_like(X)
    groups = np.asarray(groups)
    for g in set(groups.tolist()):
        m = groups == g
        sub = X[m]
        mu = np.nanmean(np.where(np.isnan(sub), np.nan, sub), axis=0) if sub.size else 0
        mu = np.where(np.isnan(mu), 0.0, mu)
        sub = np.where(np.isnan(sub), mu, sub)
        out[m] = sub - mu
    return out


def _target(rows, target):
    y = np.array([math.log(r["y"][target]) if (r["y"].get(target) or 0) > 0 else np.nan for r in rows])
    return y


class Ridge:
    def __init__(self, alpha=3.0):
        self.alpha = alpha

    def fit(self, X, y):
        self.sd = X.std(0) + 1e-9
        Z = X / self.sd
        self.w = np.linalg.solve(Z.T @ Z + self.alpha * np.eye(Z.shape[1]), Z.T @ y)
        return self

    def predict(self, X):
        return (X / self.sd) @ self.w


class GBM:
    """Least-squares boosting of depth-2 regression trees on quantile split points."""

    def __init__(self, n=150, lr=0.05, depth=2, min_leaf=5, seed=0):
        self.n, self.lr, self.depth, self.min_leaf, self.seed = n, lr, depth, min_leaf, seed

    def _tree(self, X, r, idx, depth):
        if depth == 0 or len(idx) < 2 * self.min_leaf:
            return float(r[idx].mean())
        best = None
        for j in range(X.shape[1]):
            xs = X[idx, j]
            for t in np.unique(np.quantile(xs, np.linspace(0.1, 0.9, 9))):
                L = idx[xs <= t]
                R = idx[xs > t]
                if len(L) < self.min_leaf or len(R) < self.min_leaf:
                    continue
                sse = ((r[L] - r[L].mean()) ** 2).sum() + ((r[R] - r[R].mean()) ** 2).sum()
                if best is None or sse < best[0]:
                    best = (sse, j, t, L, R)
        if best is None:
            return float(r[idx].mean())
        _, j, t, L, R = best
        return (j, t, self._tree(X, r, L, depth - 1), self._tree(X, r, R, depth - 1))

    @staticmethod
    def _eval(node, x):
        while isinstance(node, tuple):
            j, t, a, b = node
            node = a if x[j] <= t else b
        return node

    def fit(self, X, y):
        rng = np.random.default_rng(self.seed)
        self.trees, f = [], np.zeros(len(y))
        for _ in range(self.n):
            idx = rng.choice(len(y), size=max(2, int(0.8 * len(y))), replace=False)
            t = self._tree(X, y - f, idx, self.depth)
            self.trees.append(t)
            f += self.lr * np.array([self._eval(t, x) for x in X])
        return self

    def predict(self, X):
        return np.array([sum(self.lr * self._eval(t, x) for t in self.trees) for x in X])


class Bag:
    """Bootstrap-by-group ridge ensemble: mean prediction and spread (disagreement)."""

    def __init__(self, n=20, alpha=3.0, seed=0):
        self.n, self.alpha, self.seed = n, alpha, seed

    def fit(self, X, y, groups):
        rng = np.random.default_rng(self.seed)
        gs = sorted(set(groups))
        groups = np.asarray(groups)
        self.models = []
        for _ in range(self.n):
            pick = rng.choice(len(gs), size=len(gs), replace=True)
            idx = np.concatenate([np.nonzero(groups == gs[p])[0] for p in pick])
            self.models.append(Ridge(self.alpha).fit(X[idx], y[idx]))
        return self

    def all(self, X):
        return np.array([m.predict(X) for m in self.models])

    def predict(self, X):
        return self.all(X).mean(0)


class QuoteResidual:
    """The quote's own slope (least squares on the centred log quote columns), then boosted trees on the residual:
    the quote stays the backbone and the trees learn where it is wrong."""

    def __init__(self, qcols, n=80):
        self.qcols, self.n = qcols, n

    def fit(self, X, y):
        Q = X[:, self.qcols]
        self.b = np.linalg.lstsq(Q, y, rcond=None)[0] if self.qcols else np.zeros(0)
        self.gbm = GBM(n=self.n).fit(X, y - Q @ self.b)
        return self

    def predict(self, X):
        return X[:, self.qcols] @ self.b + self.gbm.predict(X)


class Model:
    def __init__(self, names, est, target):
        self.names, self.est, self.target = names, est, target

    def predict(self, rows):
        return self.est.predict(_matrix(rows, self.names))

    def spread(self, rows):
        return self.est.all(_matrix(rows, self.names)).std(0)


def fit(rows, target, kind="ridge", names=None):
    rows = [r for r in rows if not r.get("human")]
    names = names or feature_names(rows)
    y = _target(rows, target)
    ok = ~np.isnan(y)
    rows = [r for r, k in zip(rows, ok) if k]
    X = _matrix(rows, names)
    yc = _centre(y[ok][:, None], [r["group"] for r in rows])[:, 0]
    if kind == "ridge":
        est = Ridge().fit(X, yc)
    elif kind == "gbm":
        est = GBM().fit(X, yc)
    elif kind == "qres":
        est = QuoteResidual([names.index(n) for n in QUOTE_COLS.get(target, ("log_quote_R",)) if n in names]).fit(X, yc)
    elif kind == "bag":
        est = Bag().fit(X, yc, [r["group"] for r in rows])
    else:
        raise ValueError(kind)
    return Model(names, est, target)


def screen(model, rows, k):
    """Keys of the k rows with the lowest predicted target (one group's unjudged candidates)."""
    p = model.predict(rows)
    return [rows[i]["key"] for i in np.argsort(p)[:k]]


def _rho(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    m = ~(np.isnan(a) | np.isnan(b))
    if m.sum() < 4 or np.ptp(a[m]) == 0 or np.ptp(b[m]) == 0:
        return None
    return float(spearmanr(a[m], b[m]).correlation)


def lobo(rows, target, kinds=("ridge", "gbm", "bag", "qres"), min_group=4):
    """Leave-one-board-out: per group of the held-out board, Spearman of each model's prediction and of the raw quote
    against the judged target. Returns {groups: [...], overall: {...}}; overall compares on the groups where the quote
    exists (a group without a quote is listed but left out of every model's summary)."""
    rows = [r for r in rows if not r.get("human") and (r["y"].get(target) or 0) > 0]
    boards = sorted({r["board"] for r in rows})
    names = feature_names(rows)
    qn = QUOTE_FOR.get(target, "log_quote_R")
    out = []
    pooled = {k: ([], []) for k in ("quote",) + tuple(kinds)}
    for b in boards:
        train = [r for r in rows if r["board"] != b]
        test = [r for r in rows if r["board"] == b]
        models = {k: fit(train, target, k, names) for k in kinds}
        for g in sorted({r["group"] for r in test}):
            gr = [r for r in test if r["group"] == g]
            if len(gr) < min_group:
                continue
            y = np.log([r["y"][target] for r in gr])
            q = np.array([r["x"].get(qn) if r["x"].get(qn) is not None else np.nan for r in gr])
            rec = dict(group=g, n=len(gr), quote=_rho(q, y))
            if rec["quote"] is None:
                for k, m in models.items():
                    rec[k] = _rho(m.predict(gr), y)
                out.append(rec)
                continue
            pooled["quote"][0].extend(q - np.nanmean(q))
            pooled["quote"][1].extend(y - y.mean())
            for k, m in models.items():
                p = m.predict(gr)
                rec[k] = _rho(p, y)
                pooled[k][0].extend(p - p.mean())
                pooled[k][1].extend(y - y.mean())
            out.append(rec)
    overall = {}
    for k in ("quote",) + tuple(kinds):
        vals = [(r[k], r["n"]) for r in out if r.get(k) is not None and r.get("quote") is not None]
        overall[k] = dict(mean=round(float(np.mean([v for v, _ in vals])), 3) if vals else None,
                          weighted=round(sum(v * n for v, n in vals) / sum(n for _, n in vals), 3) if vals else None,
                          pooled=_rho(*pooled[k]), groups=len(vals))
    return dict(target=target, groups=out, overall=overall)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("eval")
    e.add_argument("log")
    e.add_argument("--targets", default="cost_W,L_loop_nH,R_loop_mohm")
    e.add_argument("--json", default="")
    a = ap.parse_args(argv)
    rows = JL.load_rows(a.log, judged_only=True)
    res = {}
    for t in a.targets.split(","):
        r = res[t] = lobo(rows, t)
        print(f"\n== {t}: Spearman within group, leave-one-board-out ({len(rows)} candidates)")
        print(f"{'group':70s} {'n':>3s} {'quote':>6s} {'ridge':>6s} {'gbm':>6s} {'bag':>6s} {'qres':>6s}")
        f = lambda v: f"{v:6.2f}" if v is not None else "     -"  # noqa: E731
        for g in r["groups"]:
            print(f"{g['group'][:70]:70s} {g['n']:3d} {f(g['quote'])} {f(g['ridge'])} {f(g['gbm'])} {f(g['bag'])} {f(g['qres'])}")
        for k, v in r["overall"].items():
            print(f"  {k:6s} mean {v['mean']} n-weighted {v['weighted']} pooled-centred "
                  f"{round(v['pooled'], 3) if v['pooled'] is not None else None} groups {v['groups']}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
