# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic only. Audit reordered literal courtyard line records exactly.

The source and submitted KiCad shapes still drive their own native and
physical checks. A temporary clone is used only for the component contract.
Run this script to generate a separately fingerprinted referee module.
"""
import json
from collections import defaultdict
from copy import copy
from hashlib import sha256
from pathlib import Path


def line_order(path):
    """Return exact front-side line records, preserving direction, stroke and UUID."""
    from haslam.board import sexpr
    root = sexpr.parse(Path(path).read_text(encoding="utf-8"))
    result = defaultdict(list)
    for fp in sexpr.kids(root, "footprint"):
        refs = [r[2] for r in sexpr.kids(fp, "property") if len(r)>2 and r[1]=="Reference"]
        if len(refs)!=1:
            continue
        lines = []
        eligible = sexpr.value(fp,"layer")=="F.Cu"
        for item in fp:
            if not isinstance(item,list) or not item:
                continue
            if sexpr.first(item,"layers") and item[0].startswith("fp_"):
                eligible = False
            if sexpr.value(item,"layer")!="F.CrtYd":
                continue
            if item[0]!="fp_line" or not sexpr.value(item,"uuid"):
                eligible = False
            lines.append(json.dumps(item, separators=(",",":")))
        result[refs[0]].append(lines if eligible and len(lines)>=3 else [])
    return {name:seq[0] for name,seq in result.items() if len(seq)==1 and seq[0]}


def equivalent_orders(original, candidate):
    a, b = line_order(original), line_order(candidate)
    return {ref:sha256(json.dumps(sorted(lines)).encode()).hexdigest()
            for ref,lines in a.items() if ref in b and lines!=b[ref] and sorted(lines)==sorted(b[ref])}


def reordered_contract(source, board, source_path, submitted_path, contract):
    proof = equivalent_orders(source_path, submitted_path)
    if not proof:
        return {}
    sources = {f.ref:f for f in source.footprints}
    if len(sources)!=len(source.footprints) or len(set(f.ref for f in board.footprints))!=len(board.footprints):
        return {}
    proof = {f.ref:proof[f.ref] for f in board.footprints if f.ref in proof and f.ref in sources
             and f.courtyard != sources[f.ref].courtyard}
    if not proof:
        return {}
    temp = copy(board)
    temp.footprints = [copy(f) for f in board.footprints]
    for f in temp.footprints:
        if f.ref in proof:
            if f.ref not in sources or f.side!="F" or sources[f.ref].side!="F":
                return {}
            f.courtyard = sources[f.ref].courtyard
    if contract(source)["parts"] != contract(temp)["parts"]:
        return {}
    return proof


def install(source, dest):
    """Embed this implementation into a copy to bind the whole diagnostic by SHA."""
    import shutil
    if dest.exists():
        raise FileExistsError(dest)
    dest.mkdir(parents=True)
    for file in source.glob("*.py"):
        shutil.copyfile(file,dest/file.name)
    target = dest/"native10.py"
    code = target.read_text()
    marker = '    if "outline" in errors and source_path and submitted_path:'
    if code.count(marker)!=1:
        raise ValueError("unexpected independent referee version")
    hook = """    if errors == ["parts"] and source_path and submitted_path:
        proof = reordered_contract(source,board,source_path,submitted_path,cold8.contract)
        if proof:
            errors.remove("parts")
            witness = dict(reordered_courtyard_line_digests=proof)
"""
    helper = Path(__file__).read_text().split("\ndef install(")[0]
    target.write_text(code.replace(marker,hook+marker)+"\n"+helper,encoding="utf-8")
    print(sha256(target.read_bytes()).hexdigest())


if __name__=="__main__":
    import sys
    install(Path(sys.argv[1]),Path(sys.argv[2]))
