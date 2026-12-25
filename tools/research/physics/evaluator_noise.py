# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How much do the physics numbers of one layout change when only its description changes?

    python evaluator_noise.py --ref HUMAN.kicad_pcb --board NAME=LAYOUT.kicad_pcb[.gz] ... --out OUT.json
                              [--measure fast,quote,loss,field] [--variants turn45,split,...]

Every layout is evaluated as it is (variant "same") and after transformations that leave its physics alone (VARIANTS):
KiCad's own move, turn and mirror of the whole board (evaluator_noise_kicad.py), new uuids and item order, tracks cut into
collinear pieces, and for the raster evaluators another raster origin. The spread is the evaluator's numerical noise. Give
both arms of a comparison as two --board: their common part cancels in the difference, which evaluator_noise_read.py measures.

Measures: fast (haslam.route.critical_recheck.board_physics: modules u, worst rail; the brief and place terms come from
--ref, as in the experiments), quote (haslam.excite.cellquote.quote_cells), loss (the power pass's rail loss, mW), field
(haslam.excite.evaluate; --field-scope all or losses). Zones are refilled by KiCad for every variant. Resumable: values
already in OUT.json are kept. Needs KiCad (HASLAM_KICAD_WRAP) and the haslam package of the code under test.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import uuid
from pathlib import Path

SHIFT = (0.1037, 0.0613)            # mm: no multiple of any grid or pitch in use
VARIANTS = dict(same=("save", {}), shift=("shift", dict(dx=SHIFT[0], dy=SHIFT[1])), turn90=("turn", dict(deg=90)),
                turn45=("turn", dict(deg=45)), turn10=("turn", dict(deg=10)), mirror=("mirror", {}),
                relabel=("text", {}), split=("text", {}), raster1=("raster", {}), raster2=("raster", {}),
                raster3=("raster", {}))
UUID = re.compile(r'"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"')
AUTO_NET = re.compile(r'"(Net-\((?:[^"\\]|\\.)*)"')
MOVABLE = ("segment", "arc", "via", "footprint", "zone")


# ------------------------------------------------------------------ transformations of the file's text
def blocks(text):
    """(head, [(kind, block text)], tail) of a board file as KiCad 10 writes it: its top-level blocks."""
    lines = text.split("\n")
    out, k = [], next(i for i, s in enumerate(lines) if s.startswith("\t("))
    head = lines[:k]
    while k < len(lines) and lines[k].startswith("\t("):
        a = k
        if not balanced(lines[k]):
            k = next(i for i in range(k + 1, len(lines)) if lines[i] == "\t)")
        k += 1
        out.append((re.match(r"\t\((\w+)", lines[a]).group(1), "\n".join(lines[a:k])))
    return "\n".join(head), out, "\n".join(lines[k:])


def balanced(s):
    s = re.sub(r'"(?:[^"\\]|\\.)*"', "", s)
    return s.count("(") == s.count(")")


def new_uuid(u):
    return str(uuid.uuid5(uuid.NAMESPACE_OID, "relabel" + u))


def new_net(n):
    """An auto-named net under a sheet of its own: its base name still says what the pins are."""
    return f"/r{uuid.uuid5(uuid.NAMESPACE_OID, n).hex[:4]}/{n}"


def relabel(text, seed=0):
    """New uuids, auto-named nets renamed (named nets carry meaning), and tracks, vias, footprints and zones in
    another order. The maps depend on the old name only, so two files of one board stay matched."""
    text = UUID.sub(lambda m: f'"{new_uuid(m.group(1))}"', text)
    text = rename(text)
    head, bl, tail = blocks(text)
    rng = random.Random(seed)
    slots = [i for i, (k, _) in enumerate(bl) if k in MOVABLE]
    perm = slots[:]
    rng.shuffle(perm)
    out = list(bl)
    for i, j in zip(slots, perm):
        out[i] = bl[j]
    return "\n".join([head] + [b for _, b in out] + [tail])


def rename(text):
    return AUTO_NET.sub(lambda m: f'"{new_net(m.group(1))}"', text)


def split_tracks(text, seed=0, least=0.3):
    """Every straight track longer than `least` mm in two or three collinear pieces (ends on KiCad's 1 nm grid)."""
    rng = random.Random(seed)
    head, bl, tail = blocks(text)
    out = []
    for kind, s in bl:
        pts = [re.search(rf"\({k} (\S+) (\S+)\)", s) for k in ("start", "end")] if kind == "segment" else None
        if not pts:
            out.append(s)
            continue
        a, c = ((float(m.group(1)), float(m.group(2))) for m in pts)
        if math.dist(a, c) < least:
            out.append(s)
            continue
        ts = sorted(rng.uniform(0.15, 0.85) for _ in range(rng.choice((1, 2))))
        ps = [a] + [(round(a[0] + t * (c[0] - a[0]), 6), round(a[1] + t * (c[1] - a[1]), 6)) for t in ts] + [c]
        for k, (p, q) in enumerate(zip(ps[:-1], ps[1:])):
            t = re.sub(r"\(start \S+ \S+\)", f"(start {p[0]:.6f} {p[1]:.6f})", s)
            t = re.sub(r"\(end \S+ \S+\)", f"(end {q[0]:.6f} {q[1]:.6f})", t)
            out.append(t if k == 0 else UUID.sub(lambda m, k=k: f'"{uuid.uuid5(uuid.NAMESPACE_OID, m.group(1) + str(k))}"', t))
    return "\n".join([head] + out + [tail])


def symmetric_stackup(b):
    s = b.stackup
    near = lambda x: all(abs(p - q) < 1e-6 for p, q in zip(x, x[::-1]))        # noqa: E731
    return near(s.gaps) and near(s.cu_thickness) and near(s.er)


# ------------------------------------------------------------------ measurements
def fast(path, brief, terms, fills):
    from haslam.board.kicad_file import load
    from haslam.joint.scorecard import physics_total
    from haslam.route.critical_recheck import board_physics
    ph = board_physics(load(path), brief=brief, fills=fills, terms=terms)
    mods = {k: v for k, v in ph.items() if not k.startswith("_") and isinstance(v, dict)}
    rails = {f"{n}|{r}": x for n, l in (ph.get("_rails") or {}).items() if isinstance(l, dict) for r, x in l.items()}
    ok = [x for x in rails.values() if isinstance(x, (int, float))]
    return dict(total=physics_total({k: v.get("u") for k, v in mods.items()}), rails=rails,
                worst_rail=max(ok) if ok else None,
                modules={k: [v.get("kind"), v.get("u"), v.get("open_hops")] for k, v in mods.items()})


def quote(path, fills):
    from haslam.excite import cellquote as CQ
    rows = CQ.quote_cells(str(path), log=lambda *a: None, fills=fills)
    return dict(score=CQ.score(rows), cells={r["source"]: [r["state"], r.get("L_nH"), r.get("R_mohm")] for r in rows})


def loss(path, fills):
    """Rail loss as the power pass's own optimization ends it (the measure of the rail experiments).

    A net it cannot solve has no loss: it is named in "unsolved", never counted as 0 in a comparison of two layouts."""
    from haslam.route.power_copper import PowerCopper
    pc = PowerCopper(path, {}, log=lambda *a, **k: None, fills=fills)
    pc.vector_or_widen()
    per, unsolved = {}, {}
    for net, rep in (pc.stats.get("optimization") or {}).items():
        sel = (rep or {}).get("selected") or {}
        if sel.get("loss_mw") is not None:
            per[str(net)] = float(sel["loss_mw"]) + float(sel.get("side_mw") or 0.0)
        else:
            unsolved[str(net)] = ((rep or {}).get("original") or {}).get("fail")
    return dict(loss_mW=sum(per.values()), nets=per, unsolved=unsolved)


def field(path, fills, scope):
    from haslam.excite import evaluate as EV
    t = time.process_time()
    ev = EV.evaluate(str(path), fills=fills, log=lambda *a: None, scope=None if scope == "all" else scope)
    obs = {}
    for o in ev["observations"]:
        k = "|".join(str(o.get(x) or "") for x in ("id", "subject", "observer", "source", "ref", "net", "part"))
        v = sorted(o["values"])
        obs[k] = [o["id"], o["unit"], o["values"][0], v[len(v) // 2]]
    return dict(cpu=round(time.process_time() - t, 1), pitch=ev.get("pitch"), complete=(ev.get("total") or {}).get("complete"),
                not_computed=(ev.get("total") or {}).get("not_computed"), obs=obs,
                total={k: v for k, v in (ev.get("total") or {}).items() if not isinstance(v, (list, dict))},
                harms={f"{h['observer']}|{h['source']}": [h["kind"], h.get("u")] for h in ev["harms"]},
                cells={c["cell"]: [c["state"], c.get("L_loop_nH"), c.get("R_loop_mohm"), (c.get("overshoot_V") or {}).get("typ"),
                                   (c.get("window") or {}).get("pitch")] for c in ev.get("cells") or []},
                parts={c["cell"]: dict(board=c.get("global"), **{k: (c.get("window") or {}).get(k) for k in (
                    "L_raw_nH", "trunc_L_nH", "R_raw_mohm", "trunc_R_mohm", "margin_mm", "grown", "box")}) for c in ev.get("cells") or []},
                open_cells=ev.get("open_cells"))


class RasterOrigin:
    """The raster of the board and of every cell window starts up to one board cell further out."""

    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.dx, self.dy = self.rng.uniform(0, 0.25), self.rng.uniform(0, 0.25)

    def __enter__(self):
        from haslam.excite import evaluate as EV, hotloop as HL
        self.old = EV, HL, EV.board_window, HL._pad_box
        bw, pb = EV.board_window, HL._pad_box
        out = lambda b: b and (b[0] - self.dx, b[1] - self.dy, b[2], b[3])      # noqa: E731
        EV.board_window = lambda *a, **k: out(bw(*a, **k))
        HL._pad_box = lambda *a, **k: out(pb(*a, **k))

    def __exit__(self, *a):
        EV, HL, EV.board_window, HL._pad_box = self.old


# ------------------------------------------------------------------ driver
def angles(b):
    """Track length (mm) by direction modulo 90 degrees: along an axis, at 45, any other."""
    d = dict(axis=0.0, diag=0.0, other=0.0)
    for t in b.tracks:
        L = math.dist(t.start, t.end)
        a = math.degrees(math.atan2(t.end[1] - t.start[1], t.end[0] - t.start[0])) % 90
        k = "other" if getattr(t, "mid", None) is not None else "axis" if min(a, 90 - a) < 1 else "diag" if abs(a - 45) < 1 else "other"
        d[k] += L
    return {k: round(v, 2) for k, v in d.items()}


def kicad(jobs, wd):
    p = wd / "jobs.json"
    p.write_text(json.dumps(jobs))
    r = subprocess.run(shlex.split(os.environ.get("HASLAM_KICAD_WRAP", "")) +
                       ["python3", str(Path(__file__).with_name("evaluator_noise_kicad.py")), str(p)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stdout + r.stderr)[-1500:])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ref", required=True, help="the board's human layout: brief, place terms and design rules")
    ap.add_argument("--board", action="append", required=True, metavar="NAME=PATH")
    ap.add_argument("--out", required=True)
    ap.add_argument("--measure", default="fast")
    ap.add_argument("--variants", default="same,shift,turn90,turn45,turn10,mirror,relabel,split")
    ap.add_argument("--field-scope", default="losses", choices=("losses", "all"))
    a = ap.parse_args()
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.place.stubs import make_terms
    from haslam.route.critical_recheck import fills_of
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    res = json.loads(out.read_text()) if out.exists() else dict(boards={})
    want, meas = a.variants.split(","), a.measure.split(",")

    def save():
        t = out.with_suffix(".tmp")
        t.write_text(json.dumps(res))
        t.replace(out)
    with tempfile.TemporaryDirectory(prefix="noise-", dir=os.environ.get("HASLAMQ_SCRATCH")) as wd:
        wd = Path(wd)
        ref = wd / "ref" / "board.kicad_pcb"
        ref.parent.mkdir()
        kicad([dict(src=os.path.abspath(a.ref), dst=str(ref), op="save")], wd)
        rules = {e: Path(a.ref).with_suffix(e) for e in (".kicad_pro", ".kicad_dru") if Path(a.ref).with_suffix(e).exists()}
        ctx = {}

        def context(v):
            """Brief and place terms from the human layout; relabelled with the same maps for the relabelled layout."""
            k = "relabel" if v == "relabel" else "same"
            if k not in ctx:
                p = ref
                if k == "relabel":
                    p = wd / "refl" / "board.kicad_pcb"
                    p.parent.mkdir()
                    p.write_text(relabel(ref.read_text()))
                b = load(p)
                br = build(b)
                try:
                    ctx[k] = br, make_terms(b, br)[0]
                except Exception as e:  # noqa: BLE001 - as physics_board.py: a board without terms is measured without
                    res["terms_error"] = repr(e)[:300]
                    ctx[k] = br, None
            return ctx[k]
        for spec in a.board:
            name, _, src = spec.partition("=")
            rec = res["boards"].setdefault(name, dict(path=src, variants={}))
            todo = [v for v in want if any(m not in rec["variants"].get(v, {}) for m in meas)]
            if not todo:
                continue
            d = wd / name
            d.mkdir()
            raw = d / "raw.kicad_pcb"
            with (gzip.open if src.endswith(".gz") else open)(src, "rb") as f, open(raw, "wb") as g:
                shutil.copyfileobj(f, g)
            path = {v: d / v / "board.kicad_pcb" for v in set(want) | {"same"}}
            for v, p in path.items():
                p.parent.mkdir()
                for e, q in rules.items():
                    t = q.read_text(errors="replace")
                    p.with_suffix(e).write_text(rename(t) if v == "relabel" else t)
            kicad([dict(src=str(raw), dst=str(path["same"]), op="save")], d)
            base = load(path["same"])
            rec["angles"], rec["layers"] = angles(base), len(base.stackup.copper)
            rec["stackup"] = base.stackup.source
            if not symmetric_stackup(base) and "mirror" in todo:
                todo.remove("mirror")
            kicad([dict(src=str(path["same"]), dst=str(path[v]), op=VARIANTS[v][0], **VARIANTS[v][1])
                   for v in todo if VARIANTS[v][0] in ("shift", "turn", "mirror")], d)
            text = path["same"].read_text()
            for v in todo:
                r = rec["variants"].setdefault(v, {})
                try:
                    if v in ("relabel", "split"):
                        path[v].write_text((relabel if v == "relabel" else split_tracks)(text))
                    p = path[v] if VARIANTS[v][0] != "raster" else path["same"]
                    br, terms = context(v)
                    fills = fills_of(p)
                    r["fill_mm2"] = round(sum(g.area for per in fills.values() for gs in per.values() for g in gs), 4)
                except Exception:  # noqa: BLE001
                    r["error"] = traceback.format_exc()[-1500:]
                    save()
                    continue
                for m in meas:
                    if m in r:
                        continue
                    t = time.process_time()
                    try:
                        f = dict(fast=lambda: fast(p, br, terms, fills), quote=lambda: quote(p, fills),
                                 loss=lambda: loss(p, fills), field=lambda: field(p, fills, a.field_scope))[m]
                        if VARIANTS[v][0] == "raster":
                            with RasterOrigin(v):
                                r[m] = f()
                        else:
                            r[m] = f()
                    except Exception:  # noqa: BLE001 - one unmeasured value, recorded
                        r[m] = dict(error=traceback.format_exc()[-1500:])
                    r[m]["cpu_s"] = round(time.process_time() - t, 1)
                    save()
    res["done"] = True
    save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
