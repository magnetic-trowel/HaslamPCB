# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cross-check finalist susceptibility under grid translations and a separate polygon mesh."""
from pathlib import Path
import sys
from compare19n16 import read,save,AXES
from operators19n15 import inputs,paired
from haslam.stage import polygon,convergence,population,promotion
from haslam.physics.coverage import verified


def verify(path):
    f=path.with_suffix(".fills")
    board,fills=inputs(f,f.parent)
    if not f.with_suffix(".paired.json").exists():
        save(f.with_suffix(".paired.json"),paired(f,f.parent))
    ladder=[]
    for h in convergence.SPANS:
        target=f.with_suffix(f".span{h}.json")
        if not target.is_file():
            save(target,polygon.extract(board,fills,h))
        ladder.append(read(target))
    save(f.with_suffix(".verified.json"),convergence.interval(ladder))


def holdout(path,h=.10):
    """Post-selection challenge only. Never feed this result to the search."""
    from haslam.excite.evaluate import evaluate
    f=path.with_suffix(".fills")
    _,fills=inputs(f,f.parent)
    sample=read(f.with_suffix(".probe.json"))
    if h>=min(sample["pitches"]):
        raise ValueError("not a finer challenge")
    ev=evaluate(str(f.with_suffix(".kicad_pcb")),signed=True,pitch=h,cell_pitch=h/2,
                nsub=2,n_corners=2,fills=fills,log=lambda *_:None)
    if not (verified(ev) and ev["total"]["complete"] and ev["cells"] and
            not ev["open_cells"] and not ev["dc_open_rails"]):
        raise ValueError("incomplete challenge")
    values=population.objectives(ev)
    save(f.with_suffix(".holdout.json"),dict(pitch=h,values={a:values[a] for a in AXES},
        diagnostics={a:promotion.challenge(sample["values"][a]+[values[a]]) for a in AXES}))


def phase(path,h=.14):
    from haslam.excite.evaluate import evaluate,board_window
    f=path.with_suffix(".fills")
    b,fills=inputs(f,f.parent)
    sample=read(f.with_suffix(".probe.json"))
    series=[{k:sample["values"][k][i] for k in AXES} for i in range(4)]
    assert h==sample["pitches"][-1]
    def shifted(k,phase):
        x,y=phase
        target=f.with_suffix(f".shift{int(x*2)}{int(y*2)}.json")
        if not target.is_file():
            window=tuple(v+h*d for v,d in zip(board_window(b),phase*2))
            ev=evaluate(str(f.with_suffix(".kicad_pcb")),signed=True,window=window,pitch=h,
                        cell_pitch=h/2,nsub=2,n_corners=2,fills=fills,log=lambda *_:None)
            if not (verified(ev) and ev["total"]["complete"] and ev["cells"] and
                    not ev["open_cells"] and not ev["dc_open_rails"]):
                raise ValueError("incomplete translated mesh")
            values=population.objectives(ev)
            save(target,{a:values[a] for a in AXES})
        return read(target)
    result=promotion.reliable({"board":series[:2]},lambda _:series[2],lambda _:series[3],phase_probe=shifted)
    save(f.with_suffix(".phase.json"),dict(diagnostics=result["mesh_checks"],phases=result["phase_checks"],
                                            bounds=result["bounds"],unstable=result["unstable"]))


if __name__=="__main__":
    for name in sys.argv[2:]:
        {"phase":phase,"verify":verify,"holdout":holdout}[sys.argv[1]](Path(name))
