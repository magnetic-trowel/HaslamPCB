# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile the routing denominator and select controls before inspecting field grades."""
from argparse import ArgumentParser
import csv
from pathlib import Path
from registered14 import submitted
from options14 import ARMS, SEEDS, bundle, choose, read, save, stamp


def decisions(runner, grade, boards):
    rows={}
    with (grade/"gates.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            key=row["board"],int(row["seed"]),row["arm"]
            if key in rows:
                raise ValueError("duplicate independent gate")
            rows[key]=row
    for board in sorted(boards):
        for seed in SEEDS:
            for arm in ARMS:
                folder=runner/"runs"/f"{board}-{seed}"/arm
                pcb=folder/"board.kicad_pcb"
                skip=folder.with_suffix(".skip")
                ticket=folder/"result.json"
                if skip.exists() and (ticket.exists() or pcb.exists()):
                    raise ValueError("contradictory run evidence")
                if not ticket.is_file() and not skip.is_file():
                    raise ValueError(f"pending physical trial {board} {seed} {arm}")
                if ticket.exists():
                    identity=read(ticket)
                    if (identity["name"]!=board or int(identity["seed"])!=seed
                            or not identity["source_intact"]):
                        raise ValueError("inconsistent source receipt")
                gate=rows.pop((board,seed,arm),None)
                if not submitted(folder):
                    if gate is not None:
                        raise ValueError("missing saved PCB")
                    yield dict(board=board,seed=seed,arm=arm,strict="False")
                    continue
                if (gate is None or stamp(pcb)!=gate["sha256"]
                        or Path(gate["file"]).resolve()!=pcb.resolve()):
                    raise ValueError(f"pending or stale independent gate {board} {seed} {arm}")
                yield gate
    if rows:
        raise ValueError("gates from a different study")


def controls(runner, grade, work):
    inputs=read(runner/"common/inputs.json")
    boards=sorted({r["board"] for r in inputs.values()})
    if set(inputs)!={f"{b}-{s}" for b in boards for s in SEEDS}:
        raise ValueError("incomplete start ledger")
    candidates=choose(list(decisions(runner,grade,boards)),boards)
    controls={}
    ledger=[]
    for item in candidates:
        b,s,a=item["board"],int(item["seed"]),item["arm"]
        path=Path(item["file"])
        files=bundle(path)
        signature=b,tuple(sorted(files.items()))
        case=f"{b}-{s}-{a}"
        parent=dict(board=b,seed=s,arm=a,file=str(path),files=files,
                    sha256=item["sha256"],data=inputs[f"{b}-{s}"]["data"])
        first=not any(k[0]==b for k in controls)
        subject=controls.setdefault(signature,case)
        ledger.append(dict(board=b,seed=s,arm=a,selection=item["selection"],
                           sha256=item["sha256"],study=subject,editor=first))
        if case!=subject:
            continue
        if first:
            editor=runner/"edits"/b/"parent.json"
            if not editor.exists() or read(editor)!=parent:
                raise ValueError(f"incorrect first editor parent {case}")
        else:
            dest=work/"other"/case/"parent.json"
            dest.parent.mkdir(exist_ok=True,parents=True)
            if not dest.exists():
                save(dest,parent)
            if read(dest)!=parent:
                raise ValueError("changed downstream selection")
    target=work/"controls.json"
    if not target.exists():
        save(target,ledger)
    elif read(target)!=ledger:
        raise ValueError("changed control set")
    return ledger


if __name__=="__main__":
    parser=ArgumentParser()
    for name in ("runner","grade","work"):
        parser.add_argument(name,type=Path)
    rows=controls(**vars(parser.parse_args()))
    print("labels",len(rows),"studies",len({r["study"] for r in rows}),
          "editor controls",sum(r["editor"] for r in rows))
