# SPDX-License-Identifier: GPL-3.0-or-later
"""Plan the power pass on real routed boards (no KiCad: synthetic export info) and score every planned rail
under the DC plan with the sheet solver. Usage: bench.py SRC_ROOT VARIANT [VARIANT...]"""
import json, math, shutil, sys, tempfile, time
from pathlib import Path
src = Path(sys.argv[1])
sys.path[:0] = [str(src / "haslam/src"), str(src / "haslam/tests")]
import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.route import power_copper as pc
from haslam.physics import width
from shapely.geometry import LineString
from shapely.ops import unary_union

BOARDS = {"obd-solar": "tools/research/llm-design/designs/obd-solar/handoff/routed-s1/obd-solar.kicad_pcb",
          "bme280": "tools/research/llm-design/designs/bme280-array/fab/bme280-array.kicad_pcb"}
VARIANTS = {"off": dict(optimization="off"), "auto": dict(optimization="auto")}
VARIANTS.update(json.loads(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].startswith("{") else {})


def board_info(p):
    """The fixtures' synthetic export info with the board's own Default net-class clearance and track width
    (from its .kicad_pro), not the fixtures' 0.2 mm."""
    pro = Path(p).with_suffix(".kicad_pro")
    nc = dict(F.NETCLASS)
    if pro.exists():
        d = next((c for c in json.load(open(pro)).get("net_settings", {}).get("classes", []) if c.get("name") == "Default"), {})
        nc.update({k: d[k] for k in ("clearance", "track_width") if isinstance(d.get(k), (int, float))})
    old = dict(F.NETCLASS)
    F.NETCLASS.update(nc)
    try:
        return F.synth_info(load(p))
    finally:
        F.NETCLASS.clear(); F.NETCLASS.update(old)


def stored_fills(path):
    """{net: {layer: [Polygon]}} of the fills saved in the file (KiCad's last refill), without pcbnew."""
    import re
    from shapely.geometry import Polygon
    text = Path(path).read_text()
    out = {}
    for blk in re.split(r"\n\s*\(zone\b", text)[1:]:
        m = re.search(r'\(net_name "([^"]*)"\)', blk) or re.search(r'\(net "([^"]+)"\)', blk)
        if not m or not m.group(1):
            continue
        for fp in re.finditer(r'\(filled_polygon\s*\(layer "([^"]+)"\)(?:\s*\(island\))?\s*\(pts(.*?)\)\s*\)', blk, re.S):
            pts = [(float(a), float(b)) for a, b in re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", fp.group(2))]
            if len(pts) >= 3:
                g = Polygon(pts)
                out.setdefault(m.group(1), {}).setdefault(fp.group(1), []).append(g if g.is_valid else g.buffer(0))
    return out


def area(tracks, nets):
    return unary_union([LineString([t.start, t.end]).buffer(t.width / 2) for t in tracks if t.net in nets]).area


def score(board_name, variant):
    with tempfile.TemporaryDirectory() as d:
        b = Path(BOARDS[board_name]) if Path(BOARDS[board_name]).is_absolute() else src / BOARDS[board_name]
        p = Path(d) / b.name
        for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
            if b.with_suffix(ext).exists():
                shutil.copy(b.with_suffix(ext), p.with_suffix(ext))
        t0 = time.time()
        o = pc.PowerCopper(p, dict(VARIANTS[variant]), info=board_info(p), fills=stored_fills(p), log=lambda *a: None)
        o.vector_or_widen()
        dst = Path(d) / "out.kicad_pcb"
        o.write(dst)
        secs = time.time() - t0
        out = load(dst)
        nets = sorted(o.power | o.ground)
        pads = o._plan_pads(set(nets))
        rows, loss, fails, viol = [], 0.0, 0, 0
        for t in out.tracks:
            if t.net in nets and o.sp.track_violations(t.net, t.layer, t.width, t.start, t.end, first=True):
                viol += 1
        for n in nets:
            inj = {k: v for k, v in o.plan_inj.items() if k in {tok for tok, *_ in pads.get(n, [])}}
            if not any(v > 0 for v in inj.values()) or not any(v < 0 for v in inj.values()):
                continue
            s = sum(v for v in inj.values() if v > 0); s2 = -sum(v for v in inj.values() if v < 0)
            inj = {k: (v / s if v > 0 else v / s2) for k, v in inj.items()}
            vol = (o.o["optimization"] or {}).get("nets", {}).get(n, {}).get("drop_mv") if isinstance(o.o["optimization"], dict) else None
            from haslam.route.copper_opt import rail_volts
            rv = rail_volts(o)
            vlim = (rv.get(n) or min(rv.values() or [5.0])) * 0.01
            fl = {l: list(gs) for l, gs in (o.fills.get(n) or {}).items()}
            for zn, zl, zg, _u in getattr(o, "zones", []):
                if zn == n:
                    fl.setdefault(zl, []).append(zg)
            r = width.physics_net(n, out.tracks, out.vias, pads.get(n, []), fl, inj, s, 10.0,
                                  t_of=o.sp.tcu, z=o.sp.z, board_h=o.sp.thickness, v_allow=vlim,
                                  outer={o.sp.cu[0], o.sp.cu[-1]})
            if r.get("resistance_model") != "sheet":
                rows.append(dict(net=n, model=r.get("resistance_model"), note=r.get("resistance_note")))
                continue
            loss += r["loss_w"]; fails += bool(r["physics_fail"])
            rows.append(dict(net=n, A=round(s, 3), mW=round(r["loss_w"] * 1e3, 2), mV=r["drop_mv"],
                             lim=round(vlim * 1e3, 1), fail=r["physics_fail"], j=r.get("j_a_mm2"),
                             j_at=r.get("j_at"), hot=r.get("hot_rise_c"), hot_at=r.get("hot_at")))
        return dict(board=board_name, variant=variant, secs=round(secs, 1), loss_mW=round(loss * 1e3, 2),
                    nets_scored=sum("mW" in r for r in rows), fails=fails, violations=viol,
                    area_mm2=round(area(out.tracks, set(nets)), 1),
                    optimized=sorted((o.stats.get("optimization") or {})), rows=rows,
                    stats={k: o.stats[k] for k in ("bends", "openings", "jostle") if k in o.stats})


if __name__ == "__main__":
    for v in sys.argv[2].split(","):
        for b in BOARDS:
            r = score(b, v)
            print(json.dumps({k: r[k] for k in r if k != "rows"}))
            with open(f"rows-{b}-{v}.json", "w") as f:
                json.dump(r, f, indent=1)
