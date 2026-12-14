# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent signed path screens for a matched refilled host."""

from math import isfinite
from .host_menu import export_path, inspect
from . import assembly
from haslam.route.critical_physics import via_current


def drill_offer(amps, available, *, max_util=1.0):
    """First allowed single-transition size. Do not divide by via count."""
    if not isfinite(amps) or amps <= 0 or not 0 < max_util <= 1:
        raise ValueError("invalid barrel demand")
    for d in sorted(available):
        if not isfinite(d) or d <= 0:
            raise ValueError("invalid drill")
        if via_current(d) * max_util >= amps:
            return d
    return None


def rail(board, fills, load, pitch):
    result = export_path(
        board,
        fills,
        load["net"],
        load["contacts"],
        load["amps"],
        pitch=pitch,
        detail_barrels=True,
    )
    path = result["path"]
    barrels = path.get("barrels")
    ok = barrels is not None and all(
        isfinite(b["utilization"]) and 0 <= b["utilization"] <= 1 for b in barrels
    )
    result["within_limit"] = result["within_limit"] and ok
    return result


def audit(report, module, board, policy, fills, loads, *, pitch=0.125):
    """Require both paths on one board. Never combine heat from independent drives."""
    if not {"feed", "output"} <= loads.keys() or len(
        {l["net"] for l in loads.values()}
    ) != len(loads):
        raise ValueError("supply distinct feed and output paths")
    result = inspect(report, module)
    result.update(assembly=assembly.check_board(board, policy), paths={}, paired=False)
    if not result["connected"] or result["assembly"]:
        return result
    for name, load in loads.items():
        result["paths"][name] = [
            rail(board, fills, load, p) for p in (pitch, pitch / 2)
        ]
    result["paired"] = all(
        r["within_limit"] for rows in result["paths"].values() for r in rows
    )
    return result


def propose(row, drills=(), *, max_util=1.0):
    """Identify repair targets, leaving each actual edit to the host router."""
    if not row["connected"] or row["assembly"]:
        return {"host": "repair host first"}
    targets = {}
    for name, runs in row["paths"].items():
        if all(r["within_limit"] for r in runs):
            continue
        paths = [r["path"] for r in runs]
        if any(p["state"] != "nominal" or "barrels" not in p for p in paths):
            targets[name] = {"action": "resolve path"}
            continue
        peak = max((b["utilization"] for p in paths for b in p["barrels"]), default=0.0)
        if peak > 1:
            # Size for a single transition carrying the declared load even
            # when the previous geometry happened to split it across vias.
            drill = drill_offer(runs[0]["load_A"], drills, max_util=max_util)
            targets[name] = dict(
                action="resize transition" if drill else "avoid transition",
                drill_mm=drill,
                peak_util=peak,
            )
        else:
            targets[name] = {"action": "rebuild copper"}
    return targets


def finalists(arms):
    """Keep nondominated paired paths for return and coupled thermal checks."""
    if "release" not in arms:
        raise ValueError("missing release control")
    profiles = {}
    scenario = None
    for key, row in arms.items():
        if not row.get("paired"):
            continue
        signature = []
        metrics = []
        for name, runs in sorted(row["paths"].items()):
            for r in runs:
                p = r["path"]
                signature.append((name, p["net"], r["load_A"], r["contacts"]))
            metrics.extend(
                [
                    max(r["path"]["drop_mV"] for r in runs),
                    max(r["path"]["rise_K"] + r["path"]["rise_delta_K"] for r in runs),
                    max(r["path"].get("max_via_util", 0.0) for r in runs),
                ]
            )
        if scenario is not None and scenario != signature:
            raise ValueError("different load scenarios")
        scenario = signature
        profiles[key] = metrics
    return sorted(
        k
        for k, m in profiles.items()
        if not any(
            other != m and all(x <= y for x, y in zip(other, m))
            for other in profiles.values()
        )
    )


def refine_fill(parent, evaluate, scales):
    """Probe an ordered scale menu for a planar output repair.

    evaluate(scale) must rebuild from the original, refill, run DRC, and
    return audit() with the same load basis. A failure skips only that
    scale. No monotonicity assumed. Return a diagnostic, never promote.
    """
    if propose(parent) != {"output": {"action": "rebuild copper"}}:
        return None, []

    def basis(row):
        return {
            k: [(r["path"]["net"], r["contacts"], r["load_A"]) for r in runs]
            for k, runs in row["paths"].items()
        }

    history = []
    for scale in sorted(set(scales)):
        if not isfinite(scale) or scale < 1:
            raise ValueError("invalid fill scale")
        try:
            trial = evaluate(scale)
        except (ValueError, ArithmeticError, OSError, RuntimeError) as exc:
            history.append((scale, type(exc).__name__))
            continue
        if not trial["connected"] or trial["assembly"]:
            history.append((scale, "host veto"))
            continue
        if basis(parent) != basis(trial):
            raise ValueError("different load scenarios")
        if trial["paired"]:
            history.append((scale, "requires coupled checks"))
            return trial, history
        history.append((scale, "path veto"))
    return None, history
