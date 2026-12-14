# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded speculative search on fully evaluated, private stage snapshots."""

import hashlib
import json
import math
import time
from collections import Counter, deque
from copy import deepcopy
from dataclasses import dataclass

from . import feedback, front


@dataclass(frozen=True)
class Config:
    policy: str = "beam"
    residual: bool = False
    fanout: bool = False
    extension_mm: float = 0.0
    width: int = 3
    depth: int = 3
    patience: int = 8
    solves: int = 24
    seconds: float = 300
    memory_mib: int = 4096
    exact_terminals: bool = False

    def __post_init__(self):
        if (
            not math.isfinite(self.extension_mm)
            or self.extension_mm < 0
            or (self.extension_mm and not self.fanout)
        ):
            raise ValueError("extension requires fanout and nonnegative length")
        if type(self.residual) is not bool:
            raise ValueError("residual must be boolean")
        if type(self.exact_terminals) is not bool:
            raise ValueError("exact_terminals must be boolean")
        if type(self.fanout) is not bool:
            raise ValueError("fanout must be boolean")
        if self.policy not in ("beam", "repair", "monotone", "conflict", "throat"):
            raise ValueError("unknown exploration policy")
        if any(
            type(x) is not int or x < 1
            for x in (
                self.width,
                self.depth,
                self.patience,
                self.solves,
                self.memory_mib,
            )
        ):
            raise ValueError("positive integer limits required")
        if not math.isfinite(self.seconds) or self.seconds <= 0:
            raise ValueError("invalid timeout")


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def geometry(m, context):
    # Exclude generated UUIDs, filenames, metrics and proposal history.
    return digest(
        [
            context,
            m["anchor"],
            {
                k: sorted(m[k], key=digest) if isinstance(m[k], list) else m[k]
                for k in ("parts", "copper", "vias", "ports", "lanes", "zone_objects")
            },
        ]
    )


def evidence(m):
    """Match independent injections as well as their envelopes. Fail closed."""
    if m["verification"] != "isolated_refill" or not m["interface_complete"]:
        raise ValueError("unverified interface")
    t = m["thermal"]
    if t["state"] != "estimated" or t["pitch_mm"] <= 0:
        raise ValueError("missing thermal evidence")
    values = [t[k] for k in ("peak_rise_K", "total_W", "excess_K", "pitch_mm")]
    if t["packages"]:
        values.append(t["junction_C"])
    values.extend(p["junction_C"] for p in t["packages"].values())
    if not m["cells"] or set(m["cells"]) != set(m["quotes"]):
        raise ValueError("missing loop evidence")
    for q in m["quotes"].values():
        values.extend(q[k] for k in ("quote_W", "L_nH", "R_mohm"))
    rows = []
    for field in feedback.SCREENS:
        for r in m[field]["results"]:
            if r["state"] not in ("nominal", "no_dc_excitation", "input_leg") and not (
                field == "dc_screen"
                and r["state"] == "unresolved"
                and r.get("reason") == "no boundary current"
            ):
                raise ValueError("unresolved path")
            cases = r.get("cases", [])
            if r["state"] == "nominal":
                if field != "dc_screen" and not cases:
                    raise ValueError("missing terminal sweep")
                for c in [r, *cases]:
                    if c["state"] != "nominal":
                        raise ValueError("unresolved terminal")
                    values.extend(
                        c[k]
                        for k in ("rise_K", "loss_W", "rise_delta_K", "loss_delta_W")
                    )
                    values.append(c.get("max_via_util", 0))
            rows.append(
                [
                    field,
                    r.get("cell"),
                    r["net"],
                    r["state"],
                    r.get("load_A"),
                    r.get("terminal"),
                    [c["injection"] for c in cases],
                ]
            )
    if not all(math.isfinite(x) for x in values):
        raise ValueError("nonfinite evidence")
    ports = [
        [p["net"], p["current_A"], p.get("design_current_A"), p["pads"]]
        for p in m["ports"]
    ]
    return digest(
        [
            sorted(rows, key=digest),
            sorted(ports, key=digest),
            sorted(m["cells"]),
            t["load_scope"],
            t["solved_rails"],
            sorted(t["packages"]),
            sorted(t["unresolved_packages"]),
            sorted(t["unresolved_rails"]),
        ]
    )


def verdict(a, b):
    reason = feedback.compare(a, b)
    if reason:
        return reason
    right = dict(feedback.paths(b))
    for key, r in feedback.paths(a):
        for x, y in zip(r.get("cases", []), right[key].get("cases", []), strict=True):
            for v, delta in (("rise_K", "rise_delta_K"), ("loss_W", "loss_delta_W")):
                if y[v] - x[v] > x[delta] + y[delta] + 1e-10:
                    return "terminal regression"
            if (y["over_limit"] and not x["over_limit"]) or (
                y.get("max_via_util", 0) > max(1, x.get("max_via_util", 0)) + 1e-8
            ):
                return "terminal overload"
    return None


@dataclass(frozen=True)
class Snapshot:
    step: int
    pair: tuple
    edits: tuple
    score: dict
    violations: tuple
    pitch: float


def snapshot(step, pair, edits):
    m = pair[0]
    paths = list(feedback.paths(m))
    hot = tuple(sorted(m["thermal"]["high_parts"]))
    violations = tuple(k for k, r in paths if r["over_limit"]) + hot
    score = dict(
        heat=m["thermal"]["peak_rise_K"],
        watts=m["thermal"]["total_W"],
        loop=sum(q["quote_W"] for q in m["quotes"].values()),
        stress=max((feedback.stress(r) for _, r in paths), default=0),
    )
    score.update({str(k): r["loss_W"] for k, r in paths})
    return Snapshot(
        step, deepcopy(pair), edits, score, violations, m["thermal"]["pitch_mm"]
    )


def prioritize(node, moves):
    """Fix competing high-current exits first, then try bounded spreading."""
    rows = [r for k, r in feedback.paths(node.pair[0]) if k[0] != "dc_screen"]
    overloaded = {r["net"] for r in rows if r["over_limit"]}
    if len(overloaded) > 1:
        # Do not starve a specialist's best alternative with speculative
        # crossings. Keep one independent proposal ahead of the retry queue.
        keep = int(bool(moves) and moves[0][0] in ("pose", "link", "neck", "via"))
        return moves[:keep] + sorted(moves[keep:], key=lambda m: m[0] != "crossing")
    # A crossing can strand the other layer's exits if the perimeter grows.
    # Planar fanout instead benefits from a full return spread.
    if (
        node.edits
        and node.edits[-1][0] == "crossing"
        and not overloaded
        and node.pair[0]["thermal"]["high_parts"]
    ):
        for move in moves:
            if move[0] == "spread" and move[3]:
                return [("infill", (), 1.0, move[3]), *moves]
    return moves


def throat_first(node, moves):
    """Prefer local widening when only the port width trips the path gate."""
    rows = [r for key, r in feedback.paths(node.pair[0]) if r["over_limit"]]
    if not rows or not all(
        r.get("state") == "nominal"
        and 0 < r.get("port_width_mm", 0) < r.get("full_output_width_mm", 0)
        and r["rise_K"] + r["rise_delta_K"] < feedback.DT_MAX_K
        and r.get("max_via_util", float("inf")) <= 1
        for r in rows
    ):
        return moves
    nets = {r["net"] for r in rows}
    for i, move in enumerate(moves):
        if move[0] == "flare" and nets == set(move[1]):
            keep = int(moves[0][0] in ("pose", "link", "neck", "via"))
            return moves[:keep] + [move] + moves[keep:i] + moves[i + 1 :]
    return moves


def redirect(queue, blocked, counts):
    """After independent walls on one exit, seek a complementary repair.

    Counts belong to this parent only. A wall can be caused by a different
    net's growth, so never prune a move or transfer blame to a child.
    """
    counts.update(set(blocked))
    recurring = {n for n in blocked if counts[n] >= 2}
    if not recurring:
        return

    def penalty(move):
        kind, nets, _, spread = move
        if kind == "infill":
            return 0
        if not recurring.intersection(nets):
            return 1
        # A coupled edit can also unlock a clipped infill on failure.
        return 2 if spread else 3

    ordered = sorted(queue, key=penalty)
    queue.clear()
    queue.extend(ordered)
    return sorted(recurring)


def with_reference_infill(options_for, heat, cells):
    """Retain a bounded stock alternative when a specialist replaces spreading.

    Both planners receive the same parent on independent copies. Only the
    reference request crosses the boundary, never its metrics or layout.
    """

    def plan(pair):
        moves = list(options_for(deepcopy(pair)))
        if any(
            k == "spread" and q and "exclusive_group" in q for k, _, _, q in moves
        ) and not any(r["over_limit"] for _, r in feedback.paths(pair[0])):
            parent = deepcopy(pair)
            heat([parent])
            for kind, _, _, q in feedback.proposals(parent[0], cells):
                if kind == "spread" and q:
                    yield ("infill", (), 1.0, q)
                    break
        yield from moves

    return plan


def thermal_margin(old, new, check):
    """Veto an unresolved claimed temperature gain on a matched finer mesh."""
    a, b = check["fine_before"], check["fine_after"]
    if b.get("high_parts") is None:
        return "missing fine package status"
    if b["high_parts"]:
        return "hot package on finer grid"
    coarse = old["thermal"]["peak_rise_K"] - new["thermal"]["peak_rise_K"]
    if coarse > 0.05:
        fine = a["peak_rise_K"] - b["peak_rise_K"]
        drift = abs(fine - coarse)
        check.update(fine_gain_K=fine, gain_drift_K=drift)
        if not math.isfinite(fine) or fine <= max(0.05, drift):
            return "unresolved thermal gain"
    return None


def search(
    seed,
    evaluate,
    cells,
    limit,
    expired,
    confirm,
    *,
    config,
    context,
    propose=feedback.proposals,
    options_for=None,
    host_check=None,
    promotions=None,
    clock=time.monotonic,
    memory=lambda: 0,
    fanout_available=lambda pair, nets: False,
):
    """Callbacks receive copies. A declined trial can become a parent, never a fallback."""
    start = clock()
    scope = evidence(seed[0])
    had_overload = any(r["over_limit"] for _, r in feedback.paths(seed[0]))
    root = snapshot(0, seed, ())
    archive = (root,)
    seen = {geometry(seed[0], context)}
    history, beam = [], []
    queues = {}
    walls, visits = {}, Counter()
    infills = set()
    solved = stale = 0

    def stop():
        return (
            expired()
            or clock() - start >= config.seconds
            or memory() >= config.memory_mib
        )

    def options(node):
        if node.step not in queues:
            try:
                moves = list(
                    options_for(deepcopy(node.pair))
                    if options_for is not None
                    else propose(deepcopy(node.pair[0]), cells)
                )
            except (
                ValueError,
                ArithmeticError,
                RuntimeError,
                OSError,
                LookupError,
            ) as exc:
                # An unavailable specialist must not drop an accepted parent.
                queues[node.step] = deque(
                    [("planning", (), 1.0, {"failure": f"{type(exc).__name__}: {exc}"})]
                )
                return queues[node.step]
            if config.policy == "repair":
                # Prefer destructive launches and joint thermal + electrical edits.
                moves.sort(
                    key=lambda x: (
                        x[0] not in ("reopen", "crossing", "flare"),
                        not (x[1] and x[3]),
                        -len(x[1]),
                    )
                )
            # A clipped infill changes the available copper. Reconsider a
            # coupled growth on the rebuilt geometry before bare growth.
            if node.edits and not (config.residual and node.edits[-1][0] == "infill"):
                # Try complementary changes before repeating the parent operation.
                kind, nets, _, request = node.edits[-1]
                moves.sort(
                    key=lambda x: (
                        x[0] == kind and x[1] == nets,
                        bool(request and x[3]),
                    )
                )
            if config.residual:
                moves = prioritize(node, moves)
            if config.policy == "throat":
                moves = throat_first(node, moves)
            if config.fanout and not node.edits:
                targets = tuple(
                    sorted(
                        {
                            k[2]
                            for k, r in feedback.paths(node.pair[0])
                            if k[0] != "dc_screen" and r["over_limit"]
                        }
                    )
                )
                if targets and fanout_available(deepcopy(node.pair), targets):
                    moves[:0] = [
                        ("fanout", targets, slope, None) for slope in (0.70, 0.63)
                    ]
            queues[node.step] = deque(moves)
        return queues[node.step]

    priority = None
    for i in range(limit):
        if stop() or solved >= config.solves or stale >= config.patience:
            break
        best = archive[-1]
        parents = [best, *beam]
        if beam and (config.policy == "repair" or i % 2):
            parents = [*beam, best]
        if config.policy in ("conflict", "throat"):
            # Give each retained alternate a turn before another speculative
            # descent. Keep the original incumbent slots and explicit retries.
            alternatives = sorted(beam, key=lambda n: visits[n.step])
            parents = [*alternatives, best] if i % 2 else [best, *alternatives]
        # Finish a measured partial repair and its blocked-port retry
        # before spending the remaining budget back at the incumbent.
        if priority is not None:
            parents.insert(0, priority)
            priority = None
        parent = next((n for n in parents if options(n)), None)
        if stop():
            break
        if parent is None:
            break
        queue = options(parent)
        visits[parent.step] += 1
        move = queue.popleft()
        kind, nets, scale, request = move
        edits = parent.edits + (move,)
        if config.residual and kind == "infill":
            infills.add((parent.step, digest(request)))
        tick = clock()
        row = dict(
            step=i + 1,
            parent=parent.step,
            kind=kind,
            nets=nets,
            scale=scale,
            spread=request and request.get("layer"),
            edits=edits,
            rejection=None,
        )
        history.append(row)
        stale += 1
        try:
            if kind == "planning":
                raise ValueError(request["failure"])
            trial = evaluate(deepcopy(parent.pair), deepcopy(move), i, row)
            solved += 1
            m = trial[0]
            drc = row.get("drc", {})
            if drc.get("errors") or drc.get("unconnected"):
                raise ValueError("failed DRC")
            if row.get("obligations") or evidence(m) != scope:
                raise ValueError("changed coverage or pending reroute")
            key = geometry(m, context)
            node = snapshot(i + 1, trial, edits)
            row.update(
                metrics=feedback.summary(m),
                geometry=key,
                pitch=node.pitch,
                violations=node.violations,
                obligations=[],
                objectives=node.score,
            )
            if stop():
                raise TimeoutError("resource limit")
            if key in seen:
                raise ValueError("duplicate state")
            seen.add(key)
            reason = verdict(root.pair[0], m) or verdict(best.pair[0], m)
            fan = next((edit for edit in edits if edit[0] == "fanout"), None)
            pending = (
                config.extension_mm
                and fan
                and not any(edit[0] == "fanout_extend" for edit in edits)
            )
            if pending and not reason:
                reason = "continuation required"
            # Confirm a recovered electrical solution even when a package
            # still needs cooling. Such branches remain diagnostic only.
            electrically_clear = not any(r["over_limit"] for _, r in feedback.paths(m))
            diagnostic = (
                config.fanout
                and electrically_clear
                and (had_overload or not config.residual)
            )
            if not reason and (not node.violations or diagnostic):
                for incumbent in (root,) if best is root else (root, best):
                    check = {}
                    reason = confirm(deepcopy(incumbent.pair), deepcopy(trial), check)
                    row.setdefault("checks", []).append(check)
                    if stop():
                        raise TimeoutError("resource limit")
                    if reason:
                        break
                    if not (
                        0
                        < check["fine_before"]["pitch_mm"]
                        == check["fine_after"]["pitch_mm"]
                        < min(node.pitch, incumbent.pitch)
                    ):
                        raise ValueError("insufficient refinement")
                    if config.residual and not node.violations:
                        reason = thermal_margin(incumbent.pair[0], m, check)
                        if reason:
                            break
            if not reason and node.violations:
                if row.get("checks"):
                    row["partial"] = "electrical improvement with hot packages"
                reason = "remaining violations"
            if not reason and host_check is not None:
                host = row["host"] = {}
                started = clock()
                try:
                    reason = host_check(deepcopy(trial), host)
                    if reason is None and host.get("retained") is not True:
                        reason = "missing host evidence"
                    if reason is not None and (
                        not isinstance(reason, str) or not reason
                    ):
                        raise ValueError("invalid host verdict")
                finally:
                    host["seconds"] = clock() - started
            row["rejection"] = reason
            if stop():
                raise TimeoutError("resource limit")
            if not reason:
                archive += (node,)
                beam.clear()
                stale = 0
            elif config.policy != "monotone" and len(edits) < config.depth:
                pool = [*beam, node]

                def rank(n):
                    dominated = any(
                        p.violations == n.violations
                        and p.pitch == n.pitch
                        and front.dominates(p.score, n.score, n.score.keys())
                        for p in pool
                    )
                    return (
                        dominated,
                        len(n.violations),
                        n.score["stress"],
                        n.score["watts"],
                        -n.step,
                    )

                ordered = sorted(pool, key=rank)
                row["dominated"] = rank(node)[0]
                diverse = {}
                for n in ordered:
                    diverse.setdefault(digest(n.edits[-1][:2]), n)
                beam = list(diverse.values())[: config.width]
                if reason == "continuation required" and any(n is node for n in beam):
                    options(node).extendleft(
                        ("fanout_extend", fan[1], factor, None)
                        for factor in (1.1, 1.2, 1.0)
                    )
                    priority = node
                if reason == "remaining violations" and any(n is node for n in beam):
                    priority = node
        except (
            ValueError,
            TypeError,
            ArithmeticError,
            RuntimeError,
            OSError,
            LookupError,
            StopIteration,
        ) as exc:
            row["rejection"] = f"{type(exc).__name__}: {exc}"
            if config.policy in ("conflict", "throat") and row.get("blocked"):
                row["recurring_walls"] = redirect(
                    queue, row["blocked"], walls.setdefault(parent.step, Counter())
                )
            if row.get("retry_protected") or row.get("retry_clearance"):
                queue.appendleft(move)
                if row.get("retry_protected") and len(nets) > 1:
                    queue.extendleft(
                        ("launch", (n,), 1.0, None) for n in reversed(nets)
                    )
            if row.get("retry_profile") and kind == "neck":
                queue.appendleft(row["retry_profile"])
                priority = parent
            if (
                row.get("retry_inside_hull")
                and kind == "pose"
                and request
                and not request.get("bound_tree")
            ):
                queue.appendleft((kind, nets, scale, dict(request, bound_tree=True)))
                priority = parent
            if (
                row.get("blocked")
                and request
                and kind in ("spread", "grow", "launch", "reopen")
            ):
                if config.residual and (parent.step, digest(request)) in infills:
                    row["skipped_duplicate_infill"] = True
                else:
                    queue.appendleft(("infill", (), 1.0, request))
                    priority = parent
        if (
            kind == "fanout_extend"
            and row["rejection"]
            and not row.get("partial")
            and queue
            and queue[0][0] == "fanout_extend"
            and any(n is parent for n in beam)
        ):
            priority = parent
        row.update(
            seconds=clock() - tick,
            solves=solved,
            incumbent=archive[-1].step,
            frontier=[n.step for n in beam],
            rss_mib=memory(),
        )
    if history:
        history[-1]["stop"] = (
            "resource limit"
            if stop()
            else (
                "solve limit"
                if solved >= config.solves
                else (
                    "stalled"
                    if stale >= config.patience
                    else "attempt limit" if len(history) == limit else "exhausted"
                )
            )
        )
    if promotions is not None:
        promotions.extend(deepcopy(archive[1:]))
    return deepcopy(archive[-1].pair), history
