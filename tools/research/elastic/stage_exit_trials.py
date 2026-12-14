# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare one exit alternative at a time to a root and its matched release."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import time

from haslam.elastic import stages
from haslam.elastic.__main__ import DEFAULT_GROUND
from haslam.stage import host_feeds


def _boundary(m):
    def key(port):
        return (port["net"], port.get("current_A"), port.get("design_current_A"))
    return (Path(m["source"]["board"]).resolve(), host_feeds.signature([m]),
            Counter(map(key, m["ports"])),
            Counter((e["net"], e["port"].get("current_A"), e["port"].get("design_current_A")) for e in m["escapes"]))


def _trial(board, modules, seed):
    design, score = stages._board_trial(str(board), deepcopy(modules), seed, DEFAULT_GROUND, True)
    actual = [design.bodies[i].stage for i in stages.stage_bodies(design)]
    def identity(m):
        return m["name"], m["variant"], tuple(sorted(m["cells"]))
    if (Counter(map(identity, actual)) != Counter(map(identity, modules))
            or any(m.get("dropped") or (m.get("interface") or {}).get("missing") for m in actual)):
        raise ValueError("missing stage, variant or interface")
    return score


def compare(board, modules, index, variants, *, seed):
    """Keep every arm, including failed imports. No placement authorizes routing.

    board is a common prepared Elastic input. modules are the root set.
    variants maps labels to complete replacements for modules[index].
    Other modules remain held, including in the release control.
    """
    if not 0 <= index < len(modules) or len({m["name"] for m in modules}) != len(modules):
        raise ValueError("invalid module selection")
    if {"root", "release"}.intersection(variants):
        raise ValueError("reserved arm name")
    root = list(map(host_feeds.tagged, modules))
    target = _boundary(root[index])
    rows = {}
    for name, candidate in [("release", None), ("root", root[index]), *variants.items()]:
        start = time.monotonic()
        row = rows[name] = {}
        try:
            held = root.copy()
            if name == "release":
                held.pop(index)
            else:
                if (not candidate or not candidate.get("interface_complete")
                        or candidate.get("verification") != "isolated_refill"
                        or _boundary(candidate) != target):
                    raise ValueError("incomplete or changed exit contract")
                held[index] = host_feeds.tagged(candidate)
                row["ports"] = deepcopy(candidate["ports"])
            row["held"] = {m["name"]: m["variant"] for m in held}
            row["scores"] = _trial(board, held, seed)
        except Exception as exc:
            row["failure"] = f"{type(exc).__name__}: {exc}"
        row["seconds"] = time.monotonic() - start
    for name, row in rows.items():
        if "scores" in row:
            for ref in ("root", "release"):
                if ref != name and "scores" in rows[ref]:
                    row["delta_"+ref] = {k: row["scores"][k] - rows[ref]["scores"][k]
                                          for k in ("violations", "unrouted", "overflow_mm", "routing_mm")}
    return dict(seed=seed, stage=root[index]["name"], arms=rows, verified=False)
