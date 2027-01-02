# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit filled zones on every authenticated primary output with native KiCad."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse

from runhost_cad14 import k, read, save, digest, copper


def inspect(runner):
    totals = defaultdict(Counter)
    memo = {}
    for receipt in read(runner/"matched.json")["trials"]:
        signature=receipt.get("board_sha256")
        if not signature:
            continue
        key,arm=receipt["case"],receipt["slot"]
        p=runner/"runs"/key/arm/"board.kicad_pcb"
        if digest(p)!=signature:
            raise ValueError("changed native artifact")
        if signature not in memo:
            board=k.LoadBoard(str(p))
            memo[signature]=tuple(sorted((z.GetNetname(),tuple(z.GetLayerSet().Seq()),
                all(z.HasFilledPolysForLayer(layer) for layer in z.GetLayerSet().Seq()))
                for z in copper(board)))
        totals[key.rsplit("-",1)[0]][memo[signature]]+=1
    return {name:[dict(layers=key,count=count) for key,count in values.items()]
            for name,values in totals.items()}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runner",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    save(a.out,inspect(a.runner))
