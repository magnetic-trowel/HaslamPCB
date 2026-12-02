# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PST17 space mapping: choose which power-stage candidates the full evaluator (fine model) judges next, from the cell
quote and closed forms (coarse model), with a per-term affine output correction refit after every fine call
(aggressive space mapping) inside a trust region in candidate-parameter space.

    space_mapping.py simulate LOG_DIR [--target cost_W] [--json OUT]

Model, per term t (in log units): fine_t(x) ~ a_t + b_t . c_t(x), c_t the coarse inputs of x (cost_W: log quote R and
log quote L; L_loop: log quote L; R_loop: log quote R). b_t is ridge-pulled toward its prior b0_t (loss ~ R: slope 1 on
log R; L_loop ~ quote L: slope 1), a_t is free, so one fine call already gives the output-space shift and later calls
fit the slopes. The trust region is a ball (normalised parameters, each dimension scaled to [0, 1] over the candidate
set) around the incumbent (best judged); its radius grows when a step's actual improvement is >= 0.75 of the
predicted one, shrinks when < 0.25 (TuRBO-style; empty region -> the radius doubles). A candidate is worth judging when
its corrected prediction minus kappa x residual sd beats the incumbent; none left = stop.

Interface:
    sm = SpaceMap(coarse, params, prior=(1.0, 0.0), kappa=1.0)   # coarse [n, m] (log), params [n, d]
    sm.tell(i, fine)                                              # a fine result (log target) of candidate i
    sm.ask(k=1) -> [i]                                            # next candidates to judge ([] = stop)
    next_candidates(coarse, params, judged={i: fine}, k=1, ...) -> [i]   # stateless form (re-fits from `judged`)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge_log as JL  # noqa: E402

COARSE_FOR = {"cost_W": (("log_quote_R", "log_quote_L"), (1.0, 0.0)),
              "L_loop_nH": (("log_quote_L",), (1.0,)),
              "R_loop_mohm": (("log_quote_R",), (1.0,))}


class SpaceMap:
    def __init__(self, coarse, params, prior=None, lam=1.0, kappa=1.0, radius=0.3, r_min=0.05, r_max=2.0):
        self.C = np.atleast_2d(np.asarray(coarse, float))
        if self.C.shape[0] == 1 and np.asarray(coarse).ndim == 1:
            self.C = self.C.T
        P = np.asarray(params, float).reshape(len(self.C), -1)
        span = np.ptp(P, axis=0)
        self.P = (P - P.min(0)) / np.where(span > 0, span, 1.0)
        self.b0 = np.asarray(prior if prior is not None else [1.0] + [0.0] * (self.C.shape[1] - 1), float)
        self.lam, self.kappa = lam, kappa
        self.radius, self.r_min, self.r_max = radius, r_min, r_max
        self.judged = {}
        self.last = None                # (incumbent value before the step, predicted value of the step)
        self.fit()

    # correction: min ||y - a - C b||^2 + lam ||b - b0||^2, a free
    def fit(self):
        idx = list(self.judged)
        self.sigma = 0.0
        if not idx:
            self.a, self.b = 0.0, self.b0.copy()
            return
        C = self.C[idx]
        y = np.array([self.judged[i] for i in idx])
        Cm, ym = C.mean(0), y.mean()
        Cc, yc = C - Cm, y - ym
        self.b = np.linalg.solve(Cc.T @ Cc + self.lam * np.eye(C.shape[1]), Cc.T @ yc + self.lam * self.b0)
        self.a = ym - Cm @ self.b
        if len(idx) >= 3:
            res = y - (self.a + C @ self.b)
            self.sigma = float(np.sqrt((res ** 2).sum() / max(1, len(idx) - 1)))
        else:
            self.sigma = 0.1            # prior residual (log units, ~10 %) until three fine calls exist

    def predict(self):
        return self.a + self.C @ self.b

    def incumbent(self):
        return min(self.judged, key=self.judged.get) if self.judged else None

    def tell(self, i, fine):
        inc = self.incumbent()
        if self.last is not None and inc is not None:
            f_inc, f_pred = self.last
            pred_gain, gain = f_inc - f_pred, f_inc - fine
            rho = gain / pred_gain if pred_gain > 1e-12 else (1.0 if gain > 0 else 0.0)
            if rho >= 0.75:
                self.radius = min(self.r_max, self.radius * 2)
            elif rho < 0.25:
                self.radius = max(self.r_min, self.radius / 2)
        self.judged[i] = float(fine)
        self.fit()

    def ask(self, k=1):
        free = [i for i in range(len(self.C)) if i not in self.judged]
        if not free:
            return []
        pred = self.predict()
        inc = self.incumbent()
        if inc is None:                 # nothing judged: the coarse optimum
            out = sorted(free, key=lambda i: pred[i])[:k]
            self.last = None
            return out
        f_inc = self.judged[inc]
        worth = [i for i in free if pred[i] - self.kappa * self.sigma < f_inc]
        if not worth:
            return []
        r = self.radius
        while True:
            d = np.linalg.norm(self.P[worth] - self.P[inc], axis=1)
            inside = [i for i, di in zip(worth, d) if di <= r]
            if inside or r >= self.r_max * 4:
                break
            r *= 2
        self.radius = max(self.radius, r) if not inside else self.radius
        pool = inside or worth
        out = sorted(pool, key=lambda i: pred[i])[:k]
        self.last = (f_inc, float(pred[out[0]]))
        return out


def next_candidates(coarse, params, judged, k=1, **kw):
    """Stateless: the next k candidate indices to judge given {index: fine (log)} results so far ([] = stop)."""
    sm = SpaceMap(coarse, params, **kw)
    for i, v in judged.items():
        sm.judged[i] = float(v)
    sm.fit()
    return sm.ask(k)


# ----------------------------------------------------------------------------- simulation on the judge log
def params_of(rows):
    """[n, d]: copper parameters and each moved part's displacement (refs united over the group)."""
    refs = sorted({ref for r in rows for ref in (r.get("moved") or {})})
    P = []
    for r in rows:
        cp = r.get("copper") or {}
        mv = r.get("moved") or {}
        P.append([cp.get(k) or 0.0 for k in JL.COPPER_KEYS] + [mv.get(ref, 0.0) for ref in refs])
    return np.array(P, float)


def simulate_group(rows, target="cost_W", kappa=1.0, budget=None):
    names, prior = COARSE_FOR[target]
    rows = [r for r in rows if all(r["x"].get(n) is not None for n in names) and (r["y"].get(target) or 0) > 0]
    n = len(rows)
    if n < 4:
        return None
    C = np.array([[r["x"][nm] * math.log(10) for nm in names] for r in rows])   # log10 -> ln, as the fine target
    y = np.log([r["y"][target] for r in rows])
    best = int(np.argmin(y))
    sm = SpaceMap(C, params_of(rows), prior=prior, kappa=kappa)
    calls, found_at = 0, None
    while calls < (budget or n):
        nxt = sm.ask(1)
        if not nxt:
            break
        i = nxt[0]
        sm.tell(i, y[i])
        calls += 1
        if i == best and found_at is None:
            found_at = calls
    stop_best = min(sm.judged.values())
    q_order = np.argsort(C[:, 0])
    return dict(n=n, calls_at_stop=calls, found_at=found_at, regret_at_stop=float(math.exp(stop_best - y[best]) - 1),
                quote_order_found_at=int(np.nonzero(q_order == best)[0][0]) + 1, random_expected=(n + 1) / 2)


def simulate(rows, target="cost_W", kappa=1.0):
    rows = [r for r in rows if not r.get("human")]
    out = {}
    for g in sorted({r["group"] for r in rows}):
        res = simulate_group([r for r in rows if r["group"] == g], target, kappa)
        if res:
            out[g] = res
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("simulate")
    s.add_argument("log")
    s.add_argument("--target", default="cost_W")
    s.add_argument("--kappa", type=float, default=1.0)
    s.add_argument("--json", default="")
    a = ap.parse_args(argv)
    rows = JL.load_rows(a.log, judged_only=True)
    res = simulate(rows, a.target, a.kappa)
    print(f"{'group':70s} {'n':>3s} {'stop':>4s} {'found':>5s} {'regret':>7s} {'q-order':>7s} {'random':>6s}")
    for g, r in res.items():
        print(f"{g[:70]:70s} {r['n']:3d} {r['calls_at_stop']:4d} {str(r['found_at']):>5s} "
              f"{100 * r['regret_at_stop']:6.1f}% {r['quote_order_found_at']:7d} {r['random_expected']:6.1f}")
    N = sum(r["n"] for r in res.values())
    print(f"total: exhaustive {N}, space mapping stops after {sum(r['calls_at_stop'] for r in res.values())} calls "
          f"(best found before stop in {sum(r['found_at'] is not None for r in res.values())}/{len(res)} groups, "
          f"median regret {100 * float(np.median([r['regret_at_stop'] for r in res.values()])):.1f} %), quote order "
          f"needs {sum(r['quote_order_found_at'] for r in res.values())} to reach every best")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
