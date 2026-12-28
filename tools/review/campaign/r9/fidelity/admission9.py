# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind an observed edit or assisted proposal to the same native geometry at selection."""
from pathlib import Path

from . import gate9


def binding(base, meta, saved, *, assisted=False):
    from experiment9 import read
    return dict(editable=list(read(base/"loads.json")), preserve=read(Path(meta["data"])/"roles.json")["preserve_nets"],
                assisted=assisted, source_sha256=meta["files"][".kicad_pcb"],saved_sha256=saved[".kicad_pcb"])


def check(base, meta, destination, summary, edit, *, record=False, assisted=False):
    from experiment9 import PCB
    pcb, target = base/PCB, destination/PCB
    terms = binding(base,meta,summary["files"],assisted=assisted)
    if record:
        summary["fidelity"] = gate9.gate(pcb,target,edit,**terms)
    return gate9.current(summary.get("fidelity",{}),pcb,target,edit,**terms)


def ordinary(base, meta, destination, summary, detail):
    from experiment9 import read, translate
    if "fidelity" in summary and not summary["fidelity"]["eligible"]:
        detail["fidelity"] = gate9.feedback(summary["fidelity"],meta.get("trackids"))
    if summary["selected"] != "candidate":
        return
    edit = read(destination/"request.json")
    proposal = translate(read(destination/"shown.json"),meta.get("trackids"))
    if edit!=proposal or not check(base,meta,destination,summary,edit):
        raise ValueError("missing or stale request-to-save evidence")


def assisted(base, meta, work, receipt, *, candidate, record=False):
    """Withhold the entire measured comparison if a submitted competitor diverged.

    The frozen host can include one ordinary competitor. Verify its own net
    assignment, rather than interpreting it as a generated tool variant.
    """
    from experiment9 import read, sha
    root = work/"trials"
    raw = read(root/"result.json")
    if receipt["review_sha256"] != sha(work/"review.out"):
        raise ValueError("changed review")
    variants = read(work/"review.out")["assist"]["variants"]
    by_id = {v["id"]:v["edit"] for v in variants}
    if len(by_id)!=len(variants):
        raise ValueError("duplicate staged ID")
    evidence = receipt.setdefault("fidelity", {})
    ok = True
    for label, file in raw["boards"].items():
        folder = (root/file).resolve().parent
        if folder != (root/label).resolve() or not folder.is_relative_to(root.resolve()):
            raise ValueError("unexpected saved option path")
        edit = {}
        generated = label not in ("input","candidate")
        if generated:
            edit = by_id[raw["rows"][label]["id"]]
        elif label=="candidate":
            outcome = read(candidate/"outcome.json")
            ordinary(base,meta,candidate,outcome,{})
            if outcome["selected"]!="candidate":
                raise ValueError("invalid additional candidate")
            edit = read(candidate/"request.json")
        context = dict(files=receipt["files"][label],fidelity=evidence.get(label,{}))
        valid = check(base,meta,folder,context,edit,record=record,assisted=generated)
        if record:
            evidence[label] = context["fidelity"]
        ok &= valid
    return ok and set(evidence)==set(receipt["files"])==set(raw["boards"])
