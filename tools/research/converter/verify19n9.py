# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cross-check multiport work on a withheld simultaneous excitation."""
from collections import defaultdict
import json
from pathlib import Path
import numpy as np
from haslam.stage import dispatch, operating
from haslam.route.critical_recheck import fills_of


def check(path,hints):
    board=dispatch.load(path)
    fills=fills_of(path)
    results=[]
    for key,hint in hints.items():
        for net,item in hint["transfers"].items():
            branches=[r for r in hint["paths"] if r["net"]==net]
            matrix=np.asarray(item["matrix_ohm"])
            ratios=np.arange(1,len(branches)+1,dtype=float)
            ratios/=ratios.sum()
            sources=defaultdict(float)
            for branch,amp in zip(branches,ratios):
                for ref,current in [(branch["a"],amp),(branch["b"],-amp)]:
                    pads={f.ref+"."+p.number for f in board.footprints if f.ref==ref
                          for p in f.pads if p.net==net}
                    for pad in pads:
                        sources[pad]+=current/len(pads)
            drive={net:{k:[v] for k,v in sources.items()}}
            def solve(pitch):
                return operating.operating(board,fills,drive,[1.],pitch=pitch,hz=hint["hz"])["watts"]
            actual=solve(.32)
            refined=solve(.24)
            predicted=float(ratios @ matrix @ ratios)
            np.testing.assert_allclose(predicted,actual,rtol=1e-5,atol=1e-10)
            results.append(dict(cell=key,net=net,hz=hint["hz"],ports=len(branches),
                                predicted=predicted,actual=actual,refined=refined))
    return results


if __name__=="__main__":
    import sys
    d=Path(sys.argv[1])
    rows=check(d/"out.kicad_pcb",json.loads((d/"feedback.json").read_text()))
    print(json.dumps(rows,indent=2))
