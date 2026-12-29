# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, auditable sets of complementary measurements from one physical menu."""
from itertools import combinations
from .trade import interval, direction, _changed_signs


def _cover(offers,order):
    """One witness per class of gain. Solve the common one- and two-copy cases exactly."""
    if not offers:
        return [],True
    remaining = set.union(*offers.values())
    chosen = []
    while remaining:
        item = min(offers,key=lambda k:(-len(remaining & offers[k]),order(k)))
        chosen.append(item)
        remaining.difference_update(offers[item])
    # Remove redundancies in reverse order. A gain lost by doing this
    # must be represented by at least one of the remaining candidates.
    for k in chosen[::-1]:
        if offers[k]<=set().union(*(offers[j] for j in chosen if j!=k)):
            chosen.remove(k)
    if len(chosen)<=2:
        return chosen,True
    # Only distinct gain patterns can form a better pair. Keep the least
    # costly witness for each pattern. Larger covers need no claim of optimality.
    unique = {}
    for k in sorted(offers,key=order):
        unique.setdefault(frozenset(offers[k]),k)
    target = set().union(*unique)
    for a,b in combinations(unique,2):
        if a|b==target:
            return [unique[a],unique[b]],True
    return chosen,len(chosen)==3


def additions(result):
    """Find extra copies worth inspecting without changing the recommendation or frontier.

    A measured axis qualifies when ranges separate and no other comparable
    interval strictly improves on the offered range. Separately report reversals
    and incomplete comparisons. Overlapping intervals need no inferred ordering.
    """
    lead = result.get("recommended")
    if not lead or lead in result["unresolved"]:
        return None
    data = result["records"]
    primary = data[lead]
    front = [k for k in result["frontier"] if k!=lead and k not in result["unresolved"]]
    eligible = [k for k in front if primary["samples"].keys()<=data[k]["samples"].keys()
                and set(data[k]["missing"])<=set(primary["missing"])]
    common = set(primary["samples"])
    # Always leave the full menu accessible. A change in sign may itself
    # be useful, but needs a receiver model to determine its consequences.
    signs = {k:set(_changed_signs(primary,data[k])) for k in eligible}
    readings = {k:{m:interval(data[k],m) for m in common} for k in [lead,*eligible]}
    gains = {}
    risks = {k:set() for k in eligible}
    for m in sorted(common):
        cost = readings[lead][m]
        improving = []
        for k in eligible:
            change = direction(readings[k][m],cost)
            if change=="lower" and m not in signs[k]:
                improving.append(k)
            if change=="higher":
                risks[k].add(m)
        if improving:
            best = min(readings[k][m][1] for k in improving)
            for k in improving:
                if readings[k][m][0]<=best:
                    gains.setdefault(k,set()).add(m)
    if not gains:
        return None
    def priority(k):
        return (bool(data[k].get("fill_precision")),len(signs[k]),
                readings[k][result["prefer"]][1],k)
    choices,proven = _cover(gains,priority)
    rows = []
    for k in choices:
        rows.append(dict(choice=k,lower=sorted(gains[k]),higher=sorted(risks[k]),
                         polarity_changes=sorted(signs[k]),
                         inspect_fill=bool(data[k].get("fill_precision") or primary.get("fill_precision"))))
    return dict(against=lead,alternatives=rows,minimum_count_proven=proven,
                scope="For inspection only. One witness per separated gain over the proposed choice. "
                      "Other measured ranges can overlap. Keep all trade-offs and unresolved copies. "
                      "A smaller magnitude with reversed sign is not counted as an improvement.")
