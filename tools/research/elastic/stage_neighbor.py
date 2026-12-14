# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional DC preview of existing protected planner proposals."""
from copy import deepcopy

from haslam.board.kicad_file import load
from haslam.board.model import rings_to_poly
from haslam.stage.neighbor import preview
from stage_electrical import necks


def screened(pair, cells, checks, *, injection, count=4, margin_mm=.025):
    """Rerank a fixed shortlist, leaving unresolved trials in fallback order.

    Do not mix independent stress watts into a simultaneous DC score.
    Unmodeled nets, displaced polygons or a numerical failure cannot earn
    a favorable rank. All trials still go through the original referee.
    """
    moves = necks(pair, cells, checks, policy="protected", injection=injection,
                  margin_mm=margin_mm)
    if not moves or count <= 0:
        return moves
    m, path = pair
    board = load(str(path))
    fills = checks.fills(path)

    def score(move):
        _, (net,), _, request = move
        field = request["stress"]
        exits, flow = m["escapes"], injection
        if field != "dc_screen":
            rows = [r for r in m[field]["results"] if r["net"] == net
                    and r.get("state") == "nominal" and r.get("cases")]
            if len(rows) != 1:
                return float("inf")
            row, = rows
            exits = [deepcopy(e) for e in exits if e["net"] == net]
            if len(exits) != 1:
                return float("inf")
            exits[0]["port"]["current_A"] = row["load_A"]
            flow = max(row["cases"], key=lambda c: c["loss_W"])["injection"]
        try:
            rows = preview(board, fills, exits, flow, net, request["layer"],
                           rings_to_poly(request["profile"]))
        except (ValueError, ArithmeticError, RuntimeError) as error:
            request["preview_error"] = str(error)
            return float("inf")
        request["preview"] = rows
        if len(rows) != 1 or rows[net]["state"] != "estimated":
            return float("inf")
        row = rows[net]
        return row["delta_W"] + row["mesh_W"]

    return rank_within_scope(moves, count, score)


def rank_within_scope(moves, count, score):
    """Preserve every independent stress slot, including unresolved scopes."""
    result = list(moves)
    groups = {}
    for i, (_, nets, _, request) in enumerate(result[:count]):
        field = request["stress"]
        key = (field, None if field == "dc_screen" else tuple(nets))
        groups.setdefault(key, []).append(i)
    for slots in groups.values():
        ranked = sorted([result[i] for i in slots], key=score)
        for i, move in zip(slots, ranked):
            result[i] = move
    return result
