# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit source parity and exclude prior circuits before scoring any layout.

A board name or file checksum alone cannot detect a reroute or a fork.
Fingerprint physical pin groups, then run reference- and net-name-independent
color refinement, both pin-aware and unlabeled. A collision is an exclusion,
never proof of identical circuits. No placement or tracks enter these checks.
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree as XML

from haslam.board.kicad_file import load


def stable(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def contacts(board):
    groups = defaultdict(set)
    for fp in board.footprints:
        for pad in fp.pads:
            if not pad.net:
                continue
            if not pad.number:
                raise ValueError(f"connected unnumbered contact on {fp.ref}")
            groups[fp.ref, pad.number].add(pad.net)
    return {k: only(v) for k,v in groups.items()}


def only(items):
    item, = items
    return item


def physical(path):
    """Some historic references are original Eagle XML under a KiCad suffix."""
    if path.read_bytes().lstrip().startswith(b"<"):
        signals = XML.parse(path).find("drawing/board/signals")
        if signals is None:
            raise ValueError("not a supported Eagle design")
        return {(p.get("element"),p.get("pad")):net.get("name")
                for net in signals.findall("signal") for p in net.findall("contactref")}
    return contacts(load(path))


def partition(terms):
    nets = defaultdict(list)
    for pin,net in terms.items():
        nets[net].append(pin)
    return sorted(sorted(group) for group in nets.values())


def graph(terms, pin_aware):
    """A conservative bipartite topology screen. Ignore singleton and NC nets."""
    neighbors = defaultdict(list)
    color = {}
    for index,pins in enumerate(partition(terms)):
        if len(pins)<2:
            continue
        wire = ("wire",index)
        color[wire] = "net"
        for ref,pin in pins:
            part = ("part",ref)
            kind = re.sub(r"\d+$","",ref.upper())
            color[part] = kind if pin_aware else "component"
            role = pin if pin_aware and kind not in ("R","C","L","FB") else ""
            neighbors[part].append((wire,role))
            neighbors[wire].append((part,role))
    for _ in range(8):
        color = {v:stable([label, sorted((port,color[w]) for w,port in neighbors[v])])
                 for v,label in color.items()}
    return stable(sorted(color.values()))


def fingerprint(terms):
    if not terms:
        raise ValueError("empty design")
    return dict(pin_groups=stable(partition(terms)), pinned_graph=graph(terms,True),
                topology=graph(terms,False))


def compare(sheet, board):
    """Check the export against actual reference IDs, footprints and all supplied terminals."""
    tree = XML.parse(sheet)
    symbols = tree.findall("components/comp")
    parts = {s.get("ref"):s for s in symbols}
    devices = [fp for fp in board.footprints if fp.path]
    refs = {fp.ref:fp for fp in devices}
    if len(symbols)!=len(parts) or len(refs)!=len(devices):
        raise ValueError("duplicate symbol or device")
    terms = {}
    functions = {}
    for net in tree.findall("nets/net"):
        for node in net.findall("node"):
            key = (node.get("ref"),node.get("pin"))
            if key in terms:
                raise ValueError("duplicate source pin")
            terms[key] = net.get("name")
            functions[key] = node.get("pinfunction") or ""
    bp = contacts(board)
    if partition(terms) != partition(bp):
        raise ValueError("XML and physical terminal groups disagree")
    if parts.keys() != refs.keys():
        raise ValueError("XML and layout component sets differ")
    for ref,fp in refs.items():
        s = parts[ref]
        if fp.path.rsplit("/",1)[-1] not in s.findtext("tstamps").split():
            raise ValueError(f"instance mismatch for {ref}")
        if fp.lib_id != s.findtext("footprint") or fp.value != s.findtext("value"):
            raise ValueError(f"value or footprint mismatch for {ref}")
    absent = []
    repeated = defaultdict(int)
    for fp in board.footprints:
        for p in fp.pads:
            if not p.net:
                continue
            k = (fp.ref,p.number)
            repeated[k]+=1
            name = functions[k]
            if name and not p.pinfunction:
                absent.append(k)
            if p.pinfunction and p.pinfunction not in {name,name.removesuffix("_"+p.number)}:
                raise ValueError(f"pin function mismatch at {k}")
    return dict(**fingerprint(bp), devices=len(refs), terminals=len(bp), nets=len(set(bp.values())),
                absent_board_functions=sorted(set(absent)), repeated_contacts=sorted(k for k,v in repeated.items() if v>1),
                renamed_nets=sorted(set((v,bp[k]) for k,v in terms.items() if v!=bp[k])))


def historic_boards(cache):
    """All prior campaign reference layouts, including screened-out cases."""
    patterns = ("editorR7/sources/*.kicad_pcb", "review1/native/*.kicad_pcb",
                "review-extra/inputs/*.kicad_pcb", "review-rf5/inputs/*.kicad_pcb",
                "r8verify/scan/inputs/*.kicad_pcb", "r8verify/scan/*/human.kicad_pcb",
                "editorR8/data/*/human.kicad_pcb", "editorR8/local/data/*/human.kicad_pcb",
                "n27/*/source/*.kicad_pcb")
    for pattern in patterns:
        for path in sorted(cache.glob(pattern)):
            label = path.parent.name if path.stem=="human" else path.stem
            yield label,path


def historical(cache, required):
    # Mixes native, original and KiCad-imported versions of the same boards.
    history = {}
    identities = set()
    labels = set()
    for label,path in historic_boards(cache):
        labels.add(label)
        file_hash = sha256(path.read_bytes()).hexdigest()
        if file_hash in identities:
            continue
        history[file_hash] = dict(name=label, **fingerprint(physical(path)))
        identities.add(file_hash)
    if required-labels:
        raise ValueError(f"incomplete previous controls {sorted(required-labels)}")
    return history


def verify_history(history,required):
    """The public exclusion file and regenerated archive share one digest schema."""
    fields = {"name","pin_groups","pinned_graph","topology"}
    if not isinstance(history,dict) or not history:
        raise ValueError("empty prior history")
    for key,row in history.items():
        if (not isinstance(row,dict) or set(row)!=fields or
                not isinstance(row["name"],str) or not row["name"]):
            raise ValueError("invalid prior descriptor")
        for value in (key,row["pin_groups"],row["pinned_graph"],row["topology"]):
            if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{64}",value):
                raise ValueError("invalid historical digest")
    if not required <= {r["name"] for r in history.values()}:
        raise ValueError("missing historic entries")
    return history


def distinct(case, history):
    for record in history.values():
        for key in ("pin_groups","pinned_graph","topology"):
            if case[key]==record[key]:
                raise ValueError(f'{key} matches {record["name"]}')
