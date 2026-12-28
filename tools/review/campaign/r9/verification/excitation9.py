# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay active AC terminal patterns and ideal-copper passive sharing.

The ideal-copper projection helps distinguish an imposed terminal current
from a device-current excitation. It is not the full loaded current map.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
import math
from pathlib import Path

import cold8
import measure9 as m
import verify


def vector(values):
    return {n:[float(q.real),float(q.imag)] for n,q in sorted(values.items())}


def prescribed(drive):
    active = defaultdict(float)
    for _,plus,minus in drive:
        active[plus] += 1.
        active[minus] -= 1.
    return {k:v for k,v in active.items() if v}


def compare(target, ideal):
    """Fit a single complex coefficient while preserving the original sign."""
    denom = math.fsum(v**2 for v in target.values())
    if not denom:
        raise ValueError("empty reference current")
    keys = target.keys() | ideal.keys()
    coeff = sum(ideal.get(k,0.)*v for k,v in target.items())/denom
    def mismatch(c):
        return math.sqrt(math.fsum(abs(ideal.get(k,0.)-target.get(k,0.)*c)**2 for k in keys)/denom)
    return dict(coefficient=[float(coeff.real),float(coeff.imag)], amplitude=float(abs(coeff)),
                referenced_rms=mismatch(1.), reversed_rms=mismatch(-1.), residual_rms=mismatch(coeff))


def replay(folder, e):
    file=folder/"native"/"board.kicad_pcb"
    if verify.sha(file)!=e["native"]["refilled_sha256"]:
        raise ValueError("native bytes changed")
    cfg=e["config"]
    board,_ = m.read_board(file)
    board,inputs = m.model_board(board,cfg)
    if inputs!=e["model_inputs"] or m.circuit(board,cfg)!=e["recognition"]:
        raise ValueError("netlist or operating inputs changed")
    result={}
    for code, group in e["full"].items():
        facts=deepcopy(group["facts"])
        if cold8.digest(facts)!=code:
            raise ValueError("inconsistent operating point")
        b=deepcopy(board)
        b.stackup,_,_=m.evaluate.assume_stackup(b)
        brief=m.B.build(b,facts=facts,inverting=True)
        brief,facts=m.evaluate.S.resolved_legs(brief,facts)
        bd=m.evaluate.M.build(b,brief)
        cells=m.evaluate.S.add_all(bd,brief,intent=facts)
        output=result[code]=dict(mean=group["current"],excitation={})
        for sw,record in e["recognition"].items():
            name="cell:"+record["id"]
            source,=[x for x in cells if x.name==name]
            bands=[q["bands"][name] for q in group["samples"].values()]
            if not all(b==bands[0] for b in bands):
                raise ValueError("excitation changed across grid")
            target=prescribed(cfg["drives"][sw])
            f=bands[0]["fund"]
            rows=[]
            for hz in sorted({f,3*f,5*f,bands[0]["edge"]}):
                sol=bd.circuit.solve(hz,[source])[source.name]
                rows.append(dict(frequency_Hz=hz,external_A=vector(sol["Ja"]),ideal_A=vector(sol["J"]),
                                 relative_to_imposed=compare(target,sol["J"])))
            output["excitation"][sw]=dict(source=name,from_pin=source.pa,to_pin=source.pb,
                expected_A=target,drive=cfg["drives"][sw],support=bands[0],samples=rows)
    return dict(conditions=e["conditions"],groups=result)


def run(index,cache):
    out={}
    for code,row in index["records"].items():
        folder=cache/code
        if "error" in row:
            out[code]=dict(unavailable="worker failed")
            continue
        path=folder/"evidence.json"
        if cold8.digest(row["key"])!=code or verify.sha(path)!=row["evidence_sha256"]:
            raise ValueError("invalid measurement receipt")
        e=cold8.read(path)
        if e.get("skipped") or e.get("recognition",{}).get("error") or not e.get("full"):
            out[code]=dict(unavailable="no loaded excitation")
            continue
        if any("bands" not in s for g in e["full"].values() for s in g["samples"].values()):
            out[code]=dict(unavailable="missing loaded measurements")
            continue
        out[code]=replay(folder,e)
    return dict(manifest_sha256=index["manifest_sha256"],candidates=index["candidates"],boards=out)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("index",type=Path)
    cli.add_argument("cache",type=Path)
    cli.add_argument("out",type=Path)
    a=cli.parse_args()
    cold8._write(a.out,run(cold8.read(a.index),a.cache))
