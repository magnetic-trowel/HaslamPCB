# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit one fresh no-copper benchmark seed. Only an explicitly pinned run may
produce an independent copy with machine-generated last-mile locks released.

This is a control for the layout experiment, never a user PCB editor. The host
must freeze the trusted inputs after running its own neutral placement and
routing. A self-reported hash from an agent is not evidence of origin.
"""
import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from haslam.board import sexpr
from haslam.board.kicad_file import load
from haslam.route import critical_write as writer


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def anchors(board):
    items = [f for f in board.footprints if f.locked]
    table = {f.ref: (f.lib_id,f.x,f.y,f.rot%360,f.side) for f in items}
    require(len(table)==len(items), "duplicate locked reference")
    return table


def art_layers(node):
    """Accept graphic-only footprints. The footprint's own Cu layer specifies side."""
    drawings = {"fp_arc", "fp_circle", "fp_curve", "fp_line", "fp_poly", "fp_rect",
                "fp_text", "fp_text_box"}
    metadata = {"at", "attr", "descr", "tags", "layer", "locked", "uuid", "embedded_fonts",
                "duplicate_pad_numbers_are_jumpers", "path", "sheetname", "sheetfile"}
    allowed = {"F.SilkS", "B.SilkS", "F.Fab", "B.Fab", "Dwgs.User", "Cmts.User"}
    layers = []
    require(sexpr.value(node, "layer") in ("F.Cu", "B.Cu"), "ambiguous artwork side")
    for item in node[2:]:
        require(isinstance(item, list) and item, "unsupported artwork atom")
        if item[0] in metadata:
            continue
        require(item[0] in drawings | {"property"}, "non-graphic artwork member")
        layer = sexpr.value(item, "layer")
        require(layer in allowed and len(list(sexpr.kids(item, "layer"))) == 1
                and sexpr.first(item, "layers") is None, "unsupported artwork layer")
        if item[0] in drawings:
            layers.append(layer)
    require(layers, "no graphics in extra lock")
    return sorted(set(layers))


def locked_art(path, extra, before):
    """Fingerprint every locked footprint in both the raw and geometry readers."""
    board = load(path)
    root = sexpr.parse(path.read_text(encoding="utf-8-sig"))
    require(not any(item.locked for item in board.tracks + board.vias + board.zones),
            "artwork requires no routing or zone locks")
    if before:
        require(not board.copper and not any(
            obj[0].startswith("gr_") and str(sexpr.value(obj, "layer")).endswith(".Cu")
            for obj in root if isinstance(obj, list)), "authored copper artwork")
        require(not any(sexpr.first(z, key) is not None for z in sexpr.kids(root, "zone")
                        for key in ("filled_polygon", "fill_segments")), "inherited copper fill")
    nodes = list(sexpr.kids(root, "footprint"))
    by_id = {sexpr.value(item, "uuid"): item for item in nodes}
    require(len(by_id) == len(nodes) and all(by_id), "ambiguous footprint identity")
    locked = {}
    for fp in board.footprints:
        if not fp.locked:
            continue
        item = by_id.get(fp.uuid)
        require(item and sexpr.flag(item, "locked"), "locked footprint identity differs")
        entry = dict(uuid=fp.uuid, object_sha256=fingerprint(item),
                     geometry_sha256=fingerprint(fp.to_dict()))
        if fp.ref in extra:
            require(not fp.pads and not fp.edge_cuts and not fp.net_ties, "electrical or cut artwork")
            entry["drawing_layers"] = art_layers(item)
        locked[fp.ref] = entry
    require(len(locked) == sum(bool(sexpr.flag(n, "locked")) for n in nodes),
            "locked identity count differs")
    return locked


def copper(path, fixed=None):
    """Cross-check parsed copper against the file writer, including all identifiers."""
    board = load(path)
    if fixed is not None:
        require(anchors(board)==fixed, "fixed anchors changed")
    items = board.tracks + board.vias
    written = writer.routing(path)
    require(len(items) == len(written), "unsupported routing item")
    flags = {item.uuid: item.locked for item in items}
    require(len(flags) == len(items) and all(flags), "duplicate or empty UUID")
    require({item["uuid"]: item["locked"] for item in written} == flags, "parser disagreement")
    geometry = {}
    for item in items:
        data = asdict(item)
        data.pop("locked")
        geometry[item.uuid] = data
    return geometry, {uid for uid, locked in flags.items() if locked}


def provenance(seed, routed=None):
    """Return the host's evidence. Refuse inherited, protected or ambiguous locks."""
    data = seed.parent
    raw = routed or seed/"routed.kicad_pcb"
    src = seed/"board.kicad_pcb" if (seed/"board.kicad_pcb").exists() else raw
    paths = dict(start=data/"start.kicad_pcb", placed=seed/"placed.kicad_pcb", raw=raw, board=src,
                 fixed=data/"fixed.json", place=seed/"place.json", route=seed/"route.json")
    rules = {}
    for suffix in (".kicad_pro", ".kicad_dru"):
        policy = data/("reference"+suffix)
        if policy.is_file():
            paths[suffix] = policy
            rules[suffix] = policy
    hashes = {k:digest(v) for k,v in paths.items()}
    fixed = anchors(load(paths["start"]))
    declared = set(read(paths["fixed"]))
    extra = set(fixed) - declared
    require(declared <= set(fixed), "locked interfaces differ from declaration")
    for key in ("start", "placed"):
        require(not copper(paths[key],fixed)[0], "authored or inherited routes present")
    require(not read(paths["place"])["physics"], "specialist placement")
    require(set(read(paths["place"])["fixed"]["refs"]) == set(read(paths["fixed"])), "anchor mismatch")
    report = read(paths["route"])
    require(str(report["seed"]) == seed.name and report["status"] == "routed", "not a completed seed")
    require(report["fixed_items"] == report["soft_items"] == 0, "protected pre-route copper")
    require(report["opts"]["passes"] == 0, "router finish enabled")
    geometry, locks = copper(src,fixed)
    require(geometry and (geometry, locks) == copper(raw,fixed), "raw route and saved copper differ")
    if extra:
        require(not locks, "cannot release any route lock with additional artwork")
        locked = locked_art(paths["start"], extra, True)
        for key in ("placed", "raw", "board"):
            require(locked_art(paths[key], extra, key == "placed") == locked,
                    "locked geometry or identity changed")
    joins = [step for step in report["repair"]["rounds"] if step.get("kept") and
             step.get("level") == "last_mile free"]
    require(sum(step["added"] for step in joins) == len(locks), "unattributed route locks")
    require(all(not step["ripped"] and not step["pruned"] and not step["ripped_soft"]
                for step in joins), "complex last-mile provenance")
    evidence = dict(schema="haslam.review.neutral-locks/1", fixture=data.name, seed=int(seed.name),
                    sha256=hashes, geometry_sha256=fingerprint(geometry),
                    generated_locks={uid:geometry[uid]["net"] for uid in sorted(locks)},
                    counts=dict(Counter(geometry[uid]["net"] for uid in locks)))
    if extra:
        evidence["unchanged_art"] = dict(copy_only=True, refs=sorted(extra), locked=locked)
    evidence["authorization_sha256"] = fingerprint(evidence)
    return evidence, src, rules


def expected_text(src, locked):
    """Independently bound the exact allowed difference to standalone route flags."""
    text = src.read_text(encoding="utf-8")
    blocks, cursor = [], 0
    for item in writer.routing(text):
        if item["uuid"] in locked:
            a,b = item["start"],item["end"]
            clean, count = re.subn(r"\n\t\t\(locked yes\)(?=\n)", "", text[a:b])
            require(count == 1, "unsupported lock spelling")
            blocks.extend((text[cursor:a],clean))
            cursor = b
    return "".join(blocks) + text[cursor:]


def derive(seed, output, authorization, routed=None):
    evidence, src, rules = provenance(seed, routed)
    require(authorization == evidence["authorization_sha256"], "untrusted or stale provenance")
    ids = set(evidence["generated_locks"])
    require(not output.exists(), "output must be a new directory")
    with TemporaryDirectory() as folder:
        test = Path(folder)/"board.kicad_pcb"
        if "unchanged_art" in evidence:
            require(not ids, "artwork control is copy-only")
            test.write_bytes(src.read_bytes())
            require(digest(test) == evidence["sha256"]["board"], "copy differs")
            evidence["copied_unchanged"] = True
        else:
            writer.edit(src, test, unlock=ids)
        require(test.read_text(encoding="utf-8") == expected_text(src, ids), "non-lock text changed")
        geometry, remaining = copper(test)
        require(not remaining and fingerprint(geometry) == evidence["geometry_sha256"], "geometry mismatch")
        evidence.update(derived_sha256=digest(test), geometry_equal=True, only_route_locks_changed=True)
        files = {"board.kicad_pcb":test.read_bytes()}
        for suffix, path in rules.items():
            data = path.read_bytes()
            require(sha256(data).hexdigest() == evidence["sha256"][suffix], "project rules changed")
            files["board"+suffix] = data
        require(provenance(seed, routed)[0]["authorization_sha256"] == authorization, "inputs changed")
        output.mkdir(parents=True, exist_ok=False)
        for name,payload in files.items():
            with (output/name).open("xb") as f:
                f.write(payload)
        (output/"provenance.json").write_text(json.dumps(evidence, indent=1, sort_keys=True)+"\n")
    return evidence


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("seed", type=Path, help="data/<fixture>/<seed>")
    ap.add_argument("--routed", type=Path, help="saved raw route if archived separately")
    ap.add_argument("--new-directory", type=Path)
    ap.add_argument("--authorize-generated-locks", metavar="SHA256", help="pinned authorization_sha256")
    args = ap.parse_args()
    if bool(args.new_directory) != bool(args.authorize_generated_locks):
        ap.error("creating a new control requires explicit authorization of the exact input hashes")
    if args.new_directory:
        result = derive(args.seed, args.new_directory, args.authorize_generated_locks, args.routed)
    else:
        result = provenance(args.seed, args.routed)[0]
    print(json.dumps(result, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
