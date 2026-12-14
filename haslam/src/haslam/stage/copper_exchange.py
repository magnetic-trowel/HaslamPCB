# SPDX-License-Identifier: GPL-3.0-or-later
"""Check paired zone refills on one authorized layer before solving.

Inputs are KiCad fills_of mappings in mm. The contract is for two simple
pours. Tracks, vias, exit and assembly checks remain with the host.
"""

from dataclasses import dataclass
from math import isfinite

from shapely.ops import unary_union


@dataclass(frozen=True)
class Delta:
    before: object
    after: object
    added: object
    removed: object


def exchange(before, after, *, layer, nets, room, required, minimum, clearance):
    """Return (layer, net) deltas or reject unauthorized and fragile changes.

    required maps both nets to nonempty landing and protected path masks.
    Check the entire new pour, not difference strips which can be narrow
    even after a healthy boundary edit. Yield nothing on partial failure.
    """
    if (
        not layer
        or len(nets) != 2
        or len(set(nets)) != 2
        or not all(nets)
        or set(required) != set(nets)
        or room.is_empty
        or not room.is_valid
        or room.area <= 0
        or not all(isfinite(v) and v > 0 for v in (minimum, clearance))
    ):
        raise ValueError("invalid authority")

    def flatten(data):
        return {
            (l, n): unary_union(gs)
            for n, layers in data.items()
            for l, gs in layers.items()
        }

    a, b = flatten(before), flatten(after)
    allowed = {(layer, n) for n in nets}
    for key in (a.keys() | b.keys()) - allowed:
        if key not in a or key not in b or not a[key].equals(b[key]):
            raise ValueError("unapproved neighbor refill")
    result = {}
    for key in sorted(allowed):
        n = key[1]
        mask = required[n]
        if (
            key not in a
            or key not in b
            or mask.is_empty
            or not mask.is_valid
            or mask.area <= 0
        ):
            raise ValueError("missing rail or protected geometry")
        old, new = a[key], b[key]
        if not old.covers(mask) or not new.covers(mask):
            raise ValueError("displaced landing or return")
        if new.geom_type != "Polygon" or not new.is_valid or new.interiors:
            raise ValueError("island or perforated pour")
        delta = Delta(old, new, new - old, old - new)
        if any(
            not p.is_empty and not room.covers(p) for p in (delta.added, delta.removed)
        ):
            raise ValueError("outside exchange region")
        # Test connectivity after a half-width inset. Use square joins
        # to distinguish a narrow spur from an ordinary square land corner.
        r = minimum / 2
        core = new.buffer(-r, join_style="mitre")
        if (
            core.is_empty
            or core.geom_type != "Polygon"
            or not core.buffer(r + 1e-6, join_style="mitre").covers(new)
        ):
            raise ValueError("sliver or narrow neck")
        result[key] = delta
    if b[layer, nets[0]].distance(b[layer, nets[1]]) < clearance:
        raise ValueError("clearance")
    return result


def preserve_ports(source, fills, exits, net, layer, parts, *, score):
    """Greedy whole-component test for an additive window, before writing.

    Use only with fixed tracks and unchanged port locations. Project the
    additional metal onto the existing fill for an early access test.
    Physical refill, independent checks and current verification still apply.
    """
    from . import interface

    interface._verify_ports(source, exits, fills=fills)
    kept = []
    blocked = []
    for part in sorted(parts, key=score, reverse=True):
        trial = dict(fills)
        trial[net] = dict(fills.get(net, {}))
        trial[net][layer] = list(trial[net].get(layer, ())) + kept + [part]
        try:
            interface._verify_ports(source, exits, fills=trial)
        except interface.WalledPorts:
            blocked.append(part)
        else:
            kept.append(part)
    return tuple(kept), tuple(blocked)


def accessible_addition(window, source, fills, exits, *, failed_refill=None):
    """Rebuild from an immutable copper_topology.exit_window.

    After a failed first attempt cut a minimum-feature buffer around
    lost target fill. Never delete prior copper or change clearances.
    A failed candidate is only evidence about where to restrict growth.
    """
    from .copper_states import Addition, StateWindow

    if not window.target:
        raise ValueError("expected bound exit window")
    net, layer = window.target
    room = window.design
    if failed_refill is not None:
        old = unary_union(fills.get(net, {}).get(layer, []))
        lost = old - unary_union(failed_refill.get(net, {}).get(layer, []))
        if lost.is_empty or lost.area <= 0:
            raise ValueError("no target loss to repair")
        room = room - lost.buffer(window.minimum)
    c = StateWindow(
        window.fixed,
        room,
        [window.source, window.sink],
        [[window.current_A, -window.current_A]],
        pitch=window.pitch,
        minimum=window.minimum,
        thickness_mm=window.thickness_um / 1000,
    )

    def score(part):
        return window.baseline.ohms - window.solve(window.base | window.mask(part)).ohms

    kept, blocked = preserve_ports(
        source, fills, exits, net, layer, c.full_space().parts, score=score
    )
    if not kept:
        raise ValueError("no accessible growth")
    shape = unary_union(kept)
    return Addition(
        kept,
        (shape - window.fixed).area,
        c.solve(c.base | c.mask(shape)),
        window.target,
        window.minimum,
    ), blocked


def matched_rows(record, nets):
    """Extract copper_pair.review input from a paired bench record.

    Currents are signed per pad, in state order. Unknown or unsupported
    states, duplicate samples and missing thermal points are not usable.
    """
    from math import fsum

    if (
        record.get("failure")
        or record.get("errors") != 0
        or record.get("unconnected") != 0
    ):
        raise ValueError("unchecked or failed geometry")
    if tuple(record["terminals"]) != tuple(nets) or len(nets) != 2:
        raise ValueError("rail order changed")
    pins = set()
    states = None
    for mapping in record["terminals"].values():
        if len(mapping) < 2 or pins.intersection(mapping):
            raise ValueError("invalid terminal membership")
        pins.update(mapping)
        for currents in mapping.values():
            if states is None:
                states = len(currents)
            if (
                not states
                or len(currents) != states
                or any(a is None or not isfinite(a) for a in currents)
            ):
                raise ValueError("unknown excitation")
        for row in zip(*mapping.values(), strict=True):
            if abs(fsum(row)) > 1e-10 or max(row) <= 0:
                raise ValueError("unsupported excitation")
    result = {}
    for sample in record["rows"]:
        key = sample["pitch"], sample["state"]
        if (
            key in result
            or sample["state"] not in range(states)
            or not 0 < sample["thermal_pitch"] < float("inf")
        ):
            raise ValueError("invalid verification point")
        result[key] = sample["rails"], sample["K"]
    if len({i for _, i in result}) != states:
        raise ValueError("missing excitation")
    return result


def compare_records(parent, trial, *, nets, path_limit_K, board_limit_K=None):
    """Strict no-regression screen on matched operating states after exchange.

    The host must check stack, pose, contacts, external returns, loop and
    via requirements separately. This screen does not infer any design slack.
    """
    import numpy as np

    from .copper_pair import review

    a, b = (matched_rows(r, nets) for r in (parent, trial))

    def mesh(r):
        return {(v["pitch"], v["state"]): v["thermal_pitch"] for v in r["rows"]}

    if parent["terminals"] != trial["terminals"] or mesh(parent) != mesh(trial):
        raise ValueError("unmatched excitation or mesh")
    verdict = review(a, b, path_limit_K=path_limit_K, board_limit_K=board_limit_K)
    if verdict != "advance":
        return verdict
    for key in a:
        if (
            np.any(np.asarray(b[key][0]) > np.asarray(a[key][0]))
            or b[key][1] > a[key][1]
        ):
            return "individual regression"
    return "advance"
