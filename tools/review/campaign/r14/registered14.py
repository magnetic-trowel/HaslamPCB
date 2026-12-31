# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the timed attempt ledger. A temporary CAD file is not a submission."""

from options14 import read, stamp


def submitted(folder):
    ticket=folder/"result.json"
    pcb=folder/"board.kicad_pcb"
    skip=folder.with_suffix(".skip")
    if ticket.exists()==skip.exists() or skip.exists() and pcb.exists():
        raise ValueError("incomplete or contradictory physical trial")
    if skip.exists():
        return False
    row=read(ticket)
    if not row.get("source_intact"):
        raise ValueError("source changed during layout")
    if row.get("status")=="failed" and "sha256" not in row:
        if not row.get("failure") or not row.get("failed_stage"):
            raise ValueError("incomplete failure receipt")
        return False
    if not pcb.is_file() and not row.get("sha256"):
        return False
    if not pcb.is_file() or stamp(pcb)!=row.get("sha256"):
        raise ValueError("stale or missing physical artifact")
    return True
