# SPDX-License-Identifier: GPL-3.0-or-later
"""Retain independent confirmed variants for paired placement experiments."""

from copy import deepcopy
from math import isfinite

from . import exploration, feedback, host_menu


def directions(module, fixed):
    """One unconstrained exit at a time. Never replace an existing approach."""
    yield "ordinary", deepcopy(fixed)
    stressed = sorted(
        {
            r["net"]
            for key, r in feedback.paths(module)
            if key[0] != "dc_screen" and r["over_limit"] and r["net"] not in fixed
        }
    )
    for i, net in enumerate(stressed):
        for tag, vector in zip("NESW", ((0, -1), (1, 0), (0, 1), (-1, 0))):
            yield f"exit-{i}-{tag}", {**deepcopy(fixed), net: vector}


def first_move(policy, root, cells):
    """Separate growth from spreading on electrically clear starting copper."""
    if policy not in ("bare", "infill", "spread"):
        raise ValueError("unknown first move")

    def plan(pair):
        moves = list(feedback.proposals(pair[0], cells))
        if pair[1] != root:
            return moves
        for kind, nets, scale, request in moves:
            if policy == "bare" and kind == "grow" and not request:
                return [(kind, nets, scale, None)]
            if policy != "bare" and kind == "spread" and request:
                return [(policy, nets, scale, request)]
        return []

    return plan


def siblings(root, branches, context):
    """branches yields (label, promotions) from independent refine calls.

    A retained snapshot belongs to its original file. Do not splice pose and
    copper or reuse a score across calls. Keep both experimental controls.
    """
    host_menu.menu(root[0], root[0], context)
    arms = {"release": None, "root": deepcopy(root)}
    seen = {exploration.geometry(root[0], context): "root"}
    aliases = {}
    for branch, nodes in branches:
        for node in nodes:
            key = f"{branch}/{node.step}"
            if key in arms or key in aliases:
                raise ValueError("duplicate arm")
            m = node.pair[0]
            host_menu.menu(root[0], m, context)
            if node.violations or m.get("verification") != "isolated_refill":
                raise ValueError("unconfirmed candidate")
            signature = exploration.geometry(m, context)
            if signature in seen:
                aliases[key] = seen[signature]
            else:
                arms[key] = deepcopy(node.pair)
                seen[signature] = key
    return arms, aliases


def placement(board, module, seed, *, ground="auto"):
    """Single-stage host estimate with the same physics as the ordinary picker."""
    from haslam.elastic import stages

    if module is not None and not module.get("interface_complete"):
        raise ValueError("compaction would change the experiment")
    specs = [] if module is None else [module]
    design, score = stages._board_trial(str(board), specs, seed, ground, True)
    held = [design.bodies[i].name for i in stages.stage_bodies(design)]
    if getattr(design, "stage_pad_permissions", None) is None:
        raise ValueError("placement lacks assembly policy")
    if getattr(design, "margin_walls", None) is None:
        raise ValueError("placement lacks project margins")
    return dict(
        score,
        held=len(held),
        held_names=held,
        assembly_checked=True,
        project_margins=True,
    )


def veto(score, module):
    expected = [] if module is None else [module["name"]]
    if (
        type(score.get("held")) is not int
        or score["held"] != len(expected)
        or score.get("held_names") != expected
    ):
        raise ValueError("wrong held stage")
    for field in ("violations", "stage_violations", "unrouted", "overflow_mm"):
        x = score.get(field)
        if type(x) not in (int, float) or not isfinite(x) or x < 0:
            raise ValueError("missing or invalid " + field)
    return next(
        (
            key
            for key in ("violations", "stage_violations", "unrouted", "overflow_mm")
            if score[key]
        ),
        None,
    )


def shortlist(
    arms,
    seeds,
    probe,
    *,
    required=1,
    expired=lambda: False,
    exhaustive=False,
    candidates=(),
    first_only=False,
):
    """Find the first required clean placements per variant, never a route proof.

    Try controls for every seed. Stop an arm only when the requested number
    of witnesses has been found or can no longer be reached. Solver seeds
    are alternative placements, not different electrical operating points.
    """
    seeds = tuple(seeds)
    if (
        type(required) is not int
        or not 1 <= required <= len(seeds)
        or any(type(s) is not int for s in seeds)
        or len(set(seeds)) != len(seeds)
    ):
        raise ValueError("invalid placement seeds")
    if arms.get("root") is None or "release" not in arms or arms["release"] is not None:
        raise ValueError("missing controls")
    controls = ("root", "release")
    if first_only and exhaustive:
        raise ValueError("choose first witness or exhaustive evaluation")
    rows = []
    witnesses = {}

    def check(key, pair, seed):
        module = deepcopy(pair[0]) if pair else None
        if module is not None:
            module.pop("alternatives", None)
            module.pop("feedback", None)
        row = dict(arm=key, seed=seed)
        rows.append(row)
        try:
            result = probe(deepcopy(module), seed)
            if not isinstance(result, dict):
                raise ValueError("missing placement")
            row["veto"] = veto(result, module)
            # A malformed optional metric must not destroy the experiment log.
            import json

            json.dumps(result, allow_nan=False)
            row["score"] = deepcopy(result)
        except (
            ArithmeticError,
            ValueError,
            RuntimeError,
            LookupError,
            TypeError,
            OSError,
        ) as exc:
            row.pop("veto", None)
            row["error"] = str(exc)
            return None
        return row["veto"] is None

    matched = []
    for seed in seeds:
        outcomes = {}
        for key in controls:
            if expired():
                return dict(rows=rows, complete=False, shortlist={})
            outcomes[key] = check(key, arms[key], seed)
        if None not in outcomes.values():
            matched.append(seed)
            for key, ok in outcomes.items():
                if ok:
                    witnesses.setdefault(key, []).append(seed)

    def variants():
        for key in sorted(set(arms) - set(controls)):
            yield key, arms[key]
        yield from candidates

    seen = set(controls)
    if len(matched) >= required:
        for key, pair in variants():
            if key in seen or pair is None:
                raise ValueError("invalid variant")
            seen.add(key)
            hits = witnesses[key] = []
            for i, seed in enumerate(matched):
                if not exhaustive and (
                    len(hits) >= required or len(hits) + len(matched) - i < required
                ):
                    break
                if expired():
                    return dict(rows=rows, complete=False, shortlist={})
                if check(key, pair, seed):
                    hits.append(seed)
            if first_only and len(hits) >= required:
                break
    complete = not expired()
    return dict(
        rows=rows,
        complete=complete,
        matched=matched,
        shortlist={
            k: v[:required]
            for k, v in witnesses.items()
            if complete and len(v) >= required
        },
    )


def reserve(report):
    """One paired routing experiment when a clean sibling is one witness short.

    Only a predicted overflow may be challenged by actual routing. Never
    convert a failed placement into a witness or relax a physical limit.
    """
    if not report["complete"] or report["required"] < 2:
        return None
    seeds = set(report["matched"])
    hits = {}
    offers = []
    for row in report["rows"]:
        key = row["arm"]
        if key in ("root", "release") or row["seed"] not in seeds or "error" in row:
            continue
        if row["veto"] is None:
            hits.setdefault(key, set()).add(row["seed"])
        elif row["veto"] == "overflow_mm":
            offers.append((row["score"]["overflow_mm"], key, row["seed"]))
    for overflow, key, seed in sorted(offers):
        clean = hits.get(key, set())
        if len(clean) == report["required"] - 1 and seed not in clean:
            return dict(arm=key, seed=seed, overflow_mm=overflow, clean=sorted(clean))
    return None


def compare_heat(before, after, point):
    """Compare two refilled hosts on the same scenario and nested pitch list.

    Inject Stage 04 operating_limits.point. The observed range measures mesh
    sensitivity only. It cannot bound discretization or model error.
    """
    if len(before) != len(after) or len(before) < 2:
        raise ValueError("need matching refinements")
    rows = []
    previous = float("inf")
    common = None
    for a, b in zip(before, after):
        samples = []
        for result in (a, b):
            if result["scope"] != "routed_board" or result["state"] != "estimated":
                raise ValueError("missing routed estimate")
            conditions = tuple(
                result[k] for k in ("ambient_C", "h_W_m2K", "spread_goal_K")
            )
            pitch = result["pitch_mm"]
            if not all(
                type(x) in (int, float) and isfinite(x) for x in (*conditions, pitch)
            ):
                raise ValueError("invalid thermal conditions")
            identity = (
                conditions,
                sorted((k, p["limit_C"]) for k, p in result["packages"].items()),
            )
            if common is None:
                common = identity
            if common != identity or pitch != a["pitch_mm"] or not 0 < pitch < previous:
                raise ValueError("unmatched thermal conditions")
            verdict = point(result, conditions[-1])
            if verdict["state"] not in ("exceeds", "within_model") or not isfinite(
                verdict["peak_rise_K"]
            ):
                raise ValueError("unresolved heat balance")
            samples.append(verdict)
        previous = pitch
        rows.append(
            dict(
                pitch_mm=pitch,
                before=samples[0],
                after=samples[1],
                delta_K=samples[1]["peak_rise_K"] - samples[0]["peak_rise_K"],
            )
        )
    changes = [r["delta_K"] for r in rows]
    return dict(
        rows=rows,
        observed_delta_K=[min(changes), max(changes)],
        cooler_on_all_meshes=max(changes) < 0,
        qualified=False,
    )
