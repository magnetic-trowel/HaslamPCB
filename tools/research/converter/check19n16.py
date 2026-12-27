# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Audit every slot from delivered copper, independently of evolutionary scores."""
import json,sys,time,shutil
from pathlib import Path
from haslam.stage.population import save
from haslam.route import drc
from verify19n5 import inspect_geometry
from compare19n6 import geometry,load
from check19n15 import audit


def check(root,d,out):
    source=load(root/"in.kicad_pcb")
    anchors={f.ref for f in source.footprints if f.pads and f.locked}
    m=json.loads((d/"member.json").read_text())
    dst=d/"out.kicad_pcb"
    row=dict(tag=d.name,eligible=False,retained=False,seed=m["seed"])
    if not dst.exists():
        return row
    report=drc.run(str(dst),str(d/"independent.json"),cache=False)
    row.update(errors=sum(x["severity"]=="error" for x in report["violations"]),
               opens=len(report["unconnected_items"]),
               mechanical=geometry(source,load(dst),anchors)["feasible_2d"])
    witness={}
    for cell,name in m["selected"].items():
        try:
            witness[cell]=inspect_geometry(json.loads((d/"offers"/name).read_text()),dst)
        except (ValueError,KeyError,AssertionError,RuntimeError):
            continue
    row.update(retained=bool(witness and len(witness)==len(m["selected"])),witness=witness)
    if row["retained"] and row["mechanical"] and not row["errors"] and not row["opens"]:
        name=root.name.split("-")[1]
        export=out/(root.name+"-"+d.name+".kicad_pcb")
        shutil.copyfile(dst,export)
        for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
            if dst.with_suffix(ext).exists():
                shutil.copyfile(dst.with_suffix(ext),export.with_suffix(ext))
        axes=audit(export,root.parent/"sources",root.parent/"sources")
        if axes:
            row.update(eligible=True,axes=axes)
            save(export.with_suffix(".axes.json"),axes)
    return row


if __name__=="__main__":
    base,out=map(Path,sys.argv[1:3])
    board=sys.argv[3]
    start=time.monotonic()
    while time.monotonic()-start<3600:
        for path in sorted(base.glob("*-"+board+"-*/slots.json")):
            root=path.parent
            for slot in json.loads(path.read_text()):
                target=out/(root.name+"-"+slot["tag"]+".check.json")
                if not target.exists():
                    row=check(root,root/slot["tag"],out)
                    print(target.name,row["eligible"],flush=True)
                    save(target,row)
        if len(list(out.glob("*-"+board+"-*.check.json")))>=8:
            break
        time.sleep(5)
