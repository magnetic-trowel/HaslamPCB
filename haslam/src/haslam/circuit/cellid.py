# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The ids of a board's commutation cells: one id, one cell.

    cell:<kind>:<controller>          the cell's id where no other cell of the board has it
    cell:<kind>:<controller>@<part>   the channels of one controller that would share it: <part> is the channel's inductor

Every reader finds a cell by its id, so channels that share one get each other's parts, rails and currents. The part that tells the
channels apart does not depend on the layout or on the order of the parts, so an id stands when the board is evaluated again. Where the
inductors do not tell them apart: the external switches, then the switch node.

A name without the part (a fact or an intent term written on cell:buck:U1) means EVERY channel of that controller. A fact on a channel's
own id wins over it. A channel that states its current in one form (I_out_A, say) drops the shared fact's other forms of it, which would
otherwise override it; the same for its switched voltage.
"""
import re
from collections import defaultdict

SEP = "@"
_NAME = re.compile(r"((?:^|:)cell:[a-z_]+:[^@]+)@.+$")
# facts that state one quantity in several forms: a form the channel states replaces the shared fact's others
FORMS = (({"I_A", "I_switch_A", "I_out_A"}, {"I_A", "I_switch_A", "I_out_A"}), ({"V_in_V", "V_out_V"}, {"V_V"}))


def distinguish(cells):
    """Give cells that share an id one of their own, in place."""
    by = defaultdict(list)
    for c in cells:
        by[c["id"]].append(c)
    for cid, cs in by.items():
        if len(cs) < 2:
            continue
        ctrl = cs[0].get("controller")

        def switches(c):
            s = c.get("switches") or {}
            return "+".join(x for x in (s.get("high"), s.get("low")) if x and x != ctrl)
        for tag in (lambda c: c.get("inductor"), switches, lambda c: c.get("sw")):
            tags = [tag(c) for c in cs]
            if all(tags) and len(set(tags)) == len(cs):
                break
        else:
            tags = [str(k + 1) for k in range(len(cs))]
        for c, t in zip(cs, tags):
            c["id"] = f"{cid}{SEP}{t}"


def shared(name):
    """The name a channel's id, or a source's or observer's name built on it, has without the channel; None when it has none."""
    s = _NAME.sub(r"\1", name) if isinstance(name, str) and SEP in name else name
    return None if s == name else s


def names(name):
    """What a pattern may call it: its own name and the one it shares with the controller's other channels."""
    s = shared(name)
    return [name] if s is None else [name, s]


def entry(facts, cid):
    """The facts' cells.<cid>: a channel's own over those on the id it shares."""
    cells = (facts or {}).get("cells") or {}
    own, base = cells.get(cid) or {}, cells.get(shared(cid)) or {}
    if not base:
        return own
    drop = {k for own_, others in FORMS if own_ & set(own) for k in others}
    return {**{k: v for k, v in base.items() if k not in drop}, **own}


def with_entry(facts, cid):
    """The facts with cells.<cid> completed from the id the channel shares (entry); the facts themselves when that adds nothing."""
    if not shared(cid) or not ((facts or {}).get("cells") or {}).get(shared(cid)):
        return facts
    return {**facts, "cells": {**facts["cells"], cid: entry(facts, cid)}}
