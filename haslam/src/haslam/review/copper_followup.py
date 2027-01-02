# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Carry a newly routed placement through staging and paired copper review."""
from collections import defaultdict
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import shapely as sh

from .summary import digest, read_json


_BATCH = "haslam.review.copper-batch/1"


def _screen(snapshot, report, policy, item):
    """Repeat ordinary stage permissions and clearance for the complete edit.

    Special replay permissions (branch removal, compact widening, etc.) stay
    in the full menu. Never splice together independently screened proposals.
    """
    from . import stage
    edit = item["edit"]
    editable, compact, protected = stage._policy(snapshot, dict(policy=policy, trial=item), report)
    widths = stage._widths(snapshot.board, edit, editable - compact)
    changed = [t for t in snapshot.board.tracks if widths.get(t.uuid, t.width) > t.width]
    items = defaultdict(list)
    for kind, _, data in stage._geometry(edit.get("geometry", {}), snapshot, editable, compact, 0):
        items[kind].append(data)
    stage._screen(snapshot, widths, items, protected)
    counts = dict(resize=len(changed), **{k: len(v) for k, v in items.items()})
    nets = {t.net for t in changed}
    nets.update(row["net"] for k in items for row in edit.get("geometry", {}).get(k, ()))
    if not nets:
        raise ValueError("No physical change.")
    return dict(id=item["id"], kind=item["kind"], nets=sorted(nets),
                counts={k: v for k, v in counts.items() if v})


def plan(snapshot, report, data, pitch):
    """A small set of independent trials, all based on this exact routed file."""
    from .assist import _counts
    policy = data["policy"]
    out = dict(schema="haslam.review.copper-followup/1", parent_sha256=report["board_sha256"],
               status="held", trials=[], recommended=None)
    if data["skipped"].get("all"):
        return dict(out, reason=data["skipped"]["all"])
    if not snapshot.board.tracks and not snapshot.board.vias:
        return dict(out, reason="Route the new placement and save its actual copper before --assist.")
    if Path(snapshot.board.path or "").suffix != ".kicad_pcb":
        return dict(out, reason="Offline staging needs a saved KiCad 10 board.")
    if any(r.status != "saved_unverified" for r in snapshot.saved.layers):
        return dict(out, reason="Resolve missing or stale parent fills before editing.")
    if any("error" in r for r in report["results"].values()):
        return dict(out, reason="Resolve all declared loads on the routed parent first.")

    # The width control isolates the effect of the added metal. Prefer one
    # already integrated geometry for each operation needing a trial.
    rows = [(v, _counts(v["edit"])) for v in data["variants"]
            if v["kind"] != "projected" and not v.get("designer_edit") and not v.get("corridors_from_edit")
            and not (v["edit"].keys() - {"tracks", "geometry"})]
    rows.sort(key=lambda p: (p[0].get("coupling_forecast", {}).get("profile") == "quiet",
                             -sum(k in p[1] for k in ("resize", "pours", "vias")),
                             "estimated_delta_W" not in p[0]))
    seen = set()
    covered = set()
    for role, accept in (
            ("width", lambda v, c: set(c) == {"resize"}),
            ("combined", lambda v, c: "resize" in c and len(c) > 1),
            ("pours", lambda v, c: "pours" in c),
            ("vias", lambda v, c: "vias" in c),
            ("quiet", lambda v, c: v.get("coupling_forecast", {}).get("profile") == "quiet"),
            ("balanced", lambda v, c: v.get("kind") == "balanced-copper"),
            ("guarded", lambda v, c: v.get("kind") == "guarded-copper"),
            ("local", lambda v, c: v.get("kind") == "local-copper"),
            ("plane", lambda v, c: v.get("kind") == "inner-supply")):
        if role in covered:
            continue
        for item, counts in rows:
            if item.get("kind")=="inner-supply" and role!="plane":
                continue
            if item.get("kind") in ("balanced-copper", "guarded-copper", "local-copper") and item["kind"] != role + "-copper":
                continue
            if item["id"] in seen or not accept(item, counts):
                continue
            seen.add(item["id"])
            try:
                trial = _screen(snapshot, report, policy, item)
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                out.setdefault("screen_issue", str(exc))
                continue
            out["trials"].append(dict(role=role, **trial))
            covered.update(trial["counts"])
            if item.get("coupling_forecast", {}).get("profile") == "quiet":
                covered.add("quiet")
            break
    if not out["trials"]:
        return dict(out, reason="No supported automatic width, pour or via trial. Keep the routed parent.")
    flags = ["--loads LOADS"]
    if report.get("checks_sha256") not in (None, digest({})):
        flags.append("--checks CHECKS")
    if report.get("inspect", {}).get("intent_sha256"):
        flags.append("--intent INTENT")
    if report.get("assumptions", {}).get("effective_film_W_m2K"):
        flags.append("--film FILM")
    if "charge_request" in data:
        flags.append("--charge SOURCES")
    return dict(out, status="awaiting_saved_child", pitch_mm=pitch,
                unavailable=sorted({"resize", "pours", "vias"} - covered),
                stage="ROUTED --report REPORT --variant ID --stage EMPTY_DIR",
                stage_all="ROUTED --report REPORT --variant all --stage EMPTY_DIR",
                review_all="ROUTED --report DIR/batch.json --tradeoffs " + " ".join(flags) + " --refine",
                recheck="CHILD --before ROUTED --tradeoffs --receipt RECEIPT " +
                        " ".join(flags) + f" --pitch {pitch} --refine",
                scope="Use one ID per copy. Save stage output as RECEIPT. Refill, save and run native DRC "
                      "and connectivity checks. Compare each saved child against this routed parent "
                      "with the same inputs. No improvement is credited from a forecast.")


def measured(parent, receipt, docs):
    """Called only after verifying the saved child's physical route inventory."""
    from . import realization
    staged = docs["staged"]
    issues = []
    if (not staged.get("relative_to_before") or
            receipt.get("parent_fill_inputs_sha256") != digest(parent.saved.inputs)):
        issues.append("Use the unchanged routed parent and its rules as --before.")
    if staged.get("charge_request_matched") is False:
        issues.append("Repeat --charge with the staged sources and receivers.")
    if receipt["routes"] == realization.receipt(realization.inventory(parent.board)):
        issues.append("No route edit relative to the supplied parent.")
    if not docs.get("measurements", {}).get("dc_uW"):
        issues.append("Missing paired DC evidence.")
    if issues:
        docs["holds"]["followup"] = issues
    docs["followup"] = dict(variant=receipt.get("variant"),
                            status="held" if docs["holds"] else "screen_only",
                            parent_sha256=docs["board_sha256"]["before"],
                            saved_child_sha256=docs["board_sha256"]["after"],
                            scope="Actual saved copper only. Native refill, DRC and connectivity remain external.")


def _checked_plan(snapshot, report):
    """Reconstruct the shortlist and safe directory names from bound variants."""
    from . import __version__, assist
    if (not isinstance(report, dict) or report.get("schema") != "haslam.review.dc/1"
            or report.get("solver_version") != __version__
            or report.get("board_sha256") != snapshot.saved.board_sha256
            or report.get("fill_inputs_sha256") != digest(snapshot.saved.inputs)):
        raise ValueError("Use the unchanged routed parent, rule files and solver.")
    data = report.get("assist")
    if not isinstance(data, dict) or not isinstance(data.get("followup"), dict):
        raise ValueError("Run --assist on the saved routed parent first.")
    # Check every trial identity before publishing even the first copy.
    assist.options(report)
    declared = data["followup"]
    pitch = declared.get("pitch_mm", .125)
    if type(pitch) not in (int, float) or not math.isfinite(pitch) or pitch <= 0:
        raise ValueError("Invalid paired pitch.")
    if declared.get("trials") and any(result.get("pitch_mm") != pitch for result in report["results"].values()):
        raise ValueError("The follow-up pitch differs from the routed parent solve.")
    expected = plan(snapshot, report, data, pitch)
    if digest(expected) != digest(declared):
        raise ValueError("Changed follow-up choices. Regenerate --assist from the routed parent.")
    return expected


def _regular(path, *, directory=False, optional=False):
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        raise ValueError("Use real files and directories for copper copies.")
    if optional and not path.exists():
        return False
    if not (path.is_dir() if directory else path.is_file()):
        raise ValueError("Missing or invalid copper file or directory: " + path.name)
    return True


def _write(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, allow_nan=False, sort_keys=True)
        f.write("\n")


def stage_all(snapshot, report, destination):
    """Stage distinct ordinary trials as siblings, never as successive edits."""
    from . import realization, stage
    choices = _checked_plan(snapshot, report)
    output = dict(schema=_BATCH, parent_sha256=snapshot.saved.board_sha256,
                  report_sha256=digest(report), trials=[], holds={}, recommended=None)
    if not choices["trials"]:
        output["holds"]["parent"] = choices["reason"]
        return dict(output, status="held")
    root = Path(destination)
    if _regular(root, directory=True, optional=True) and any(root.iterdir()):
        raise ValueError("Choose a new empty destination directory.")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    _regular(root, directory=True)
    seen = {digest(realization.receipt(realization.inventory(snapshot.board)))}
    for trial in choices["trials"]:
        role = trial["role"]
        # Stage to private scratch first. Never publish a duplicate physical
        # edit, an unsuccessful stage or a reserialized no-op as an option.
        with TemporaryDirectory(dir=root) as temp:
            try:
                receipt = stage.stage(snapshot, report, trial["id"], temp)
            except ValueError as exc:
                output["holds"][role] = str(exc)
                continue
            routes = digest(receipt["routes"])
            if routes in seen:
                output["holds"][role] = "Duplicate routed copper."
                continue
            seen.add(routes)
            folder = root / role
            files = stage._files(Path(temp) / "board.kicad_pcb")
            hashes = stage._write(folder, files)
            if hashes != receipt["files"]:
                raise ValueError("Staged files changed while preparing the batch.")
            _write(folder / "receipt.json", receipt)
            output["trials"].append(dict(**trial, board=role + "/board.kicad_pcb",
                                         receipt=role + "/receipt.json", receipt_sha256=digest(receipt)))
    output.update(pitch_mm=choices["pitch_mm"], recheck=choices["review_all"],
                  status="held" if output["holds"] else "awaiting_saved_children",
                  next="Refill and save each copy in the editor. Check connectivity and native DRC. "
                       "Put native DRC JSON in each trial's drc.json and any trusted bound refill "
                       "record in attest.json. Keep the parent and run the batch recheck.")
    _write(root / "report.json", report)
    _write(root / "batch.json", output)
    return output


def _comparison(row):
    """Summarize only numerically separated comparisons against this parent."""
    table = row.get("vs_input", {})
    changes = {direction: sorted(k for k, v in table.items() if "after" in v.get(direction, ()))
               for direction in ("lower", "higher", "polarity_changes")}
    changes["charge"] = {source: {name: axis["direction"] for name, axis in result["axes"].items()}
                         for source, result in row.get("charge", {}).get("sources", {}).items()}
    return changes


def review_all(board, manifest, loads, *, checks=None, sources=None, film=None, intent=None, refine=False):
    """Recheck actual saved files. Preserve every refusal and the untouched control."""
    from . import attempt, pair, stage
    from .session import Session
    manifest = Path(manifest)
    root = manifest.parent
    for path in (root, manifest, root / "report.json"):
        _regular(path, directory=path == root)
    batch, report = read_json(manifest), read_json(root / "report.json")
    session = Session()
    parent = session.snapshot(board)
    choices = _checked_plan(parent, report)
    if (not isinstance(batch, dict) or batch.get("schema") != _BATCH
            or batch.get("report_sha256") != digest(report)
            or batch.get("parent_sha256") != parent.saved.board_sha256
            or not choices["trials"] or batch.get("pitch_mm") != choices["pitch_mm"]
            or not isinstance(batch.get("trials"), list) or not isinstance(batch.get("holds"), dict)):
        raise ValueError("Batch does not match the routed parent and original assistance report.")
    if not loads or digest(loads) != report["loads_sha256"]:
        raise ValueError("Use the same staged --loads.")
    trials = {v["role"]: v for v in batch["trials"]}
    expected = {v["role"]: v for v in choices["trials"]}
    holds = dict(batch["holds"])
    if (len(trials) != len(batch["trials"]) or trials.keys() & holds.keys()
            or trials.keys() | holds.keys() != expected.keys() or not all(holds.values())):
        raise ValueError("Missing, duplicate or unexpected batch trial.")
    out = dict(schema="haslam.review.copper-results/1", batch_sha256=digest(batch),
               parent_sha256=parent.saved.board_sha256, holds=holds,
               comparisons={}, results={}, native_reports={}, lower_loss_and_drop=[], recommended=None,
               scope="Each child compared only to the saved parent. A hold keeps that child out of "
                     "comparisons. Check all objectives and warnings. Native reports are external "
                     "observations and do not authenticate the editor or certify a board.")
    for role, trial in expected.items():
        if role in holds:
            continue
        entry = trials[role]
        folder = root / role
        child = folder / "board.kicad_pcb"
        if (any(entry.get(k) != v for k, v in trial.items())
                or entry.get("board") != role + "/board.kicad_pcb"
                or entry.get("receipt") != role + "/receipt.json"):
            raise ValueError("Unexpected trial or path in batch.")
        try:
            _regular(folder, directory=True)
            _regular(folder / "receipt.json")
            receipt = read_json(folder / "receipt.json")
            if (digest(receipt) != entry.get("receipt_sha256")
                    or receipt.get("schema") != "haslam.review.staged/1"
                    or receipt.get("variant") != trial["id"]):
                raise ValueError("Stage receipt changed or belongs to another trial.")
            stage._files(child)
            refill = read_json(folder / "attest.json") if _regular(folder / "attest.json", optional=True) else None
            if _regular(folder / "drc.json", optional=True):
                native = attempt.read_attempt(folder / "drc.json")
                out["native_reports"][role] = native
                if native["holds"]:
                    holds[role] = dict(native=native["holds"])
                    continue
            result = pair.review(child, board, loads, checks=checks, sources=sources, film=film,
                                 intent=intent, pitch=choices["pitch_mm"], refine=refine,
                                 receipt=receipt, refill=refill, session=session)
            out["results"][role] = result
            if result["holds"]:
                holds[role] = result["holds"]
            else:
                comparison = out["comparisons"][role] = _comparison(result)
                if {"dc_uW", "drop_uV"} <= set(comparison["lower"]):
                    out["lower_loss_and_drop"].append(role)
        except (OSError, KeyError, TypeError, ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
            holds[role] = dict(reason=str(exc))
    if session.snapshot(board) is not parent:
        raise ValueError("Parent or project rules changed during batch review.")
    out["status"] = "held" if holds else "screen_only"
    return out
