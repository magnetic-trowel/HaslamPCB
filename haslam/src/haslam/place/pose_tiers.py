# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pose transplant, a diagnostic: which parts a run holds at poses given from outside (a human's).

Never a method: real boards have no human poses. Off unless the joint stages get `--set pose_tier=TIER --set
pose_source=DIR`; without them the placer call is unchanged. It answers which kind of part our placements lose
routability on: hold one class at the human poses, let the placer place the rest, compare the routed boards.

Classes are read from the circuit (haslam.circuit.brief) and part a board's free parts (locked parts are nobody's):

    interface  connectors, debug headers, test points, jumpers the task leaves free (its mechanical connectors are locked)
    power      members of a switching cell, and the switches of a power path
    ic         other parts with >= BIG terminals
    active     other parts with >= 3 terminals
    decap      two-terminal capacitors with a decoupling or bulk role
    passive    every other two-terminal part
    mark       parts with fewer than two terminals (logos, holes): in no tier but `all`

A tier is `none`, `all`, a class or several joined with `+`, or `not-` one of those (every free part but these).

DIR holds one JSON per board, named by board_key and written by tools/research/diagnostics/pose_oracle.py from the
task's human placement, outside the method's sandbox: {"schema": SCHEMA, "poses": {uuid: [x, y, rot, side]}}.
"""
import hashlib
import json
from pathlib import Path

from . import fixed

CLASSES = ("interface", "power", "ic", "active", "decap", "passive")
BIG = 16                # terminals of a large IC
SCHEMA = "haslam-pose-oracle/1"
DECAP_ROLES = ("decoupling", "bulk")


class PoseOracleError(RuntimeError):
    """The held poses cannot be used: the run stops with this reason."""


def terminals(fp):
    """Distinct pad numbers over the part's copper pads (split paste pads and repeated shield pads count once)."""
    return len({str(p.number) for p in fp.pads if p.kind != "np_thru_hole" and str(p.number or "").strip()})


def classes(board, brief):
    """{uuid: class} of the board's free parts."""
    parts = brief["parts"]
    _, freed = fixed.classify(board, with_free=True)
    out = {}
    for fp in board.footprints:
        if fp.locked:
            continue
        p = parts.get(fp.uuid) or {}
        n, role = terminals(fp), p.get("role") or ""
        if n and (p.get("kind") in ("connector", "test_point", "jumper") or fp.uuid in freed):
            c = "interface"
        elif n < 2:
            c = "mark"
        elif role == "power_switch" or any(str(s).startswith("cell:") for s in p.get("structures") or ()):
            c = "power"
        elif n >= BIG:
            c = "ic"
        elif n >= 3:
            c = "active"
        elif p.get("kind") == "capacitor" and (role in DECAP_ROLES or role.startswith(DECAP_ROLES)):
            c = "decap"
        else:
            c = "passive"
        out[fp.uuid] = c
    return out


def tier_uuids(cls, tier):
    """The uuids `tier` holds, of classes(board, brief)."""
    if tier in ("", "none"):
        return set()
    if tier == "all":
        return set(cls)
    neg = tier.startswith("not-")
    names = set(tier.removeprefix("not-").split("+"))
    if names - set(CLASSES):
        raise ValueError(f"unknown pose tier {tier!r} (classes: {', '.join(CLASSES)}; all, none, not-...)")
    return {u for u, c in cls.items() if (c not in names if neg else c in names) and (neg or c != "mark")}


def board_key(board):
    """A board's name in a pose oracle: its footprint uuids (the same in a task's input and its human placement), hashed."""
    return hashlib.sha256("\n".join(sorted(f.uuid for f in board.footprints)).encode()).hexdigest()[:16]


def held_poses(board, opts):
    """{uuid: (x, y, rot, side)} of the parts to hold; empty without a tier."""
    tier = (opts or {}).get("pose_tier") or "none"
    if tier == "none":
        return {}
    if not opts.get("pose_source"):
        raise PoseOracleError(f"pose_tier={tier} needs pose_source=DIR")
    f = Path(opts["pose_source"]) / f"{board_key(board)}.json"
    if not f.is_file():
        raise PoseOracleError(f"pose_tier={tier}: no poses for this board ({f.name}) in {f.parent}")
    o = json.loads(f.read_text())
    if o.get("schema") != SCHEMA:
        raise PoseOracleError(f"pose_tier={tier}: {f.name} is not a {SCHEMA} file")
    from haslam.circuit.brief import build
    held = tier_uuids(classes(board, build(board)), tier)
    if not held:            # the run would repeat the control: say so at once instead
        raise PoseOracleError(f"pose_tier={tier}: empty tier, this board has no such part")
    lost = held - set(o["poses"])
    if lost:
        raise PoseOracleError(f"pose_tier={tier}: {len(lost)} parts have no pose in {f.name}")
    return {u: tuple(o["poses"][u]) for u in held}
