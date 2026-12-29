# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a finished board is worth: KiCad's checks, the wiring a design review sees, and the field simulation.

The report names positions and causes, worst first, because the reader decides from it what to change."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

from shapely.geometry import LineString
from shapely.ops import unary_union

from haslam import proc

CELL_MM = "0.125"
SHOWN = 14
FAR_MM = 3.0            # beyond this a capacitor is no longer beside its pin


def check(board, log=print):
    """KiCad's design-rule check, zones refilled and saved: (errors, open connections, [each of both in words])."""
    from haslam.route.drc import kicad_cli
    out = Path(board).with_suffix(".drc.json")
    out.unlink(missing_ok=True)
    r = proc.run("layout-drc", [*kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--format", "json", "--severity-all",
                                "--all-track-errors", "-o", str(out), str(board)], capture_output=True, text=True, timeout=900)
    if not out.exists():
        raise RuntimeError("KiCad's check gave no report:\n" + (r.stdout + r.stderr)[-1000:])
    d = json.loads(out.read_text())
    errors = [v for v in d["violations"] if v["severity"] == "error"]
    log(f"KiCad check: {len(errors)} errors, {len(d['unconnected_items'])} unconnected, {len(d['violations']) - len(errors)} warnings")
    lines = [f"  {v['type']}: " + " <-> ".join(f"{i['description'][:60]} ({i['pos']['x']:.2f},{i['pos']['y']:.2f})" for i in v["items"][:2])
             for v in errors + d["unconnected_items"]]
    for line in list(dict.fromkeys(lines))[:20]:
        log(line)
    print_ = [v for v in d["violations"] if v["severity"] != "error" and v["type"].startswith("silk") and any("Text" in i["description"] or "Reference" in i["description"] for i in v["items"])]
    if print_:
        log(f"  print that clashes ({len(print_)}): " + "; ".join(dict.fromkeys(" on ".join(i["description"][:45] for i in v["items"][:2]) + f" ({v['items'][0]['pos']['x']:.1f},{v['items'][0]['pos']['y']:.1f})"
                                                                        for v in print_[:8])))
    return len(errors), len(d["unconnected_items"]), list(dict.fromkeys(lines))


def photograph(board, pixels=1800):
    """The finished board as KiCad draws it, with filled copper and print: [top.png, bottom.png] beside it."""
    from haslam.board.kicad_file import load
    from haslam.route.drc import kicad_cli
    x0, y0, x1, y1 = unary_union(load(Path(board)).outline).bounds
    long, out = max(x1 - x0, y1 - y0), []
    size = [str(max(300, round(pixels * v / long))) for v in (x1 - x0, y1 - y0)]
    for side in ("top", "bottom"):
        out.append(Path(board).with_name(side + ".png"))
        proc.run("layout-render", [*kicad_cli(), "pcb", "render", "--side", side, "--background", "opaque", "--zoom", "1.4", "-w", size[0], "--height", size[1], "-o", str(out[-1]), str(board)],
                 capture_output=True, text=True, timeout=300)
    return [p for p in out if p.exists()]


def wiring(board, plan, first=(), log=print):
    """What a design review looks at and the simulation does not price: detours, layer changes, slots in the back ground, far
    capacitors. Returns {back_mm, back_max: of the net with most, sig_vias, first: "track/airwire mm, mm on the back, vias" of the precious nets}."""
    air, length, back, vias = board.airwires(), Counter(), Counter(), Counter(v[0] for v in plan["vias"])
    for net, layer, _, points in plan["tracks"]:
        mm = LineString(points).length
        length[net] += mm
        back[net] += mm * (layer == "B")
    nets = [n for n in {**length, **vias} if n != board.ground]

    def line(n):
        return f"{n} {length[n]:.0f} mm for {air.get(n, 0):.0f}" + (f", {back[n]:.0f} on the back" if back[n] else "") + (f", {vias[n]} vias" if vias[n] else "")
    log(f"\nWIRING (a design review judges this; the simulation does not price it): {sum(back[n] for n in nets):.0f} mm on the back, "
        f"{sum(vias[n] for n in nets)} signal vias")
    worst = sorted((n for n in nets if back[n] or vias[n]), key=lambda n: -back[n] - vias[n])
    if worst:
        log("  cut the back ground most: " + "; ".join(map(line, worst[:8])))
    long = sorted((n for n in nets if length[n] > 1.5 * air.get(n, 0) + 3), key=lambda n: air.get(n, 0) - length[n])
    if long:
        log("  longest detours: " + "; ".join(map(line, long[:6])))
    direct = [n for n in nets if n in first]
    if direct:
        log("  crystal and FIRST nets: " + "; ".join(map(line, direct)))
    pins = [(p, q["net"], g) for p, q, copper in board.pads() if len(p.pads) > 2 and p.ref[:1] == "U" for g in copper.values()]
    far = []
    for p, q, copper in board.pads():
        if p.ref[:1] == "C" and p.two_pads and q["net"] != board.ground and any(o["net"] == board.ground for o in p.pads):
            near = min(((g.distance(h), o.ref) for o, net, g in pins if net == q["net"] for h in copper.values()), default=None)
            if near and near[0] > FAR_MM:
                far.append((*near, p.ref))
    if far:
        log("  capacitors far from any chip pin they serve: " + ", ".join(f"{c} {d:.1f} mm from {u}" for d, u, c in sorted(far, reverse=True)[:8]))
    return dict(back_mm=round(sum(back[n] for n in nets)), back_max=round(max((back[n] for n in nets), default=0)), sig_vias=sum(vias[n] for n in nets),
                first="{:.0f}/{:.0f} {:.0f} {}".format(*(sum(k.get(n, 0) for n in direct) for k in (length, air, back, vias))))


def field(board, facts=None, log=print, open_=0):
    """The field simulation: {harm, robust, worst}. `facts`: the evaluator's intent file; open_: connections missing."""
    detail = Path(board).with_suffix(".field.json")
    detail.unlink(missing_ok=True)
    r = proc.run("layout-field", [sys.executable, "-W", "ignore", "-m", "haslam.excite.evaluate", str(board), "--cell-pitch", CELL_MM, "-o", str(detail),
                                  *(["--intent", str(facts)] if facts else [])], capture_output=True, text=True, timeout=1800)
    text = r.stdout + r.stderr
    m = re.search(r"total harm: .*robust ([\d.]+).*typical ([\d.]+).*", text)
    found = json.loads(detail.read_text(encoding="utf-8")) if detail.exists() else {}
    if m:
        out = dict(harm=float(m[2]), robust=float(m[1]))
        log("\nFIELD SIMULATION " + m[0].replace("total harm", "total harm (lower is better)"))
    elif found.get("harms"):
        out = dict(harm=round(sum(price(h["u"]) for h in found["harms"] if h.get("u") is not None), 2))
        log(f"\nFIELD SIMULATION total harm {out['harm']} WITHOUT what an open connection leaves unknown: " + ", ".join(found["total"].get("not_computed", [])[:6]))
    else:
        log("\nFIELD SIMULATION gave no result" + (" (it cannot cope with what is open)" if open_ else "") + ": " + text.strip()[-400:])
        return {}
    log("  share of the total at typical values | affected pin (position)  <-  cause (position) | coupled inductance")
    from haslam.board.kicad_file import load
    b = load(Path(board))
    pads = {f"{f.ref}.{q.number}": q for f in b.footprints for q in f.pads}
    positions = {**{f.ref: (f.x, f.y) for f in b.footprints}, **{k: (q.x, q.y) for k, q in pads.items()}}
    ways = pickup(found, {k: q.net for k, q in pads.items()})
    lines = explain(text, positions, out["harm"], ways)
    for line in lines:
        log(line)
    top = max(lines, key=lambda t: float((re.match(r"\s*u=\s*([\d.]+)", t) or [0, 0])[1]), default="")
    out["worst"] = re.sub(r"\s+", " ", top.replace("% of total", "%")).strip()
    return out


def copper_loss(board, loads, log=print):
    """{loss_mW} the board's copper turns into heat at these mean currents: {net: {REF.PAD: A}}."""
    given = Path(board).with_suffix(".loads.json")
    given.write_text(json.dumps(loads))
    r = proc.run("layout-loss", [sys.executable, "-W", "ignore", "-m", "haslam.review", str(board), "--loads", str(given), "--pitch", "0.25"], capture_output=True, text=True, timeout=600)
    try:
        nets = json.loads(r.stdout)["results"]
    except (ValueError, KeyError):
        log("\nCOPPER LOSS not measured: " + (r.stderr or r.stdout).strip()[-300:])
        return {}
    loss = {n: 1e3 * (v.get("loss_W") or 0) for n, v in nets.items()}
    log(f"\nCOPPER LOSS at the stated currents {sum(loss.values()):.2f} mW: " + ", ".join(f"{n} {v:.2f}" for n, v in sorted(loss.items(), key=lambda t: -t[1])[:6]))
    return dict(loss_mW=round(sum(loss.values()), 2))


def pickup(result, net_of):
    """{(victim, cause): "NET 80% (A .. B), .."}: through which copper a disturbance gets in.

    The victim's reading loop is a current pattern J over pads that closes within each net; the cause raises the copper's potential
    by dv there. sum(J dv) over a net's pads is that net's part of the pickup. Named are the pad with most of J, and the one whose difference to it adds most."""
    out = {}
    for o in result.get("observations", []):
        t = (o.get("transfer") or {}).get("edge") or {}
        if o.get("scope", {}).get("kind") not in ("victim", "supply") or "J" not in t:
            continue
        J, dv = ({p: complex(*v) for p, v in t[k].items()} for k in ("J", "dv"))
        parts = {}
        for p in J:
            parts.setdefault(net_of.get(p, "?"), []).append(p)
        share = {n: sum(J[p] * dv[p] for p in ps) for n, ps in parts.items()}
        whole = sum(share.values())
        if not abs(whole):
            continue
        words = []
        for n, z in sorted(share.items(), key=lambda q: -abs(q[1]))[:3]:
            part = (z * whole.conjugate()).real / abs(whole) ** 2
            if abs(part) >= 0.1:
                own = max(parts[n], key=lambda p: abs(J[p]))
                other = max(parts[n], key=lambda p: (J[p] * (dv[p] - dv[own]) * z.conjugate()).real)
                words.append(f"{n or '?'} {100 * part:.0f}% ({own} .. {other})")
        out[o["scope"]["observer"], o["scope"]["source"]] = ", ".join(words)
    return out


def price(u):
    """What the evaluator's total counts for one disturbance."""
    return u if u <= 1 else u + 4 * (u - 1) ** 2


def explain(text, positions, total, ways=None):
    """The evaluator's worst harms with their share of the total and where they are."""
    def where(name):
        spot = next((positions[k] for k in name.split(":") if k in positions), None)
        return f"({spot[0]:.1f},{spot[1]:.1f})" if spot else ""
    out, corner = [], (0.0, "")
    table = text.split("\nharms", 1)[-1].split("\nwould settle")[0].split("\n")[1:]
    for line in table:                                  # what the robust total rests on may be small at typical values
        m = re.match(r"\s*[\d.]+ \[\s*[\d.]+ +\.\. +([\d.]+)\]", line)
        if m and float(m[1]) > corner[0]:
            corner = float(m[1]), re.split(r"\s{3,}", line.split("]", 1)[1].strip())[-1]
    for line in table[:SHOWN]:
        u = re.match(r"\s*([\d.]+)", line)
        if not u or "]" not in line:
            continue
        rest, u = line.split("]", 1)[1], float(u[1])
        if "<-" in rest:
            left, cause = rest.rsplit("<-", 1)
            victim, cause = left.split()[-1], cause.strip()
        else:
            victim, cause = re.sub(r"\s{3,}", "   ", rest.strip()), ""
        henry = re.search(r"L +-?[\d.]+ nH", line)
        out.append(f"  u={u:7.2f}  {100 * price(u) / max(total, 1e-9):3.0f}% of total  {victim}{where(victim)}"
                   + (f"  <-  {cause}{where(cause)}" if cause else "") + (f"  {henry[0]}" if henry else ""))
        if u > 0.1 and (ways or {}).get((victim, cause)):
            out.append("               gets in through " + ways[victim, cause])
    if corner[0] > 1:
        out.append(f"  largest in its worst corner, which rules the robust total: u={corner[0]:.1f}  {corner[1]}")
    loss = " | ".join(x.strip() for x in text.split("\n") if "copper_loss" in x)
    if loss:
        out.append("  " + loss[:120])
    guessed = dict.fromkeys(re.findall(r"^\s+core:([^:\s]+):\S+\s+I_A\s+([\d.e-]+) .*?A\s+prior", text, re.M))
    if guessed:
        out.append("  ASSUMED switching supply currents, class guesses: " + ", ".join(f"{r} {float(i) * 1000:.0f} mA" for r, i in guessed)
                   + ". Correct wrong ones with FACTS (a part without a clocked core: {'core': False})")
    return out
