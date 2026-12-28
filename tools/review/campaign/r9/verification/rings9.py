# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent finite-volume sensitivity to current spreading in via annuli."""
from __future__ import annotations

from dataclasses import replace

import shapely as sh

import cold8
import fv8
from haslam.review.fills import read_saved_copper


def drill_contacts(sheets, vias):
    """Keep land copper in the sheet and shrink only the equipotential electrode."""
    result = []
    for sheet in sheets:
        metal, contacts = [sheet.metal], []
        for c in sheet.contacts:
            if c.name.startswith("via:"):
                via = vias[int(c.name.split(":")[1])]
                metal.append(c.shape)
                electrode = sh.Point(via.x,via.y).buffer(via.drill/2,quad_segs=24)
                if not c.shape.covers(electrode):
                    raise ValueError("drill electrode outside via")
                c = replace(c, shape=electrode)
            contacts.append(c)
        result.append(replace(sheet, metal=sh.union_all(metal), contacts=tuple(contacts)))
    return result


def study(board_path, loads_path, pitches, reference):
    saved, board = read_saved_copper(board_path, with_board=True)
    if saved.warnings:
        raise ValueError("unresolved saved copper")
    if saved.board_sha256 != reference["board_sha256"]:
        raise ValueError("wrong finite-volume board")
    loads = cold8.read(loads_path)
    out = {}
    for n, inj in loads.items():
        if not any(v.net==n for v in board.vias):
            out[n] = dict(reference["nets"][n], equivalent_contact=True)
            continue
        row = out[n] = dict(injection_A=inj,samples=[],complete=False,equivalent_contact=False)
        try:
            sheets,links = fv8.net_model(saved,board,n,inj)
            sheets = drill_contacts(sheets,board.vias)
            for pitch in pitches:
                for phase in fv8.PHASES:
                    r = fv8.solve(sheets,inj,pitch,links=links,phase=phase)
                    # fv8 reports only the externally excited pad voltages.
                    # Attaching zero-current probes to every internal barrel
                    # would introduce an additional connectivity requirement.
                    row["samples"].append(r)
            row["complete"] = True
        except (ValueError,KeyError,ArithmeticError) as exc:
            row["error"] = str(exc)
    return dict(method="independent-fv-drill-wall",nets=out,board_sha256=saved.board_sha256,
                loads_sha256=reference["loads_sha256"])
