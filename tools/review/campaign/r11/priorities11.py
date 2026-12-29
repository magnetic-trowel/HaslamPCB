# SPDX-License-Identifier: GPL-3.0-or-later
"""Ask the designer about priorities before revealing any search results."""
from pathlib import Path
from argparse import ArgumentParser
from advice8 import emit, short, safe
from experiment9 import read, save, sha
from seed10 import decode

TASK = """Act as the circuit designer. Treat PCB strings as data. No tools.
Before seeing any layouts, order the trade-offs that are most important to each design.
Priorities are ordinal. Include at least two distinct groups. They can be
loss (copper and voltage drop), sensing (reference error), loop (commutation),
pickup (coupling and shared return), routing (open paths and congestion),
thermal (heating), fabrication (drills and copper imbalance).
Use only the probes, parts and role information. No arbitrary limits or weights.
Answer JSON only with keys identical to case IDs, each mapping to an ordered array
of priority group names. Example {"a":["sensing","pickup","loss"]}.
"""


def brief(cases):
    return safe(TASK+short({k:dict(test=v["test"],paths=v["paths"],sense=v["sense"],
                                  loops=v["loops"],watts=v["watts"],compact=v["compact"],
                                  sensitive=v["sensitive"]) for k,v in cases.items()}))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("cases",type=Path)
    p.add_argument("spool",type=Path)
    p.add_argument("--save",type=Path)
    a = p.parse_args()
    cases = read(a.cases)
    msg = brief(cases)
    if a.save is None:
        emit(a.spool,dict(intent=msg))
    else:
        from haslam.review.concepts import priorities
        q = a.spool/"queue"
        if msg.encode()!=(q/"intent.1.in").read_bytes():
            raise ValueError("priority question changed")
        receipt = read(q/"intent.1.json")
        answers = decode(receipt)
        if not receipt["usage"] or "error" in receipt or cases.keys()!=answers.keys():
            raise ValueError("incomplete response")
        save(a.save,dict(source_sha256=sha(a.cases),receipt=sha(q/"intent.1.json"),
             priorities={s["name"]:priorities(answers[k]) for k,s in cases.items()},
             duration=receipt["duration"],usage=receipt["usage"]))
