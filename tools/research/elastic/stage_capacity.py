# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent output and bridge checks for an isolated copper candidate."""

from pathlib import Path

from haslam.board.kicad_file import load
from haslam.stage import output_capacity, phase_capacity, interface


def annotate(module, board, fills, cells, facts):
    """Stamp the load envelope without replacing the board-plan current."""
    levels = {}
    problems = []
    unknown = []
    for field, test in (("phase_stress", phase_capacity.stress), ("output_stress", output_capacity.stress)):
        result = test(board, fills, cells, facts, module["escapes"], corners=True)
        module[field] = result
        for row in result["results"]:
            if row.get("load_A"):
                levels[row["net"]] = max(levels.get(row["net"], 0.0), row["load_A"])
            if row.get("over_limit") or ("load_A" in row and not row["meets_full_output"]):
                problems.append(field)
            if row["state"] == "unresolved":
                unknown.append(row["cell"])
    for p in module["ports"]:
        if p.get("net") in levels:
            p["design_current_A"] = levels[p["net"]]
    for r in module["escapes"]:
        if r["net"] in levels:
            r["port"]["design_current_A"] = levels[r["net"]]
    module["capacity_verified"] = False
    module["path_screen"] = dict(
        state="overload" if problems else "unresolved" if unknown else "estimated" if levels else "not_applicable",
        unresolved=sorted(set(unknown)),
    )
    return sorted(set(problems))


def qualify(completed, full, cells, facts, checks, directory, notes, poses=None):
    """Repair undersized exits with the same layer-aware check used by the audit.

    A repair may move other exits. Screen the actual final geometry again for
    every operating case. Never attach an old measurement to changed copper.
    """
    from stage_geometry import repair_bridge
    from stage_synth import approaches

    accepted = []
    for i, (m, path) in enumerate(completed):
        selected = [c for c in cells if c["id"] in m["cells"]]
        if len(selected) != len(m["cells"]):
            notes.append("source cells missing in load screen")
            continue
        try:
            b = load(str(path))
            pending = annotate(m, b, checks.fills(path), selected, facts)
            tried = set()
            while pending:
                field = pending[0]
                if field in tried:
                    raise ValueError("overload persists after changing an adjacent path")
                tried.add(field)
                dest = Path(directory) / str(i) / field
                aim = approaches(full, b, selected, poses) if poses else None
                m["source"] = dict(board=str(full.path), stage_board=str(path))
                method = phase_capacity.stress if field == "phase_stress" else output_capacity.stress
                prior = m
                m = repair_bridge(
                    m, full, facts, selected, checks, dest, corners=True, approach=aim, stress_fn=method
                )
                path = Path(m["source"]["stage_board"])
                b = load(str(path))
                pending = annotate(m, b, checks.fills(path), selected, facts)
                for k in ("phase_stress", "output_stress"):

                    def solved(mod):
                        return {(r["cell"], r["net"]) for r in mod[k]["results"] if r["state"] == "nominal"}

                    if not solved(prior) <= solved(m):
                        raise ValueError("lost solved current paths")
                if prior.get("cell_stress"):
                    raise ValueError("separate stress scenario requires replay")
            interface._verify_ports(path, m["escapes"], fills=checks.fills(path))
            accepted.append((m, path))
        except (ValueError, ArithmeticError, RuntimeError, KeyError, OSError) as exc:
            notes.append(f"declared current screen: {type(exc).__name__}: {exc}")
    return accepted
