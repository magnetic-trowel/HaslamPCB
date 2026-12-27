# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Out-of-sample fine-pitch confirmation of nominal projected objectives."""
from pathlib import Path
import sys
from haslam.excite import evaluate
from haslam.physics.coverage import verified
from haslam.stage import population,promotion
from operators19n15 import inputs
from compare19n16 import AXES,read


def probe(f):
    board,fills=inputs(f,f.parent)
    p=f.with_suffix(".kicad_pcb")
    rows=read(f.with_suffix(".axes.json"))
    for h in (.18,.14):
        ev=evaluate.evaluate(str(p),signed=True,pitch=h,cell_pitch=h/2,nsub=2,n_corners=2,
                             fills=fills,log=lambda *_:None)
        if not (verified(ev) and ev["total"]["complete"] and ev["cells"] and
                not ev["open_cells"] and not ev["dc_open_rails"]):
            raise ValueError("incomplete diagnostic solve "+str(p))
        rows.append(population.objectives(ev))
    series={k:[r[k] for r in rows] for k in AXES}
    population.save(f.with_suffix(".probe.json"),dict(pitches=[.32,.24,.18,.14],values=series,
        diagnostics={k:promotion.challenge(v) for k,v in series.items()}))


if __name__=="__main__":
    for f in sys.argv[1:]:
        probe(Path(f))
