# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage a single reviewed copper variant offline on a fresh KiCad 10 copy.

No editor, shell or refill is invoked. The variant ID detects stale handoffs
and mistakes, it does not authenticate an untrusted author. Only the caller
controls the source snapshot and destination directory.
"""
from collections import Counter, defaultdict
from copy import copy
from dataclasses import replace
from hashlib import sha256
import math
import os
from pathlib import Path

import shapely as sh

from haslam.board import sexpr
from haslam.board.model import Track, Via
from haslam.route import critical_write as W
from haslam.route.arcs import track_coords
from . import __version__, access_guard, assist
from .__main__ import _design
from .dc import Snapshot
from .distribute import _ZONE_WEB
from .edits import _via_screen
from .guide import Space
from .probe import _clearance
from .refine import _pour_clearance
from .summary import digest


_GRID = 1_000_000
# Circumscribe true arcs when staging. The inverse bound below must use
# the same chord angle as the polygon used to test an adjacent barrel.
_ARC_SEGMENTS = 16
_ARC_FACTOR = math.cos(math.pi/(4*_ARC_SEGMENTS))
_FIELDS = {"tracks": {"net", "layer", "start", "end", "width"},
           "vias": {"net", "at", "size", "drill", "layers"},
           "pours": {"net", "layer", "ring"}}


def _mm(value, positive=True):
    if type(value) not in (int, float) or not -2148 < value < 2148:
        raise ValueError("expected finite board dimension in mm")
    nm = round(value * _GRID)
    if abs(nm) >= 2**31 or (positive and nm <= 0):
        raise ValueError("invalid board dimension")
    return nm / _GRID


def _point(point):
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("expected [x, y]")
    return tuple(_mm(c, False) for c in point)


def _polygon(ring):
    if not isinstance(ring, list) or not 3 <= len(ring) <= 512:
        raise ValueError("expected an open ring of 3 to 512 vertices")
    points = [_point(p) for p in ring]
    nm = [(round(x*_GRID), round(y*_GRID)) for x, y in points]
    for i, (x, y) in enumerate(nm):
        a, b = nm[i-1]
        c, d = nm[(i+1) % len(nm)]
        if (x-a)*(d-b) == (y-b)*(c-a):
            raise ValueError("collinear vertices")
    if len(set(nm)) != len(nm) or not sh.Polygon(nm).is_valid:
        raise ValueError("invalid or self-intersecting ring")
    return points


def _policy(live, handoff, report):
    policy = handoff["policy"]
    board = live.board
    if policy.get("checks_sha256") != report.get("checks_sha256", digest({})):
        raise ValueError("variant policy differs from the reviewed checks")

    def names(key):
        rows = policy.get(key)
        if not isinstance(rows, list) or any(not isinstance(n, str) or not n or
                                             n not in board.nets for n in rows):
            raise ValueError(f"invalid {key}")
        return set(rows)

    fixed = names("preserve_nets")
    compact = names("compact_nets")
    editable = names("editable_nets")
    guide, checks = report.get("guide", {}), report.get("checks", {})
    if not isinstance(guide, dict) or not isinstance(checks, dict):
        raise ValueError("invalid checks or policy evidence")
    if "parts" in checks or "parts_sha256" in policy:
        from .checks import _parts
        rows = checks.get("parts")
        if not isinstance(rows, dict) or not rows:
            raise ValueError("missing required part checks")
        for ref, row in rows.items():
            if not isinstance(row, dict) or "error" in row or "expected" not in row:
                raise ValueError(f"unresolved part check for {ref}")
        expected = {ref:row["expected"] for ref, row in rows.items()}
        if "parts_sha256" in policy and digest(expected) != policy["parts_sha256"]:
            raise ValueError("part checks differ from the reviewed policy")
        for ref, row in _parts(live, expected).items():
            if "error" in row:
                raise ValueError(f"unresolved part check for {ref}")
    roles = guide.get("policy", {})
    for k in ("preserve_nets", "compact_nets"):
        if (not isinstance(roles, dict) or (k in roles and roles[k] != policy[k]) or
                (k in checks and (not isinstance(checks[k], dict) or checks[k].keys() != set(policy[k])))):
            raise ValueError("variant policy differs from the reviewed intent")
    locked = {obj.net for objs in (board.tracks, board.vias, board.zones) for obj in objs if obj.locked and obj.net}
    valid = {n for n, result in report["results"].items()
             if isinstance(result, dict) and "error" not in result and result.get("injection_A")}
    if not editable <= valid - fixed - locked:
        raise ValueError("editable nets include an unresolved, protected or locked net")
    for n in editable:
        injection = report["results"][n]["injection_A"]
        pins = Counter(key for key, _, _ in live.pads.get(n, ()))
        try:
            present = isinstance(injection,dict) and all(
                pins[k] == 1 and type(v) in (int,float) and math.isfinite(v) for k,v in injection.items())
        except OverflowError:
            present = False
        if not present:
            raise ValueError("invalid loaded contacts")
        amps = sum(v for v in injection.values() if v > 0)
        if (not amps or not math.isfinite(amps) or
                not math.isclose(amps,-sum(v for v in injection.values() if v < 0),rel_tol=1e-10)):
            raise ValueError("invalid loaded currents")
    exposed = handoff["trial"].get("exposed_planes", [])
    if not isinstance(exposed, list) or any(not isinstance(n, str) or n not in editable for n in exposed):
        raise ValueError("would expose a protected or locked plane")
    return editable, compact, fixed | locked


def _widths(board, request, available):
    targets, groups = request.get("tracks", {}), request.get("width", {})
    if not isinstance(targets, dict) or not isinstance(groups, dict):
        raise ValueError("expected width maps")
    index = defaultdict(list)
    for t in [*board.tracks, *board.vias]:
        if t.uuid:
            for key in {t.uuid, t.uuid[:8]}:
                index[key].append(t)
    widths, used = {}, set()
    for key, value in targets.items():
        if not isinstance(key, str) or len(index[key]) != 1:
            raise ValueError("unknown or ambiguous track ID")
        t, = index[key]
        if not hasattr(t, "width") or t.locked or t.net not in available or t.uuid in widths:
            raise ValueError("duplicate, protected or unavailable track")
        widths[t.uuid] = _mm(value)
    for t in board.tracks:
        if t.net not in groups or t.uuid in widths:
            continue
        if t.locked or t.net not in available or not t.uuid or len(index[t.uuid]) != 1:
            raise ValueError("cannot resize locked, unavailable or ambiguous track")
        widths[t.uuid] = _mm(groups[t.net])
        used.add(t.net)
    if groups.keys() != used:
        raise ValueError("unused net width edit")
    if any(widths.get(t.uuid,t.width) < t.width for t in board.tracks):
        raise ValueError("review proposals cannot narrow a track")
    return widths


def _geometry(geometry, live, editable, compact, priority):
    if not isinstance(geometry, dict) or geometry.keys() - (_FIELDS.keys() | {"pending"}):
        raise ValueError("unexpected geometry")
    pending = geometry.get("pending", [])
    if not isinstance(pending, list) or not all(isinstance(s, str) for s in pending):
        raise ValueError("invalid pending checks")
    for kind, keys in _FIELDS.items():
        rows = geometry.get(kind, [])
        if not isinstance(rows, list):
            raise ValueError("expected geometry arrays")
        for item in rows:
            if not isinstance(item, dict) or (kind != "pours" and item.keys() != keys):
                raise ValueError(f"invalid {kind} fields")
            if kind == "pours":
                gap = _pour_clearance(live.board,item)
            n = item["net"]
            if not isinstance(n, str) or n not in editable or not n.isprintable():
                raise ValueError("unknown or protected geometry net")
            layer = item.get("layer")
            if kind != "vias" and (not isinstance(layer, str) or layer not in live.z):
                raise ValueError("unknown copper layer")
            if n in compact and kind != "pours":
                raise ValueError("compact node requires an area-limited pour")
            if kind == "tracks":
                a, b = _point(item["start"]), _point(item["end"])
                if a == b:
                    raise ValueError("coincident ends")
                width = _mm(item["width"])
                yield kind, W.track_sexpr(n, layer, width, a, b, locked=False), Track("",n,layer,width,a,b)
            elif kind == "vias":
                size, drill = _mm(item["size"]), _mm(item["drill"])
                if item["layers"] != ["F.Cu", "B.Cu"] or drill >= size or not {"F.Cu", "B.Cu"} <= live.z.keys():
                    raise ValueError("expected plated through via")
                xy = _point(item["at"])
                via = Via("",n,*xy,size,drill,list(live.z))
                yield kind, W.via_sexpr(n, *xy, size, drill, locked=False), via
            else:
                ring = _polygon(item["ring"])
                if n in compact:
                    copper = [g for net, g, _ in live._shapes.get(layer, ()) if net == n]
                    hull = sh.union_all(copper).convex_hull.buffer(max(live.board.rules.max_error, _ZONE_WEB/10))
                    if not live._strokes.get((n, layer)) or not hull.covers(sh.Polygon(ring)):
                        raise ValueError("pour extends the compact node envelope")
                priority += 1
                if not 0 < priority < 2**31:
                    raise ValueError("invalid zone priority")
                text = W.zone_sexpr(n, layer, [ring], "", priority=priority,
                                    clearance=gap, min_thickness=_ZONE_WEB, connect="solid")
                yield kind, text, None


def protected_zone_conflicts(snapshot, edit, protected):
    """Sorted nets whose protected fill might move if this edit is applied.

    New higher-priority zones can change a whole plane's boundary rounding
    even when clear of every saved island. Compare zone outlines for those
    additions. A solid stroke or drill is checked against the actual metal.
    A missing fill uses the outline as a conservative obstacle.
    """
    b = snapshot.board
    locked = {item.net for group in (b.tracks,b.vias,b.zones) for item in group if item.locked}
    keep = set(protected) | locked
    planes = defaultdict(list)
    for z in b.zones:
        if not z.net or z.net not in keep:
            continue
        for layer in z.layers:
            metal = snapshot.fills.get(z.net,{}).get(layer,())
            if not metal or snapshot.zones.get(z.net,set()) - {"saved_unverified"}:
                metal = (z.outline,)
            planes[layer].append((z,metal))
    if not planes:
        return []
    changed = set()

    def near(net, layer, geom, radius=0., *, drill=0., pour_gap=0.):
        for z,metal in planes.get(layer,()):
            if z.net in changed or z.net == net:
                continue
            gap = max(z.clearance,_clearance(b,z.net),_clearance(b,net),pour_gap)
            margin = max(radius+gap, drill/2+b.rules.hole_clearance if drill else 0.)
            for g in ([z.outline] if pour_gap else metal):
                distance = g.distance(geom)
                if distance <= radius or distance+1/_GRID < margin:
                    changed.add(z.net)
                    break

    _visit_edit(snapshot, edit, planes, near)
    return sorted(changed)


def _visit_edit(snapshot, edit, layers, near):
    """Inspect the actual rounded edits on each affected face, including drill lands."""
    b = snapshot.board
    widths = _widths(b,edit,set(b.nets))
    for t in b.tracks:
        if t.uuid in widths:
            near(t.net,t.layer,sh.LineString(track_coords(t)),widths[t.uuid]/2)
    geometry = edit.get("geometry", {})
    for t in geometry.get("tracks", ()):
        near(t["net"],t["layer"],sh.LineString([_point(t["start"]),_point(t["end"])]),_mm(t["width"])/2)
    for v in geometry.get("vias", ()):
        for layer in layers:
            near(v["net"],layer,sh.Point(_point(v["at"])),_mm(v["size"])/2,drill=_mm(v["drill"]))
    for p in geometry.get("pours", ()):
        near(p["net"],p["layer"],sh.Polygon(_polygon(p["ring"])),pour_gap=_pour_clearance(b,p))


def access_conflicts(snapshot, edit, regions):
    """Reject new copper in an external access area before writing a copy.

    Use the whole proposed pour as its possible extent. An editor does not
    know to clip around a region that only appears in the intent manifest.
    Existing, indirectly changed fills still need a native recheck.
    """
    blocked = set()

    def near(net, layer, geom, radius=0., *, drill=0., pour_gap=0.):
        for name, area in regions.get(layer, ()):
            if (geom.intersection(area).area > 0 if pour_gap else geom.distance(area) < radius):
                blocked.add(f"{name} {layer} {net}")

    if regions:
        _visit_edit(snapshot, edit, regions, near)
    return sorted(blocked)


def via_width_limit(board,track,via):
    """Largest conservative trace width beside a planned foreign via, in mm."""
    if track.net==via.net or track.layer not in via.layers:
        return math.inf
    from .probe import _clearance
    gap = max(_clearance(board,via.net),_clearance(board,track.net))
    keep = max(via.size/2+gap,via.drill/2+board.rules.hole_clearance)
    spine = sh.LineString(track_coords(track))
    room = spine.distance(sh.Point(via.x,via.y))-keep
    return max(0.,2*room*_ARC_FACTOR-2/_GRID)


def _screen(live, widths, items, protected):
    """Recheck solids together. Zone outlines can clip around solid copper.

    Only saved, unprotected fills can yield to new solids. A high-priority
    pour may displace another zone even if the request omits exposed_planes.
    This screen cannot predict the actual native refill or custom rules.
    """
    view = copy(live)
    view.board = replace(live.board, vias=list(live.board.vias))
    view._plated = defaultdict(list, {l:list(rows) for l, rows in live._plated.items()})
    movable = {id(g) for r in live.saved.layers if r.net and r.net not in protected
               and r.status == "saved_unverified" for g in r.polygons}
    view._shapes = defaultdict(list, {l:[row for row in rows if id(row[1]) not in movable]
                                      for l,rows in live._shapes.items()})
    space = Space(view)
    tracks = [replace(t,width=widths[t.uuid]) for t in view.board.tracks if t.uuid in widths]
    for t in tracks + items["tracks"]:
        limit,_ = space.room(t)
        if t.width < live.board.rules.track_min or (limit is not None and t.width > limit + 1/_GRID):
            raise ValueError("track width or clearance conflicts with the board")
        spine = sh.LineString(track_coords(t))
        space.added[t.layer].append((t.net,spine,t.width/2))
    for layer, rows in space.added.items():
        for net,spine,radius in rows:
            view._shapes[layer].append((net,spine.buffer(radius/_ARC_FACTOR,quad_segs=_ARC_SEGMENTS),None))
    for via in items["vias"]:
        reason = _via_screen(view,via,require_contacts=False)
        if isinstance(reason,str):
            raise ValueError(f"via clearance or dimensions unresolved ({reason})")
        center = sh.Point(via.x,via.y)
        land = center.buffer(via.size/2/_ARC_FACTOR,quad_segs=_ARC_SEGMENTS)
        for layer in via.layers:
            view._plated[layer].append((via.net,center.buffer(via.drill/2)))
            view._shapes[layer].append((via.net,land,None))
        view.board.vias.append(via)


def _source_edits(text, widths, remove=None, replace_zone=None):
    """Locate direct children by token spans, preserving strings and artwork.

    Strip every saved fill output. A width or zone edit can invalidate copper
    on other nets, including ostensibly protected planes.
    """
    stack, edits, seen = [], [], set()
    remove,deleted = remove or {},set()
    end, priority, versions = None, 0, []
    for token in sexpr._TOK.finditer(text):
        atom = token[0]
        if end is not None:
            raise ValueError("trailing data after board")
        if atom == "(":
            stack.append([token.start(), None, []])
        elif atom == ")" and stack:
            start, head, fields = stack.pop()
            if not stack:
                if head != "kicad_pcb":
                    raise ValueError("expected a KiCad board")
                end = token.start()
            elif stack[-1][1] == "zone" and head in ("filled_polygon", "fill_segments"):
                edits.append((start, token.end(), ""))
            elif len(stack)==1 and head=="zone" and replace_zone:
                node=sexpr.parse(text[start:token.end()])
                if sexpr.value(node,"uuid")==replace_zone:
                    if sexpr.flag(node,"locked") or replace_zone in deleted:
                        raise ValueError("ambiguous or locked supply sheet")
                    deleted.add(replace_zone)
                    edits[:]=[e for e in edits if e[0]<start]
                    edits.append((start,token.end(),""))
            elif len(stack) == 1 and head == "version":
                versions.append(W.stamp(text[start:token.end()]))
            elif len(stack) == 2 and stack[-1][1] == "zone" and head == "priority":
                priority = max(priority, int(sexpr.parse(text[start:token.end()])[1]))
            elif len(stack) == 2 and stack[-1][1] in ("segment", "arc") and head == "width":
                stack[-1][2].append((start, token.end()))
            elif len(stack) == 1 and head in ("segment", "arc", "via") and (widths or remove):
                node = sexpr.parse(text[start:token.end()])
                uid = sexpr.value(node, "uuid")
                if uid in remove:
                    if (head not in ("segment","via") or remove[uid]!=head or uid in deleted
                            or uid in widths or sexpr.flag(node,"locked")):
                        raise ValueError("ambiguous, unsupported, or locked removal")
                    deleted.add(uid)
                    edits.append((start,token.end(),""))
                elif uid in widths:
                    if uid in seen or len(fields) != 1 or sexpr.flag(node, "locked"):
                        raise ValueError("ambiguous or locked track")
                    edits.append((*fields[0], f"(width {W.fmt(widths[uid])})"))
                    seen.add(uid)
        elif not stack:
            raise ValueError("invalid board structure")
        elif stack[-1][1] is None:
            stack[-1][1] = atom
    if deleted != set(remove) | ({replace_zone} if replace_zone else set()):
        raise ValueError("unresolved branch removal")
    if end is None or seen != widths.keys() or versions != [W.stamp(text)]:
        raise ValueError("unresolved board or width edit")
    return edits, end, priority


def _files(source):
    files = {}
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        path = source.with_suffix(suffix)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("expected regular board and sidecar files")
        if path.exists():
            files[suffix] = path.read_bytes()
    if ".kicad_pcb" not in files:
        raise ValueError("missing source board")
    return files


def _write(destination, files):
    """Create each file exclusively, writing the board last."""
    dst = Path(destination)
    if dst.is_symlink() or (dst.exists() and not dst.is_dir()):
        raise ValueError("choose a new empty destination directory")
    dst.mkdir(mode=0o700, parents=True, exist_ok=True)
    if dst.is_symlink() or getattr(dst,"is_junction",lambda:False)() or any(dst.iterdir()):
        raise ValueError("choose a new empty destination directory")
    hashes, created = {}, {}
    try:
        for suffix, contents in files.items():
            target = dst / ("board"+suffix)
            with target.open("xb") as stream:
                created[target] = os.fstat(stream.fileno())
                stream.write(contents)
            hashes[target.name] = sha256(contents).hexdigest()
    except OSError:
        # Never roll back a pre-existing file or a concurrent replacement.
        for path, stat in created.items():
            try:
                if os.path.samestat(path.lstat(), stat):
                    path.unlink()
            except OSError:
                pass
        raise
    return hashes


def stage(snapshot, report, key, destination):
    """Write board.kicad_pcb and matching rule sidecars in an empty directory."""
    try:
        if (report.get("schema") != "haslam.review.dc/1" or
                report["assist"].get("schema") != "haslam.review.assist/1" or
                not isinstance(report["results"], dict)):
            raise ValueError("expected full assistance report")
        handoff = assist.expand(report, key)
        if not isinstance(handoff["policy"], dict) or "edit" not in handoff["trial"]:
            raise ValueError("invalid edit or policy")
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("malformed assistance report") from exc
    source = Path(snapshot.board.path)
    if source.suffix != ".kicad_pcb":
        raise ValueError("offline staging requires a KiCad 10 .kicad_pcb source")
    files = _files(source)
    text = files[".kicad_pcb"].decode("utf-8")
    W.require_kicad10(text)
    live = Snapshot(source)
    if (handoff["board_sha256"] != live.saved.board_sha256 or
            handoff["board_sha256"] != snapshot.saved.board_sha256 or
            handoff["fill_inputs_sha256"] != digest(live.saved.inputs) or
            handoff["fill_inputs_sha256"] != digest(snapshot.saved.inputs) or
            handoff["design_sha256"] != _design(live.board) or handoff["solver_version"] != __version__):
        raise ValueError("variant does not match current board, rules or solver")
    editable, compact, protected = _policy(live, handoff, report)
    intent = access_guard.bound_intent(report)
    access_guard.require(live, intent)
    request = handoff["trial"]["edit"]
    if handoff["trial"].get("kind")=="contact-layers" or handoff["trial"].get("source")=="contact-layers":
        from . import copper_layers
        copper_layers.replay(live,report,handoff)
    if handoff["trial"].get("kind")=="local-copper" or handoff["trial"].get("source")=="local-copper":
        from . import copper_local
        copper_local.replay(live,report,handoff)
    release=None
    if handoff["trial"].get("kind")=="inner-supply":
        from . import copper_layers
        release=handoff["trial"].get("replace_zone")
        if not any(t["request"]==request and t["replace_zone"]==release
                   for t in copper_layers.inner(live,report,handoff["policy"])):
            raise ValueError("Unmatched supply plane trial.")
    screening,remove = live,{}
    if handoff["trial"].get("kind")=="branch-path":
        from . import branch_path
        screening,remove,node,extra = branch_path.replay(live,report,handoff)
        protected = protected | extra
        compact = compact - {node}
        request = {"geometry":request["geometry"]}
    if not isinstance(request, dict) or request.keys() - {"tracks", "width", "geometry"}:
        raise ValueError("only width and additive geometry edits are supported")
    available = editable - compact
    if handoff["trial"]["kind"] in ("compact-width","compact-extension"):
        from .compact_width import replay
        available |= replay(live,report,handoff)
    if handoff["trial"]["kind"] in ("branch-width","branch-paired","branch-flare"):
        from .branch_width import available as branch_access
        available = branch_access(live,report,handoff)
    if handoff["trial"]["kind"]=="branch-vias":
        from .branch_vias import replay
        node = replay(live,report,handoff)
        available = available | {node}
        compact = compact - {node}
    widths = _widths(live.board,request,available)
    edits, end, priority = _source_edits(text, widths, remove, release)
    counts = Counter(resize=len(widths))
    if release:
        counts["reassigned_sheet"]=1
    if remove:
        counts["removed"] = len(remove)
    additions = []
    items = defaultdict(list)
    with W.seeded_uuids(W.uuid_seed(handoff["board_sha256"], key)):
        for kind, block, data in _geometry(request.get("geometry", {}), live, editable, compact, priority):
            if release and kind=="pours":
                zone,=[z for z in live.board.zones if z.uuid==release]
                shape,=request["geometry"]["pours"]
                rings=[_polygon(shape["ring"])]+[_polygon([list(p) for p in list(r.coords)[:-1]])
                                                for r in zone.outline.simplify(0).interiors]
                if not sh.Polygon(rings[0],rings[1:]).equals(zone.outline):
                    raise ValueError("Could not preserve the original plane and cutouts.")
                block=W.zone_sexpr(shape["net"],shape["layer"],rings,"",priority=zone.priority,
                                   clearance=_pour_clearance(live.board,shape),min_thickness=_ZONE_WEB,
                                   connect="solid")
            additions.append(block)
            items[kind].append(data)
            counts[kind] += 1
    if ("geometry" in request and not additions) or not sum(counts.values()):
        raise ValueError("empty geometry edit")
    if protected_zone_conflicts(live,request,protected):
        raise ValueError("edit may change a protected fill during native refill")
    blocked = access_conflicts(live, request, access_guard.regions(intent))
    if blocked:
        raise ValueError("board intent conflict: " + blocked[0])
    _screen(screening,widths,items,protected)
    edits.append((end, end, "".join(additions)))
    output, prev = [], 0
    for start, stop, block in edits:
        output.extend([text[prev:start], block])
        prev = stop
    output.append(text[prev:])
    data = "".join(output).encode("utf-8")
    if files != _files(source) or sha256(files[".kicad_pcb"]).hexdigest() != handoff["board_sha256"]:
        raise ValueError("source changed during staging")
    files.pop(".kicad_pcb")
    files[".kicad_pcb"] = data
    hashes = _write(destination,files)
    # Capture the immutable route intent before a native save can reassign islands.
    from haslam.board.kicad_file import load
    from . import realization
    staged = Path(destination)/"board.kicad_pcb"
    routes = realization.receipt(realization.inventory(load(staged, rules=False)))
    if sha256(staged.read_bytes()).hexdigest()!=hashes[staged.name]:
        raise ValueError("staged board changed before route inventory")
    receipt = dict(schema="haslam.review.staged/1", variant=key, board="board.kicad_pcb",
                board_sha256=hashes["board.kicad_pcb"], parent_sha256=handoff["board_sha256"],
                parent_fill_inputs_sha256=handoff["fill_inputs_sha256"], loads_sha256=handoff["loads_sha256"],
                files=hashes, counts=dict(counts), refilled=False, protected_nets=sorted(protected), routes=routes,
                context=realization.context(live.board,
                    {"film":report.get("assumptions",{}).get("effective_film_W_m2K"),
                     "charge":report["assist"].get("charge_request")},bound=handoff),
                pending=["Refill all zones and compare protected fills with the original in the native editor.",
                         "Check connectivity, native DRC, masks, assembly and actual electrical performance."])
    if "charge_request" in report["assist"]:
        receipt["charge_request"] = report["assist"]["charge_request"]
        receipt["pending"].append("Remeasure saved copper with the same named charge sources and victims.")
    if live.saved.teardrops:
        receipt["parent_teardrops"] = live.saved.teardrops
        receipt["pending"].insert(0, live.saved.teardrops["action"])
    if intent is not None:
        receipt["intent_sha256"] = handoff["intent_sha256"]
        receipt["pending"].append("Recheck the refilled board with the original --intent, including access areas.")
    return receipt
