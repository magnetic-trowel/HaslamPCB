<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Cycle-averaged CCM stress: copper heat, export contacts, via currents

Scope: cycle-averaged copper heat and power balance of one CCM buck or boost on a fixed refill, its export between
physical feed and load contacts and signed via-section currents. Not
here: operating-case search and the request format -> [operating-limits](operating-limits.md); case geometry and
mesh stamps -> [stage-operating-cases](stage-operating-cases.md); source impedance, bypass sharing and band bounds ->
[stage-cycle-supply](stage-cycle-supply.md).
Keys: haslam.stage.cycle, Cycle, paths, average, combine, device, SourceTangent, cycle_export, Export, bind, split,
feed, load, cooling_floor, section_contract, reference_rails_W, conversion_loss_W, cycle_barrels, collect, moments,
evaluate, coefficients, tag, barrels, via_current, A B C patterns, five unit solves, host_front.export_load

## Symbols and current patterns

- `I`: mean winding current; `r`: peak-to-peak ripple; `s ∈ {0,1}`: port conduction state; `k = E[s]`.
- `k = I_port/I_L`: duty `D` on a buck, `1 − D` on a boost.
- `A`: winding path while the port is off (buck freewheel, boost charge). `B`: transfer of switch current to the
  port. `C`: `B` closed locally through the single commutation capacitor.
- Instantaneous injection: `A·i + B·k·I + C·(s·i − k·I)` (signed, positive into copper).
- `cycle.paths(board, cell)` builds `A, B, C` as `{"REF.pad": ±1}` maps from the loop identity. Accepted cells:
  1. buck, integrated high side, internal low side or catch diode;
  2. boost, integrated low-side switch, separate rectifier.
  Requires four distinct rails `vin, vout, sw, gnd`, exactly one confirmed loop capacitor in `cell["caps"]` and one
  contact per pin; anything else raises `ValueError`.
- `cycle.combine(a, b, x=1, y=1)` = `x·a + y·b` over the union of keys.

## Exact cycle-averaged sheet heat

With fixed linear sheets, Joule heat `Q(·)` is quadratic; `cycle.average(maps, I, k, r)` returns

```
mean  = I²·[(1−k)·Q(A) + k·Q(A+B) − k(1−k)·Q(B)]
pulse = I²·k(1−k)·Q(C) + (r²/12)·[(1−k)·Q(A) + k·Q(A+C)]
```

- Five unit solves: `Q(A), Q(B), Q(A+B), Q(C), Q(A+C)` (polarization). All contact sites stay in every solve.
- Valid only for `0 < k < 1`, `0 ≤ r < 2I` (CCM); otherwise `"outside continuous conduction"`.
- Maps are bound to one geometry, fill, contact set, stackup, port set and mesh; `operating_cases.stamp` guards them
  and `solve` raises `"changed terminals or mesh require new sheet maps"` on mismatch.

## Device priors and losses

`cycle.device(full, facts, cell, plan)` reads the parent plan's priors (via `dc._nominal_plan`): `ctrl, ind, rect`,
`edge`, `dcr = heat.winding_R`, `ron`, `alpha` (R_on tempco), `vf`. Requires one feed for the cell with no `eta`
budget and finite positive `ron`, `dcr`.

| Loss | Formula (at operating point) |
|---|---|
| ripple | `r = V·D(1−D)/(L·f)`, `V = V_in` buck, `V_out` boost; `r ≥ 2·I_L` → `"possible DCM"` |
| winding | `i2·DCR`, `i2 = I_L² + r²/12`, tempco `materials.ALPHA_CU` |
| switch conduction | `i2·R_on·(1` sync buck, `D` otherwise`)`, tempco `alpha` |
| switch edge | `heat.switching_loss(V, I_L, edge)`; `op["t_i"]` overrides `t_i_s` |
| rectifier | `(I_o − I_in)·V_f` buck, `I_o·V_f` boost |

Package heat `W = loss + slope·(T_amb − T_ref)`; only packages with `source == "model"` are replaced.

## Power balance: `Cycle.solve`

`Cycle(mesh, exits, cell, plan, *, pitch=.35, budget=14500, sheet_pitch=.25)`; `solve(plan, op, dev, *, max_steps=48,
tolerance_W=1e-5, observe=None, network_factory=None)`.

1. Start `I_in = I_o·V_o/V_i`; each step sets sheet heat `mean + pulse`, package heat, and solves `thermal.Thermal`.
2. Residual `e = V_i·I_in − P_out − loss`; stop at `|e| ≤ tolerance_W` (≤ 10 µW). Step `−e/V_i`, secant-accelerated
   within `[step, 4·step]` on the low-current branch.
3. `loss`: isolated cell = `total_W`; host (`Export`) = `copper_W + bypass_W + Σ owner hot_W + external_ripple_W`.
   Neighbouring packages heat the board but are not converter loss.
4. Exit widths: port RMS `√(I² + r²/12)` on the inductor-side port and return, mean only on the buffered port; return
   mean `|I_in − I_o|` (lower bound when returns split off-stage); required width `escape._current_width`.
5. Flags in `violations`: `"thermal limit"` (`excess_K > 0`), `"exit width"`.
6. States: `conditional`, `outside conversion region`, `possible DCM`, `nonconverged`, `nonfinite`, or the thermal
   solver's state. `verified` is always `False`.

Output fields: `conversion_loss_W, duty, input_A, output_A, ripple_pp_A, peak_A, rms_A, cap_rms_A =
√(k·i2 − I_port²), reference_mean_W, reference_pulse_W, mean_injection, widths, pitch_mm, history`. `pitch_mm` is the
actual thermal pitch (a mesh budget can enlarge it).

`observe(scene, network, SourceTangent)` is called once at a balanced point with central differences (`δ = 10⁻⁴·I_in`)
of sheet heat, package heat and slopes; a mode boundary inside `±δ` raises. `SourceTangent.supports(I)` tests CCM.

## Export between physical contacts: `cycle_export.Export`

`Export(board, fills, cell, plan, *, feed, load, split=None, pitch=.35, budget=14500, sheet_pitch=.25)` subclasses
`Cycle` with `host = True`, `sections=True` and voltage reference planes at the `feed` and `load` contacts.

- `feed`, `load`: `{"REF.pad": share > 0}`; shares on the rail and on `gnd` each sum to 1. Feed/load may not touch
  converter-internal pads.
- `bind` closes the patterns: buck `A += load`, `B += feed`; boost swaps them; `C` stays local. Each pattern must
  balance per net to 10⁻¹⁰ A.
- `split = {"REF.n": {pad_uuid: fraction}}` for same-number SMD lands of one footprint and net: every land listed,
  fractions sum to 1, aliases `REF.n~i` on a private board copy. Fractions apply to every waveform state.
- `solve` refuses `observe`; adds `reference_rails_W` (per-net reference heat, checked against deposited
  `mean + pulse`), `terminals`, `barrels`, `switching_Hz`, `section_contract` (SHA-256 of host stamp and point), and
  `"barrels over_limit"` / `"barrels unresolved"` to `violations`.
- Hot `copper_W` includes temperature feedback; `reference_rails_W` is at reference resistivity; `conversion_loss_W`
  excludes background packages.

Callers: `operating_limits.converter` (load and ambient search) and `host_front.export_load` (one `Export` per refinement level,
`sheet_pitch = pitch`, halved to convergence).

## Necessary cooling floor: `cooling_floor`

`cycle_export.cooling_floor(plan, kind, op, dev, *, goal=DT_MAX_K)` (10 K): conduction-only lower bound on converter
heat, independent of routing. `R_w`, `R_s` at ambient; `I_id = I_o·V_o/V_i`.

| Cell | `floor_W` |
|---|---|
| boost (diode) | `I_id²·R_w + I_id·(I_id − I_o)·R_s + I_o·V_f` |
| sync buck | `I_o²·(R_w + R_s)` |
| async buck | `(I_o²R_w + I_id·I_o·R_s + (I_o − I_id)·V_f)/(1 − σ)`, `σ = (I_o·R_s − V_f)/V_i < 1` |

Film conductance `G = 2·h·A` (both faces, `A` in mm² × 10⁻⁶). `state = "additional_cooling"` if `floor > goal·G`,
else `"not_ruled_out"` (no pass meaning); `minimum_extra_W_K = max(0, floor/goal − G)`. Requires a complete passive
film model: no sinks, no `sink_G`, nonnegative package heat. Caller: `operating_limits.ideal_bound`.

## Signed via-section currents: `cycle_barrels`

`collect(rows)` keys each section by `(net, x, y, top, bottom, drill)`; `evaluate(records, I, k, r)` reuses the five
unit solves and checks superposition (`A+B`, `A+C`, tolerance 10⁻⁶).

```
mean = (a + k·b)·I
var  = k(1−k)·(c·I)² + (r²/12)·[(1−k)·a² + k·(a+c)²]
rms  = √(mean² + var)
```

- Ramp ends `(a + s·c)·i + (b − c)·k·I` for `i = I ∓ r/2`, reported as `port_off_A`, `port_on_A` (increasing `i`;
  reverse the falling ramp for time order). Linear ramp `x→y`: mean `(x+y)/2`, mean square `(x²+xy+y²)/3`.
- `capacity_A = via_current(drill, dT=DT_MAX_K)`; `utilization = rms/capacity`.
- States: `over_limit` (max > 1), `unresolved` (missing driven section or failed superposition; `unresolved_nets`),
  `screened`, `no_barrels` (driven nets only). Plated pad contacts are ideal.
- `tag` adds `via_uuid`, `resistance_ohm = ρ_Cu·ℓ/A_barrel`, `reference_W = rms²·R` (a share of rail heat, not
  additional heat); section sum per net must not exceed the rail.

## Harmonic coefficients

`coefficients(I, k, r, buck, count)` gives the complex RMS harmonics 1..`count` of the winding and local-capacitor
currents of the same waveform; caller `cycle_supply` (source band and frequency sharing ->
[stage-cycle-supply](stage-cycle-supply.md)).

Removed from the production path (code at tag `archive/stage-builder-research-j101`): the harmonic via replay
(`cycle_barrels.spectrum`, `harmonics`, `response`), the contact replays `cycle_export.contact_probe` and `feed_offer`,
and the chopped-port voltage bound `cycle_voltage` (`ripple`, `probe`, `compare`, `vertical_H`) ->
[stage builder research modules](../../research/stage-builder-research-modules.md).
