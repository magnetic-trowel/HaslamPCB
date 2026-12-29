# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Localized contact recheck using cut faces and geometry-conforming triangles."""
from __future__ import annotations

import math
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace

import lock10 as lock
from origins10 import cli


def compact_nets(cfg):
    """Use declared compact or switching rails. No ranking by measured value."""
    selected = (set(cfg["compact"]) | set(cfg["drives"])) & cfg["loads"].keys()
    return sorted(selected or cfg["loads"])


def contact_study(board, fills, net, load, triangles):
    import shapely as sh
    import dc10
    import fv8
    import native10
    sheets, links = fv8.net_model(native10.fv_input(fills), board, net, load)
    shapes = [s.metal for s in sheets]
    cells = {}
    for sheet in sheets:
        for c in sheet.contacts:
            shapes.append(c.shape)
            if load.get(c.name):
                cells[c.name] = cells.get(c.name, 0.)+c.shape.area
    extent = sh.union_all(shapes).envelope
    local = SimpleNamespace(outline=[extent], stackup=board.stackup)
    support = dc10.mesh_sizes(local, (.035, .018))
    by_contact = {"land":sheets}
    if links:
        by_contact["wall"] = dc10.wall(sheets, board.vias)
    samples = []
    for pitch in support:
        sample = dict(pitch_mm=pitch, fv={})
        for name,model in by_contact.items():
            answers = []
            for phase in fv8.PHASES:
                answer = fv8.solve(model, load, pitch, links=links, phase=phase)
                answers.append(dict(phase=phase, loss_W=answer["loss_W"],
                                    kcl=answer["kcl_relative"], energy=answer["energy_relative"]))
            sample["fv"][name] = answers
        if triangles is not None:
            try:
                result, _ = triangles.solve(net, load, pitch)
                sample["triangle"] = {k:result[k] for k in ("loss_W", "nodes", "mesh_sha256")}
            except (KeyError, ArithmeticError, ValueError, RuntimeError) as e:
                sample["triangle_error"] = str(e)
        samples.append(sample)
    return dict(active_land_area_mm2=cells, samples=samples,
                distinct_triangle_meshes=len({x["triangle"]["mesh_sha256"] for x in samples
                                              if "triangle" in x}))


def stress(path, board, fills, cfg, field):
    """Re-extract only declared high-value rails on smaller independent meshes."""
    import cold8
    out = dict(rails={})
    # The triangle path uses a separate parser for component contacts and
    # a separate mesh. Keep any native translation writes in a private copy.
    with tempfile.TemporaryDirectory() as temp:
        pcb = Path(temp)/"contact.kicad_pcb"
        for suffix, source in lock.board_files(path).items():
            shutil.copyfile(source, pcb.with_suffix(suffix))
        try:
            model = cold8.Probes(pcb)
        except (ValueError, RuntimeError, KeyError, ArithmeticError) as e:
            model = None
            out["triangle_error"] = str(e)
        for net in compact_nets(cfg):
            try:
                q = contact_study(board, fills, net, cfg["loads"][net], model)
            except (ValueError, RuntimeError, KeyError, ArithmeticError) as e:
                q = dict(unsupported=str(e))
            out["rails"][net] = q
    return out


if __name__ == "__main__":
    cli(stress, __file__)
