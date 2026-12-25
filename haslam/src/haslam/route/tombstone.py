# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The tombstone judge: whether the copper on the two pads of a small two-terminal SMD part is asymmetric enough
to risk tombstoning in reflow (one pad wets before the other and the part stands up).

One rule for the check and the copper that avoids it: tools/research/llm-design/synth/scripts/tombstone_check.py
judges a finished board with it, and haslam.route.power_copper's neck="selective" necks a land only where its
predicted copper would fail it. Plain Python, no imports: tombstone_check runs under KiCad's Python and loads this
file by path.

An attachment record (one per pad, on the pad's copper layer):
    zone: "solid" | "thermal" | "none" | None   a zone of the pad's net covering the pad and how it connects
    zone_name: str                              that zone's name (messages only)
    tracks: int, track_w_mm: float              tracks of the pad's net ending in the pad, their total width
    spokes_w_mm: float                          a thermal relief's spokes, total width (2 spokes at least)
"""


def attachment(zone=None, zone_name="", tracks=0, track_w_mm=0.0, spokes_w_mm=0.0):
    """An attachment record (see the module docstring)."""
    return dict(zone=zone, zone_name=zone_name, tracks=tracks, track_w_mm=track_w_mm, spokes_w_mm=spokes_w_mm)


def copper_w(x):
    """The width of copper into a pad without a solid pour: its tracks, plus a thermal relief's spokes."""
    return x["track_w_mm"] + (x["spokes_w_mm"] if x["zone"] == "thermal" else 0)


def judge(a, b, pad_w_mm):
    """Why the two pads' copper is asymmetric, or None. a, b: attachment records; pad_w_mm: the pads' smaller
    dimension (mm).

    Asymmetric: exactly one pad solid in a pour (solid against a thermal relief, tracks or nothing), or, with no
    solid pour, one pad's tracks at least as wide as the pad and its copper more than 3x the other's. Both pads
    solid is symmetric; a thermal relief against a thin track is the usual remedy, not a risk."""
    sa, sb = a["zone"] == "solid", b["zone"] == "solid"
    if sa != sb:
        s, o = (a, b) if sa else (b, a)
        other = (f"a thermal relief ({o['zone_name'] or 'zone'})" if o["zone"] == "thermal" else
                 f"{o['tracks']} track(s), {o['track_w_mm']:g} mm wide" if o["tracks"] else "no copper")
        return f"solid pour ({s['zone_name'] or 'zone'}) on one pad, {other} on the other"
    if not sa:
        h, o = (a, b) if copper_w(a) >= copper_w(b) else (b, a)
        # the heavy side's tracks alone are as wide as the pad: a thermal relief is the accepted remedy, not a risk
        if h["track_w_mm"] >= pad_w_mm and copper_w(h) > 3 * copper_w(o):
            return (f"{h['track_w_mm']:g} mm of track into one pad, {copper_w(o):g} mm of copper into the other "
                    f"(pad {pad_w_mm:g} mm)")
    return None


# ===================================================================================================== physics judge
# Reflow heat balance of the two lands (docs/research/routing/tombstone-land-balance.md). In the ramp to peak every
# node of the board lags the oven gas by tau x ramp (quasi-steady ramp: all nodes heat at the ramp rate). A land node
# (land copper, paste, half the part) takes heat from the gas (G_h), from the board column under it (G_v), from the
# other land through the part's body (G_body) and through its copper (tracks as 1-D fins over the board, a pour as a
# 2-D sheet fin, a relief's spokes in series with it). Copper on FR-4 sits at the board's lag tau_b; the land alone
# would run ahead of the board (a chip part has less heat capacity per heated area than a 1.6 mm board), so the land
# with more copper is held back towards tau_b and reaches liquidus later. Tombstone risk: the lands' temperature
# difference at liquidus, ramp x |tau_A - tau_B|, over what the part tolerates: the alloy's pasty range scaled by the
# part's torque ratio (surface-tension torque / weight torque = 2 gamma / (rho g L^2), so allowed dT ~ L^2).
# Plain math only (tombstone_check runs it under KiCad's Python).

import math  # noqa: E402 - the physics half of the module

from haslam import materials as MAT  # noqa: E402

K_CU = 390.0             # W/(m K), haslam.materials.K_CU
CV_CU = 3.45e6           # J/(m^3 K) copper
K_FR4 = 0.30             # W/(m K) through-plane FR-4
CV_FR4 = 1850 * 1100.0   # J/(m^3 K) FR-4 (1850 kg/m^3, 1.1 kJ/(kg K))
CV_PASTE = 2.0e6         # J/(m^3 K) solder paste (about half metal by volume, flux vehicle the rest)
H_REFLOW = 80.0          # W/(m^2 K) forced-convection reflow (50-150; tm_solder_reflow.py uses 80)
RAMP_K_S = 3.0           # K/s ramp through liquidus when the board declares none: J-STD-020's maximum ramp-up (the
#                          conservative end; EFD advises ~1 for tombstone-prone boards). A declared ramp wins:
#                          pad_balance.declared_ramp (operating facts requirements.assembly.reflow_ramp_k_s, project
#                          text variable HASLAM_REFLOW_RAMP that haslamsynth writes from the board spec / fab profile)
PASTY_K = 2.0            # K SAC305 solidus-liquidus 217-219 C (EFD SSL014): the window both ends' wetting overlaps in
GAMMA = 0.5              # N/m molten SAC with flux (hv-and-manufacturing-physics, tombstoning torque)
L_REF_MM = 2.0           # the 0805 MLCC (torque ratio 4.4): allowed dT = PASTY_K at this length and MLCC density
RHO_REF = 5800.0         # kg/m^3 MLCC
STENCIL_MM = {"0201": 0.10, "0402": 0.10}     # paste height; 0.12 mm otherwise
# EIA chip outlines (L, W, H mm) for MLCC-like bodies ("C": also inductors, LEDs, diodes, fuses) and thick-film
# resistors ("R": thinner alumina)
CHIP = {"C": {"0201": (0.6, 0.3, 0.3), "0402": (1.0, 0.5, 0.5), "0603": (1.6, 0.8, 0.8), "0805": (2.0, 1.25, 0.85),
              "1206": (3.2, 1.6, 1.0)},
        "R": {"0201": (0.6, 0.3, 0.23), "0402": (1.0, 0.5, 0.35), "0603": (1.6, 0.8, 0.45), "0805": (2.0, 1.25, 0.5),
              "1206": (3.2, 1.6, 0.55)}}
# body: (volumetric heat J/(m^3 K), conductivity along the part W/(m K), density kg/m^3)
BODY = {"C": (3.0e6, 8.0, 5800.0),      # BaTiO3 (k 2.5-4) with Ni electrodes running along the part
        "R": (3.0e6, 25.0, 4000.0)}     # 96 % alumina substrate
RELIEF_GAP_MM = 0.5      # a thermal relief's spoke length (KiCad's default gap)


def body_kind(ref):
    """'R' for a resistor reference (R, RN), 'C' (MLCC-like body) otherwise."""
    r = (ref or "").upper()
    return "R" if r[:1] == "R" else "C"


def size_of(land_w, land_l=None):
    """The EIA size a two-terminal land's short side suggests (power_copper.PKG_CLASSES' bounds, 0603 for 0603-0805
    unless the land is long)."""
    if land_w <= 0.35:
        return "0201"
    if land_w <= 0.65:
        return "0402"
    if land_w <= 1.05:
        return "0805" if land_w > 0.95 else "0603"
    return "1206"


class Env:
    """The board and process the balance is judged in: copper thickness (mm), board thickness (mm), ramp (K/s)."""

    def __init__(self, cu_mm=0.035, board_mm=1.6, ramp=RAMP_K_S, h=H_REFLOW, pasty=PASTY_K):
        self.cu, self.board, self.ramp, self.h, self.pasty = cu_mm * 1e-3, board_mm * 1e-3, ramp, h, pasty
        self.g = K_FR4 / (self.board / 2) + h                 # W/(m^2 K): surface copper to board column and gas
        self.kt = K_CU * self.cu                              # W/K per square of copper
        self.lam = math.sqrt(self.kt / self.g)                # m: decay length of a track fin (width-free)
        self.gf = math.sqrt(self.kt * self.g)                 # W/(m K): a semi-infinite track's conductance per width
        self.tau_b = (CV_FR4 * self.board + CV_CU * self.cu * 2) / (2 * h)   # s: the board's own lag per K/s

    def track_g(self, path):
        """W/K into a track from the land: path [(w mm, len mm), ...] outward from the land's edge; the last piece
        runs on as a semi-infinite fin (its length ignored), each earlier one is an exact fin segment."""
        if not path:
            return 0.0
        g = path[-1][0] * 1e-3 * self.gf
        for w, ln in reversed(path[:-1]):
            gc, t = w * 1e-3 * self.gf, math.tanh(ln * 1e-3 / self.lam)
            g = gc * (g + gc * t) / (gc + g * t) if gc > 0 else 0.0
        return g

    def sheet_g(self, r0_mm):
        """W/K into a solid pour from a land of equivalent radius r0 (2-D fin, small-radius form of
        2 pi k t (r0/lam) K1/K0: 2 pi k t / ln(1.123 lam / r0))."""
        return 2 * math.pi * self.kt / math.log(max(1.123 * self.lam / (r0_mm * 1e-3), 1.5))

    def spokes_g(self, spokes_w_mm, r0_mm):
        """W/K through a relief: its spokes (total width, RELIEF_GAP_MM long) in series with the pour's sheet."""
        gs = self.kt * spokes_w_mm / RELIEF_GAP_MM
        sh = self.sheet_g(r0_mm + RELIEF_GAP_MM)
        return gs * sh / (gs + sh) if gs > 0 else 0.0


def land_node(size, kind, pad_w, pad_l, env, k_body=None):
    """(C J/K, G_h W/K, G_v W/K, G_body W/K) of one land of a chip part (size '0603', kind 'C'|'R'); k_body overrides
    the body's conductivity (W/(m K))."""
    L, W, H = (v * 1e-3 for v in CHIP[kind].get(size, CHIP[kind]["0603"]))
    cv, kb, _rho = BODY[kind]
    kb = k_body or kb
    a = pad_w * pad_l * 1e-6
    st = STENCIL_MM.get(size, 0.12) * 1e-3
    c = 0.5 * cv * L * W * H + CV_CU * a * env.cu + CV_PASTE * a * st
    s_part = 2 * (L * W + L * H + W * H)
    gh = env.h * (s_part / 2 + 0.5 * a)
    gv = K_FR4 * a / (env.board / 2)
    return c, gh, gv, kb * W * H / L


def copper_g(x, pad_w, pad_l, env):
    """W/K a land's copper ties it to the board with: its tracks (x['paths'] when given, else one semi-infinite fin
    of the total track width), plus a solid pour's sheet or a relief's spokes."""
    paths = x.get("paths")
    g = sum(env.track_g(p) for p in paths) if paths else env.track_g([(x.get("track_w_mm", 0.0), 0.0)])
    r0 = math.sqrt(pad_w * pad_l / math.pi)
    if x.get("zone") == "solid":
        g += env.sheet_g(r0)
    elif x.get("zone") == "thermal":
        g += env.spokes_g(x.get("spokes_w_mm", 0.0), r0)
    return g


def lags(ga, gb, size, kind, pad_w, pad_l, env, k_body=None):
    """(tau_A, tau_B) s: each land's lag behind the gas per K/s of ramp, with copper conductances ga, gb (W/K)."""
    c, gh, gv, gb_ = land_node(size, kind, pad_w, pad_l, env, k_body)
    a11, a22 = gh + gv + ga + gb_, gh + gv + gb + gb_
    b1, b2 = c + (gv + ga) * env.tau_b, c + (gv + gb) * env.tau_b
    det = a11 * a22 - gb_ * gb_
    return (b1 * a22 + gb_ * b2) / det, (a11 * b2 + gb_ * b1) / det


def torque_ratio(size, kind):
    """Surface-tension torque of one molten fillet over the part's weight torque: gamma W H / (rho L W H g L / 2)."""
    L = CHIP[kind].get(size, CHIP[kind]["0603"])[0] * 1e-3
    return 2 * GAMMA / (BODY[kind][2] * 9.81 * L * L)


def allowed_dt(size, kind, env):
    """K: the largest land temperature difference at liquidus the part is judged to tolerate: the pasty range at the
    0805 MLCC, scaled by the torque ratio relative to it (shorter or lighter parts tolerate less)."""
    return env.pasty * torque_ratio("0805", "C") / torque_ratio(size, kind)


def balance(a, b, part, env=None):
    """The reflow balance of a part's two lands: dict(tau_a, tau_b s per K/s, dt K at env.ramp (A minus B: positive
    when A is the later, heavier land), allow K, ok, g_a, g_b W/K). part: dict(size, kind, pad_w, pad_l) (mm)."""
    env = env or Env()
    pw, pl = part["pad_w"], part.get("pad_l") or part["pad_w"]
    ga, gb = copper_g(a, pw, pl, env), copper_g(b, pw, pl, env)
    ta, tb = lags(ga, gb, part["size"], part["kind"], pw, pl, env, part.get("k_body"))
    dt = env.ramp * (ta - tb)
    allow = allowed_dt(part["size"], part["kind"], env)
    return dict(tau_a=ta, tau_b=tb, dt=dt, allow=allow, ok=abs(dt) <= allow, g_a=ga, g_b=gb)


def judge_physics(a, b, part, env=None):
    """Why the part's lands are out of reflow balance (the physics judge), or None."""
    env = env or Env()
    r = balance(a, b, part, env)
    if r["ok"]:
        return None
    gh, gl = (r["g_a"], r["g_b"]) if r["dt"] > 0 else (r["g_b"], r["g_a"])
    return (f"lands {abs(r['dt']):.2f} K apart at liquidus (ramp {env.ramp:g} K/s), over the {r['allow']:.2f} K a "
            f"{part['size']} tolerates: the late land's copper ties it to the board with {gh * 1e3:.2f} mW/K, the "
            f"other's {gl * 1e3:.2f} mW/K")


def judge_by(model, a, b, pad_w_mm, part=None, env=None):
    """The tombstone judge by name: 'ratio' (judge(): the 3x copper-width heuristic) or 'physics' (judge_physics;
    needs `part`)."""
    if model == "physics":
        return judge_physics(a, b, part, env)
    if model != "ratio":
        raise ValueError(f"tombstone model {model!r}: ratio or physics")
    return judge(a, b, pad_w_mm)


# ----------------------------------------------------------------------------------------------- the balance neck
RISE_K = 10.0            # K: the physics width verdict's default rise limit (board.trace_rise_c)
RHO_CU = MAT.RHO_CU_OHM_MM * 1e-3   # ohm m
J_MAX = 280.0            # A/mm^2: width_check's fusing density (Onderdonk, 1 s from 50 C)
MIL = 0.0254


def ipc_amps(w_mm, t_mm, rise=RISE_K):
    """IPC-2221 external ampacity (A) of an infinitely long track at `rise` K."""
    return 0.048 * rise ** 0.44 * ((w_mm / MIL) * (t_mm / MIL)) ** 0.725


def neck_rise(w_mm, len_mm, amps, t_mm=0.035, rise=RISE_K):
    """K: the hottest rise of a neck (w x len) carrying `amps` between two ends held at the surrounding copper's
    temperature (the land and the wider track): a 1-D fin with Joule heat and the film the physics width verdict fits
    to IPC-2221 (an infinitely long piece at its ampacity rises exactly `rise`): T_inf (1 - 1/cosh(m/2))."""
    if amps <= 0:
        return 0.0
    a = w_mm * t_mm * 1e-6
    i0 = ipc_amps(w_mm, t_mm, rise)
    film = i0 * i0 * RHO_CU / a / rise                  # W/(m K)
    lam = math.sqrt(K_CU * a / film)
    t_inf = amps * amps * RHO_CU / a / film
    return t_inf * (1 - 1 / math.cosh(min(len_mm * 1e-3 / lam / 2, 300)))


def neck_ok(w_mm, len_mm, amps, t_mm=0.035, rise=RISE_K):
    """Whether a neck passes the physics width verdict at `amps`: rise and current density."""
    return neck_rise(w_mm, len_mm, amps, t_mm, rise) <= rise and amps / (w_mm * t_mm) <= J_MAX


def cut_path(path, w, ln):
    """path [(w, len), ...] with its first `ln` mm narrowed to width w (the piece where the neck ends split)."""
    out, left = [], ln
    for i, (pw, pl) in enumerate(path):
        last = i == len(path) - 1
        if left <= 1e-9:
            out.append((pw, pl))
        elif last or pl > left:
            out.append((min(w, pw), left))
            out.append((pw, max(pl - left, 0.0)))
            left = 0.0
        else:
            out.append((min(w, pw), pl))
            left -= pl
    return out


# Narrowest balance neck per size (mm): power_copper.NECK_TABLE's reflow necks (0.25 at 0603-1206 rather than 0.3, a
# floor not a target); never below the board's minimum track width (plan_neck w_min)
NECK_FLOOR = {"0201": 0.15, "0402": 0.2, "0603": 0.25, "0805": 0.25, "1206": 0.3}


def plan_neck(heavy, light, part, path, amps=0.0, w_min=0.127, len_max=3.0, env=None, step=0.25, margin=0.9,
              rise=RISE_K):
    """The neck that balances a part: the heavy land's track `path` [(w, len), ...] (outward from the land's edge;
    the heavy land's other tracks, heavy['paths'][1:], stay) gets its first L mm at width w. heavy is balance()'s
    argument a.

    The shortest neck wins (L in `step` mm up to len_max and the path's length: the change stays near the land), and
    at that length the widest (0.05 mm steps from the track's width down to max(w_min, NECK_FLOOR)) that brings |dT|
    to margin x allowed while it passes the physics width verdict at `amps` (neck_ok). Returns dict(w, len, dt,
    allow, rise), dict(ok=True) when the part is balanced already, or dict(hazard=why) when no neck balances it."""
    env = env or Env()
    lim = min(len_max, sum(ln for _w, ln in path))
    w0 = path[0][0]
    allow = allowed_dt(part["size"], part["kind"], env)
    if balance(heavy, light, part, env)["ok"]:
        return dict(ok=True)
    floor = max(w_min, NECK_FLOOR.get(part["size"], 0.25))
    rest = list(heavy.get("paths") or [])[1:]
    best, hot = None, False
    ln = step
    while ln <= lim + 1e-9:
        w = round(w0 - 0.05, 4)
        while w >= floor - 1e-9:
            x = dict(heavy, paths=[cut_path(path, w, ln)] + rest)
            r = balance(x, light, part, env)
            best = abs(r["dt"]) if best is None else min(best, abs(r["dt"]))
            if abs(r["dt"]) <= margin * allow:
                if neck_ok(w, ln, amps, env.cu * 1e3, rise):
                    return dict(w=round(w, 3), len=round(ln, 3), dt=r["dt"], allow=allow,
                                rise=round(neck_rise(w, ln, amps, env.cu * 1e3, rise), 2))
                hot = True
                break           # narrower at this length is only hotter
            w = round(w - 0.05, 4)
        ln = round(ln + step, 4)
    w_min = floor
    why = f"no neck of at most {lim:.2f} mm, {w_min:g}-{w0:g} mm wide balances it"
    if best is not None:
        why += f" (best {best:.2f} K of {allow:.2f} K allowed)"
    if hot:
        why += f"; the balancing necks fail the physics width verdict at {amps:g} A"
    return dict(hazard=why)


# ------------------------------------------------------------------------------------------------- remedies
# A part out of balance is fixed by the cheapest of: necking the heavy land's track (copper removed: the width verdict
# at its current gates it), widening the light land's track beyond a short land-width entry (copper added: clearance
# gates it, the caller's `legal`), or both. The remedy is sized with margin, not to the allowance: the lands must stay
# under MARGIN x allowed at the declared ramp in every model variant (the uncertain inputs of the sensitivity in
# docs/research/routing/tombstone-land-balance.md B2), so the warning does not come back when the body conducts less or
# the board is thicker than assumed.
MARGIN = 0.75            # remedy target: |dT| <= MARGIN x allowed in every variant (1.33x room for model error)
K_BODY_LOW = {"C": 3.0, "R": 15.0}       # W/(m K): a low-capacitance MLCC (few electrodes), a thin resistor substrate
ENTRY_OFFSET_MM = 0.3    # a widened track keeps the land's width this far out of the land (pad_entry: no wicking)
WIDEN_MAX_MM = 3.0       # widest track the light-side remedy draws


def variants(env, part, board_known=True, low_k=True):
    """[(env, part)] a remedy must hold in: the model as given and with the body's conductivity at its low end; when
    the board's thickness is not from a stackup, each again on a 1.5x thicker board."""
    envs = [env]
    if not board_known:
        envs.append(Env(cu_mm=env.cu * 1e3, board_mm=env.board * 1e3 * 1.5, ramp=env.ramp, h=env.h, pasty=env.pasty))
    parts = [part, dict(part, k_body=K_BODY_LOW[part["kind"]])] if low_k else [part]
    return [(e, p) for e in envs for p in parts]


def robust_dt(a, b, var):
    """The largest |dT| (K) of a part's lands over the variants [(env, part)]."""
    return max(abs(balance(a, b, p, e)["dt"]) for e, p in var)


def widen_path(path, w, ln, entry_w, off=ENTRY_OFFSET_MM):
    """path [(w, len), ...] with its first `off` mm at least min(w, entry_w) wide and on to `ln` mm at least w wide
    (copper only added; the last piece runs on)."""
    bounds = [(off, min(w, entry_w)), (ln, w)]
    out, pos = [], 0.0
    for i, (pw, pl) in enumerate(path):
        last = i == len(path) - 1
        end = max(pos + pl, ln) if last else pos + pl
        a = pos
        for c, cw in bounds:
            if a < c and a < end:
                b = min(c, end)
                out.append((max(pw, cw), b - a))
                a = b
        if last:
            out.append((pw, max(end - a, 0.0)))
        elif a < end:
            out.append((pw, end - a))
        pos = end
    return [p for p in out[:-1] if p[1] > 1e-9] + out[-1:]


def _area(path, ln):
    """mm^2 of a path's copper within its first ln mm (the last piece runs on)."""
    left, area = ln, 0.0
    for i, (pw, pl) in enumerate(path):
        d = left if i == len(path) - 1 else min(pl, left)
        area += pw * d
        left -= d
        if left <= 1e-9:
            break
    return area


def plan_remedy(heavy, light, part, env=None, heavy_path=None, light_path=None, amps=0.0, w_min=0.127,
                len_max=3.0, step=0.25, wstep=0.1, margin=MARGIN, rise=RISE_K, legal=None, board_known=True,
                low_k=True, patches=None, legal_patch=None):
    """The least-copper remedy that brings a part's lands within margin x allowed in every variant.

    heavy, light: attachment records (with 'paths'); heavy_path: the heavy land's track to neck, light_path: the light
    land's track to widen ([(w, len)] outward from the land; None: that remedy is not open). Necks: widths from the
    track's down to max(w_min, NECK_FLOOR) by `wstep`, lengths by `step` to len_max, each passing neck_ok at `amps`.
    Widenings: widths above the track's up to WIDEN_MAX_MM, the first ENTRY_OFFSET_MM no wider than the land,
    lengths from 0.5 mm; `legal(w, ln)` (the caller's clearance check) must accept them. Patches: same-net copper
    beside the light land, `patches` [(key, path, mm^2)] (path: the patch as a fin chain from the land's edge, added
    to the light land's paths; patch_path), `legal_patch(key)` the caller's clearance check. Cost: copper removed plus
    added (mm^2); a neck may combine with a widening or a patch. Returns dict(kind 'neck'|'widen'|'combo', neck (w, len) or None, widen (w, len) or None, dt (worst
    variant, K), allow, target, cost_mm2, rise), dict(ok=True) when already within the target, or dict(hazard=why)."""
    env = env or Env()
    var = variants(env, part, board_known, low_k)
    allow = allowed_dt(part["size"], part["kind"], env)
    target = margin * allow
    d0 = robust_dt(heavy, light, var)
    if d0 <= target:
        return dict(ok=True, dt=d0, allow=allow, target=target)
    if not heavy_path and not light_path and not patches:
        return dict(hazard="neither land has a track this pass may neck or widen, and no patch is offered")
    necks = [(None, 0.0, heavy)]
    if heavy_path:
        lim = min(len_max, sum(pl for _w, pl in heavy_path))
        rest = list(heavy.get("paths") or [])[1:]
        floor = max(w_min, NECK_FLOOR.get(part["size"], 0.25))
        w = round(heavy_path[0][0] - wstep, 4)
        while w >= floor - 1e-9:
            ln = step
            while ln <= lim + 1e-9:
                if neck_ok(w, ln, amps, env.cu * 1e3, rise):
                    p = cut_path(heavy_path, w, ln)
                    necks.append(((w, ln), _area(heavy_path, ln) - _area(p, ln), dict(heavy, paths=[p] + rest)))
                ln = round(ln + step, 4)
            w = round(w - wstep, 4)
    widens = [(None, 0.0, light)]
    if light_path:
        lim = min(len_max, sum(pl for _w, pl in light_path))
        rest = list(light.get("paths") or [])[1:]
        w = round(light_path[0][0] + wstep, 4)
        while w <= WIDEN_MAX_MM + 1e-9:
            ln = 0.5
            while ln <= lim + 1e-9:
                p = widen_path(light_path, w, ln, part["pad_w"])
                widens.append(((w, ln), _area(p, ln) - _area(light_path, ln), dict(light, paths=[p] + rest)))
                ln = round(ln + step, 4)
            w = round(w + wstep, 4)
    for key, path, area in patches or ():
        widens.append((("patch", key), area, dict(light, paths=list(light.get("paths") or []) + [path])))
    cands = sorted(((na + wa, k, nk, wd) for k, (nk, na, _h) in enumerate(necks)
                    for wd in range(len(widens)) for wa in (widens[wd][1],) if k or wd), key=lambda c: c[0])
    legal_of = {}
    best = None
    for cost, k, _nk, j in cands:
        nk, wd = necks[k][0], widens[j][0]
        d = robust_dt(necks[k][2], widens[j][2], var)
        best = d if best is None else min(best, d)
        if d > target:
            continue
        is_patch = wd is not None and wd[0] == "patch"
        chk = (legal_patch if is_patch else legal) if wd is not None else None
        if chk is not None:
            if wd not in legal_of:
                legal_of[wd] = bool(chk(wd[1]) if is_patch else chk(*wd))
            if not legal_of[wd]:
                continue
        kind = "combo" if nk and wd else "neck" if nk else "patch" if is_patch else "widen"
        return dict(kind=kind, neck=nk, widen=None if is_patch else wd, patch=wd[1] if is_patch else None, dt=d,
                    allow=allow, target=target, cost_mm2=round(cost, 4),
                    rise=round(neck_rise(nk[0], nk[1], amps, env.cu * 1e3, rise), 2) if nk else 0.0)
    why = (f"no neck{' at ' + format(amps, 'g') + ' A' if amps else ''}, widening or patch (clear of other copper) "
           f"or neck with either "
           f"within {len_max:g} mm brings |dT| to {margin:g} x {allow:.2f} K in every model variant")
    if best is not None:
        why += f" (best {best:.2f} K, from {d0:.2f})"
    return dict(hazard=why)


PATCH_W = (0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0)      # mm: patch widths tried
PATCH_L = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0)            # mm: patch lengths tried


def patch_path(entry_w, w, ln, off=ENTRY_OFFSET_MM):
    """A same-net patch beside a land as a fin chain from the land's edge: an entry no wider than the land
    (min(w, entry_w)) out to off + w/2 (where the patch's round end begins, so nothing wider than the land touches
    it), then the patch (w wide, ln long), ending there (a dead end: terminal 0)."""
    return [(min(w, entry_w), off + w / 2), (w, ln), (0.0, 0.0)]
