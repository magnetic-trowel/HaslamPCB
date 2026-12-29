# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The intent file: what belongs together, what serves what, what is precious, what a chip draws. No coordinates, no weights.

One statement per line, `#` starts a comment, several cases on one line are separated by `/` or `,`.
  block NAME: U1 C1 C2          parts that belong together, the first is the centre
  at NAME: north-east           rough region of a block or part: north south east west middle and their combinations
  flow: J1 > F1 > U1            power or signal goes this way without turning back (parts or pins)
  cap C1 at U1.3, C2 at U1.7    this capacitor serves this pin
  near: R1 R2 U1.4 / D2 J1.6    these parts close to that pin or larger part
  apart: L1 U2 / Y1 J1          keep a distance
  precious: SW FB Y1.1          nets (or the net at a pin) that must be short, uncrossed and on the front
  edge: D1 / J2 west            wants to sit at a board edge
  repeat: NAME1 NAME2           the same circuit several times: the same arrangement
  label: J1 'GND|3V3'           belongs beside this text already printed on the board
  back: JP1                     may go to the back only
  clocked: U1 / U2 20mA 1MHz    chips with a clocked core; its step of current at a clock edge and the clock, only if a source states them
  carries: 0.7A J1 > F1 > U1    this current runs from part to part; `carries: VIN 0.7A F1 > U1` names the net where they share several
  quiet: U2                     an unclocked chip that takes microamperes: supervisor, reference, sensor
  unclocked: U3 U4              chips without one (regulator, comparator, sensor, slow logic)
"""
import re
from collections import namedtuple

from .design import DesignError
from .power import carried

Intent = namedtuple("Intent", "blocks at flow caps near apart precious edge repeat label back facts carries quiet")
COMPASS = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0), "middle": (0, 0)}


def region(words):
    v = [COMPASS.get(w) for w in re.split(r"[-\s]+", words.strip())]
    if None in v:
        raise ValueError(f"region '{words}': use {' '.join(COMPASS)}")
    return tuple(max(-1, min(1, sum(a[k] for a in v))) for k in (0, 1))


def chips(board):
    """The parts that may switch current of their own: active ones with a supply and a ground pin."""
    return [r for r, p in board.parts.items() if re.match(r"(U|IC)\d", r) and any(q["net"] == board.ground for q in p.pads)]


def read(path, board):
    """The Intent; raises DesignError with every fault found, so that one round of corrections is enough."""
    out, faults = Intent({}, {}, [], [], [], [], [], {}, [], [], [], {}, {}, []), []

    def item(t):
        ref, _, n = t.partition(".")
        if ref not in board.parts:
            raise ValueError(f"no part {ref}")
        if n and not any(p["num"] == n for p in board.parts[ref].pads):
            raise ValueError(f"{ref} has no pad {n}")
        return t

    def net_at(t):
        ref, _, n = t.partition(".")
        return next(p["net"] for p in board.parts[ref].pads if p["num"] == n)

    def net(t):
        ref, dot, n = t.partition(".")
        if dot and ref in board.parts:
            return net_at(item(t))
        found = [k for k in board.routable() if k == t] or [k for k in board.routable() if k.split("/")[-1] == t]
        if len(found) != 1:
            raise ValueError(f"net {t}: {'unknown' if not found else 'ambiguous: ' + ' '.join(found)}")
        return found[0]

    def one(key, name, rest):
        groups = [g.split() for g in re.split(r"[/,]" if key != "precious" else r"[,]", rest) if g.split()]
        if key == "block":
            out.blocks[name] = [item(t) for t in rest.split()]
        elif key == "at":
            if name not in out.blocks and name not in board.parts:
                raise ValueError(f"no block or part {name}")
            out.at[name] = region(rest)
        elif key == "flow":
            out.flow.append([item(t.strip()) for t in rest.split(">")])
        elif key == "cap":
            for g in groups:
                if len(g) != 3 or g[1] != "at":
                    raise ValueError(f"cap: '{' '.join(g)}' should read 'C1 at U1.3'")
                item(g[0]), item(g[2])
                if "." not in g[2] or net_at(g[2]) not in [p["net"] for p in board.parts[g[0]].pads]:
                    raise ValueError(f"cap: {g[0]} has no pad on the net of {g[2]}")
                out.caps.append((g[0], g[2]))
        elif key == "near":
            for g in groups:
                def big(t):
                    p = board.parts[item(t).split(".")[0]]
                    return "." in t or p.locked or len(p.pads) > 2
                targets = [t for t in g[1:] if big(t)] or g[-1:]
                out.near.extend((a, t) for a in g if a not in targets for t in targets if item(a))
        elif key == "apart":
            for g in groups:
                out.apart.extend((item(g[0]), item(t)) for t in g[1:])
        elif key == "precious":
            out.precious.extend(net(t) for t in rest.replace(",", " ").split())
        elif key == "edge":
            for g in groups:
                out.edge[item(g[0])] = region(g[1]) if len(g) > 1 else None
        elif key == "repeat":
            names = rest.split()
            shapes = [[len(board.parts[r].pads) for r in out.blocks[n]] for n in names]
            if any(s != shapes[0] for s in shapes):
                raise ValueError("repeat: the blocks must list the same parts in the same order")
            out.repeat.append(names)
        elif key == "label":
            for ref, text in re.findall(r"(\S+)\s+'([^']*)'", rest):
                item(ref)
                found = [t for t in board.texts if text in t["text"]]
                if not found:
                    raise ValueError(f"no printed text '{text}'")
                out.label.append((ref, found[0]["x"], found[0]["y"]))
        elif key == "unclocked":
            out.facts.update((item(t), {"core": False}) for t in rest.replace("/", " ").replace(",", " ").split())
        elif key == "clocked":
            for ref, amps, hertz in re.findall(r"([A-Za-z]+\d\S*)(?:\s+([\d.]+\s*m?A)\b)?(?:\s+([\d.]+\s*[kM]?Hz))?", rest):
                scale = lambda v: float(re.match(r"[\d.]+", v)[0]) * {"m": 1e-3, "k": 1e3, "M": 1e6}.get(re.sub(r"[\d.\s]", "", v)[0], 1)
                out.facts[item(ref)] = {**({"core_I_A": scale(amps)} if amps else {}), **({"core_f_Hz": scale(hertz)} if hertz else {})}
        elif key == "carries":
            m = re.match(r"(?:(\S+)\s+)?([\d.]+)\s*(m?)A\s+(.*)", rest)
            if not m:
                raise ValueError("carries: should read '0.7A J1 > F1 > U1'")
            chain = [item(t.strip()).split(".")[0] for t in m[4].split(">")]
            for n, pads in carried(board, float(m[2]) * (0.001 if m[3] else 1), chain, m[1] and net(m[1])).items():
                for k, a in pads.items():
                    out.carries.setdefault(n, {})[k] = out.carries.get(n, {}).get(k, 0) + a
        elif key == "quiet":
            out.quiet.extend(item(t) for t in rest.split())
            out.facts.update((t, {"core": False}) for t in out.quiet)
        elif key == "back":
            out.back.extend(item(t) for t in rest.split())
        else:
            raise ValueError(f"unknown word '{key}'")
    for i, line in enumerate(open(path, encoding="utf-8"), 1):
        line = re.sub(r"#.*", "", line).strip()
        if not line:
            continue
        m = re.match(r"(block|at)\s+(\S+)\s*:\s*(.*)|(cap)()\s+(.*)|(\w+)()\s*:\s*(.*)", line)
        try:
            if not m:
                raise ValueError("not understood")
            one(*[g for g in m.groups() if g is not None])
        except (ValueError, KeyError) as e:
            faults.append(f"line {i}: {e}: {line}")
    silent = [r for r in chips(board) if r not in out.facts]
    if silent and not faults:
        faults.append(f"say of each of these chips whether its core is clocked (clocked: .. / unclocked: ..): {' '.join(silent)}")
    if faults:
        raise DesignError("intent\n  " + "\n  ".join(faults))
    return out
