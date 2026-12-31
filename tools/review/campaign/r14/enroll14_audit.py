# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify a sealed R14 panel and held-only DRC without reading any authored layouts."""
from pathlib import Path
import sys

from corpus.identity9 import distinct, fingerprint, physical
from experiment9 import read, sha
from haslam.board.kicad_file import load
from ports10 import Ports
from sources12 import injections, verify


def audit(enroll, held):
    pins = verify(enroll)
    here = Path(__file__).parent
    for path, digest in [
        (enroll/"pins.json", "f65ec62c892b20b5c7cdf9a911d54584ca4d23d7fa28203fe47f280a3da6d1fe"),
        (here/"terminals14.json", "8777367d1610a25faf9ade6bb2eca60c33cd3f7ce98637831e47b51bcba4ea9b"),
        (here/"sources14.json", "0b29fd99b728930378fdd31b7657e6ae191b9ad5fe8d13cd4329d208d83a9a65"),
    ]:
        if sha(path) != digest:
            raise ValueError("registration changed")
    terminals = read(here/"terminals14.json")
    sources = read(here/"sources14.json")
    public = read(enroll/"public.json")
    history = {}
    if len(public) != len(pins) or {job["name"] for job in public} != pins.keys():
        raise ValueError("incomplete job list")
    for job in public:
        name = job["name"]
        plan = pins[name]
        d = enroll/"data"/name
        path = d/"start.kicad_pcb"
        spec = terminals[plan["source"]]
        if (Path(job["data"]).resolve() != d.resolve() or job["seeds"] != spec["seeds"]
                or read(d/"diagnostic.json") != spec or spec["name"] != name):
            raise ValueError("different job")
        actual = physical(path)
        graph = fingerprint(actual)
        distinct(graph, history)
        history[name] = dict(name=name, **graph)
        if graph != plan["pins"] or graph != fingerprint(physical(d/"human.kicad_pcb")):
            raise ValueError("pin mismatch")
        b = load(path)
        expected = Ports(b).probe(spec)
        expected["loads"], _ = injections(expected["loads"])
        if any(value != read(d/(key+".json")) for key,value in expected.items()):
            raise ValueError("changed probe")
        for q in sources[name]["sources"]:
            nets = [q["net"], *q["victims"], *q["reference"]]
            if len(nets) != len(set(nets)) or set(nets)-set(actual.values()):
                raise ValueError("invalid source")
        if any(v["severity"] == "error" for v in read(held/name/"drc.json")["violations"]):
            raise ValueError("native held-assembly violation")
        print(name, plan["movable"], len(b.stackup.copper), len(job["seeds"]))


if __name__ == "__main__":
    audit(*map(Path, sys.argv[1:]))
