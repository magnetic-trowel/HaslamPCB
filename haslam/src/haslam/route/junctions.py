# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve a Class/need-width join whose wide round cap fouls a pad.

Session import preserves Freerouting's endpoint and width. At a transition
the cap still sweeps half the *wide* width, even when both continuations
clear the pad. Try the largest legal local width, only on new straight
copper and only after KiCad identifies the offending track.
"""
from collections import Counter, defaultdict
from pathlib import Path
import re

from haslam.board.kicad_file import load
from haslam.drc_items import item_nets
from . import critical_write, drc
from .critical_space import Space, TOL
from .legal_via import BoardVias
from .quantize import NM, fit


def _hits(report):
    return {i.get("uuid") for v in drc.errors(report)
            if v["type"] in ("shorting_items", "clearance", "solder_mask_bridge")
            for i in v.get("items", ()) if i.get("uuid")}


def _signature(items):
    return Counter((v.get("type"), tuple(sorted(i.get("uuid") or str(i.get("pos"))
                                               for i in v.get("items", ())))) for v in items)


def _opens(report, edited):
    # KiCad can report a different end of the same island between two
    # identical refills. Compare counts by net on untouched copper. For
    # edited or unidentified nets require the same actual endpoint pair.
    keys = Counter()
    for pair in report.get("unconnected_items", []):
        ends = [item_nets(i.get("description")) for i in pair.get("items", [])]
        if len(ends) == 2 and ends[0] == ends[1] and ends[0] and ends[0][0] not in edited:
            keys[ends[0][0]] += 1
        else:
            keys.update(_signature([pair]))
    return keys


def improved(old, new, edited):
    """The change may only remove errors. Refuse truncated open lists."""
    for report in (old, new):
        opens = report.get("unconnected_items", [])
        if len(opens) >= drc.DRC_UNCONNECTED_CAP or drc.summary(report)["unconnected"] != len(opens):
            return False
    return (_signature(drc.errors(new)) < _signature(drc.errors(old)) and
            _opens(new, edited) <= _opens(old, edited))


def _widths(tracks, ids, plan, space, rules):
    ends = defaultdict(list)
    for t in tracks:
        for point in (t.start, t.end):
            ends[t.net, t.layer, tuple(point)].append(t.width)
    for t in tracks:
        need = plan.current_nets.get(t.net)
        if t.uuid not in ids or t.locked or t.mid or not need:
            continue
        rc = plan.classes.get(plan.net_class.get(t.net))
        if rc is None or t.layer not in rc.limits:
            continue
        joins = [pt for pt in (t.start, t.end) if min(ends[t.net, t.layer, tuple(pt)]) < t.width]
        if not joins:
            continue
        # Check the round cap itself, not an unrelated mid-run conflict.
        if not any(getattr(it, "kind", None) == "pad" and gap < required
                   for pt in joins for it, gap, required in space.track_violations(
                       t.net, t.layer, t.width, pt, pt)):
            continue
        _, lo, hi = rules.track(t.net, t.layer)
        cmin, cmax = rc.limits[t.layer]
        lower = max(need, lo or 0, cmin or 0, plan.min_width)
        upper = min(w for w in (hi, cmax, t.width) if w is not None)
        for it, gap, required in space.track_violations(t.net, t.layer, t.width, t.start, t.end):
            # Spoke corridors reserve routing space. Narrowing an existing
            # segment cannot newly enter one. Refills still have to pass.
            if getattr(it, "kind", None) != "corridor":
                upper = min(upper, t.width + 2 * (gap - required - TOL))
        width = fit(upper, lower, upper, q=NM)
        if width and lower <= width <= upper + 1e-10 and width < t.width:
            yield t.uuid, dict(net=t.net, before=t.width, width=width, minimum=lower)


def propose(original, current, staged, dest, report, info, plan, fixed):
    ids = _hits(report) - fixed
    if not ids or not plan.current_nets:
        return {}
    ids.difference_update(r["uuid"] for r in critical_write.routing(original))
    text = Path(current).read_bytes().decode("utf-8")
    segments = [r for r in critical_write.routing(text) if r["kind"] == "segment"
                and not r["locked"] and r["uuid"] in ids]
    if not segments:
        return {}
    b = load(str(staged))
    changes = dict(_widths(b.tracks, {s["uuid"] for s in segments}, plan,
                           Space(b, info, plan=plan), BoardVias.of(b, staged)))
    if not changes:
        return {}
    # Retain every other byte, including locks, UUIDs and the original
    # coordinates. Never reconstruct copper from rounded DSN coordinates.
    for r in reversed(segments):
        if r["uuid"] in changes:
            a, b = r["start"], r["end"]
            replacement = "(width %.6f)" % changes[r["uuid"]]["width"]
            block, count = re.subn(r"\(width\s+[0-9.eE+-]+\)", replacement, text[a:b])
            if count != 1:
                return {}
            text = text[:a] + block + text[b:]
    Path(dest).write_bytes(text.encode("utf-8"))
    return changes
