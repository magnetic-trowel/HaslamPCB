# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare immutable R9 edit requests with raw saved KiCad 10 copper.

This is an independent read-only audit. It does not call KiCad, the editor,
the review solver, or any projection routine. Geometry is compared on the
editor's integer nanometre grid. Input UUIDs bind every surviving object.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path

from haslam.board import sexpr as sx


def require(test, issue):
    if not test:
        raise ValueError(issue)


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def nm(x):
    require(type(x) in (int, float, str) and math.isfinite(float(x)), "invalid coordinate")
    return round(float(x) * 1_000_000)


def point(values):
    require(len(values) == 2, "not a planar point")
    return tuple(map(nm, values))


def member(obj, key):
    nodes = list(sx.kids(obj, key))
    require(len(nodes) == 1, "missing or repeated " + key)
    return nodes[0]


def ring(points):
    """Cyclic start and winding are immaterial. Extra vertices still count."""
    pts = tuple(point(row) for row in points)
    if len(pts) > 1 and pts[-1] == pts[0]:
        pts = pts[:-1]
    require(len(pts) >= 3, "short zone polygon")
    low = min(pts)
    return min(p[i:] + p[:i] for p in (pts, pts[::-1]) for i, pt in enumerate(p) if pt == low)


def polygon(obj):
    rows = member(obj, "pts")[1:]
    require(all(row[0] == "xy" for row in rows), "unsupported curved zone")
    return ring(row[1:] for row in rows)


def objects(path):
    root = sx.parse(path.read_text(encoding="utf-8-sig"))
    require(root[0] == "kicad_pcb" and int(sx.value(root, "version")) > 20241229,
            "a KiCad 10 named-net board is required")
    index = {}
    for obj in root[1:]:
        if not isinstance(obj, list):
            continue
        uid = sx.value(obj, "uuid")
        if (not uid and not obj[0].startswith("gr_")
                and obj[0] not in {"segment", "via", "arc", "zone", "footprint"}):
            continue
        require(uid and uid not in index, "duplicate or missing UUID")
        index[uid] = obj
    return index


def protected_fill(node):
    return Counter((sx.value(poly, "layer"), polygon(poly)) for poly in sx.kids(node, "filled_polygon"))


def appearance(node, width=False):
    ignore = {"filled_polygon"} if node[0] == "zone" else set()
    if width:
        ignore.add("width")
    return [e for e in node if not isinstance(e, list) or e[0] not in ignore]


def actual(node):
    """Signature of one new primitive. Existing items are checked by UUID."""
    kind = node[0]
    net = member(node, "net")[1]
    require(not sx.flag(node, "locked"), "unexpected new lock")
    fields = {"segment": {"net", "uuid", "start", "end", "width", "layer"},
              "via": {"net", "uuid", "at", "size", "drill", "layers"},
              "zone": {"net", "uuid", "layer", "priority", "hatch", "connect_pads",
                       "min_thickness", "fill", "polygon", "filled_polygon"}}
    require(kind in fields and all(isinstance(t,list) and t[0] in fields[kind] for t in node[1:]),
            "unexpected new primitive or property")
    if kind == "segment":
        a, b = sorted(point(member(node, key)[1:]) for key in ("start", "end"))
        shape = (member(node, "layer")[1], a, b, nm(member(node, "width")[1]))
    elif kind == "via":
        require(isinstance(node[1], list) and not sx.first(node, "padstack"), "unsupported via type")
        shape = (tuple(member(node, "layers")[1:]), point(member(node, "at")[1:]),
                 nm(member(node, "size")[1]), nm(member(node, "drill")[1]))
    elif kind == "zone":
        connect = member(node, "connect_pads")
        require(connect[1] == "yes" and not sx.first(node, "keepout"), "unsupported zone connection")
        fill = member(node, "fill")
        require(fill[1] == "yes" and sx.value(fill, "mode", "solid") == "solid",
                "added zone is not solid")
        settings = (nm(member(connect, "clearance")[1]), nm(member(node, "min_thickness")[1]))
        shape = (member(node, "layer")[1], int(member(node, "priority")[1]),
                 polygon(member(node, "polygon")), settings)
    else:
        raise ValueError("unexpected new object of type " + kind)
    return kind, net, shape


def requested(edit, priority, board, *, assisted, zone_defaults):
    geometry = edit.get("geometry", {})
    require(not geometry.keys() - {"vias","tracks","pours","pending"}, "unsupported request geometry")
    for t in geometry.get("tracks", []):
        a, b = sorted((point(t["start"]), point(t["end"])))
        yield "segment", t["net"], (t["layer"], a, b, nm(t["width"]))
    for v in geometry.get("vias", []):
        yield "via", v["net"], (tuple(v["layers"]), point(v["at"]), nm(v["size"]), nm(v["drill"]))
    for i, zone in enumerate(geometry.get("pours", []), 1):
        net = zone["net"]
        gap = 0.5 if assisted else zone_defaults.get("min_clearance", 0.5)
        if zone.get("board_clearance"):
            netclass = board.nets[net].netclass if net in board.nets else "Default"
            rule = board.rules.netclasses.get(netclass)
            gap = max(board.rules.clearance, (rule.clearance if rule else 0) or 0)
        settings = (nm(gap), nm(0.25 if assisted else zone_defaults.get("min_thickness", 0.25)))
        yield "zone", net, (zone["layer"], priority + i, ring(zone["ring"]), settings)


def summarize_delta(missing, unexpected):
    """Pair unexplained nets only when the entire geometry agrees exactly."""
    def compact(item):
        kind, net, shape = item
        if kind == "zone":
            shape = shape[:2] + (sha256(str(shape[2]).encode()).hexdigest(), shape[3])
        return dict(kind=kind, net=net, shape_nm=shape)

    swaps = []
    for kind, net, shape in missing.elements():
        for other in unexpected:
            if unexpected[other] and other[0] == kind and other[2] == shape and other[1] != net:
                unexpected[other] -= 1
                missing[kind, net, shape] -= 1
                swaps.append(dict(**compact((kind, net, shape)), saved_net=other[1]))
                break
    return dict(reassigned=swaps,
                missing=[compact(x) for x in missing.elements()],
                unexpected=[compact(x) for x in unexpected.elements()])


def compare(source, target, edit, *, editable, preserve, assisted=False, peers=True):
    require(not edit.keys() - {"tracks","width","remove","geometry","editable_nets","preserve_nets"},
            "unknown edit fields")
    before, after = objects(source), objects(target)
    protected = set(preserve) | {sx.value(n, "net") for n in before.values() if sx.flag(n, "locked")}
    available = set(editable) - protected
    if "editable_nets" in edit:
        require(set(edit["editable_nets"]) == set(editable), "requested rights differ")
    if "preserve_nets" in edit:
        require(set(edit["preserve_nets"]) == set(preserve), "preservation mismatch")
    widths, removals = {}, edit.get("remove", {})
    by_net = edit.get("width", {})
    used = set()
    for uid, obj in before.items():
        net = sx.value(obj, "net")
        if obj[0] not in ("segment", "arc") or net not in by_net or sx.flag(obj, "locked"):
            continue
        widths[uid] = nm(by_net[net])
        used.add(net)
    require(used == set(by_net), "unbound width edit")
    explicit = set()
    for ref, value in edit.get("tracks", {}).items():
        ids = [key for key in before if ref in (key, key[:8])]
        require(len(ids) == 1 and ids[0] not in explicit, "ambiguous width target")
        uid = ids[0]
        require(before[uid][0] in ("segment", "arc"), "width must name a track")
        widths[uid] = nm(value)
        explicit.add(uid)
    for uid, kind in removals.items():
        require(assisted and kind in {"segment","via"} and uid in before and before[uid][0] == kind
                and uid not in widths, "invalid removal")
    for uid in set(widths) | set(removals):
        require(sx.value(before[uid], "net") in available and not sx.flag(before[uid], "locked"),
                "unapproved modification")
    priority = max((int(sx.value(n, "priority", "0")) for n in before.values() if n[0] == "zone"), default=0)
    board = None
    if any(z.get("board_clearance") for z in edit.get("geometry", {}).get("pours", [])):
        from haslam.board.kicad_file import load
        board = load(source)
    project = source.with_suffix(".kicad_pro")
    settings = read(project).get("board",{}).get("design_settings",{}) if project.is_file() else {}
    zone_defaults = settings.get("defaults",{}).get("zones",{})
    wanted = Counter(requested(edit, priority, board, assisted=assisted, zone_defaults=zone_defaults))
    require(all(n in available for _, n, _ in wanted), "addition on a protected or unloaded net")
    realized = Counter(actual(after[k]) for k in sorted(after.keys()-before.keys()))
    discrepancies = []
    planes = []
    for uid, original in before.items():
        obj = after.get(uid)
        if uid in removals:
            if obj is not None:
                discrepancies.append([uid, "removal not executed"])
            continue
        if not obj:
            discrepancies.append([uid, "missing existing object"])
            continue
        if appearance(original, uid in widths) != appearance(obj, uid in widths):
            discrepancies.append([uid, "changed original object", original[0]])
        if uid in widths and nm(member(obj, "width")[1]) != widths[uid]:
            discrepancies.append([uid, "incorrect width", widths[uid], nm(member(obj, "width")[1])])
        if original[0] == "zone" and protected_fill(original) != protected_fill(obj):
            net = sx.value(original, "net")
            if net in protected or sx.flag(original,"locked"):
                discrepancies.append([uid, "protected fill changed"])
            else:
                planes.append(net)
    sidecars = []
    if peers:
        for suffix in (".kicad_pro", ".kicad_dru"):
            left, right = source.with_suffix(suffix), target.with_suffix(suffix)
            if left.is_file() != right.is_file() or (left.is_file() and sha(left) != sha(right)):
                sidecars.append(suffix)
    return dict(matches=not discrepancies and not sidecars and wanted == realized,
                source_sha256=sha(source), saved_sha256=sha(target),
                counts=dict(additions=wanted.total(), widths=len(widths), removals=len(removals),
                            objects=len(before), locked=sum(bool(sx.flag(n, "locked")) for n in before.values())),
                changed_existing=discrepancies, changed_rules=sidecars,
                changed_unprotected_fills=sorted(set(planes)),
                **summarize_delta(wanted-realized, realized-wanted))


def ordinary(work, key, attempt):
    return work/"ordinary"/key if attempt == 1 else work/"retry"/key/str(attempt)


def bindings(request, shown, mapping):
    """Verify that only the board-local T identifiers were translated."""
    translated = dict(shown)
    if shown.get("tracks") and mapping:
        translated["tracks"] = {mapping[k]:v for k,v in shown["tracks"].items()}
    require(translated == request, "edit changed between model and editor")


def aliases(source, geometry, mapping):
    """Bind the model's opaque labels to saved strokes, including their direction."""
    if not mapping:
        return
    table = objects(source)
    tracks = {k:v for k,v in table.items() if v[0] in ("segment","arc")}
    require(set(mapping) == {t[0] for t in geometry["tracks"]} and len(mapping) == len(tracks),
            "incomplete opaque labels")
    prefixes = {uid[:8]:obj for uid,obj in tracks.items()}
    require(len(prefixes) == len(tracks) == len(set(mapping.values())), "ambiguous opaque label")
    for label, net, layer, width, a, b, mid, locked in geometry["tracks"]:
        obj = prefixes[mapping[label]]
        require(net == sx.value(obj,"net") and layer == sx.value(obj,"layer")
                and nm(width) == nm(sx.value(obj,"width")) and locked == sx.flag(obj,"locked")
                and point(a) == point(member(obj,"start")[1:])
                and point(b) == point(member(obj,"end")[1:])
                and (point(mid) if mid else None) == (point(member(obj,"mid")[1:])
                                                       if obj[0] == "arc" else None),
                "model-visible track and identifier differ")


def report(work, branches, selection):
    inputs = read(work/"inputs.json")
    rows, selected = [], defaultdict(list)
    if selection:
        directory = work/selection
        require(sha(directory/"audit.json") == read(directory/"frozen.json")["audit.json"],
                "selection has changed")
        for entry in read(directory/"audit.json"):
            if entry["chosen"]:
                selected[Path(entry["file"]).resolve()].append(entry["arm"])
    for key, info in sorted(inputs.items()):
        start = work/"starts"/key
        original = start/"board.kicad_pcb"
        if not info["native"]["clear"]:
            continue
        require(sha(original) == info["files"][".kicad_pcb"], "source changed")
        aliases(original, read(start/"geometry.json"), info.get("trackids"))
        source_roles = read(Path(info["data"])/"roles.json")
        preserve, editable = source_roles["preserve_nets"], list(read(start/"loads.json"))

        def inspect(path, edit, arm, label, status, saved_hash, *, assisted=False):
            row = dict(case=key, arm=arm, option=label, status=status,
                       chosen_by=sorted(selected[path.resolve()]))
            if not path.is_file():
                row["state"] = "not_materialized"
            else:
                try:
                    require(saved_hash and sha(path) == saved_hash, "candidate digest differs")
                    result = compare(original, path, edit, editable=editable, preserve=preserve,
                                     assisted=assisted)
                    row.update(result, state="exact" if result["matches"] else "diverged")
                except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
                    row.update(state="unverified", reason=str(exc) if type(exc) is ValueError
                               else type(exc).__name__)
            rows.append(row)

        for i in range(1, 5):
            d = ordinary(work, key, i)
            if not (d/"outcome.json").is_file():
                continue
            outcome = read(d/"outcome.json")
            request = read(d/"request.json") if (d/"request.json").exists() else {}
            if (d/"shown.json").is_file():
                bindings(request, read(d/"shown.json"), info.get("trackids"))
            inspect(d/"board.kicad_pcb", request, "ordinary" if i == 1 else "retry",
                    "candidate" if i == 1 else f"retry-{i}", outcome["status"],
                    outcome.get("files", {}).get(".kicad_pcb"))
        for arm in branches:
            d = arm/key
            if not (d/"trials/result.json").is_file():
                continue
            result = read(d/"trials/result.json")
            review = read(d/"review.out")
            require(result["parent_sha256"] == review["board_sha256"] == sha(original),
                    "assisted parent differs")
            variants = {v["id"]:v for v in review["assist"]["variants"]}
            for label, trial in result["rows"].items():
                folder = d/"trials"/label
                path = folder/"board.kicad_pcb"
                uid = trial.get("id")
                if label == "input":
                    edit = {}
                elif label == "candidate":
                    edit = read(work/"ordinary"/key/"request.json")
                else:
                    require(uid in variants and trial["kind"] == variants[uid]["kind"], "trial differs")
                    edit = variants[uid]["edit"]
                    if (folder/"stage.json").is_file():
                        stage = read(folder/"stage.json")
                        require(stage["variant"] == uid and stage["parent_sha256"] == sha(original),
                                "staged identity differs")
                inspect(path, edit, arm.name, label, trial["status"],
                        trial.get("native",{}).get("board_sha256"), assisted=label != "candidate")
    return {"schema":"haslam.review.realization-audit/1","rows":rows,
            "counts":dict(Counter(row["state"] for row in rows))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("campaign", type=Path)
    p.add_argument("--arm", type=Path, action="append", default=[])
    p.add_argument("--select")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    work = args.campaign.resolve()
    output = report(work, [work/d for d in args.arm], args.select)
    args.out.write_text(json.dumps(output, sort_keys=True, indent=1, allow_nan=False)+"\n")
    print(output["counts"])
    for row in output["rows"]:
        if row["state"] not in {"exact","not_materialized"}:
            print(row["case"],row["arm"],row["option"],row["status"],row["state"],
                  row.get("reason", ""), "net_changes",len(row.get("reassigned",[])),
                  "original",len(row.get("changed_existing",[])), "selected",row["chosen_by"])
    return int(any(row["state"] in {"diverged","unverified"} for row in output["rows"]))


if __name__ == "__main__":
    raise SystemExit(main())
