# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate all independent sources, returns, observations and closures."""
from __future__ import annotations

from collections import Counter, defaultdict
import math
from pathlib import Path

import cold8
import matrix9
from haslam.em import thermal

from lock10 import read


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def inputs(folder, board):
    base = Path(folder)
    checks, roles, loads = (read(base/(x+".json")) for x in ("checks", "roles", "loads"))
    cold8.validate(loads, [], roles, board)
    inventory = defaultdict(list)
    for i, fp in enumerate(board.footprints):
        for pad in fp.pads:
            if pad.net and pad.kind != "np_thru_hole":
                inventory[f"{fp.ref}.{pad.number}"].append((i, pad))
    pins = {}
    def terminal(n, p):
        if len(inventory[p]) != 1 or inventory[p][0][1].net != n:
            raise ValueError("unknown or ambiguous contact "+p+" on "+n)
        pins[p] = n
        return inventory[p][0]
    for net, row in loads.items():
        for token in row:
            terminal(net, token)
    if sum(map(len, loads.values())) != len(pins):
        raise ValueError("a loaded contact occurs on two nets")
    sense = checks.get("sense", {})
    for name, spec in sense.items():
        n, a, b = (spec[k] for k in ("net", "positive", "negative"))
        if n not in loads or a == b:
            raise ValueError("sense requires distinct contacts on a loaded net")
        terminal(n, a)
        terminal(n, b)
    closed = {}
    loops = checks.get("loops", {})
    for name, spec in loops.items():
        layers = spec.get("contact_layers", {})
        assumed, contacts, unresolved = set(), set(), set()
        for key in ("drive", "receiver"):
            if key == "receiver" and key not in spec:
                continue
            legs = spec[key]
            if not legs or not isinstance(legs, list):
                raise ValueError("missing loop legs")
            cold8.validate(loads, legs, roles, board)
            for leg, nxt in zip(legs, legs[1:]+legs[:1]):
                net, a, b = leg
                for t in (a, b):
                    contacts.add(t)
                    _, pad = terminal(net, t)
                    copper = set(pad.layers) & set(board.stackup.copper)
                    if t in layers and layers[t] not in copper:
                        raise ValueError("package contact outside pad layers")
                    if t not in layers and len(copper) != 1:
                        unresolved.add(t)
                if terminal(net, b)[0] != terminal(nxt[0], nxt[1])[0]:
                    assumed.add((b, nxt[1]))
        if layers.keys() - contacts:
            raise ValueError("unused package layer declaration")
        known = set(map(tuple, spec.get("external_links", [])))
        if known - assumed:
            raise ValueError("unused or reversed external link")
        for k in ("current_A", "di_dt_A_per_s"):
            if k in spec and not number(spec[k]):
                raise ValueError("invalid loop scale")
        closed[name] = dict(missing_layers=sorted(unresolved),
                            undeclared_external_links=sorted(assumed-known),
                            complete=not unresolved and known == assumed)
    cfg = dict(loads=loads, sense=sense, loops=loops, pins=pins, closure=closed,
               compact=roles.get("compact", []), drives={}, points={},
               observations={}, operating=None, switching=None)
    sw = base/"switching.json"
    if sw.exists():
        op = read(base/"operating.json")
        switch = read(sw)
        if not isinstance(op, dict) or not op:
            raise ValueError("missing operating evidence")
        for key in ("V_in_V", "V_out_V", "I_in_A", "I_out_A"):
            if key in op and not number(op[key]):
                raise ValueError("non-numeric operating value "+key)
        for key in ("vin", "vout", "ground"):
            if key in op and op[key] not in board.nets:
                raise ValueError("unknown operating rail "+key)
        if "controller" in op and sum(f.ref == op["controller"] for f in board.footprints) != 1:
            raise ValueError("missing or ambiguous operating controller")
        if checks.get("switching", switch) != switch or not switch.get("nodes"):
            raise ValueError("missing or conflicting switching evidence")
        if switch["schema"] != "haslam.review.switching/1":
            raise ValueError("unknown switching schema")
        cfg.update(operating=op, switching=switch)
        points = cfg["points"]
        for net, evidence in switch["nodes"].items():
            loop = evidence["drive"]
            if not evidence["assumptions"] or not evidence["source"] or loop not in loops:
                raise ValueError("switch drive or provenance missing")
            if net not in board.nets or net not in cfg["compact"]:
                raise ValueError("missing active switch node")
            cfg["drives"][net] = loop
            for c in evidence["corners"]:
                keys = ("frequency_Hz", "swing_V", "rise_s", "fall_s", "current_A", "duty")
                if (not isinstance(c["name"], str) or not c["name"] or
                        not all(number(c[k]) and c[k] > 0 for k in keys) or
                        c["frequency_Hz"]*(c["rise_s"] + c["fall_s"])/2 > min(c["duty"], 1-c["duty"])):
                    raise ValueError("invalid switching corner")
                p = points.setdefault(c["name"], {})
                if net in p:
                    raise ValueError("duplicate switching corner")
                p[net] = c
        if "nominal" not in points or any(set(p) != set(cfg["drives"]) for p in points.values()):
            raise ValueError("each corner must identify every switch")
        if "switch" in op:
            if op["switch"] not in points["nominal"]:
                raise ValueError("unknown operating switch")
            declared = points["nominal"][op["switch"]]
            for key in ("frequency_Hz", "swing_V", "current_A", "duty", "rise_s", "fall_s"):
                if key in op and (not number(op[key]) or op[key] != declared[key]):
                    raise ValueError("conflicting nominal switch field "+key)
        if len(set(cfg["drives"].values())) != len(cfg["drives"]):
            raise ValueError("one loop shared by multiple phases needs explicit phasing")
    if (base/"observations.json").exists():
        obs = matrix9.specification(base/"observations.json", cfg["drives"])
        if set(obs.get("followers", []) + obs.get("victims", [])) - board.nets.keys():
            raise ValueError("unknown observer")
        cfg["observations"] = obs
    path = base/"thermal.json"
    th = (read(path) if path.is_file() else
          dict(source="HaslamPCB comparison assumptions", h_W_m2K=thermal.H_AIR, ambient_C=25.,
               part_W={}, assumptions=["Two exposed faces in still air", "Copper heating only"]))
    if (not th.get("source") or not th.get("assumptions") or not number(th["ambient_C"])
            or not number(th["h_W_m2K"]) or th["h_W_m2K"] <= 0):
        raise ValueError("invalid thermal inputs")
    refs = Counter(f.ref for f in board.footprints)
    for ref, watts in th.get("part_W", {}).items():
        if refs[ref] != 1 or not number(watts) or watts < 0:
            raise ValueError("unknown thermal contact or invalid dissipation")
    cfg.update(thermal=th)
    return cfg
