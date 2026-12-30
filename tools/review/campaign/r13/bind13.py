# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind a portfolio to an existing, trusted independent refill run. Never assert an unobserved refill."""
from argparse import ArgumentParser
import json
from pathlib import Path

def stamps(root, portfolio):
    import gates12
    import lock10
    ledger = lock10.read(root/"manifest.json")
    records = {r["lock"]["files"][".kicad_pcb"]:r for r in ledger["rows"]}
    doc = lock10.read(portfolio)
    out = {}
    for key,file in doc["boards"].items():
        path = portfolio.parent/file
        entry = records[lock10.sha(path)]
        files = entry["lock"]["files"]
        if files!=lock10.hashes(lock10.board_files(path)):
            raise ValueError("changed sidecar")
        native = gates12.readpacket(root/entry["job"]/"native.json")
        result = native["result"]
        if (native["job"]!=entry["job"] or not result["strict"] or not result["submitted_clean"]
                or not result["refill_clean"] or result["changed_fill_mm2"] or
                result["saved_sha256"]!=files[".kicad_pcb"]):
            raise ValueError("no matching clean and invariant refill")
        out[key] = dict(board_sha256=result["saved_sha256"],files=files,job=entry["job"])
    return out


def attach(proof, portfolio):
    """Consume trusted native receipts outside the isolated grading process."""
    from hashlib import sha256
    from haslam.review.dc import Snapshot
    from haslam.review.summary import digest
    doc = json.loads(portfolio.read_bytes())
    trusted = json.loads(proof.read_bytes())
    out = {}
    for key,file in doc["boards"].items():
        row = trusted[key]
        path = portfolio.parent/file
        for suffix,value in row["files"].items():
            if sha256(path.with_suffix(suffix).read_bytes()).hexdigest()!=value:
                raise ValueError("artifact changed since native validation")
        s = Snapshot(path)
        if s.saved.board_sha256!=row["board_sha256"]:
            raise ValueError("native receipt belongs to another copy")
        out[key] = dict(board_sha256=row["board_sha256"],fill_inputs_sha256=digest(s.saved.inputs),
                        refilled=True,producer="Independent KiCad gate "+row["job"])
    return dict(doc,refill_records=out)


if __name__=="__main__":
    p = ArgumentParser()
    p.add_argument("--attach",action="store_true")
    for name in ("root","portfolio","out"):
        p.add_argument(name,type=Path)
    a = p.parse_args()
    if not __debug__ or a.out.parent.resolve()!=a.portfolio.parent.resolve():
        raise ValueError("use assertions and keep the manifest beside the original")
    data = (attach if a.attach else stamps)(a.root,a.portfolio)
    with a.out.open("x") as f:
        json.dump(data,f,sort_keys=True,indent=1)
