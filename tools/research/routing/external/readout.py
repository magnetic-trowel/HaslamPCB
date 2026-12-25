# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read out the router trial: does a rival first router add to the fork what one more fork seed does not?

    python3 readout.py RUNS_DIR [--json OUT]

Pairs are (fork seed 0 + rival) against (fork seed 0 + the null). The null is fork seed 1, and then seeds 2, 3.. as
long as its CPU is below the rival's on that row; a row whose null still used less CPU is counted in `null short`.
Of a pair the better board counts: clean first, then fewest opens, then fewest errors. Only the standard library."""
import argparse
import json
import math
import random
from pathlib import Path

BAD = (False, -(10**6), -(10**6))


def key(r):
    """Better boards compare greater. A run that wrote no board is the worst result, not a missing one."""
    return BAD if r.get("opens") is None else (r["clean"], -r["opens"], -r["errors"])


def mcnemar(wins, losses):
    """Two-sided exact sign test on the discordant rows."""
    n = wins + losses
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n) if n else 1.0


def interval(diffs, reps=10000):
    """95 % bootstrap interval of the mean difference over rows (one placement a board)."""
    rng, n = random.Random(0), len(diffs)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def load(runs):
    out = {}
    for f in sorted(Path(runs).glob("*/*/result.json")):
        r = json.loads(f.read_text())
        p = f.with_name("physics.json")
        if p.exists():
            r["modules"] = {k: m for k, m in json.loads(p.read_text())["boards"].get("out", {}).get("modules", {}).items()}
        out.setdefault(r["row"], {})[r["arm"], r["seed"]] = r
    return out


def physics(a, b):
    """(modules closed in both, sum of min(u, 5) of a, of b); modules open in either are left out."""
    ma, mb = a.get("modules") or {}, b.get("modules") or {}
    both = [k for k in ma if k in mb and not ma[k]["open_hops"] and not mb[k]["open_hops"]
            and ma[k]["u"] is not None and mb[k]["u"] is not None]
    return len(both), sum(min(ma[k]["u"], 5) for k in both), sum(min(mb[k]["u"], 5) for k in both)


def compare(data, arm):
    rows = []
    for row, d in data.items():
        a, x = d.get(("fork", 0)), d.get((arm, 0))
        null, cpu = [], 0.0
        for s in range(1, 100):
            if ("fork", s) not in d or (null and x and cpu >= x["cpu_s"]):
                break
            null.append(d["fork", s])
            cpu += d["fork", s]["cpu_s"]
        if a and x and null:
            rows.append((row, a, x, max(null, key=key), cpu))
    if not rows:
        return None
    won = lost = closed_won = closed_lost = 0
    diffs, alone, table = [], [], []
    for row, a, x, b, cpu in rows:
        px, pb = max(a, x, key=key), max(a, b, key=key)
        # a win needs fewer opens (or a closed board) with no more errors, not just another order
        better = key(px) > key(pb) and (px["clean"] or px["errors"] <= pb["errors"])
        worse = key(pb) > key(px) and (pb["clean"] or pb["errors"] <= px["errors"])
        won, lost = won + better, lost + worse
        closed_won += bool(px.get("clean")) and not pb.get("clean")
        closed_lost += bool(pb.get("clean")) and not px.get("clean")
        if px["opens"] is not None and pb["opens"] is not None:
            diffs.append(px["opens"] - pb["opens"])
        if x["opens"] is not None and a["opens"] is not None:
            alone.append(x["opens"] - a["opens"])
        table.append(dict(row=row, A=key(a), rival=key(x), null=key(b), rival_cpu=x["cpu_s"], null_cpu=round(cpu, 1),
                          physics_vs_A=physics(x, a)))
    return dict(arm=arm, rows=len(rows), pair_wins=won, pair_losses=lost, sign_p=round(mcnemar(won, lost), 4),
                closed_only_with_rival=closed_won, closed_only_with_null=closed_lost,
                mcnemar_p=round(mcnemar(closed_won, closed_lost), 4),
                pair_opens_diff=(sum(diffs) / len(diffs), interval(diffs)) if diffs else None,
                alone_opens_diff=(sum(alone) / len(alone), interval(alone)) if alone else None,
                closed_alone=sum(bool(x.get("clean")) for _, _, x, _, _ in rows),
                closed_A=sum(bool(a.get("clean")) for _, a, _, _, _ in rows),
                no_board=sum(x["opens"] is None for _, _, x, _, _ in rows),
                cpu_rival=round(sum(x["cpu_s"] for _, _, x, _, _ in rows)), cpu_A=round(sum(a["cpu_s"] for _, a, _, _, _ in rows)),
                cpu_null=round(sum(c for *_, c in rows)), null_short=sum(c < x["cpu_s"] for _, _, x, _, c in rows),
                physics=[sum(t["physics_vs_A"][i] for t in table) for i in range(3)], table=table)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs"), ap.add_argument("--json")
    a = ap.parse_args()
    data = load(a.runs)
    arms = sorted({k for d in data.values() for k in d}, key=lambda k: (k[0] != "fork", k))
    print("row | " + " | ".join(f"{n}.s{s}" for n, s in arms) + "   (opens/errors, * clean, CPU s; - no run, x no board)")
    for row, d in data.items():
        cells = []
        for k in arms:
            r = d.get(k)
            cells.append("-" if r is None else f"x {r['cpu_s']:.0f}" if r["opens"] is None
                         else f"{r['opens']}/{r['errors']}{'*' if r['clean'] else ''} {r['cpu_s']:.0f}")
        print(f"{row} | " + " | ".join(cells))
    res = [c for n in sorted({n for n, _ in arms if n != "fork"}) if (c := compare(data, n))]
    for c in res:
        print(json.dumps({k: v for k, v in c.items() if k != "table"}))
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
