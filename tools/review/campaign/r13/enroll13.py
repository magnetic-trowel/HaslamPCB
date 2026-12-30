# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit sealed R13 inputs independently of any placement or routing result."""

from argparse import ArgumentParser
from pathlib import Path

from corpus.identity9 import distinct, fingerprint, physical
from experiment9 import read, sha
from haslam.board.kicad_file import load
from ports10 import Ports
from sources12 import injections, verify

HERE = Path(__file__).resolve().parent
LOCK = {
    "pins.json": "104511dda36d767b75924c3ce5757726f00025ddfd3a0192667ce0ed83f9b44a",
    "terminals13.json": "21c30aef4c8901c1e60a24a86136afebc28e006a413d127882b1861721872142",
    "sources13.json": "2aa7bd584a994bbdc01af5713c55d0c6248ea7414c154f1bd84eac5cd90059d1",
}


def audit(root):
    for filename, digest in LOCK.items():
        path = (root if filename == "pins.json" else HERE) / filename
        if sha(path) != digest:
            raise ValueError("registration changed: " + filename)
    cases = read(HERE / "terminals13.json")
    sources = read(HERE / "sources13.json")
    jobs = read(root / "public.json")
    pins = verify(root)
    paths = read(root / "inputs.json")
    if (len(jobs) != len(cases) or {j["name"] for j in jobs} != set(pins)
            or set(sources) != set(pins) or set(cases) != {p["source"] for p in pins.values()}):
        raise ValueError("incomplete or duplicated cohort")
    seen = {}
    for job in jobs:
        name = job["name"]
        row = pins[name]
        d = Path(paths[name])
        case = cases[row["source"]]
        if (job["data"] != str(d) or job["seeds"] != row["seeds"]
                or case != read(d / "diagnostic.json") or case["name"] != name):
            raise ValueError("job mismatch")
        start = d / "start.kicad_pcb"
        board = load(start)
        contacts = physical(start)
        graph = fingerprint(contacts)
        distinct(graph, seen)
        seen[name] = dict(name=name, **graph)
        if (graph != row["pins"] or graph != fingerprint(physical(d / "human.kicad_pcb"))
                or board.tracks or board.vias or board.copper):
            raise ValueError("changed reset or human input")
        expected = Ports(board).probe(case)
        expected["loads"], _ = injections(expected["loads"])
        for key, value in expected.items():
            if value != read(d / (key + ".json")):
                raise ValueError("probe drift: " + name)
        for src in sources[name]["sources"]:
            nets = [src["net"], *src["victims"], *src["reference"]]
            if len(set(nets)) != len(nets) or set(nets) - set(contacts.values()):
                raise ValueError("invalid electric probe: " + name)
        print(name, row["movable"], len(board.stackup.copper), len(job["seeds"]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    audit(parser.parse_args().root)
