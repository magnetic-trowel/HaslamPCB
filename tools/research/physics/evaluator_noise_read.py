# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the files evaluator_noise.py wrote: the noise per quantity, and what is left of it in a difference of two layouts.

    python evaluator_noise_read.py OUT.json [OUT.json ...] [--skip shift,mirror] [--json SUMMARY.json]

Single: spread of ln(value / value of the untouched layout) over boards and variants. Pair: the same for ln(second layout /
first layout), both under the same variant; "kept" is its rms over sqrt(2) x the single rms (1: independent errors,
0: the arms share the error, which cancels). Values that appear or vanish under a variant are counted, not averaged."""
import argparse
import json
import math
import re
from collections import defaultdict

from evaluator_noise import new_net, new_uuid

FLOOR = dict(rail=0.1, loss=0.01, harm=0.01, obs=0.0)     # mOhm, mW, u: smaller values are left out of the ratios


def relabelled(k):
    k = re.sub(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", lambda m: new_uuid(m.group(0)), k)
    return re.sub(r"Net-\([^)]*\)", lambda m: new_net(m.group(0)), k)


def flat(v):
    """{(quantity, key): value or None} of one variant's record."""
    o = {}
    f = v.get("fast") or {}
    if "modules" in f:
        o["physics sum", ""] = f["total"]
        o["worst rail mOhm", ""] = f["worst_rail"]
        for k, (kind, u, _) in f["modules"].items():
            o[f"u {kind}", k] = u
        for k, x in f["rails"].items():
            o["rail mOhm", k] = x
    q = v.get("quote") or {}
    for k, (st, L, R) in (q.get("cells") or {}).items():
        o["quote L", k], o["quote R", k] = L, R
    if "loss_mW" in (v.get("loss") or {}):
        o["rail loss mW", ""] = v["loss"]["loss_mW"]
        for k, x in (v["loss"].get("nets") or {}).items():
            o["rail loss mW, net", k] = x
    e = v.get("field") or {}
    for k, (st, L, R, os_, _) in (e.get("cells") or {}).items():
        o["cell L", k], o["cell R", k], o["cell overshoot", k] = L, R, os_
        w = (e.get("parts") or {}).get(k) or {}
        o["cell L, window only", k], o["cell L, board raster", k] = w.get("L_raw_nH"), (w.get("board") or {}).get("L_loop_nH")
    kinds = defaultdict(float)
    for k, (i, unit, typ, med) in (e.get("obs") or {}).items():
        if i.startswith("loss."):
            kinds[i] += med
        else:
            o[i, k] = med
    for i, x in kinds.items():
        o[i, ""] = x
    if kinds:
        o["layout loss", ""] = sum(x for i, x in kinds.items() if i != "loss.part")
    for k, (kind, u) in (e.get("harms") or {}).items():
        o[f"harm {kind}", k] = u
    return o


def table(boards):
    """{layout: {variant: flat record keyed as the untouched layout}}"""
    out = {}
    for n, r in boards.items():
        vs = {v: flat(x) for v, x in r["variants"].items()}
        same = vs.get("same") or {}
        if "relabel" in vs:
            m = {(q, relabelled(k)): (q, k) for q, k in same}
            vs["relabel"] = {m.get(k, k): x for k, x in vs["relabel"].items()}
        out[n] = vs
    return out


def ln(a, b, q):
    """ln(b / a), None when one is missing or below the quantity's floor."""
    if a is None or b is None or not a > 0 or not b > 0:
        return None
    lo = FLOOR["rail"] if "mOhm" in q or q in ("cell R", "quote R") else FLOOR["loss"] if q.startswith("rail loss mW") else 0
    lo = FLOOR["harm"] if q.startswith(("harm", "u ")) else lo
    return math.log(b / a) if max(a, b) >= lo else None


def rms(v):
    return math.sqrt(sum(x * x for x in v) / len(v)) if v else None


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else None


def collect(files, skip=()):
    single, pair, state, n = defaultdict(list), defaultdict(list), defaultdict(int), defaultdict(int)
    for f in files:
        t = table(json.load(open(f))["boards"])
        for name, vs in t.items():
            s = vs.get("same") or {}
            for v, x in vs.items():
                if v == "same" or v in skip or not x:
                    continue
                for (q, k), a in s.items():
                    b = x.get((q, k))
                    n[q, v] += 1
                    if (a is None) != (b is None):
                        state[q, v] += 1
                    z = ln(a, b, q)
                    if z is not None:
                        single[q, v].append((z, f, name, k))
        ls = list(t)
        if len(ls) == 2:
            A, B = t[ls[0]], t[ls[1]]
            for v in set(A) & set(B) - {"same"} - set(skip):
                for (q, k), a0 in (A.get("same") or {}).items():
                    d = [ln(T1, T2, q) for T1, T2 in ((a0, B["same"].get((q, k))), (A[v].get((q, k)), B[v].get((q, k))))]
                    if None not in d:
                        za, zb = ln(a0, A[v][q, k], q), ln(B["same"][q, k], B[v][q, k], q)
                        if za is not None and zb is not None:
                            pair[q, v].append((d[1] - d[0], d[0], za, zb, f, k))
    return single, pair, state, n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--skip", default="")
    ap.add_argument("--json")
    a = ap.parse_args()
    single, pair, state, n = collect(a.files, a.skip.split(","))
    qs = sorted({q for q, _ in n})
    vs = sorted({v for _, v in n})
    out = {}
    p = lambda x: "-" if x is None else f"{100 * x:.2g}"        # noqa: E731
    print("ln ratio x 100 (about per cent). single: values, median |.|, p90 |.|, rms, mean; state = values that appear or vanish")
    for q in qs:
        for v in vs + ["ALL"]:
            z = [x[0] for w in (vs if v == "ALL" else [v]) for x in single[q, w]]
            d = [x for w in (vs if v == "ALL" else [v]) for x in pair[q, w] if abs(x[1]) > 1e-9]
            if not z:
                continue
            m = [abs(x) for x in z]
            r = dict(n=len(z), med=pct(m, .5), p90=pct(m, .9), rms=rms(z), mean=sum(z) / len(z),
                     state=sum(state[q, w] for w in (vs if v == "ALL" else [v])), pairs=len(d))
            if d:
                e = rms([x[2] for x in d] + [x[3] for x in d])
                r.update(d_med=pct([abs(x[0]) for x in d], .5), d_p90=pct([abs(x[0]) for x in d], .9), d_rms=rms([x[0] for x in d]),
                         d_mean=sum(x[0] for x in d) / len(d), kept=rms([x[0] for x in d]) / (math.sqrt(2) * e) if e else None,
                         effect_med=pct([abs(x[1]) for x in d], .5))
            out[f"{q}/{v}"] = r
            print(f"{q:22s} {v:8s} n {r['n']:5d} med {p(r['med']):>7s} p90 {p(r['p90']):>7s} rms {p(r['rms']):>7s} mean {p(r['mean']):>7s} state {r['state']:3d}"
                  + (f" | pairs {len(d):4d} med {p(r['d_med']):>7s} p90 {p(r['d_p90']):>7s} rms {p(r['d_rms']):>7s} mean {p(r['d_mean']):>7s} "
                     f"kept {r['kept'] if r['kept'] is None else round(r['kept'], 2)} (typical gap {p(r['effect_med'])})" if d else ""))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
