# SPDX-License-Identifier: GPL-3.0-or-later
"""Short circuit independent mandatory host checks on the same candidate."""

from collections import Counter
from copy import deepcopy
from math import isfinite


def neighbors(refills, displaced, verify):
    """Turn a refill difference into mandatory, net-specific rechecks.

    refills(pair) returns matched fills_of maps and the edited target net.
    displaced is neck_profile.displaced from the optional electrical moves.
    verify(pair, net, losses, record) must explicitly qualify the neighbor.
    """

    def flatten(fills):
        if not fills or not any(
            parts for layers in fills.values() for parts in layers.values()
        ):
            raise ValueError("missing refill")
        return {
            (layer, net): parts
            for net, layers in fills.items()
            for layer, parts in layers.items()
        }

    def check(pair, record):
        record.update(retained=False, qualified=False, affected={})
        before, after, target = refills(deepcopy(pair))
        if not target or target not in after:
            return "missing target refill"
        losses = displaced(flatten(before), flatten(after), target)
        if not isinstance(losses, list):
            return "missing displacement evidence"
        for item in losses:
            net = item["net"]
            if (
                not net
                or net == target
                or item["layer"] not in before.get(net, {})
                or not isfinite(item["lost_mm2"])
                or item["lost_mm2"] <= 0
            ):
                return "invalid displacement"
            record["affected"].setdefault(net, []).append(item)
        record["reviews"] = {}
        for net, rows in sorted(record["affected"].items()):
            review = record["reviews"][net] = {}
            reason = verify(deepcopy(pair), net, deepcopy(rows), review)
            if reason is not None or review.get("qualified") is not True:
                return f"unresolved displaced net {net}"
        record.update(retained=True, qualified=True)

    return check


class Portfolio:
    """One instance per search. Learn check order only, never cache outcomes.

    costs declares every required scenario with a positive relative cost.
    Each independent host_check must return None and set retained and qualified
    to True on success. No scenario may depend on another having run first.
    Use immutable, separately prepared host artifacts for each trial.
    """

    def __init__(self, costs, checks):
        if not costs or set(costs) != set(checks):
            raise ValueError("missing or unexpected scenario")
        for key, cost in costs.items():
            if (
                not isinstance(key, str)
                or not key
                or not callable(checks[key])
                or type(cost) not in (int, float)
                or not isfinite(cost)
                or cost <= 0
            ):
                raise ValueError("invalid scenario")
        self.costs = dict(costs)
        self.checks = dict(checks)
        self.calls, self.vetoes = Counter(), Counter()

    def __call__(self, pair, record):
        def priority(key):
            # Smoothed rejection probability per unit of estimated work.
            return (self.vetoes[key] + 1) / (self.calls[key] + 2) / self.costs[key]

        order = sorted(self.costs, key=priority, reverse=True)
        record.update(retained=False, order=order, scenarios={})
        for key in order:
            row = record["scenarios"][key] = {}
            reason = self.checks[key](deepcopy(pair), row)
            self.calls[key] += 1
            if (
                reason is None
                and row.get("retained") is True
                and row.get("qualified") is True
            ):
                continue
            self.vetoes[key] += 1
            if reason is None:
                reason = "missing host evidence"
            if not isinstance(reason, str) or not reason:
                raise ValueError("invalid host verdict")
            row["rejection"] = reason
            return f"{key}: {reason}"
        record["retained"] = True
