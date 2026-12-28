# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared two-land geometry and process inputs. No refill or CAD dependency."""
import json
from pathlib import Path
import re

from shapely.geometry import LineString

from . import tombstone as TS

SIZE_RE = re.compile(r"(?:^|[_:])(0201|0402|0603|0805|1206)(?:_|$)")
SIZES = ("0201", "0402", "0603", "0805", "1206")


def pad_poly(fp, pad, layer=None):
    """The copper land in the board frame, honoring layer-dependent shapes."""
    from haslam.board.transform import place_geom
    from haslam.place.legalize import pad_shape
    return place_geom(pad_shape(pad, layer), fp.x, fp.y, fp.rot, fp.side)


def _short_long(g):
    r = list(g.minimum_rotated_rectangle.exterior.coords)
    s = sorted(LineString(r[i:i + 2]).length for i in range(4))
    return s[0], s[-1]


def _parts(board, sizes=SIZES):
    """[(fp, [(pad, poly, layer)] x 2, size, kind, pad_w, pad_l)] for two-pad SMD parts of `sizes`."""
    out = []
    for f in board.footprints:
        pads = [p for p in f.pads if p.number]
        if len(pads) != 2 or len(f.pads) != 2 or any(p.kind != "smd" for p in pads):
            continue
        lands = []
        for p in pads:
            layer = next((ly for ly in p.layers if ly.endswith(".Cu")), None)
            try:
                g = pad_poly(f, p)
            except Exception:       # noqa: BLE001 - a pad shape the helper does not draw: not judged
                g = None
            if g is None or g.is_empty or layer is None:
                break
            lands.append((p, g, layer))
        if len(lands) != 2:
            continue
        m = SIZE_RE.search(f.lib_id or "")
        w, ln = _short_long(lands[0][1])
        size = m.group(1) if m else (TS.size_of(w) if w <= 1.75 else None)
        if size not in sizes:
            continue
        out.append((f, lands, size, TS.body_kind(f.ref), w, ln))
    return out


def _board_env(board, ramp, pasty=None, board_path=None):
    """(Env, thickness source): the board's thickness from its stackup when the file has one, else the board setup's
    (general (thickness ...)), else KiCad's default 1.6 mm; copper from the stackup, else 1 oz."""
    cu, th, src = 0.035, None, "KiCad default 1.6 mm"
    try:
        st = board.stackup
        cu = st.cu_thickness[0] or 0.035
        if st.source == "file":
            th, src = sum(st.cu_thickness) + sum(st.gaps), "stackup"
    except Exception:       # noqa: BLE001 - no stackup: the setup's thickness or the default
        pass
    if th is None and board_path:
        try:
            text = Path(board_path).read_text(errors="replace")[:20000]
            m = re.search(r"\(general\s*\(thickness\s+([0-9.]+)\)", text)
            if m:
                th, src = float(m.group(1)), "board setup"
        except OSError:
            pass
    return TS.Env(cu_mm=cu, board_mm=th or 1.6, ramp=ramp, pasty=pasty or TS.PASTY_K), src


def declared_process(board_path, operating=None):
    """(ramp K/s, pasty range K, where from) of the board's reflow: the operating facts' requirements.assembly
    (reflow_ramp_k_s, pasty_k), else the project text variables HASLAM_REFLOW_RAMP / HASLAM_REFLOW_PASTY_K (haslamsynth
    writes them from the board spec or the fab profile's assembly section), else J-STD-020's 3 K/s maximum ramp-up and
    SAC305's 2 K (tombstone.RAMP_K_S, PASTY_K)."""
    asm = ((operating or {}).get("requirements") or {}).get("assembly") or {}
    ramp, pasty, src = asm.get("reflow_ramp_k_s"), asm.get("pasty_k"), "operating facts"
    if ramp is None:
        try:
            data = json.loads(Path(board_path).with_suffix(".kicad_pro").read_text()) if board_path else {}
            tv = data.get("text_variables") if isinstance(data,dict) else None
            if not isinstance(tv,dict):
                tv = {}
        except (OSError, ValueError):
            tv = {}
        ramp, src = tv.get("HASLAM_REFLOW_RAMP"), "project HASLAM_REFLOW_RAMP"
        pasty = pasty if pasty is not None else tv.get("HASLAM_REFLOW_PASTY_K")
    try:
        ramp = float(ramp) if ramp not in (None, "") else None
        pasty = float(pasty) if pasty not in (None, "") else None
    except (TypeError, ValueError):
        ramp = pasty = None
    if not ramp or ramp <= 0:
        ramp, src = TS.RAMP_K_S, "undeclared: J-STD-020 maximum ramp-up"
    return ramp, pasty or TS.PASTY_K, src
