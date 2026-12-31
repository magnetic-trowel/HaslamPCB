# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze a portable portfolio after independent native checks. No reference field input."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r13"))
from bind13 import stamps, attach


def write(p,d):
    with p.open("x") as f:
        json.dump(d,f,sort_keys=True,allow_nan=False)


def prepare(study, cases, probes, dest):
    import gates12
    import lock10
    if not __debug__:
        raise ValueError("use assertions")
    dest.mkdir(parents=True)
    docs=gates12.frozen(study,study/"audit.json")
    if len({(s["board"],s["seed"]) for s,r in docs})!=1:
        raise ValueError("expected one start")
    boards={}
    proposals={}
    signals=set()
    control="parent" if any(s["arm"]=="parent" for s,_ in docs) else "human"
    for s,ticket in docs:
        key="parent" if s["arm"]==control else s["arm"]
        native=gates12.readpacket(study/ticket["job"]/"native.json")
        if native["job"]!=ticket["job"]:
            raise ValueError("native job mismatch")
        if not native["result"]["strict"] or not (key=="parent" or key.startswith("r14-")):
            continue
        if native["result"]["saved_sha256"]!=ticket["lock"]["files"][".kicad_pcb"]:
            raise ValueError("native mismatch")
        if key in boards:
            raise ValueError("duplicate arm")
        board=s["board"]
        file=Path(s["file"])
        signature=lock10.sha(file)
        if signature in signals:
            continue
        signals.add(signature)
        boards[key]=str(file.resolve())
        proposals[key]=dict(board_sha256=signature,role="original" if key=="parent" else "software")
    if "parent" not in boards or len(boards)<2:
        write(dest/"no-pair.json",{"eligible":list(boards)})
        return
    base=cases/board
    doc=dict(boards=boards,proposals=proposals,baseline="parent",pitch_mm=.5,
             loads=lock10.read(base/"loads.json"),checks=lock10.read(base/"checks.json"))
    write(dest/"manifest.json",doc)
    write(dest/"charge.json",lock10.read(probes)[board])
    write(dest/"proof.json",stamps(study,dest/"manifest.json"))
    print("eligible",list(boards))


def local(dest):
    write(dest/"bound.json",attach(dest/"proof.json",dest/"manifest.json"))


def directions(study,dest):
    from audit13 import compare
    portable=json.loads((dest/"screen.json").read_bytes())
    if portable["holds"] or portable["status"]!="screen_only":
        write(dest/"held.json",dict(holds=portable["holds"],status=portable["status"]))
        return
    grade=json.loads((study/"judgments.json").read_bytes())
    rows=compare(portable,grade)
    write(dest/"directions.json",rows)


if __name__=="__main__":
    ap=ArgumentParser()
    subs=ap.add_subparsers(dest="stage",required=True)
    for key,paths in (("prepare","study cases probes dest"),("local","dest"),("directions","study dest")):
        parser=subs.add_parser(key)
        for k in paths.split():
            parser.add_argument(k,type=Path)
        parser.set_defaults(func=globals()[key])
    args=vars(ap.parse_args())
    args.pop("stage")
    args.pop("func")(**args)
