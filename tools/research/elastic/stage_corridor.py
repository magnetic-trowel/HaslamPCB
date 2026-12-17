# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in isolated stage experiments, using the normal refill and feedback gates."""
from dataclasses import asdict, replace
from pathlib import Path

from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.route import critical_write
from haslam.stage import corridor_forces, feedback, wire
from haslam.stage.copper import _remove_zones
from stage_synth import boundary_currents


def pose_text(source, written, moved):
    """Transfer only identified footprint blocks. KiCad resaves can reorder zones."""
    def blocks(text):
        result = {}
        for _, a, b in critical_write._blocks(text, ["footprint"]):
            uid = critical_write._uuid_of(text[a:b])
            if uid in moved:
                if uid in result:
                    raise ValueError("duplicate footprint identity")
                result[uid] = (a, b)
        if result.keys() != set(moved):
            raise ValueError("missing footprint identity")
        return result

    new = blocks(written)
    for uid, (a, b) in reversed(blocks(source).items()):
        i, j = new[uid]
        source = source[:a]+written[i:j]+source[b:]
    return source


def write_retained(src, dst, poses):
    original = Path(src).read_text(encoding="utf-8")
    critical_write.require_kicad10(original, src)
    pcbnew_io.write_poses(str(src), str(dst), poses)
    output = pose_text(original, Path(dst).read_text(encoding="utf-8"), poses)
    Path(dst).write_text(output, encoding="utf-8")


def competing(change, detail):
    """Pair overloaded exits competing for the same movable pad field."""
    other = {}
    for ray in detail:
        if ray["net"] == change.net or ray["layer"] != change.layer:
            continue
        for kind, _, uid, _, room in ray.get("blockers", ()):
            if kind == "pad" and uid in change.proposed:
                deficit = ray["demand_mm"] - room
                other[ray["net"]] = max(deficit, other.get(ray["net"], 0.))
    if not other:
        return (change.net,)
    return change.net, max(sorted(other), key=other.get)


class Experiments:
    def __init__(self, mode, seed, full, cells, checks, aim):
        self.paired = mode.startswith("paired")
        mode = mode.replace("paired", "joint")
        self.joint = mode in ("joint", "joint-blind", "joint-stationary")
        self.mode = "directed" if mode == "joint" else mode.removeprefix("joint-")
        self.seed, self.full = seed, full
        self.cells, self.checks, self.aim = cells, checks, aim
        self.paired_sampling = None
        self.slides = ()
        self.retain_copper = False
        self.probe_pose = False
        self.history = []
        self.diagnostics = []

    @staticmethod
    def hull(board, fills):
        from shapely.geometry import Point
        from shapely.ops import unary_union
        from haslam.route.critical_recheck import pad_poly
        from haslam.stage import escape
        from haslam.stage.copper import _track_geom

        shapes = [g for layers in fills.values() for polys in layers.values() for g in polys]
        shapes.extend(_track_geom(t) for t in board.tracks)
        shapes.extend(Point(v.x, v.y).buffer(v.size / 2) for v in board.vias)
        shapes.extend(pad_poly(f, p, layer) for f in board.footprints for p in f.pads
                      for layer in board.stackup.copper if escape._on(p, layer))
        return unary_union(shapes).convex_hull

    def options(self, pair):
        module, path = pair
        rows = [r for k, r in feedback.paths(module) if k[0] != "dc_screen"]
        if any(r["over_limit"] for r in rows):
            board = load(str(path))
            envelope = self.hull(board, self.checks.fills(path))
            existing = {z.net for z in board.zones if z.name == "stage-link"}
            connected = tuple(dict.fromkeys(n for n, _, _ in corridor_forces.links(board, rows, envelope)
                                            if n not in existing))
            if connected:
                yield ("link", connected, 1., None)
            choices, detail = corridor_forces.propose(
                board, self.cells, self.full, rows, aim=self.aim,
                blind_seed=self.seed if self.mode == "blind" else None,
                history=self.history, fills=self.checks.fills(path), paired=self.paired,
                paired_sampling=self.paired_sampling, slides=self.slides)
            self.diagnostics.append(detail)
            spread = max(module["thermal"]["requests"], key=lambda q: q["gain_K"], default=None)
            tried = set()
            singles = len(connected) > 1
            for change in choices:
                if singles and not change.bridge:
                    for n in connected:
                        yield ("link", (n,), 1., None)
                    singles = False
                nets = (change.net,) if change.bridge else competing(change, detail)
                if getattr(change, "companion", None):
                    nets = (change.net, change.companion)
                if self.mode == "stationary":
                    if nets in tried:
                        continue
                    tried.add(nets)
                    if hasattr(change, "sweeps"):
                        change = replace(change, sweeps=(), return_overlap_mm2=None)
                    change = replace(change, proposed=change.original, recovered_mm=0.,
                                     explanation="same tree rebuild and launch with the original poses")
                touched = set(change.touched).union(nets)
                if spread and not change.bridge:
                    touched.add(spread["net"])
                change = replace(change, touched=tuple(sorted(touched)))
                request = dict(layer=spread and spread["layer"], proposal=change,
                               spread=None if change.bridge else spread)
                if self.probe_pose and change.original != change.proposed:
                    yield ("pose", nets, 1., dict(request, retain_copper=True, restore_pose=True))
                if self.retain_copper:
                    yield ("pose", nets, 1., dict(request, retain_copper=True))
                yield ("pose", nets, 1., request)
            if singles:
                for n in connected:
                    yield ("link", (n,), 1., None)
        yield from feedback.proposals(module, self.cells)

    def children(self, current, trial, record):
        yield from self.followup(current, trial, record)
        if self.joint:
            from haslam.stage.return_corridor import residuals
            yield from residuals(current, trial, record)

    @staticmethod
    def followup(current, trial, record):
        """Try one additional link on an electrically useful rejected pose.

        The trial is a construction input only. Each sibling is compared to
        the original current solution. Never chain speculative generations.
        """
        if record["kind"] != "pose" or record["rejection"] != "loop regression":
            return
        old, new = current[0], trial[0]
        previous = dict(feedback.paths(old))
        paths = [(key, r) for key, r in feedback.paths(new) if key[0] != "dc_screen"]
        if not any(r["net"] in record["nets"] and not r["over_limit"]
                   and key in previous and previous[key]["over_limit"] for key, r in paths):
            return
        penalties = {}
        for _, r in paths:
            net, cid = r["net"], r.get("cell")
            if net in record["nets"] or not r["over_limit"] or len(r.get("terminal", ())) != 2:
                continue
            if cid not in old["quotes"] or cid not in new["quotes"]:
                continue
            a, b = old["quotes"][cid], new["quotes"][cid]
            # Rank by the worst relative loss, resistance or inductance increase.
            ratios = [b[k]/a[k] for k in ("quote_W", "L_nH", "R_mohm") if a[k] > 0]
            if ratios and max(ratios) > 1:
                penalties[net] = max(max(ratios), penalties.get(net, 0.))
        for net in sorted(penalties, key=lambda n: (-penalties[n], n)):
            yield ("extend", (net,), 1., dict(layer=None, parent=trial, step=record["step"]))

    @staticmethod
    def restore(src, trial, change, record):
        """Keep the discovered exit and restore parent footprints before refill."""
        probe = Path(trial).read_text(encoding="utf-8")
        parent = Path(src).read_text(encoding="utf-8")
        restored = pose_text(probe, parent, change.proposed)
        Path(trial).write_text(restored, encoding="utf-8")
        record["routing_probe"] = record.pop("pose")
        record["pose"] = asdict(replace(change, proposed=change.original, recovered_mm=None,
                                        explanation="original placement with the probe's exit"))
        record["pose"].pop("sweeps", None)
        record["pose"].pop("return_overlap_mm2", None)
        record["returned_to_parent"] = True

    def retain(self, pair, change, directory, record):
        """Try a launch against the existing trees before a complete rip-up.

        This is an isolated stage. Preserve the native switch copper and vias.
        build_move replaces eligible exit stubs and the normal refill, opens,
        assembly, electrical and thermal checks still decide the trial.
        """
        module, src = pair
        board = load(str(src))
        self.checks.contract(self.full, self.cells).check(board)
        by = {fp.uuid: fp for fp in board.footprints}
        if not change.proposed or change.original.keys() != change.proposed.keys():
            raise ValueError("incomplete proposal")
        for uid, pose in change.original.items():
            fp = by[uid]
            if fp.locked or tuple(pose) != (fp.x, fp.y, fp.rot, fp.side):
                raise ValueError("protected or stale pose")
        record.update(pose=asdict(change), pose_mode=self.mode, retained_tree=True)
        dst = critical_write.stage(src, directory, "retained")
        write_retained(src, dst, change.proposed)
        return dst, module

    def rebuild(self, pair, change, directory, facts, record, *, copper_limit=None):
        module, src = pair
        self.history.append(change.proposed)
        self.history.append(change.original)
        record["pose"] = asdict(change)
        record["pose_mode"] = self.mode
        b = load(str(src))
        contract = self.checks.contract(self.full, self.cells)
        contract.check(b)
        record["rebuilt_nets"] = sorted({p.net for f in b.footprints for p in f.pads if p.net})
        zones = [z for z in b.zones if not z.footprint]
        if any(t.locked or not t.uuid for t in [*b.tracks, *b.vias, *zones]):
            raise ValueError("cannot regenerate locked or unidentified copper")
        if any(not (z.name or "").startswith(("stage-", "haslam-pst:")) for z in zones):
            raise ValueError("unrecognized isolated zone")
        blank = critical_write.stage(src, directory, "blank")
        critical_write.edit(src, blank, remove=[t.uuid for t in [*b.tracks, *b.vias]])
        _remove_zones(blank, blank, [z.uuid for z in zones])
        pose = critical_write.stage(blank, directory, "pose")
        pcbnew_io.write_poses(str(blank), str(pose), change.proposed)
        currents = boundary_currents(self.full, {r for _, r in contract.parts},
                                     contract.external, facts, include_internal=True)
        trial = Path(directory) / "tree.kicad_pcb"
        policy = module.get("interface_policy") or {}
        grid = policy.get("grid", .1) if policy.get("method") == "wire" else .05
        ch = wire.route(pose, trial, self.cells, self.full, currents, self.checks,
                        grid=grid, approach=self.aim, copper_limit=copper_limit,
                        perimeter=bool(policy.get("perimeter")))
        return trial, dict(module, escapes=ch["nets"])
