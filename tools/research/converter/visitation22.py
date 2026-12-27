# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched local-search forks of saved production prefixes. Never refit on the next child."""
import argparse
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
from time import perf_counter
from unittest.mock import patch

from haslam.stage import allocation, dispatch, field_search, population, shared


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def inputs(root):
    rows = read(root / "progress.json")["members"]
    if not rows or rows[0]["tag"] != "incumbent":
        raise ValueError("expected a production incumbent")
    for i, row in enumerate(rows):
        if i and (row["tag"] != f"p{i-1}" or not row.get("local")):
            raise ValueError("requires consecutive completed local rounds")
        if not shared.clean(row) or dispatch.digest(root / row["tag"] / "out.kicad_pcb") != row["output"]:
            raise ValueError("changed or invalid historical parent")
    return rows


def field(root, row):
    """Reuse only the original, board-bound field receipt, with its original solver key."""
    path = root / row["tag"] / "field.json"
    if not path.exists():
        return {}
    raw = read(path)
    key = raw["key"]
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("invalid field key")
    if (raw.get("status")=="unavailable" and raw.get("reason") and
            raw.get("output")==row["output"] and "field" not in raw):
        # The solver intentionally caches only successful field solves.
        # No field evidence or vote is available for this parent.
        return {}
    restored = field_search.restored(root / "field-cache" / (key+".json"), key, row["output"])
    if not restored or restored.get("field") != raw.get("field"):
        raise ValueError("unverified field replay")
    return restored


def choose(root, prefix, enabled):
    """Same archive, mutation and field tournament. Off uses the ordinary least-visited fallback."""
    history = deepcopy(prefix)
    turn = len(history)-1
    archive = population.archive(history)
    # Earlier production receipts used screen objectives even in local
    # mode. Infer the policy from completed prefix data only.
    local=any(r.get("requested_focus") in population.LOCAL_FOCUSES for r in history)
    with nullcontext() if enabled else patch.object(allocation, "choose", return_value=None):
        parent, focus = population.mutation(history,local_only=local)
    first = parent["tag"]
    selection = parent.get("selection") if enabled else None
    if selection and selection["parent"] != first:
        raise ValueError("selection receipt does not name nominee")
    lookup = {}
    def evaluate(row):
        lookup[row["tag"]] = field(root, row)
        return lookup[row["tag"]]
    if turn % 2 == 0 and shared.clean(parent) and not parent.get("local"):
        if turn:
            data = evaluate(parent)
            if data:
                parent = dict(parent, rail_field=data["field"])
    else:
        tournament = field_search.Search(root)
        tournament.evaluate = evaluate
        parent = tournament.choose(history, parent, turn % 2 == 0)
    # In off mode a parent may itself be an older child. Its selection
    # recorded its own ancestry, never the current decision.
    if not enabled:
        parent.pop("selection", None)
    info = dict(nominee=first, parent=parent["tag"], focus=focus,
                projection=(selection or {}).get("projection"),
                frontier=[row["tag"] for row in archive],
                field_missing=sorted(t for t,x in lookup.items() if not x))
    return parent, info


def generate(root, rows, parent, info, seed):
    """Give the actual local router one call in a disposable workspace."""
    from haslam.route import drc
    with tempfile.TemporaryDirectory(prefix="visit22-") as tmp:
        stage = Path(tmp)
        for stem in ("in", "plane", parent["tag"]+"/out"):
            for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
                path = root / (stem+suffix)
                if path.is_file():
                    dst = stage / (stem+suffix)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, dst)
        offers = stage / parent["tag"] / "offers"
        offers.mkdir()
        for name in parent["selected"].values():
            if Path(name).name != name:
                raise ValueError("bad specialist filename")
            shutil.copyfile(root / parent["tag"] / "offers" / name, offers / name)
        start = perf_counter()
        child = population.route(stage, "probe", plane=parent["plane"], seed=seed, seconds=0,
                                 focus=info["focus"], parent=parent, history=rows, shared_trials=1,
                                 incremental=True, local_only=True)
        elapsed = perf_counter()-start
        if not child:
            return dict(generated=False, seconds=elapsed)
        path = stage / "probe/out.kicad_pcb"
        if (child["parent"] != parent["tag"] or child["parent_sha"] != parent["output"]
                or child["output"] != dispatch.digest(path) or child["selected"] != parent["selected"]):
            raise ValueError("unmatched child")
        report = drc.run(str(path), str(stage / "check.json"), cache=False)
        board = dispatch.load(path)
        if (report["unconnected_items"] or any(v["severity"] == "error" for v in report["violations"])
                or not all(dispatch.measure(board, read(offers / name))["retained"]
                           for name in parent["selected"].values())):
            raise ValueError("proposal failed independent recheck")
        return dict(generated=True, seconds=elapsed, realized=child.get("operator",child["focus"]),
                    mode=child["local"]["proposal"]["mode"], output=child["output"],
                    novel=all(r["output"] != child["output"] for r in rows))


def replay(root, *, proposals=False):
    rows = inputs(root)
    turns = []
    for end in range(2, len(rows)+1):
        prefix = rows[:end]
        existing = rows[end] if end < len(rows) else {}
        seed = rows[0]["seed"]+end-2
        if existing and existing["seed"] != seed:
            raise ValueError("nonconsecutive production seeds")
        turn = dict(seed=seed, recorded=existing.get("parent"),
                    recorded_nominee=(existing.get("selection") or {}).get("parent"))
        for enabled in (False, True):
            parent, info = choose(root, prefix, enabled)
            if proposals:
                info.update(generate(root, prefix, parent, info, seed))
            turn["on" if enabled else "off"] = info
        turns.append(turn)
    return dict(completed=(root/"delivery.json").is_file(), base=rows[0]["output"],
                rounds=len(rows)-1, turns=turns)


def summary(cases):
    counts = Counter()
    for case in cases:
        counts["completed" if case["completed"] else "progress"] += 1
        for mode in ("on", "off"):
            counts[mode+"_unique_visits"] += len({t[mode]["parent"] for t in case["turns"]})
            counts[mode+"_unique_nominees"] += len({t[mode]["nominee"] for t in case["turns"]})
        for turn in case["turns"]:
            a, b = turn["on"], turn["off"]
            counts["pairs"] += 1
            counts["changed_nominee"] += a["nominee"] != b["nominee"]
            counts["changed_parent"] += a["parent"] != b["parent"]
            counts["changed_focus"] += a["focus"] != b["focus"]
            if turn["recorded"]:
                counts["observed"] += 1
                counts["recorded_override"] += turn["recorded"] != turn["recorded_nominee"]
                counts["reproduced"] += (turn["recorded"] == a["parent"] and
                                         turn["recorded_nominee"] == a["nominee"])
            for mode in ("off", "on"):
                row = turn[mode]
                counts[mode+"_overrides"] += row["parent"] != row["nominee"]
                counts[mode+"_missing_field"] += bool(row["field_missing"])
                if "generated" in row:
                    counts[mode+"_attempts"] += 1
                    counts[mode+"_generated"] += row["generated"]
                    counts[mode+"_new"] += row.get("novel", False)
            if a.get("generated") and b.get("generated"):
                counts["paired_success"] += 1
                counts["different_output"] += a["output"] != b["output"]
                counts["changed_operator"] += a["mode"] != b["mode"]
    return dict(counts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("roots", nargs="+", type=Path)
    p.add_argument("--proposals", action="store_true", help="run actual routing, refill and KiCad DRC")
    args = p.parse_args()
    if len({r.resolve() for r in args.roots}) != len(args.roots):
        p.error("duplicate search")
    cases = [replay(r, proposals=args.proposals) for r in args.roots]
    print(json.dumps(dict(cases=cases, totals=summary(cases)), allow_nan=False))


if __name__ == "__main__":
    main()
