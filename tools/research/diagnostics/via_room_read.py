#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-out of via_room.py. usage: via_room_read.py OUTDIR..."""
import collections
import glob
import json
import sys

import numpy as np

for d in sys.argv[1:]:
    B = [json.load(open(p)) for p in sorted(glob.glob(d + "/*.json"))]
    print(f"\n=== {d}: {len(B)} boards")
    row, why, left, op, used = [], collections.Counter(), collections.Counter(), collections.Counter(), []
    for b in B:
        S = [s for s in b["starts"] if "low" in s]
        for s in b["starts"]:
            if "low" not in s:
                print("  not judged:", b["board"], s["start"], s.get("skipped") or s.get("error"))
        L = [x for s in S for x in s["low"]]
        used += S
        if not L:
            continue
        g = [x["fail"] is None and x["v1"] >= x["v0"] + 4 for x in L]
        row.append((b["board"], len(L), sum(g), sum(x["band"] for x, y in zip(L, g) if y)))
        for x, y in zip(L, g):
            why["gained" if y else x["fail"] or "gained, then lost to a later move"] += 1
            op["gained" if y else "not", bool(x["open"])] += 1
            if not y:
                left["the part's own pads" if x["own"] < x["v0"] + 4 else "with parts that stay" if x["own_fixed"] < x["v0"] + 4 else "movable neighbours"] += 1
    n, g, bd = (sum(r[i] for r in row) for i in (1, 2, 3))
    big = [r for r in row if r[1] >= 3]
    ok = [r for r in big if r[2] >= r[1] / 3]
    print(f"placements {len(used)}, connections {sum(s['links'] for s in used)}, spot count differs from the stored one on {sum(s['differ'] for s in used)}, not found {sum(s['lost'] for s in used)}")
    print(f"low connections {n} on {len(row)} boards; gained {g} ({100 * g / max(n, 1):.0f} %); of the gained on escape-band packages {bd} ({100 * bd / max(g, 1):.0f} %)")
    print(f"R1: boards with >= 3 low {len(big)}; at least a third of them gained on {len(ok)} ({100 * len(ok) / max(len(big), 1):.0f} %)")
    print("mean share gained, boards equal:", round(float(np.mean([r[2] / r[1] for r in big])), 3) if big else None)
    print("outcome:", dict(why.most_common()))
    print("no gain, limited by:", dict(left))
    print("open in the stored run:", {f"{a}, {'open' if o else 'closed'}": c for (a, o), c in sorted(op.items())})
    mv = [s for s in used if s["moves"]]
    if mv:
        h = [100 * (s["hpwl"][1] / s["hpwl"][0] - 1) for s in mv]
        sh = [x for s in mv for x in s["shift_mm"] if x]
        print(f"cost on {len(mv)} changed placements: moves {sum(s['moves'] for s in mv)}, parts {sum(s['moved'] for s in mv)}, turned {sum(s['turned'] for s in mv)}, shift median {np.median(sh or [0]):.2f} max {max(sh or [0]):.2f} mm; "
              f"length % median {np.median(h):+.3f} p90 {np.percentile(h, 90):+.3f} max {max(h):+.3f}; crossings {sum(s['crossings'][0] for s in mv)} -> {sum(s['crossings'][1] for s in mv)}")
        print(f"exact findings {sum(s['exact'] for s in used)}, terms worse {sum(len(s['worse']) for s in used)}, ends pushed below 4 {sum(s['below'] for s in used)}; "
              f"terms total % median {np.median([100 * (s['terms_total'][1] / s['terms_total'][0] - 1) for s in mv if s['terms_total'][0]]):+.3f}; term changes {sum(len(s['changed']) for s in mv)}, up {sum(v > 0 for s in mv for _, v in s['changed'])}")
    print("levels:", dict(collections.Counter(s["severity"] for s in used)), "CPU h", round(sum(s.get("cpu", 0) for b in B for s in b["starts"]) / 3600, 2))
    print("boards:", "; ".join(f"{r[0][:28]} {r[2]}/{r[1]}" for r in sorted(row, key=lambda r: -r[1])))
