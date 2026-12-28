# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify schematic provenance and disjointness before inspecting routed results."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path

from contracts import CASES, read


def assert_equal(value, expected, context):
    if value != expected:
        raise ValueError(f"{context} differs")


def validate(directory):
    from haslam.board.kicad_file import load
    from identity9 import contacts, fingerprint

    circuit = read(directory/"netlist.json")
    start = directory/"start.kicad_pcb"
    board = load(start)
    if board.tracks or board.vias:
        raise ValueError("seed includes routed copper")
    source = read(directory/"provenance.json")
    assert_equal(sha256(json.dumps(circuit,sort_keys=True).encode()).hexdigest(),
                 source["netlist_sha256"],"frozen netlist")
    assert_equal(CASES[directory.name].prompt_blob, source["prompt_blob"], "request")
    assert_equal(source["human"],False,"human reference flag")
    assert_equal(read(directory/"findings.json")["status"]["ok"],True,"synthesis gate")
    assert_equal({fp.ref for fp in board.footprints if fp.locked}, set(read(directory/"fixed.json")),
                 "mechanical anchors")
    actual = contacts(board)
    expected = {(r, str(pin)): n["name"] for n in circuit["nets"] for r,pin in n["nodes"]}
    floated = {(p["ref"],num) for p in circuit["parts"] for num,k in p["pins"].items() if k["nc"]}
    for terminal in floated:
        name = actual.get(terminal, "")
        if not name.startswith("unconnected-(") or Counter(actual.values())[name] != 1:
            raise ValueError("no-connect terminal acquired another connection")
    assert_equal(set(actual), set(expected) | floated, "pad identities")
    assert_equal({k:actual[k] for k in expected},expected,"pin-level connectivity")
    assert_equal({fp.ref:(fp.value,fp.lib_id) for fp in board.footprints},
                 {p["ref"]:(p["value"],p["footprint"]) for p in circuit["parts"]}, "parts")
    pads = {ref+"."+num:net for (ref,num),net in actual.items()}
    loads = read(directory/"loads.json")
    for net, injections in loads.items():
        if not math.isclose(math.fsum(injections.values()),0,abs_tol=1e-12):
            raise ValueError(f"unbalanced DC probe {net}")
        for pin in injections:
            assert_equal(pads[pin],net,"DC pin")
    drive = read(directory/"checks.json")["loops"]["bypass"]["drive"]
    assert_equal(read(directory/"plan.json")["drive"],drive,"drive consistency")
    for net,a,b in drive:
        assert_equal((pads[a],pads[b]),(net,net),"loop endpoints")
    roles = read(directory/"roles.json")
    if not set(roles["compact"]+roles["preserve_nets"]) <= set(pads.values()):
        raise ValueError("missing role net")
    return dict(name=directory.name, controller=CASES[directory.name].part,
                split=CASES[directory.name].split, parts=len(board.footprints),
                terminal_count=len(expected), no_connects=len(floated), **fingerprint(actual))


def audit(data, history, names):
    from identity9 import distinct

    if not history:
        raise ValueError("history and current corpus comparison set required")
    records = {}
    history = dict(history)
    for name in names:
        rec = validate(data/name)
        distinct(rec, history)
        history["brief/"+name] = records[name] = rec
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("history_and_corpus", type=Path)
    parser.add_argument("fixtures", nargs="+", choices=tuple(CASES))
    args = parser.parse_args()
    cases = read(args.history_and_corpus)
    print(json.dumps(dict(compared_with_records=len(cases),
                          fixtures=audit(args.data,cases,args.fixtures)),indent=1,sort_keys=True))


if __name__ == "__main__":
    main()
