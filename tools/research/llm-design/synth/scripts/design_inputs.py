# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a routed seed, a size search and a stage's verdict rest on, as content hashes (pipeline.py, size_search.py).

A result counts only while the inputs it came from are still the design's. Before, seeds were counted by being in the
folder and stages by file times, so after a design edit three seeds of the previous circuit passed `layout`, and the
first of them went on to `physics` and `fab` (audit 2026-12-24).

`route`: what the router works from; another value needs another layout:
    circuit      netlist.json: each part's reference, value, footprint, DNP and the net of each pin
    geometry     board.json without its notes and outline (layers, stackup, zones, slots, keep-outs, fixed parts)
    outline      [W, H]
    rules        <slug>.kicad_pro and .kicad_dru
    footprints   the design's own footprint files
    loads        rated currents and injection shapes used to plan and grow copper
`judge`: what the width gate reads beyond that (the rest of netlist.json). Another
value needs only a new judgement of the routed board.
`intent`: <slug>.haslam_intent.json: it guides the placer, but a board is judged under the current one, so the physics
stage copies it to the seed and evaluates again.
Part fields (LCSC, MPN) are not here: sch_to_board.py --update carries them onto the routed board at the fab stage.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

SEED_FILE = "inputs.json"            # in a seed's folder: `seed_inputs` when its routing began


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def file_hash(p):
    """The content's hash, or None when there is no such file."""
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return None


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def circuit(netlist, values=True):
    return sorted([p["ref"], p.get("value") if values else None, p.get("footprint"), bool(p.get("dnp")),
                   sorted((n, x.get("net")) for n, x in (p.get("pins") or {}).items())]
                  for p in (netlist or {}).get("parts", []) if p.get("ref"))


def _no_notes(x):
    if isinstance(x, dict):
        return {k: _no_notes(v) for k, v in x.items() if k != "note"}
    return [_no_notes(v) for v in x] if isinstance(x, list) else x


def _rules(out, slug):
    return [file_hash(Path(out) / f"{slug}{ext}") for ext in (".kicad_pro", ".kicad_dru")]


def _footprints(design_dir):
    d = Path(design_dir) / "footprints"
    return [[str(f.relative_to(d)), file_hash(f)] for f in sorted(d.rglob("*.kicad_mod"))]


def seed_inputs(out, slug, board_json, outline):
    """{"route": {name: hash}, "judge": hash, "intent": hash} of a build's out/ folder at an outline."""
    out = Path(out)
    nl, geo = load(out / "netlist.json"), dict(load(board_json) or {})
    injections = out / "width_injections.json"
    if not injections.is_file():
        injections = out.parent / "width_injections.json"
    ratings = {n["name"]: n["i_max"] for n in (nl or {}).get("nets", []) if n.get("i_max")}
    for k in ("outline", "outline_required"):
        geo.pop(k, None)
    return dict(route=dict(circuit=digest(circuit(nl)), geometry=digest(_no_notes(geo)),
                           loads=digest([ratings, load(injections)]),
                           outline=digest([float(v) for v in outline or []]), rules=digest(_rules(out, slug)),
                           footprints=digest(_footprints(out.parent)),
                           modules=digest([file_hash(out.parent / n) for n in ("modules.json", "power.json")]
                                          + [file_hash(out / (slug + suffix)) for suffix in
                                             (".power.json", ".synth-power.json", ".components.json")])),
                judge=digest(nl),
                intent=file_hash(out / f"{slug}.haslam_intent.json"))


def size_inputs(out, slug, board_json):
    """{name: hash} a size search rests on: the seed's `route` inputs without the outline it searches for and without
    the part values, which do not change what fits."""
    r = seed_inputs(out, slug, board_json, [])["route"]
    r.pop("outline")
    return dict(r, circuit=digest(circuit(load(Path(out) / "netlist.json"), values=False)))


def changed(old, new):
    """The names whose hash differs between two {name: hash} dicts (nested ones as name.sub), in order."""
    if not isinstance(old, dict) or not isinstance(new, dict):
        return ["everything"] if old != new else []
    out = []
    for k in sorted(set(old) | set(new)):
        a, b = old.get(k), new.get(k)
        if a != b:
            out += [f"{k}.{s}" for s in changed(a, b)] if isinstance(a, dict) and isinstance(b, dict) else [k]
    return out
