# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.ref_planes.ROOM_SIGMA re-estimated from stored runs.

  room_sigma.py --on METHOD --off METHOD [--plane METHOD ...] [--on ... --off ... per recipe] --boards FILE

One sample per board, seed and recipe: z = (actual - estimated difference in open connections) / sqrt(sum of the two
estimates), difference = best plane configuration minus no inner plane. Estimates and the best plane configuration are
those the `on` run logged (whole connections). The actual count of the plane side is the `on` run's when it took that
configuration, else that of a `--plane` run (ref_planes.inner = adjacent or gnd-pwr) that did; without one the sample is
counted as unobserved: leaving out boards the choice kept free of planes would bias z. Samples with both estimates 0
have no scale and are counted apart. sigma = median |z| / 0.6745, as the constant was fitted; the interval
resamples boards. The last line shows what the constant decides: the samples whose estimates favour no plane, by the
largest ROOM_SIGMA that still takes none. On plane-choice30-e1a2 (30 boards) this prints the constant's own 79 samples
and 2.568. --on and --off pair up in the order given (route, then joint-fixed).
"""
import argparse
import ast
import gzip
import json
import math
import os
import random
import re
import statistics
from pathlib import Path

LINE = re.compile(r"\[ref-planes\] (?:no inner planes: (\{.*?\})|planes before routing: .*?; ([^ ]+): (\{.*?\}))")


def choice_of(run):
    """(configuration taken, {candidate: (opens, exceeded, spent)}) of a run's first plane choice, else None."""
    with gzip.open(run / "adapter.log.gz", "rt", errors="replace") as f:
        for line in f:
            m = LINE.search(line)
            if m:
                score = ast.literal_eval((m[1] or m[3]).replace("inf", "1e999"))
                return m[2] or "none", score
    return None


def opens(run, evaluator=None):
    """Unconnected items of a run by its newest DRC evaluation (or `evaluator`), else None."""
    got = []
    for p in (run / "evals").glob("*.json"):
        if p.name.endswith(".drc.json") or (evaluator and p.stem != evaluator):
            continue
        d = json.loads(p.read_text())
        if (d.get("score") or {}).get("unconnected") is not None:
            got.append((d.get("at") or "", d["score"]["unconnected"]))
    return max(got)[1] if got else None


def runs(root, board, method):
    return {p.name.rsplit(".a", 1)[1]: p for p in (root / board / "runs").glob(f"*.{method[:8]}.a*")}


def samples(root, boards, pairs, planes, evaluator=None):
    out, lost = [], dict(no_run=0, no_choice=0, both_zero=0, unobserved=0)
    for recipe, (on, off) in enumerate(pairs):
        for b in boards:
            a, z = runs(root, b, on), runs(root, b, off)
            forced = [runs(root, b, m) for m in planes]
            for seed in sorted(set(a) | set(z)):
                if seed not in a or seed not in z or opens(z[seed], evaluator) is None:
                    lost["no_run"] += 1
                    continue
                got = choice_of(a[seed])
                if not got or "none" not in got[1] or len(got[1]) < 2:
                    lost["no_choice"] += 1
                    continue
                name, score = got
                best = min((k for k in score if k != "none"), key=lambda k: (tuple(score[k]), k != "gnd"))
                e0, e1 = score["none"][0], score[best][0]
                if e0 + e1 <= 0:
                    lost["both_zero"] += 1
                    continue
                side = [a[seed]] if name == best else []
                for f in forced:
                    r = f.get(seed)
                    c = r and _forced(r)
                    if c == best:
                        side.append(r)
                y = next((v for v in (opens(r, evaluator) for r in side) if v is not None), None)
                if y is None:
                    lost["unobserved"] += 1
                    continue
                d = y - opens(z[seed], evaluator)
                out.append(dict(board=b, seed=seed, recipe=recipe, choice=name, best=best, none=e0, plane=e1, actual=d,
                                z=(d - (e1 - e0)) / math.sqrt(e0 + e1)))
    return out, lost


def _forced(run):
    c = choice_of(run)
    if c:
        return c[0]
    with gzip.open(run / "adapter.log.gz", "rt", errors="replace") as f:       # "adjacent" logs no scores
        return "gnd" if any("[ref-planes] planes before routing" in l for l in f) else None


def sigma(zs):
    return statistics.median(abs(z) for z in zs) / .6745


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--on", action="append", required=True)
    ap.add_argument("--off", action="append", required=True)
    ap.add_argument("--plane", action="append", default=[])
    ap.add_argument("--boards", required=True)
    ap.add_argument("--evaluator")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    root = Path(os.environ.get("HASLAM_RESULTS") or Path.home() / "haslam-baselines") / "boards"
    boards = [l.split()[0] for l in Path(a.boards).read_text().splitlines() if l.strip() and l[0] != "#"]
    got, lost = samples(root, boards, list(zip(a.on, a.off)), a.plane, a.evaluator)
    print(f"{len(got)} samples on {len({s['board'] for s in got})} boards; left out: {lost}")
    if a.json:
        Path(a.json).write_text(json.dumps(got, indent=1))
    sel = dict(fit=got, both=[s for s in got if s["none"] > 0 and s["plane"] > 0])
    for name, ss in sel.items():
        if not ss:
            continue
        by = {}
        for s in ss:
            by.setdefault(s["board"], []).append(s["z"])
        rng, keys = random.Random(0), sorted(by)
        bs = sorted(sigma([z for k in rng.choices(keys, k=len(keys)) for z in by[k]]) for _ in range(4000))
        zs = [s["z"] for s in ss]
        print(f"{'either estimate > 0 (as fitted)' if name == 'fit' else 'both estimates > 0'}: n {len(zs)} on {len(by)} boards, "
              f"sigma {sigma(zs):.3f} [{bs[100]:.2f}, {bs[3899]:.2f}], median z {statistics.median(zs):+.2f}")
    lead = sorted(((s["plane"] - s["none"]) / math.sqrt(s["none"] + s["plane"]), s["board"], s["choice"], s["actual"])
                  for s in got if s["plane"] > s["none"])
    print(f"estimates favour no plane in {len(lead)}: " + "; ".join(f"{t:.2f} {b}: {c}, actual {d:+d}" for t, b, c, d in lead))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
