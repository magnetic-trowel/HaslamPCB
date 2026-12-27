# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover pin functions lost in EAGLE XML to KiCad PCB import.

A device connects schematic gates to package pads. A connected pad needs
agreement between schematic pinref, EAGLE signal and imported copper.
"""
from collections import defaultdict
import json
import re
from xml.etree import ElementTree

from . import sexpr


def _unique(rows, key):
    result={}
    for row in rows:
        name=key(row)
        if name in result:
            raise ValueError("duplicate EAGLE binding "+str(name))
        result[name]=row
    return result


def source_pins(board,schematic):
    brd=ElementTree.parse(board).find("drawing/board")
    sch=ElementTree.parse(schematic).find("drawing/schematic")
    if brd is None or sch is None:
        raise ValueError("expected EAGLE XML board and schematic")
    parts=_unique(sch.findall("parts/part"),lambda x:x.get("name"))
    devices=_unique(((lib.get("name"),ds.get("name"),dev)
                     for lib in sch.findall("libraries/library")
                     for ds in lib.findall("devicesets/deviceset")
                     for dev in ds.findall("devices/device")),
                    lambda x:(x[0],x[1],x[2].get("name","")))
    def bind(nodes,tag,keys):
        result={}
        for node in nodes:
            net=node.attrib["name"]
            for link in node.findall(tag):
                k=tuple(link.attrib[t] for t in keys)
                if result.setdefault(k,net)!=net:
                    raise ValueError("multiple EAGLE nets for "+str(k))
        return result
    signals=bind(brd.findall("signals/signal"),"contactref",("element","pad"))
    names=bind(sch.findall("sheets/sheet/nets/net"),"segment/pinref",("part","gate","pin"))
    elements=_unique(brd.findall("elements/element"),lambda x:x.attrib["name"])
    pins={}
    for ref,item in elements.items():
        if ref not in parts:
            continue  # mechanical or board-only symbol
        part=parts[ref]
        key=part.get("library"),part.get("deviceset"),part.get("device","")
        if key not in devices:
            raise ValueError("missing EAGLE device for "+ref)
        dev=devices[key][2]
        if dev.get("package")!=item.get("package") or key[0]!=item.get("library"):
            raise ValueError("mismatched EAGLE package "+ref)
        for connect in dev.findall("connects/connect"):
            pin=connect.attrib["pin"]
            link=names.get((ref,connect.attrib["gate"],pin))
            for pad in connect.attrib["pad"].split():
                net=signals.get((ref,pad))
                if not net:
                    continue
                if link!=net:
                    raise ValueError("schematic and board disagree on "+ref+"."+pad)
                if pins.setdefault((ref,pad),(pin,net))!=(pin,net):
                    raise ValueError("ambiguous logical pin "+ref+"."+pad)
    return pins


def annotate(text,pins):
    """Insert only pinfunction fields, retaining all original geometry and IDs."""
    from haslam.route.critical_write import _blocks
    edits=[]
    seen=set()
    for _,a,b in _blocks(text,("footprint",)):
        block=text[a:b]
        fp=sexpr.parse(block)
        ref,=[p[2] for p in sexpr.kids(fp,"property") if p[1]=="Reference"]
        for start in re.finditer(r"(?m)^\s*\(pad\s",block):
            i=block.index("(",start.start())
            end=sexpr.block_end(block,i)
            pad=sexpr.parse(block[i:end])
            key=ref,pad[1]
            if key not in pins:
                continue
            label,net=pins[key]
            connection=sexpr.first(pad,"net")
            if not connection or connection[-1]!=net:
                raise ValueError("changed imported net "+str(key))
            old=sexpr.value(pad,"pinfunction")
            if old is not None and old!=label:
                raise ValueError("conflicting imported pin "+str(key))
            seen.add(key)
            if old is None:
                edits.append((a+end-1," (pinfunction "+json.dumps(label,ensure_ascii=False)+")"))
    if seen!=pins.keys():
        raise ValueError("unbound imported pads "+str(sorted(pins.keys()-seen)[:3]))
    for offset,extra in reversed(edits):
        text=text[:offset]+extra+text[offset:]
    return text


def reference(pins):
    """Use only physical XML connections for the independent pair list."""
    inductors=defaultdict(set)
    for (ref,_),(_,net) in pins.items():
        if re.fullmatch(r"L\d+",ref):
            inductors[net].add(ref)
    links=set()
    for (ref,_),(pin,net) in pins.items():
        if re.fullmatch(r"(?:U|IC|Q)\d+",ref) and re.fullmatch(
                r"(?:V?SW|SWC|SWE|LX|OUT|L_HV|PH|SWITCH|SW_NODE)\d*",pin,re.I):
            links.update((ref,winding,net) for winding in inductors[net])
    return sorted(links)
