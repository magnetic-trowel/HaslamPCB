# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject nonfaithful KiCad 10 edits before admission to a campaign.

Call gate after saving, filling and restoring project rules. Check current at
selection against the frozen request and hashes. A pass concerns edit fidelity
only. Native checks and independent electrical verification are still required.
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

if __package__:
    from . import realization9 as proof
else:
    import realization9 as proof


_SCHEMA = "haslam.review.edit-fidelity/1"
_SIDES = (".kicad_pro", ".kicad_dru")
_KINDS = {"segment": "tracks", "via": "vias", "zone": "pours"}


def _digest(x):
    return sha256(json.dumps(x, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _rights(values):
    if not isinstance(values, (list, tuple, set, frozenset, dict)) or any(
            not isinstance(x, str) or not x for x in values):
        raise ValueError("expected approved net names")
    return sorted(set(values))


def _binding(source, target, edit, editable, preserve, assisted):
    if type(assisted) is not bool:
        raise ValueError("expected boolean assisted mode")
    def peers(pcb):
        return {ext:proof.sha(p) for ext in _SIDES if (p:=pcb.with_suffix(ext)).is_file()}
    return dict(source_sha256=proof.sha(source), saved_sha256=proof.sha(target),
                request_sha256=_digest([edit, _rights(editable), _rights(preserve), assisted]),
                source_rules=peers(source), saved_rules=peers(target))


def _context(path):
    """Compare settings outside the UUID proof. Reject trailing forms."""
    roots = proof.sx.parse("(" + path.read_text(encoding="utf-8-sig") + ")")
    if len(roots) != 1:
        raise ValueError("expected one board")
    ambient, indexed = [], {}
    for row in roots[0][1:]:
        uid = proof.sx.value(row,"uuid") if isinstance(row,list) else None
        if uid:
            indexed[uid] = row
        else:
            ambient.append(row)
    return ambient,indexed


def _solid(zone):
    """Only the native additive editor's solid, direct-connect pour grammar."""
    connect = proof.member(zone,"connect_pads")
    fill = proof.member(zone,"fill")
    if len(connect) != 3 or connect[1] != "yes" or connect[2][0] != "clearance":
        return False
    extras = set()
    for field in fill[2:]:
        if (not isinstance(field,list) or len(field)!=2 or field[0] in extras
                or field[0] not in {"thermal_gap","thermal_bridge_width","mode","island_removal_mode"}):
            return False
        extras.add(field[0])
        if field[0]=="island_removal_mode" and field[1]!="0":
            return False
    return True


def _schema(edit):
    if not isinstance(edit, dict):
        raise ValueError("expected edit object")
    if "why" in edit and not isinstance(edit["why"], str):
        raise ValueError("expected a text rationale")
    geometry = edit.get("geometry", {})
    if not isinstance(geometry,dict):
        raise ValueError("expected geometry object")
    required = {"tracks":{"start","end","net","width","layer"},
                "vias":{"net","at","size","drill","layers"},
                "pours":{"net","ring","layer"}}
    for kind, keys in required.items():
        if not isinstance(geometry.get(kind, []), list):
            raise ValueError("expected geometry array")
        for item in geometry.get(kind, []):
            if not isinstance(item, dict) or not (item.keys() == keys or
                    (kind == "pours" and item.keys() == keys | {"board_clearance"}
                     and type(item["board_clearance"]) is bool)):
                raise ValueError("unspecified or unsupported geometry property")


def _indices(edit):
    # Multiple coincident requests may be indistinguishable. Do not invent an ID.
    positions = defaultdict(list)
    for kind, key in _KINDS.items():
        for i, x in enumerate(edit.get("geometry", {}).get(key, [])):
            if kind == "segment":
                shape = (x["layer"], *sorted((proof.point(x["start"]),proof.point(x["end"]))),
                         proof.nm(x["width"]))
            elif kind == "via":
                shape = (tuple(x["layers"]), proof.point(x["at"]), proof.nm(x["size"]),proof.nm(x["drill"]))
            else:
                shape = (x["layer"], sha256(str(proof.ring(x["ring"])).encode()).hexdigest())
            positions[kind,x["net"],shape].append(i)
    return positions


def _mm(point):
    return [v/1e6 for v in point]


def _new_issue(reason, row, positions, edit):
    kind, shape, net = row["kind"], row["shape_nm"], row["net"]
    d = dict(kind=reason, geometry=_KINDS[kind])
    if reason == "unexpected addition":
        d["saved_net"] = net
    else:
        key = (shape[0],shape[2]) if kind == "zone" else shape
        ids = positions[kind, net, key]
        d.update(requested_net=net)
        if len(ids) == 1:
            d["index"] = ids[0]
        if "saved_net" in row:
            d["saved_net"] = row["saved_net"]
    if kind == "via":
        d.update(layers=list(shape[0]), at_mm=_mm(shape[1]), size_mm=shape[2]/1e6, drill_mm=shape[3]/1e6)
    elif kind == "segment":
        d.update(layer=shape[0], start_mm=_mm(shape[1]), end_mm=_mm(shape[2]), width_mm=shape[3]/1e6)
    else:
        d.update(layer=shape[0], priority=shape[1])
        if "index" in d:
            d["ring_anchor_mm"] = edit["geometry"]["pours"][d["index"]]["ring"][0]
    return d


def _issues(report, source, target, edit):
    setup_a, a = _context(source)
    setup_b, b = _context(target)
    if setup_a != setup_b:
        yield dict(kind="board settings, stack or setup changed")
    for uid, node in b.items():
        if uid not in a and node[0] == "zone" and not _solid(node):
            yield dict(kind="unsupported pour settings", saved_net=proof.sx.value(node,"net"))
    for suffix in report["changed_rules"]:
        yield dict(kind="rules changed", file_type=suffix)
    if report["reassigned"] or report["missing"] or report["unexpected"]:
        pos = _indices(edit)
        for name, reason in (("reassigned","net reassigned"), ("missing","missing addition"),
                             ("unexpected","unexpected addition")):
            for row in report[name]:
                yield _new_issue(reason, row, pos, edit)
    if report["changed_existing"]:
        for uid, reason, *extra in report["changed_existing"]:
            original = a[uid]
            d = dict(kind=reason, object_type=original[0], uuid=uid)
            net = proof.sx.value(original,"net")
            if net:
                d["requested_net"] = net
            if uid in b and proof.sx.value(b[uid],"net"):
                d["saved_net"] = proof.sx.value(b[uid],"net")
            if proof.sx.value(original,"layer"):
                d["layer"] = proof.sx.value(original,"layer")
            for key in ("start","end","at"):
                p = proof.sx.first(original,key)
                if p and len(p)>=3:
                    d[key+"_mm"] = _mm(proof.point(p[1:3]))
            if reason == "incorrect width":
                d.update(requested_width_mm=extra[0]/1e6, saved_width_mm=extra[1]/1e6)
            yield d


def gate(source, target, edit, *, editable, preserve=(), assisted=False,
         source_sha256, saved_sha256, limit=4):
    """Return an explicit refusal for missing, stale, unsupported or mismatched saves.

    Pass trusted hashes from the frozen start and the native save receipt.
    Supplied indexes into geometry arrays are zero-based. A zero limit returns
    all diagnostics. Limit never affects eligibility.
    """
    start = perf_counter()
    result = dict(schema=_SCHEMA, eligible=False, status="unverified",
                  source_sha256=None, saved_sha256=None, counts={}, issues=[])
    try:
        if type(limit) is not int or limit < 0:
            raise ValueError("invalid issue limit")
        a, b = Path(source), Path(target)
        binding = _binding(a, b, edit, editable, preserve, assisted)
        result.update(binding)
        if source_sha256 != binding["source_sha256"] or saved_sha256 != binding["saved_sha256"]:
            result.update(status="stale", issues=[dict(kind="board digest differs")])
        else:
            _schema(edit)
            proposal = {k:v for k,v in edit.items() if k != "why"}
            proof_report = proof.compare(a, b, proposal, editable=editable, preserve=preserve,
                                         assisted=assisted)
            issues = list(_issues(proof_report,a,b,proposal))
            if not issues and not proof_report["matches"]:
                raise ValueError("unexplained fidelity difference")
            if (binding != _binding(a,b,edit,editable,preserve,assisted)
                    or proof_report["source_sha256"] != source_sha256
                    or proof_report["saved_sha256"] != saved_sha256):
                result.update(status="stale", issues=[dict(kind="inputs changed during check")])
            else:
                result.update(eligible=not issues, status="diverged" if issues else "exact",
                              counts=proof_report["counts"], issues=issues,
                              changed_unprotected_fills=proof_report["changed_unprotected_fills"])
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError,
            RecursionError, AssertionError) as exc:
        # Avoid exposing path names, local identities, board metadata or model text.
        result["issues"] = [dict(kind="unverified board or request", reason=type(exc).__name__)]
    result["issue_count"] = len(result["issues"])
    result["issues"] = result["issues"][:limit or None] if type(limit) is int and limit>=0 else result["issues"]
    result["elapsed_s"] = perf_counter() - start
    result["receipt_sha256"] = _digest(result)
    return result


def current(receipt, source, target, edit, *, editable, preserve=(), assisted=False,
            source_sha256, saved_sha256):
    """Recheck eligible receipt bindings before use. Keep receipts in trusted storage."""
    try:
        if (receipt.get("schema") != _SCHEMA or receipt.get("eligible") is not True
                or receipt.get("status") != "exact" or receipt.get("issue_count") != 0
                or receipt.get("issues") != [] or receipt.get("source_sha256") != source_sha256
                or receipt.get("saved_sha256") != saved_sha256):
            return False
        if receipt.get("receipt_sha256") != _digest({k:v for k,v in receipt.items() if k!="receipt_sha256"}):
            return False
        binding = _binding(Path(source),Path(target),edit,editable,preserve,assisted)
        return (binding["source_rules"] == binding["saved_rules"]
                and all(receipt.get(k)==v for k,v in binding.items()))
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, ArithmeticError):
        return False


def feedback(receipt, trackids=None):
    """Expose only actionable evidence to the next model turn, without private IDs."""
    lookup = {uid:alias for alias,uid in (trackids or {}).items()}
    items = []
    for item in receipt["issues"]:
        detail = dict(item)
        uid = detail.pop("uuid", None)
        if uid and (uid in lookup or uid[:8] in lookup):
            detail["track"] = lookup.get(uid,lookup.get(uid[:8]))
        items.append(detail)
    return dict(status=receipt["status"], issue_count=receipt["issue_count"], issues=items)
