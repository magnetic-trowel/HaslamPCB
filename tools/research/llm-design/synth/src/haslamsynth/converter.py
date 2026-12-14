# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One declaration per power converter: `d.converter(...)` writes its operating facts, physics terms and placement
relations, and returns an object whose numbers the design's calcs use.

Before, a converter's numbers were repeated in the haslam rail fact, its cell facts, its hot loops, its near
relations, its feedback-pickup, overshoot and junction terms and the calcs; swapping one IC touched ~25 places and
nothing listed the stale ones (obd-solar FRICTION.md #43). Here each number is stated once, with its source:

    u = d.converter("U301", "buck_boost", vin="VBAT", vout="VBUS",
                    v_in=(11.5, 12.6, 24.0), v_out=(5.0, 12.0, 12.1), i_out=(0.05, 1.0, 2.0), eta=(0.85, 0.94),
                    f_sw_Hz=1e6, fb="USB/BB_FB", v_ref=1.0, abs_max_V=45, tj_max_C=125,
                    hot_loops=[[u3["PVIN"], c306["1"], c306["2"], u3["PGND1"]]],
                    near=[(l301, "tight", "inductor over SW1/SW2 (DS Fig. 17)")],
                    why="LTC3115-1 4-switch buck-boost", source="LTC3115-1 DS p.2-3, p.35")
    c("vout_ripple", ..., f"{u.f_sw_Hz:g}")     # calcs read u.v_in, u.v_out, u.i_out, u.f_sw_Hz, u.eta

What it writes (each also available by hand, for what this does not cover):
1. rail fact on `vout` (haslam: d.haslam.net): typical V, range, source part, input rail, kind, efficiency;
2. commutation cells (d.haslam.cell): buck: switched voltage v_in, current i_L; boost: v_out, i_L; buck_boost both;
   half_bridge like buck; linear none. i_L defaults to i_out (the inductor current of a buck; give it for a boost);
3. hot loops (d.place.hot_loop, which haslamsynth writes as requested tight near relations) and near relations;
4. terms: feedback pickup (limit, `fb_pickup_pct` of v_ref, default 1 %), switch-node overshoot (hard, abs_max_V minus
   the highest switched voltage minus 0.5 V margin), junction temperature (hard, tj_max_C). Each term is written only
   when its inputs are given. `v_in_transient` (V): the input's short transient peak (a load dump, a surge the
   TVS clamps), above the operating `v_in`: the overshoot bound leaves room above it, while the cell's switched
   voltage and haslam's operating (thermal) corners stay `v_in` (the dcdc-50v-buck test, 2026-12-05: a 60 V transient
   given as `v_in` max made haslam score a steady 60 V / 1.5 A corner);
5. junction-to-board thermal resistance (`theta_jb_C_W`, K/W: the datasheet's theta_JB, or theta_JC to a soldered
   exposed pad) as a part fact; without it haslam uses a class prior and the build warns (haslam_intent.thermal_prior);
6. the switching frequency `f_sw_Hz` on every cell (haslam reads cells.<id>.f_sw_Hz; without it haslam takes a 1 MHz
   class prior: the dcdc-50v-buck test, 2026-12-05 evaluated a 388 kHz part at 1 MHz).
Every number triple is (min, typ, max); a pair is (min, max) with typ their mean.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .ir import DesignError

TOPOLOGIES = {"buck": ("buck",), "boost": ("boost",), "buck_boost": ("buck", "boost"), "half_bridge": ("half_bridge",),
              "linear": ()}


def _triple(x, what):
    if isinstance(x, (int, float)):
        return (float(x),) * 3
    x = tuple(float(v) for v in x)
    if len(x) == 2 and x[0] <= x[1]:
        return (x[0], (x[0] + x[1]) / 2, x[1])
    if len(x) == 3 and x[0] <= x[1] <= x[2]:
        return x
    raise DesignError(f"converter {what}: give a value, (min, max) or (min, typ, max) in order, not {x!r}")


@dataclass
class Converter:
    ref: str
    topology: str
    vin: str
    vout: str
    v_in: tuple
    v_out: tuple
    i_out: tuple
    i_L: tuple
    eta: tuple | None
    f_sw_Hz: float | None
    why: str
    source: str
    terms: list = field(default_factory=list)
    v_in_transient: float | None = None

    @property
    def p_out(self):
        """(min, typ, max) output power, W."""
        return tuple(v * i for v, i in zip(self.v_out, self.i_out))

    @property
    def v_switched_max(self):
        """The highest voltage a switch node sees (V): the input for a buck stage, the output for a boost stage."""
        return max([self.v_in[2] if c in ("buck", "half_bridge") else self.v_out[2]
                    for c in TOPOLOGIES[self.topology]] or [self.v_in[2]])

    @property
    def v_switched_peak(self):
        """The highest voltage a switch node sees in a transient (V): v_switched_max with the input at
        v_in_transient for the stages that switch the input (a boost's switch node sits at its output)."""
        vt = self.v_in_transient
        if vt is None:
            return self.v_switched_max
        return max([vt if c in ("buck", "half_bridge") else self.v_out[2]
                    for c in TOPOLOGIES[self.topology]] or [vt])


def converter(d, ref, topology, *, vin, vout, v_in, v_out, i_out, why, source="", eta=None, f_sw_Hz=None, i_L=None,
              hot_loops=(), near=(), fb=None, v_ref=None, fb_pickup_pct=1.0, abs_max_V=None, tj_max_C=None,
              fb_rate="2 mW_eq/mV", theta_jb_C_W=None, v_in_transient=None, electrical=None, t_i_s=None):
    if topology not in TOPOLOGIES:
        raise DesignError(f"converter {ref}: topology {topology!r}; use one of {sorted(TOPOLOGIES)}")
    if not why:
        raise DesignError(f"converter {ref}: say why (the part and its operating point)")
    vi, vo, io = _triple(v_in, f"{ref} v_in"), _triple(v_out, f"{ref} v_out"), _triple(i_out, f"{ref} i_out")
    il = _triple(i_L, f"{ref} i_L") if i_L is not None else io
    et = tuple(float(x) for x in eta) if eta is not None else None
    if v_in_transient is not None:
        v_in_transient = float(v_in_transient)
        if v_in_transient < vi[2]:
            raise DesignError(f"converter {ref}: v_in_transient {v_in_transient:g} V is below the operating v_in max "
                              f"{vi[2]:g} V; give the transient peak, or leave it out")
    from math import isfinite
    if f_sw_Hz is not None and (type(f_sw_Hz) not in (int, float) or not isfinite(f_sw_Hz) or f_sw_Hz <= 0):
        raise DesignError(f"converter {ref}: f_sw_Hz={f_sw_Hz!r}; give one switching frequency in Hz as a positive "
                          f"number (the datasheet's typical value; a range is not accepted here)")
    cv = Converter(ref, topology, vin, vout, vi, vo, io, il, et, f_sw_Hz, why, source, v_in_transient=v_in_transient)
    k, pl = d.haslam, d.place
    if t_i_s is not None and (type(t_i_s) not in (int, float) or not isfinite(t_i_s) or t_i_s <= 0):
        raise DesignError(f"converter {ref}: t_i_s={t_i_s!r}; give the current transition time in seconds as a "
                          f"positive number, or leave it out")
    if electrical is not None:
        if topology != "buck":
            raise DesignError(f"converter {ref}: electrical= is supported for topology 'buck' only, not {topology!r}")
        if not f_sw_Hz:
            raise DesignError(f"converter {ref}: electrical= needs f_sw_Hz (the comparison runs at the switching "
                              f"frequency)")
        if not isinstance(electrical, dict):
            raise DesignError(f"converter {ref}: electrical= expects a dict with keys (source, load, cases, "
                              f"evidence, assumptions[, limits]), got {type(electrical).__name__}")
        own = sorted({"cell", "frequency_Hz"} & set(electrical))
        if own:
            raise DesignError(f"converter {ref}: electrical keys {own} come from the converter declaration; drop them")
        try:
            k.stage_electrical(dict(electrical, cell=f"cell:buck:{ref}", frequency_Hz=float(f_sw_Hz)),
                               vin=vin, vout=vout)
        except DesignError:
            raise
        except ValueError as exc:
            raise DesignError(f"converter {ref}: electrical: {exc}") from None
    k.net(vout, vo[1], range_V=(vo[0], vo[2]), source=ref, from_=vin, kind="linear" if topology == "linear" else
          "switching", eta=et, why=why)
    for cls in TOPOLOGIES[topology]:
        # f_sw_Hz on the cell: haslam's every reader (excite params, facts.apply, the router's critical modules)
        # takes cells.<id>.f_sw_Hz, else a 1 MHz class prior
        k.cell(ref, cls, I_A=il, vin=vin, vout=vout, V_V=vo if cls == "boost" else vi, why=why,
               **({"t_i_s": t_i_s} if t_i_s is not None else {}),
               **(dict(V_in_V=vi, V_out_V=vo, I_out_A=io) if topology == "buck" else {}),
               **({"f_sw_Hz": float(f_sw_Hz)} if f_sw_Hz else {}))
    for pins in hot_loops:
        pl.hot_loop(list(pins), note=f"{ref} hot loop")
    for item in near:
        part, how, note = (tuple(item) + ("",))[:3]
        if isinstance(how, (int, float)):
            pl.near(part, ref, within_mm=float(how), note=note or f"{ref}: {source}")
        else:
            pl.near(part, ref, how, note=note)
    if fb and v_ref:
        mv = round(v_ref * 1e3 * fb_pickup_pct / 100, 1)
        cv.terms.append(f"T-FB-{ref}")
        k.term(f"T-FB-{ref}", "limit", "pickup.peak", where={"net": fb}, max=f"{mv:g} mV", rate=fb_rate,
               why=f"{fb_pickup_pct:g} % of the {v_ref:g} V feedback reference", source=source or why)
    if abs_max_V and topology != "linear":
        # one hard term (haslam refuses two of equal specificity on one cell): with a transient, its room is what is
        # left above the transient peak, the tighter of the two
        vsw = cv.v_switched_peak
        head = round(abs_max_V - vsw - 0.5, 1)
        what = "transient peak" if vsw != cv.v_switched_max else "switched"
        if head <= 0:
            raise DesignError(f"converter {ref}: abs_max_V {abs_max_V} V leaves no overshoot room above the {what} "
                              f"{vsw:g} V")
        cv.terms.append(f"T-OS-{ref}")
        k.term(f"T-OS-{ref}", "hard", "overshoot.peak", where={"part": ref}, max=f"{head:g} V", source=source or why,
               why=f"abs max {abs_max_V:g} V - {what} {vsw:g} V - 0.5 V margin")
    if theta_jb_C_W is not None:
        # junction to board, K/W: the datasheet's theta_JB, or theta_JC to an exposed pad soldered to the board
        k.part(ref, theta_jb_C_W=theta_jb_C_W, why=f"{ref} junction to board: {source or why}")
    if tj_max_C:
        cv.terms.append(f"T-TJ-{ref}")
        k.term(f"T-TJ-{ref}", "hard", "temp.junction", where={"part": ref}, max=f"{tj_max_C:g} C",
               source=source or why, why="junction rating")
    d.converters.append(cv)
    return cv
