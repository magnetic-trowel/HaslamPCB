# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare a moved stage with its stationary rebuild under explicit neighboring drives."""

from collections import Counter
from math import fsum, isfinite, isclose

from . import dc_screen, thermal
from .paired_pose import return_delta


def _identity(board):
    return Counter((f.uuid, f.ref, p.uuid, p.number, p.net) for f in board.footprints for p in f.pads)


def _rails(board, flow):
    pins = {}
    for f in board.footprints:
        for p in f.pads:
            pins.setdefault(f"{f.ref}.{p.number}", []).append(p)
    rails = {}
    for key, amps in flow.items():
        if len(pins.get(key, ())) != 1 or not isfinite(amps):
            raise ValueError("need unique physical contacts and finite drives")
        pad = pins[key][0]
        if not pad.net or not pad.uuid:
            raise ValueError("unidentified contact")
        rails.setdefault(pad.net, []).append(amps)
    if len(rails) != 2 or any(abs(fsum(v)) > 1e-9 or max(v) <= 0 for v in rails.values()):
        raise ValueError("expected two balanced driven rails")
    if not isclose(*(fsum(x for x in v if x > 0) for v in rails.values()), rel_tol=1e-9):
        raise ValueError("unequal supply and return")
    return sorted(rails)


def compare(control, trial, plan, cells, drives, *, path_limit_K, board_limit_K,
            audit, exact_pitch=False, pitches=((.125, .175), (.0625, .125)), budget=140000):
    """Run the Stage 03 neighbor audit on explicit supply/return stress probes.

    Each input is (board, fresh fills, module) after geometry checks on the
    same source, stack and rules. The caller identifies the matched unshifted
    rebuild and passes its paired candidate. Package heat uses the unchanged
    operating plan, independently of the probe excitation. Never add them.
    """
    if (not drives or len({s for s, _ in pitches}) != len(pitches)
            or len({t for _, t in pitches}) < 2
            or any(not isfinite(x) or x <= 0 for pair in pitches for x in pair)):
        raise ValueError("require named drives and distinct paired resolutions")
    if _identity(control[0]) != _identity(trial[0]) or control[0].stackup != trial[0].stackup:
        raise ValueError("unmatched board or contacts")

    def boundary(module):
        return Counter((e["net"], e["port"].get("current_A"), e["port"].get("design_current_A"))
                       for e in module["escapes"])
    if boundary(control[2]) != boundary(trial[2]) or control[2]["cells"] != trial[2]["cells"]:
        raise ValueError("changed loads or cells")
    labels = {name: _rails(control[0], flow) for name, flow in drives.items()}
    if len(set(map(tuple, labels.values()))) != 1:
        raise ValueError("changed rail pair")
    rails = next(iter(labels.values()))

    def collect(arm):
        limits = []
        board, fills, module = arm
        samples, grids, counts = {}, {}, {}
        for sheet, target in pitches:
            scene = thermal.Scene(board, fills, plan, module["escapes"], pitch=target, budget=budget)
            heat = scene.solve()
            if heat["state"] != "estimated":
                raise ValueError("unresolved package heat")
            grids[sheet] = scene.grid.pitch
            for state, flow in drives.items():
                opts = {"exact_pitch": True} if exact_pitch else {}
                rows = dc_screen.screen(board, fills, [], flow, pitch=sheet, **opts)
                if sorted(r["net"] for r in rows) != rails or any(r["state"] != "nominal" for r in rows):
                    raise ValueError("unresolved neighboring paths")
                pair = sorted(rows, key=lambda r: r["net"])
                for r in pair:
                    sizes = (r.get("coarse_nodes", 0), r.get("nodes", 0))
                    if not 0 < sizes[0] < sizes[1]:
                        raise ValueError("sheet mesh did not refine")
                    counts.setdefault(state, {}).setdefault(r["net"], {})[sheet] = sizes
                samples[sheet, state] = ([[r["loss_W"]*1000, r["drop_mV"], r["rise_K"]]
                                          for r in pair], heat["peak_rise_K"])
                limits.extend(r.get("max_via_util", 0.) for r in pair)
        for nets in counts.values():
            for series in nets.values():
                fine = [series[p][1] for p in sorted(series, reverse=True)]
                if any(y <= x for x, y in zip(fine, fine[1:])):
                    raise ValueError("repeated or coarser sheet mesh")
        return samples, grids, limits, counts

    before, a, _, old_counts = collect(control)
    after, b, limits, new_counts = collect(trial)
    if a != b or len(set(a.values())) < 2:
        raise ValueError("thermal grids did not match or refine")
    result = audit(before, after, path_limit_K=path_limit_K, board_limit_K=board_limit_K)
    if any(not isfinite(u) or u > 1 for u in limits):
        result["reasons"].append("barrel limit")
    return dict(verified=False, retain_control=bool(result["reasons"]), rails=rails, heat_pitch_mm=a, review=result,
                sheet_nodes=dict(control=old_counts, trial=new_counts),
                return_zones=return_delta(control[1], trial[1], cells))


def refill_changes(before, after, *, targets, audit):
    """Use Stage 08 audit for an explicit set of intended net/layer additions.

    A targeted layer may only gain. Never offset a loss by a gain, even on
    the same layer. Area comparison cannot check connectivity or clearance.
    """
    keys = set(targets)
    if not before or not after or not keys or any(not n or not l for n, l in keys):
        raise ValueError("require full fills and named targets")
    n, layer = min(keys)
    _, _, changes = audit(before, after, n, layer)
    expected = {(net, face) for fills in (before, after)
                for net, layers in fills.items() for face in layers}
    if set(changes) != expected or not all(isfinite(v) and v >= 0 for pair in changes.values() for v in pair):
        raise ValueError("incomplete fill audit")
    removed = fsum(loss for loss, _ in changes.values())
    gain = fsum(add for key, (_, add) in changes.items() if key in keys)
    other = fsum(add for key, (_, add) in changes.items() if key not in keys)
    return dict(removed_mm2=removed, intended_mm2=gain, other_mm2=other,
                retain_control=gain <= 0 or removed + other > 1e-6, verified=False,
                layers=[dict(net=k[0], layer=k[1], removed_mm2=a, added_mm2=b, target=k in keys)
                        for k, (a, b) in sorted(changes.items())])
