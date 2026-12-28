# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a board's footprint and pad assignments against an independent netlist.

Accept KiCad XML or S-expression netlist exports and the reviewer's
--netlist JSON. No editor, routing, field solve or write to the project.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from haslam_review.board import sexpr
from haslam_review.review.dc import Snapshot


class _Tree(ET.TreeBuilder):
    def doctype(self, *args):
        raise ValueError("unexpected DTD in netlist export")


def _xml(text):
    root = ET.fromstring(text,parser=ET.XMLParser(target=_Tree()))
    if root.tag!="export" or any(len(root.findall(k))!=1 for k in ("components","nets")):
        raise ValueError("expected a KiCad XML netlist")
    def scalar(c,name):
        nodes=c.findall(name)
        if len(nodes)>1 or (nodes and len(nodes[0])):
            raise ValueError("expected one scalar "+name+" in netlist")
        return nodes[0].text if nodes else None
    components = [(c.get("ref"),scalar(c,"value"),scalar(c,"footprint"))
                  for c in root.findall("components/comp")]
    nets = [(n.get("name"),[(p.get("ref"),p.get("pin")) for p in n.findall("node")])
            for n in root.findall("nets/net")]
    return components,nets


def _sexpr(text):
    # The shared reader normally consumes the first expression. Require one
    # complete export so an accidental concatenation cannot hide a second.
    root, = sexpr.parse("("+text+")")
    if not root or root[0]!="export" or any(len(list(sexpr.kids(root,k)))!=1 for k in ("components","nets")):
        raise ValueError("expected a KiCad S-expression netlist")
    def v(node,name):
        fields=sexpr.kids(node,name)
        if not fields:
            return None
        if len(fields)!=1 or len(fields[0])!=2 or not isinstance(fields[0][1],str):
            raise ValueError("expected one scalar "+name+" in netlist")
        return fields[0][1]
    components = [(v(c,"ref"),v(c,"value"),v(c,"footprint"))
                  for c in sexpr.kids(sexpr.first(root,"components"),"comp")]
    nets = [(v(n,"name"),[(v(p,"ref"),v(p,"pin")) for p in sexpr.kids(n,"node")])
            for n in sexpr.kids(sexpr.first(root,"nets"),"net")]
    return components,nets


def _json(text,context):
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError("repeated field in netlist JSON")
        return dict(pairs)
    row=json.loads(text,object_pairs_hook=unique)
    if not isinstance(row,dict) or row.get("schema")!="haslam.review.netlist/1":
        raise ValueError("expected --netlist JSON from the reviewer")
    warnings=row.get("warnings",[])
    if not isinstance(warnings,list) or not all(isinstance(s,str) for s in warnings):
        raise ValueError("invalid source warnings")
    context.update(source_warnings=warnings,origin=row.get("board_sha256"))
    parts=[]
    groups=defaultdict(set)
    empty=defaultdict(int)
    for entry in row["parts"]:
        if not isinstance(entry,list) or len(entry)!=3 or not isinstance(entry[2],list):
            raise ValueError("expected a [reference, value, pins] list")
        ref,value,pins=entry
        if not isinstance(ref,str) or not ref or not isinstance(value,str):
            raise ValueError("invalid JSON component")
        if not pins:
            empty[ref]+=1
        parts.append((ref,value,None))
        for pin in pins:
            if not isinstance(pin,list) or len(pin)!=3:
                raise ValueError("expected a [number, net, function] list")
            # A footprint can have several identical lands on one pin.
            groups[pin[1]].add((ref,pin[0]))
    # Duplicate identifiers on purely mechanical footprints can be
    # ubiquitous. Retain the board inventory as a separate advisory.
    assigned={ref for terminals in groups.values() for ref,_ in terminals}
    context["repeated"]={ref:sorted(v for k,v,_ in parts if k==ref)
                         for ref,n in empty.items() if n>1 and ref not in assigned}
    return [part for part in parts if part[0] in assigned or empty[part[0]]<2],groups.items()


def read_source(raw,context=None):
    text=raw.decode("utf-8-sig").lstrip()
    parse=_xml if text.startswith("<") else _sexpr if text.startswith("(") else _json
    components,nets=(_json(text,context if context is not None else {}) if parse is _json else parse(text))
    parts={}
    pins={}
    names=set()
    for ref,value,footprint in components:
        if not isinstance(ref,str) or not ref or ref in parts:
            raise ValueError("missing or duplicate component reference in source")
        if any(s is not None and not isinstance(s,str) for s in (value,footprint)):
            raise ValueError("invalid value or footprint in source")
        parts[ref]=(value,footprint)
    for net,members in nets:
        if not isinstance(net,str) or not net or net in names:
            raise ValueError("missing or duplicate signal name in source")
        names.add(net)
        if not members:
            raise ValueError("empty signal in source")
        for ref,pin in members:
            if ref not in parts or not isinstance(pin,str) or not pin or (ref,pin) in pins:
                raise ValueError("unknown reference, unnumbered or repeated terminal in source")
            pins[ref,pin]=net
    if not parts or not pins:
        raise ValueError("empty source netlist")
    return parts,pins


def _groups(expected,actual):
    """Compare the partition on shared pins in linear work before sorting."""
    targets=defaultdict(set)
    origins=defaultdict(set)
    counts=defaultdict(int)
    for key in expected.keys() & actual.keys():
        a,b=expected[key],actual[key]
        targets[a].add(b)
        origins[b].add(a)
        counts[a]+=1
    split=[dict(source=a,board=sorted(bs)) for a,bs in sorted(targets.items()) if len(bs)>1]
    merged=[dict(board=b,source=sorted(origins[b])) for b in sorted(origins) if len(origins[b])>1]
    names=[]
    for a,bs in sorted(targets.items()):
        if len(bs)==1:
            b=next(iter(bs))
            if len(origins[b])==1 and a!=b:
                names.append(dict(source=a,board=b,common_pins=counts[a]))
    return split,merged,names


def compare(source,board,limit=4,*,board_sha256=None):
    """Separate assignment, label, footprint and unassigned-land evidence."""
    if limit<0:
        raise ValueError("limit must be nonnegative")
    context={}
    parts,expected=read_source(source,context)
    seen=defaultdict(list)
    lands=defaultdict(set)
    counts=defaultdict(int)
    for f in board.footprints:
        seen[f.ref].append(f)
        for pad in f.pads:
            if pad.kind!="np_thru_hole" and (pad.number or pad.net):
                lands[f.ref,pad.number].add(pad.net or "")
                counts[f.ref,pad.number]+=1
    actual={pair:next(iter(nets)) for pair,nets in lands.items()
            if len(nets)==1 and "" not in nets and len(seen[pair[0]])==1}
    def detail(keys):
        return [dict(ref=ref,pin=pin,source=expected.get((ref,pin)),board=sorted(lands.get((ref,pin),())),
                     land_count=counts.get((ref,pin),0))
                for ref,pin in sorted(keys)]
    split,merged,names=_groups(expected,actual)
    electrical = {ref for (ref,_),nets in lands.items() if nets-{""}}
    evidence={
        "missing_parts":sorted(parts.keys()-seen.keys()),
        "duplicate_refs":sorted(k for k,fs in seen.items() if len(fs)>1 and (k in parts or k in electrical)),
        "missing_assignments":detail(expected.keys()-actual.keys()),
        "extra_assignments":detail(actual.keys()-expected.keys()),
        "inconsistent_lands":detail(k for k,ns in lands.items() if len(ns)>1),
        "split_assignments":split,
        "merged_assignments":merged,
    }
    linked=not any(evidence.values())
    changes=[]
    for ref,(value,lib_id) in sorted(parts.items()):
        if len(seen.get(ref,()))!=1:
            continue
        f=seen[ref][0]
        diff={}
        for k,a,b in (("value",value,f.value),("footprint",lib_id,f.lib_id)):
            if a and a!=b:
                diff[k]=dict(source=a,board=b)
        if diff:
            changes.append(dict(ref=ref,**diff))
    repeated=context.get("repeated",{})
    if context.get("origin") and board_sha256==context["origin"]:
        evidence["same_board_source"]=["This export came from the same board. Supply an independent reference."]
    evidence.update(part_differences=changes,renamed_groups=names,source_warnings=context.get("source_warnings",[]),
                    repeated_pinless_refs=[dict(ref=k,source=values,board=sorted(f.value for f in seen.get(k,())))
                                           for k,values in sorted(repeated.items())],
                    board_only_parts=[dict(ref=k,count=len(seen[k])) for k in sorted(seen.keys()-parts.keys()-repeated.keys())],
                    unassigned_lands=detail(k for k,ns in lands.items() if ns=={""} and k not in expected))
    return dict(schema="haslam.review.source/1",groups_match=linked,assignments_match=linked and not names,
                source_parts=len(parts)+sum(map(len,repeated.values())),
                source_pins=len(expected),common_pins=len(expected.keys() & actual.keys()),
                source_footprint_ids=sum(bool(v[1]) for v in parts.values()),
                counts={k:len(v) for k,v in evidence.items() if v},
                inspect={k:v[:limit or None] for k,v in evidence.items() if v},
                scope="Pin groups in the supplied netlist. Confirm renamed signals, part changes and unused lands. "
                      "Check routed copper, operating assumptions and mechanical fit separately.")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("board",type=Path)
    p.add_argument("source",type=Path,help="independent XML, .net or --netlist JSON")
    p.add_argument("--limit",type=int,default=4,help="examples per difference, 0 for all")
    args=p.parse_args(argv)
    try:
        raw=args.source.read_bytes()
        snapshot=Snapshot(args.board)
        result=compare(raw,snapshot.board,args.limit,board_sha256=snapshot.saved.board_sha256)
        result.update(source_sha256=sha256(raw).hexdigest(),board_sha256=snapshot.saved.board_sha256)
    except (ValueError,TypeError,IndexError,KeyError,OSError,ET.ParseError) as exc:
        p.error(str(exc))
    print(json.dumps(result,allow_nan=False))
    return int(bool(result["counts"]))


if __name__=="__main__":
    sys.exit(main())
