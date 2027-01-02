# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep native refill attestations distinct from no-zone migration checks.

Only a byte-identical, gated refill can provide a refill record. On a
drawing with no zones, a CAD version change may rewrite the entire file.
Keep that original and check both saved drawings without issuing a record.
"""
from pathlib import Path
import sys

from options14 import bundle,read,save


def receipt(path,refill,files,native,job):
    r=native["result"]
    if (native["job"]!=job or not r["strict"] or not r["submitted_clean"] or
            not r["refill_clean"] or r["changed_fill_mm2"] or r["issues"]):
        raise ValueError("no clean, invariant, independent receipt")
    if bundle(path)!=files:
        raise ValueError("changed submission or project rules")
    observed=bundle(refill)
    if observed!=dict(files,**{".kicad_pcb":r["saved_sha256"]}):
        raise ValueError("unbound native output or rules")
    proof=dict(board_sha256=files[".kicad_pcb"],files=files,job=job)
    if r["saved_sha256"]!=proof["board_sha256"]:
        if bundle(refill.with_name("candidate.kicad_pcb"))!=files:
            raise ValueError("native submission mismatch")
        proof["migration"]=dict(path=str(refill),files=observed)
    return proof


def stamps(study,portfolio):
    import gates12
    entries=read(study/"manifest.json")["rows"]
    out={}
    for k,source in read(portfolio)["boards"].items():
        path=portfolio.parent/source
        files=bundle(path)
        jobs={r["job"] for r in entries if r["lock"]["files"]==files}
        if len(jobs)!=1:
            raise ValueError("missing or ambiguous independent receipt")
        job=next(iter(jobs))
        folder=study/job
        native=gates12.readpacket(folder/"native.json")
        out[k]=receipt(path,folder/"native/refill.kicad_pcb",files,native,job)
    return out


def identical_bare(before,after):
    if before["zones"]!=0 or after["zones"]!=0:
        raise ValueError("zones require the exact saved board")
    if before!=after:
        raise ValueError("different placement, rules, or copper after migration")
    return before


def bind(folder):
    from haslam.review.dc import Snapshot
    from haslam.review.summary import digest
    from physical_alias14 import observe
    doc=read(folder/"manifest.json")
    proofs=read(folder/"proof.json")
    if set(proofs)!=set(doc["boards"]):
        raise ValueError("unmatched native records")
    exact={}
    bare={}
    for k,f in doc["boards"].items():
        board=folder/f
        row=proofs[k]
        if bundle(board)!=row["files"] or row["files"][".kicad_pcb"]!=row["board_sha256"]:
            raise ValueError("changed input after checking")
        if "migration" in row:
            m=row["migration"]
            before=observe(board,row["files"])[1]
            after=observe(Path(m["path"]),m["files"])[1]
            bare[k]=identical_bare(before,after)
            continue
        s=Snapshot(board)
        if s.saved.board_sha256!=row["board_sha256"]:
            raise ValueError("stale receipt")
        exact[k]=dict(board_sha256=row["board_sha256"],fill_inputs_sha256=digest(s.saved.inputs),
                      refilled=True,producer="Independent KiCad gate "+row["job"])
    if exact:
        doc["refill_records"]=exact
    return doc,bare


if __name__=="__main__":
    folder=Path(sys.argv[1])
    doc,bare=bind(folder)
    save(folder/"migration.json",bare)
    save(folder/"bound.json",doc)
