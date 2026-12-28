# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired outcomes from independent, sealed, saved-layout evaluations.

Only reads an evaluator's collect9 output. No imports from the optimizer or
reviewer. Geometry keys are verified by the evaluator. A tie on the same
geometry is exact even when a different floating summation order differs.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import median


METHODS = ("terminal", "drill_wall", "triangle", "fv")
ARMS = ("ordinary", "retry", "r8", "r9")
POINT = "nondominated_medians"
RANGE = "not_strictly_dominated_over_observed_envelopes"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def eligible(r):
    return all(r[k] for k in ("admissible", "feasible_2d", "strict_native")) and not any(
        r[k] for k in ("opens", "errors", "excluded_errors", "submitted_opens", "submitted_errors", "issues"))


def geometry(r):
    return r["geometry_sha256"]


def interval(v):
    values = [v[k] for k in ("low", "median", "high")]
    if not all(math.isfinite(x) and x >= 0 for x in values) or sorted(values) != values:
        raise ValueError("invalid interval")
    return v


def loss(r, model="terminal"):
    return interval(r["nominal_layout_subtotal_W"][model])


def compare(a, b):
    """Cost of a compared to b, both minimizing. Same physical shape is handled separately."""
    x, y = interval(a), interval(b)
    if x["high"] < y["low"]:
        return "lower"
    if y["high"] < x["low"]:
        return "higher"
    if x["low"] == y["low"] == x["high"] == y["high"]:
        return "equal"
    return "overlap"


def pair(a, b):
    if not eligible(a) or not eligible(b):
        return dict(status="ineligible")
    if geometry(a) == geometry(b):
        return dict(status="same", delta_W=dict.fromkeys(METHODS, 0.0), terminal_saving_pct=0.0,
                    point=dict.fromkeys(METHODS, "equal"), envelope=dict.fromkeys(METHODS, "equal"))
    deltas, bounds, points = {}, {}, {}
    for model in METHODS:
        x, y = loss(a, model), loss(b, model)
        deltas[model] = d = x["median"] - y["median"]
        points[model] = "lower" if d < 0 else "higher" if d > 0 else "equal"
        bounds[model] = compare(x, y)
    signs = set(bounds.values())
    conclusion = (next(iter(signs)) if len(signs) == 1 else
                  "reversal" if {"lower", "higher"} <= signs else "overlap")
    denom = loss(b)["median"]
    return dict(status=conclusion, point=points, envelope=bounds, delta_W=deltas,
                terminal_saving_pct=-100*deltas["terminal"]/denom if denom else None)


def projections(suite, rows):
    """Refuse to treat absent exposures, multiple supports or a partial solve as a win."""
    codes = {r["code"] for r in rows if eligible(r)}
    fronts = {}
    for view, scopes in suite["nominal_views"].items():
        available = scopes["strict"]
        if not available:
            continue
        if len(available) != 1 or codes != set(available[0]["eligible"]):
            raise ValueError(f"incomplete or unmatched nominal support for {view}")
        fronts[view] = {field: set(available[0][field]) for field in (POINT, RANGE)}
    if codes and "layout" not in fronts:
        raise ValueError("missing independent loss frontier")
    return fronts


def values(r):
    item = dict(arm=r["arm"], id=r.get("id"), code=r["code"], board_sha256=r["pcb"],
                submitted_opens=r["submitted_opens"], opens=r["opens"], errors=r["errors"],
                strict_native=r["strict_native"], feasible_2d=r["feasible_2d"],
                eligible=eligible(r), issues=r["issues"])
    if eligible(r):
        node, = r["nominal"].values()
        pulse, = r["terminal_pulse_W"].values()
        current = {}
        for state, coupling in node.get("feedback", {}).items():
            current[state] = {name: interval(q["fixed_potential_peak_A"])
                              for name, q in coupling["victims"].items() if q}
        item.update(geometry=geometry(r), dc=interval(r["dc_W"]["terminal_W"]),
                    pulse=interval(pulse), charge=interval(node["hard_cycle_W"]),
                    loop=interval(node["L_nH"]), magnetic=node.get("declared_pickup_V"), electric=current,
                    loss={m: loss(r,m) for m in METHODS})
        for level in ("low", "median", "high"):
            total = math.fsum(item[k][level] for k in ("dc", "pulse", "charge"))
            if not math.isclose(total, loss(r)[level], rel_tol=1.e-12):
                raise ValueError("disjoint terminal terms do not add up")
    return item


def index(group, required):
    rows = {}
    for r in group:
        if r["chosen"]:
            arm = r["arm"]
            if arm in rows:
                raise ValueError("duplicate selection")
            rows[arm] = r
    if not set(required) <= rows.keys():
        raise ValueError("missing required selection")
    originals = [r for r in group if r["arm"].split("-")[0] == "ordinary" and r.get("id") == "input"]
    if len(originals) != 1:
        raise ValueError("missing or duplicate original")
    rows["input"] = originals[0]
    for arm in ("r8", "r9"):
        if arm in required:
            automatic, = [r for r in group if r["arm"].split("-")[0] == arm and r.get("automatic")]
            rows[arm+"-auto"] = automatic
    return rows


def score(group, suite, arms):
    rows = index(group, arms)
    fronts = projections(suite, group)
    options = {k: values(r) for k,r in rows.items()}
    for k,r in rows.items():
        options[k]["front"] = {view: {f: r["code"] in ids for f,ids in bands.items()}
                               for view,bands in fronts.items()}
    gaps = {}
    for arm in arms:
        own = [r for r in group if r["arm"].split("-")[0] == arm and eligible(r)]
        if not own or not eligible(rows[arm]):
            continue
        winner = min(own, key=lambda r: loss(r)["median"])
        gaps[arm] = dict(available=len({geometry(r) for r in own}), best_id=winner["id"],
                         actual_id=rows[arm]["id"], best_terminal_W=loss(winner)["median"],
                         compared_to_best=pair(rows[arm], winner))
    # Oracle is diagnostic only. Do not feed its labels back to either arm.
    best = [r for r in group if eligible(r) and r["arm"] != "human"]
    lowest = min(best, key=lambda r: loss(r)["median"]) if best else None
    check = {arm:{k: pair(rows[arm], other) for k,other in rows.items() if k != arm}
             for arm in rows if arm not in ("input", "human")}
    return dict(board=suite["board"], seed=suite["seed"], distinct=len({geometry(r) for r in best}),
                choices=options, hindsight=gaps, comparisons=check,
                oracle=values(lowest) if lowest else None)


def aggregate(rows, arm, base):
    by_board = defaultdict(list)
    matched = []
    for r in rows:
        data = r["comparisons"].get(arm, {}).get(base)
        if data is None:
            continue
        matched.append(data)
        v = data.get("terminal_saving_pct")
        if v is not None:
            by_board[r["board"]].append(v)
    board_savings = {k: median(vals) for k,vals in by_board.items()}
    return dict(starts=len(matched), paired=len([r for r in matched if "point" in r]),
                boards=len(by_board), sensitivity=dict(Counter(r["status"] for r in matched)),
                methods={m:{scope:dict(Counter(r[scope][m] for r in matched if scope in r))
                            for scope in ("point","envelope")} for m in METHODS},
                board_terminal_saving_pct=board_savings,
                median_board_terminal_saving_pct=median(board_savings.values()) if board_savings else None)


def scorecard(data, arms=ARMS):
    if data["schema"] != "haslam.review.verification/9" or data["unavailable"]:
        raise ValueError("expected a complete independent evaluation")
    groups = defaultdict(list)
    for r in data["candidates"]:
        groups[r["board"],r["seed"]].append(r)
    suites = {(r["board"],r["seed"]): r for r in data["frontiers"] if not r["selections_only"]}
    if not groups or groups.keys() != suites.keys():
        raise ValueError("start coverage differs")
    rows = [score(groups[key], suites[key], arms) for key in sorted(groups)]
    alternatives = sorted({k for row in rows for k in row["choices"]})
    pairs = {a:{b:aggregate(rows,a,b) for b in alternatives if b != a}
             for a in alternatives if a not in ("input","human")}
    counts = {}
    for a in alternatives:
        seen = [r["choices"][a] for r in rows if a in r["choices"]]
        totals = dict(starts=len(seen), strict=sum(r["eligible"] for r in seen),
                      unique_strict=len({r["geometry"] for r in seen if r["eligible"]}))
        for name in ("layout","layout_and_exposure"):
            ok = [r["front"][name] for r in seen if r["eligible"] and name in r["front"]]
            totals[name] = dict(covered=len(ok), point=sum(f[POINT] for f in ok), possible=sum(f[RANGE] for f in ok))
        counts[a] = totals
    return dict(schema="haslam.review.scorecard/1", pairs=pairs, counts=counts, starts=rows)


def csv_rows(card):
    for row in card["starts"]:
        for arm,v in row["choices"].items():
            out = dict(board=row["board"], seed=row["seed"], arm=arm, option=v["id"],
                       pcb_sha256=v["board_sha256"], submitted_opens=v["submitted_opens"], opens=v["opens"],
                       strict_drc=v["strict_native"], clear_2d=v["feasible_2d"], eligible=v["eligible"])
            for k in ("dc","pulse","charge"):
                out["terminal_"+k+"_mW"] = v[k]["median"]*1.e3 if v["eligible"] else None
            for k in METHODS:
                for l in ("median","low","high"):
                    out[k+"_"+l+"_mW"] = v["loss"][k][l]*1.e3 if v["eligible"] else None
            out["loop_nH"] = v["loop"]["median"] if v["eligible"] else None
            out["pickup_mV"] = v["magnetic"]["median"]*1.e3 if v.get("magnetic") else None
            for state in ("fixed","tracking"):
                current = v.get("electric", {}).get(state, {})
                out["worst_"+state+"_uA"] = max(x["median"] for x in current.values())*1.e6 if current else None
            for name in ("layout","layout_and_exposure"):
                for field in (POINT,RANGE):
                    out[name+"_"+field] = v["front"].get(name, {}).get(field) if v["eligible"] else None
            yield out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("evaluation",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--arms",nargs="+",default=ARMS)
    options = cli.parse_args()
    card = scorecard(read(options.evaluation), options.arms)
    options.output.mkdir(parents=True, exist_ok=True)
    (options.output/"scorecard.json").write_text(json.dumps(card, indent=1, allow_nan=False)+"\n", encoding="utf-8")
    items = list(csv_rows(card))
    with (options.output/"choices.csv").open("w", newline="",encoding="utf-8") as f:
        writer = csv.DictWriter(f,fieldnames=list(items[0]))
        writer.writeheader()
        writer.writerows(items)
    print(json.dumps(card["counts"],indent=1))
