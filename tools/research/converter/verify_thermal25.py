# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check extracted contact superposition with independent simultaneous sparse solves."""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.sparse.linalg import spsolve
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of
from haslam.stage import dispatch, host_thermal, interfaces


def verify(path,spec,pitches=(.32,.24,.18,.14)):
    board=load(path)
    fills=fills_of(path)
    rows=[]
    for pitch in pitches:
        model=spec["thermal_dc"]
        r=interfaces.evaluate(spec,board=board,fills=fills,pitch=pitch)["thermal_dc"]
        t,b=host_thermal.assemble(model,spec["ports"],board,fills,pitch)
        for sample in r["samples"]:
            drive=b @ sample["heat_W"]
            temp=spsolve(t.A,drive,permc_spec="COLAMD",use_umfpack=False)
            observed=b.T @ temp
            escaped=t.diag @ temp
            np.testing.assert_allclose(observed,sample["rise_K"],atol=1e-10,rtol=1e-8)
            np.testing.assert_allclose(escaped,sum(sample["heat_W"]),atol=1e-12,rtol=1e-8)
            rows.append(dict(pitch_mm=pitch,cells=r["cells"],sample=sample,
                             direct_error_K=float(max(abs(observed-sample["rise_K"]))),
                             balance_error_W=float(abs(escaped-sum(sample["heat_W"])))))
    return dict(board_sha256=dispatch.digest(path),interface=spec,rows=rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("board",type=Path)
    p.add_argument("deck",type=Path)
    args=p.parse_args()
    print(json.dumps(verify(args.board,json.loads(args.deck.read_text())["interface"]),allow_nan=False))
