<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter synthesis audit: math and bug findings (2026-12-18)

Scope: review of the converter-synthesis code on branch `physics/buck-first-principles` at `b48e1a25`: stage synthesis, operating-point solver, field and thermal extraction, buck circuit and loss models, and search/pruning/selection. Not here: the plan and results themselves -> [converter-synthesis](converter-synthesis.md), [buck-engine](buck-engine.md).
Keys: converter audit, review findings, via plating units, StageBoard plating, LM27402 current trip, RC DCR sensing, crossing mode inductor current, four-switch screen, XGL4030 inductance, stress bound, publish crash, broken bound, copper TCR

- Provenance: 2026-12-18, branch `physics/buck-first-principles` at `b48e1a2500608c298dbf24d7bbc578f7f9166d47`. Review notes only: nothing on the branch was changed except adding this file. Fixes below are suggestions for the branch owner.
- Method: read the code against first-principles derivations and datasheets, then reproduced each finding by calling the branch's own functions with small synthetic inputs (no KiCad, no ngspice). Every finding below was reproduced or confirmed by reading the code at the cited line; anything not confirmed is labelled "plausible".
- Severity: **high** changes published numbers or verdicts across a whole milestone's evidence; **medium** changes a class of results or can lose a run; **low** is a small bias, a latent bug or a doc error; **nit** is below 1 %.

## Summary of findings

| # | Severity | Where | One line |
|---|---|---|---|
| [B1](#b1-via-barrel-thermal-conductance-is-1000-too-large-in-every-converter-thermal-solve-high) | high | `converter/board15.py:150` | Via plating passed in mm where metres are expected: every via is a near thermal short, hotspots read ~10 K cool (M15-M16) |
| [D1](#d1-lm27402-current-trip-headroom-compares-the-wrong-quantity-medium-high) | medium-high | `buck/coupled11.py:177`, `buck/search9b.py:73-76`, `converter/problem14.py:153` | Discrete trip uses DCR × true peak; the RC replica senses ~1.9× less ripple, so ~0.35 A of headroom is lost |
| [A1](#a1-the-stage-screen-undercounts-inductor-current-in-the-four-switch-crossing-mode-medium) | medium | `converter/stage15.py:79-84` | Screen ignores `I_L = io/(0.85 − q)` in crossing mode and losses; not a conservative bound |
| [A2](#a2-the-m15-reference-inductor-values-cannot-be-built-in-the-footprint-they-are-placed-in-and-l-has-no-dc-bias-drop-medium) | medium | `converter/stage15.py:12,65,107`, `switch15.py:42` | 10/15 µH at 26/40 mΩ and 6 A in a 4 × 4 mm XGL4030 land; L constant with current |
| [C2](#c2-finishing-a-pruned-board-in-publish-is-unguarded-so-one-solver-failure-aborts-the-whole-run-medium) | medium | `converter/pipeline15b.py:239-250`, `search14.py:149-153` | A nominal-case solver failure while finishing a pruned board aborts `publish` and loses all fronts |
| [A6](#a6-m15-stages-use-the-nominal-clock-with-no-oscillator-tolerance-low-medium) | low-medium | `converter/stage15.py`, `switch15.py:72` | No oscillator tolerance (TPS55340: −20 %/+28 %); stress corner is not worst case for ripple/peak |
| [C3](#c3-a-broken-bound-in-joint16-is-filed-as-unresolved-and-hidden-from-the-audit-low-medium) | low-medium | `converter/joint16.py:105-111` | The in-search "broken bound" audit is caught by its own `except` and filed as unresolved |
| [B2](#b2-copper-temperature-coefficient-is-referenced-to-25-c-in-the-converter-loop-20-c-elsewhere-low) | low | `converter/broad15b.py:123` | Copper TCR referenced to 25 °C while ρ = 1.72e-8 is the 20 °C value: copper loss ~2 % low |
| [D2](#d2-sw-node-board-capacitance-loss-is-counted-twice-low) | low | `buck/coupled11.py:143` | SW-node board capacitance loss uses C·V²·f; hard-switched CCM loses ½·C·V²·f |
| [D3](#d3-r6-bias-filter-loss-is-counted-twice-low) | low | `buck/coupled11.py:146`, `buck/search9b.py:77` | R6 bias-filter I²R already inside `Vin·I` gate/bias terms |
| [D4](#d4-recovery-charge-of-the-high-and-sampled-cards-is-scaled-past-the-datasheet-test-value-low) | low | `buck/coupled11.py:102` | Qrr scaled by `I/IO` on cards that already hold the 16 A value |
| [D5](#d5-ripple-used-for-feed-and-transition-loss-differs-from-the-solved-inductor-ripple-low) | low | `buck/real8c.py:235` | `pp` differs from solved ripple by 2-4 % |
| [A3](#a3-minimum-on-time-and-maximum-duty-are-not-enforced-in-buck-mode-or-for-tps55340-low) | low | `converter/switch15.py:154-160`, TPS55340 card | Min on-time not applied in buck mode; TPS55340 Dmax 89 % and 77 ns missing |
| [A4](#a4-output-capacitance-check-counts-parts-by-mpn-not-by-net-low-latent) | low, latent | `converter/problem14.py:178` | Output bank counted by MPN, not by OUT net |
| [C4](#c4-near-a-user-limit-m12-judges-a-witness-with-one-solver-and-the-board-it-pruned-with-another-low-plausible) | low, plausible | `buck/verify12.py`, `run12.py`, `design12.py` | Near-limit reference re-solve can invalidate a witness without reviving the boards it pruned |
| [C5](#c5-refine15g-fronts-depend-on-the-worker-count-low) | low | `converter/refine15g.py:119-128` | Witness batches sized by `workers`, so fronts depend on worker count |
| [C1](#c1-the-stressed-build-is-not-worse-on-every-axis-the-m14b-doc-claim-is-wrong-low-doc) | low, doc | `converter-synthesis.md` §M14b | Stressed build is not worse on headroom; pruning is sound only via the superset of rows |
| [D6](#d6-duty-input-drop-charges-the-full-load-current-to-the-source-resistance-nit) | nit | `buck/real8c.py:223,233` | Source resistance charged with `io` instead of `io·D` in the duty |
| [A5](#a5-edge-filtered-harmonics-are-subtracted-but-the-unfiltered-dc-resistance-loss-is-kept-nit) | nit | `converter/broad15b.py:74-116` | Sinc-filtered harmonics subtracted from unfiltered RMS heat (~0.3 % of AC copper loss) |

Order to fix: B1 first, because it moves every converter temperature and therefore the electrothermal resistances, `max_C`, the `MAX_TJ` flags and the rankings. Then rerun the M15-M16 evidence once, after D1, A1, A2, B2 and C2 are also in, rather than after each fix.

## A. Converter stage and operating point (stage15, switch15, package15b, control15b, problem14)

### A1. The stage screen undercounts inductor current in the four-switch crossing mode [medium]

Where: `tools/research/converter/stage15.py:79-84` (`synthesize`).

The screen takes the mean inductor current as `max(1, vo/vin)·io`. In the crossing sequence of `states()`
(`(.15+q,1,0), (.70,1,1), (.15−q,0,1)`) the output bridge conducts only for `0.85 − q` of the period, so
`I_L = io/(0.85 − q)` with `q = 0.85·(vo − vin)/(vo + vin)`. At `vin = vo` that is `io/0.85 = 1.18·io`, not `io`.
The screen also ignores losses (`I_L = io·vo/(η·vin)` in boost mode).

Evidence (`SPECS['crossing']`, first option: 10 µH, 400 kHz, 22 µF, zero copper, `operating(..., circuit_only=True)`):

| vin V | mode | solver peak A | screen peak A |
|---:|---|---:|---:|
| 8.00 | boost | 3.485 | 3.333 |
| 12.00 | crossing | 2.444 | 2.270 |
| 12.24 | crossing | 2.399 | 2.275 |

So the screen is not a conservative bound, although the `.18` ripple floor is. The solver's own
`headroom_A > 0` check still catches real violations, so the effect is to admit options that later fail, and to
make the CCM test `mean <= half` use too small a mean.

Fix: for `kind == 'four'` at lines where `|q| <= .15`, use `mean = io/(0.85 − q)`; everywhere divide by a minimum
efficiency (or by the screen's own conduction estimate) before comparing with `limit`.

### A2. The M15 reference inductor values cannot be built in the footprint they are placed in, and L has no DC-bias drop [medium]

Where: `stage15.py:12` (`choke_limit_A=6.`), `stage15.py:65` (`(10e-6,.026),(15e-6,.04)`), `stage15.py:107`
(`L1` uses package `XGL4030`); `switch15.py:42` (constant `m['L']`).

The catalog's own XGL4030 records give 5.6 µH at 31.5 mΩ typ with a 30 % inductance drop at 4.2 A, and
3.3 µH at 19.9 mΩ with a 30 % drop at 5.3 A (`catalog13.json`, `XGL4030-562MEC`, `XGL4030-332MEC`). In one
4 × 4 mm core, DCR grows roughly with L (turns²) and the saturation current falls roughly with 1/√L. A 10 µH
XGL4030 is therefore about 55-60 mΩ with a 30 % drop near 3 A, not 26 mΩ and 6 A. The crossing request peaks
at 3.5 A at 8 V, so the 10 µH winner would run deep into roll-off. `switch15` keeps L constant at every current,
while the buck path applies `curve_drop` (`problem14.py:138`). Winding loss, current ripple, peak current and
headroom for every M15/M15b-M16a winner are therefore optimistic, and the 6 A choke limit has no source.

The same applies, more weakly, to the output capacitors: the doc declares 22/47 µF as *effective*
capacitance, but the catalog's 22 µF 35 V 1206 keeps 30 % of its value at 10 V. A 47 µF effective bank at
12 V is several parts, not one 1206 land.

Fix: bind the M15 L1 options to catalog records (a larger body, or the published 10/15 µH XGL parts with
their real DCR and drop table), take `limit` from that record, and make `segment()` use `L(i)` (or at least
`L(peak)`), as the buck path does. Size the C6 land count to the effective capacitance.

### A3. Minimum on-time and maximum duty are not enforced in buck mode or for TPS55340 [low]

Where: `switch15.py:154-160`; `catalog13.json` `TPS55340` card.

In `operating()` the controller minimum on-time `on` constrains only the boost-mode bracket (`right = 1 − on`).
Buck mode uses `left, right = guard, 1 − guard`, so the input high-side on-time `q/fs` can fall below
`on_min_max_ns`. The TPS55340 card has no `on_min_max_ns` and no maximum duty, but the datasheet (SLVSBD4E,
electrical characteristics) gives `Tmin_on = 77 ns` and `Dmax = 89 %` minimum at `RFREQ = 80 kΩ`. The solver
accepts switch duty up to `1 − 50 ns·fs` (97-98 %). The shipped specs (duty ≤ 0.6) do not reach either limit,
but a 3 → 18 V request would.

Fix: in buck mode use `left = max(guard, on)`; add `on_min_max_ns` and a `max_duty` field to the TPS55340 card
and use `right = min(1 − on, ...)` for the switch duty `1 − q`.

### A4. Output-capacitance check counts parts by MPN, not by net [low, latent]

Where: `problem14.py:178`.

`sum(q['mpn']==p['C6']['mpn'] for q in p.values())` counts every part with the same MPN as C6. Today the input
caps (`CGA5L1X7R1H106K160AC`) and output caps (`C3216X5R1V226M160AC`) differ, so the count is right. A card
that uses one MPN on VIN and OUT, which is common, would count its input caps as output capacitance and pass
`min_effective_uF` wrongly. `spice14.py:23` already selects the bank by the OUT net.

Fix: count parts whose pins are `{OUT, GND}`, as `spice14.parameters` does.

### A5. Edge-filtered harmonics are subtracted but the unfiltered DC-resistance loss is kept [nit]

Where: `broad15b.py:74-116` (`spectrum`, `joule`).

`spectrum` multiplies the harmonics by `sinc(n·fs·edge_s)`. `joule` subtracts `R_dc·Σ|J_n|²` using these
filtered amplitudes from the time-domain heat, which was computed from the unfiltered waveform. Each harmonic
keeps `R_dc·|J_n|²·(1 − sinc²)` at DC resistance on top of its AC loss. For a square input-branch current at
400 kHz with 8 ns edges this is about 0.3 % of the AC copper loss, conservative. Either apply the same filter to
the time-domain RMS or subtract the unfiltered harmonics.

### A6. M15 stages use the nominal clock with no oscillator tolerance [low-medium]

Where: `stage15.py:65-87` (`fs` in `[400000, 600000]`), `switch15.py:72` (`fs = m['fs']`); compare
`problem14.py:141-142`, which uses the card's `clock_kHz` minimum for peak current and maximum for valley.

Ripple current and peak current scale with `1/fs`. The TPS55340 datasheet (SLVSBD4E, electrical
characteristics) gives 460 / 577 / 740 kHz (min/typ/max) at `RFREQ = 80 kΩ`, i.e. −20 % / +28 %. Neither the
nominal nor the stressed (`stress = 1.25`) corner varies `fs`, so `ripple_V`, `peak_A` and `headroom_A` are
computed only at the typical clock, and the stress corner is not a worst case for them.

Fix: carry a `[min, typ, max]` clock per card like the buck cards, and evaluate the stress corner at `fs_min`
(worst ripple, peak and headroom), or add it as a separate corner.

## B. Field extraction and thermal solvers (board15, broad15b, thermal86 and the buck field kernels)

### B1. Via barrel thermal conductance is 1000× too large in every converter thermal solve [high]

Where: `tools/research/converter/board15.py:150`, `self.plating = np.full(len(self.rim),.020)`. It is consumed at
`tools/research/buck/thermal86.py:218`:
`wall = norm(rim)·K_CU·domain.plating/domain.spacing_mm`.

`rim` and `spacing_mm` are in mm, so `plating` must be in metres for `wall` to be in W/K. The other two
domains pass metres: `thermal86.Domain` uses `mesh.thickness`, and `fab11.Fabricated:122` uses
`p.plating*.001`. `StageBoard` passes the mm value, so a 20 µm wall is modelled as 20 mm. The EM barrel
three lines above uses the correct `.020e-3` (`board15.py:135`).

The correct value is `G_via = k_Cu·(2π·r·t)/L`. For a 0.3 mm drill, 20 µm plating and a 1.6 mm span that is
about 5.0e-3 W/K, or about 200 K/W per via. The code gives 4.98 W/K, so every via is close to a thermal short
between the layers.

Evidence (script under [Reproduction](#reproduction)): a 20 × 20 mm two-layer coupon with 4 vias, a 1 W part through 18 K/W,
`h = 40 W/m²K`, using the real `Native` solver:

| plating passed | junction rise K | top-sheet max K | bottom-sheet max K |
|---|---:|---:|---:|
| `.020` (current) | 95.07 | 80.94 | 48.68 |
| `20e-6` (metres) | 105.19 | 90.79 | 40.79 |

`StageBoard` is the domain for `broad15b.extract/assemble → heat12d.thermal → Native`. It is also used by mesh15g,
refine15e, bench15g, compare15c, diagnose15f, audit_pairs15f and `board15.extract`. So every M15-M16 converter
temperature (boost, four-switch and the M16a joint search) is affected: `foil_C`, the component temperatures, `max_C`, the electrothermal R feedback in
`broad15b.coupled`, the thermal objective, the operating-limit flags (`MAX_TJ`) and the rankings. The audits
did not catch it because they share `StageBoard`. The unit tests use `thermal86.Domain` or `Fabricated`, never
`StageBoard`.

Fix: `self.plating = np.full(len(self.rim), .020e-3)`, taken from the same constant as the EM `Barrel` so the two
cannot drift apart. Add a unit test that builds a `StageBoard` and compares one via's wall conductance with
`k·2πrt/L`. Then rerun the M15-M16 evidence; designs near `MAX_TJ` may change verdict. The M13/M14 buck path
(`layout14 → solve12d → fab11.Fabricated`) converts plating to metres and is not affected.

### B2. Copper temperature coefficient is referenced to 25 °C in the converter loop, 20 °C elsewhere [low]

Where: `tools/research/converter/broad15b.py:123`,
`cu,coil,switch = 1+np.array([.00393,.00393,.004])*(temps-25)`.

The field R, the heat and the slab skin factor (`broad15b.py:105`, `rho*1.72e-8`) all use 1.72e-8 Ω·m. The
buck-engine doc defines that as the 20 °C value (`buck-engine.md:135, :700`), and
`thermal46.copper_factor` uses `1 + 0.00393·(T − 20)`. Winding DCR and switch resistance are 25 °C datasheet
values, so `T − 25` is right for `coil` and `switch`, but not for `cu`. Copper resistance and copper loss are
low by `0.00393 × 5 ≈ 2 %` at every temperature, including the stressed cases and the density15d current
densities.

Fix: `cu = 1 + .00393*(temps[0] − 20)`, keeping `T − 25` for `coil` and `switch`.

## C. Search, pruning and selection (search14/15, pipeline15b, joint16, refine15g, buck design12/verify12)

Stress-first pruning is sound, but not for the reason the doc gives. Every completion appends the nominal
rows to the stressed rows (`rows.extend`, `base['rows']+fast['rows']`), and the final metrics are extrema over
that superset (`switch15.metrics`, `optimize11.envelope`, the reasons union, `max(partial, nominal)` for the
control terms). A stressed-only envelope is therefore an optimistic bound by construction. Randomised brute
force against the real `witness`/`summarize`/`metrics` (search15/pipeline15b) and `dominates` (joint16), with
ties forced by rounding, gave 0 front or winner mismatches in 400 trials each.

### C1. The stressed build is not worse on every axis; the M14b doc claim is wrong [low, doc]

Where: `converter-synthesis.md` §M14b ("Its minimum current headroom and efficiency are upper bounds" because
the stressed build is evaluated first).

In buck mode, extra series resistance raises the duty `D`, which shrinks `ΔI = vo·(1 − D)/(L·fs)` and lowers
the peak current. So nominal headroom can be lower than stressed headroom. Calling the real
`switch15.operating(..., circuit_only=True)` on random synthetic fields, nominal headroom was lower in 136 of
1104 solved corners: four-switch converters in buck mode at 16 V and in crossing mode at 12.24 V, by 1-2 mA.
A diagonal 5-10 mΩ port field on `SPECS['crossing']` (10 µH, 400 kHz) gives a peak of 2.35477 A nominal and
2.35024 A stressed at 16 V (buck mode), so nominal headroom is 4.5 mA lower.
The pruning stays correct only because of the superset construction above.

Fix: reword the doc to rest the bound on the superset of rows. Rename the stressed-only values that pruned
records store under `metrics` in `b*.json` (search15, pipeline15b), for example to `bound`. Every consumer
filters them out by `witness` today, but the name invites someone to read them as final metrics.

### C2. Finishing a pruned board in `publish` is unguarded, so one solver failure aborts the whole run [medium]

Where: `tools/research/converter/pipeline15b.py:239-250` (`publish`). The same pattern is at
`search14.py:149-153` (`verify → complete → full_board`).

When a raw-front witness fails the operating checks, `publish` finishes the board it pruned by calling
`extract(...)` and `simulate(m, field, [1.], retry_transition=True)`. There is no `try/except`, and
`diagnostics(m, r['rows'])` at line 250 is unguarded for every board as well. `switch15.operating` raises
`ValueError` for 'current limit', 'requires DCM or reverse current' and 'dropout or pulse limit', and
`broad15b.coupled` raises `ArithmeticError('thermal feedback unresolved')`. In `solve()` the same failure
would be caught and logged as a failed board. Here it propagates through `publish` (and `polish15c`, which
calls it again), `converter.py` returns `status: error`, and every operating front and the recommendation are
lost. C1 shows that a board which passed at 1.25× can fail at nominal, and the doc confirms that "Five pruned
trials required additional nominal solves".

Evidence: a mocked run with witness W flagged by `diagnostics`, board C pruned by W, and a nominal `simulate`
that raises `ValueError('current limit')` prints `publish aborted: ValueError current limit`.

Fix: wrap lines 244-250 in `try/except (ValueError, ArithmeticError, MemoryError, GEOSException)`. Save the board
as `unresolved` or `outside_model_limits` with a flag in `alternatives.csv`, and keep it out of `eligible`. Do
the same in `search14.verify`.

### C3. A broken bound in joint16 is filed as "unresolved" and hidden from the audit [low-medium]

Where: `tools/research/converter/joint16.py:105-111`.

`require(dominates({by:known[by]},values,axes)==by,'broken bound')` raises `ValueError` (`catalog13.require`). It
sits inside the `try` whose `except (ValueError, ArithmeticError, MemoryError)` records
`status='unresolved', reason=...`. A broken bound, which is exactly what this in-search audit exists to catch,
becomes a numerically unresolved circuit and drops out of `known` and the front while the run continues.
`audit16.py` checks only records carrying `by` or `audit_of`, and `audit_of` is set only after the `require`
passes, so the independent audit cannot see the failure either. With today's monotone `measures` the bound
cannot break, so this only hides a future regression.

Evidence: a mocked full evaluation that comes out better than its bound prints
`{'status': 'unresolved', 'reason': 'broken bound'}`.

Fix: run the check after the `try`, and either raise or store `status='audit_failed', audit_of=by`. At minimum,
set `audit_of` before the check.

### C4. Near a user limit, M12 judges a witness with one solver and the board it pruned with another [low, plausible]

Where: `tools/research/buck/verify12.py:78-83` (`classify`), `buck/run12.py:156-164` (`near_limit` re-solve),
`buck/design12.py:184-186` (limit filter).

`verify12.classify` skips board C when witness W satisfies `W_complete < C_screen − err` with `err ≥ GUARD`.
With user limits, `run12.population` re-solves only verified boards within GUARD of a limit, replaces their
metrics with the reference solve, and `design12` then filters by the limit. If the reference solve pushes
`W_ref` over the limit, C can still pass under the reference model: `C_ref` can sit up to GUARD below
`C_complete`. But C is never re-solved, because `complete()` runs only when no candidates remain or for large
alternative counts. This contradicts buck-engine §M12, which says strict dominance "protects ... arbitrary upper
limits ... within the observed error model". It needs margins of about one GUARD (70 µW / 3.3 µV / 0.04 °C), so
it should be rare.

Fix: when a near-limit witness fails after its reference re-solve, put back the boards it pruned (the
`selection.json['witnesses']` entries that name it) for direct and reference solves.

### C5. refine15g fronts depend on the worker count [low]

Where: `tools/research/converter/refine15g.py:119-128`.

`known` (the witnesses) is frozen per chunk of `workers` names, so which boards are deferred, and therefore
`fronts.json`, changes with `workers`. The worker count and order digest are saved, and "Deferred boards may
change the front" is documented. Nothing says that rerunning with a different worker count can change the
reported fronts.

Fix: freeze `known` on a fixed batch size that does not depend on `workers`, as `joint16` does with `batch`.

## D. Buck circuit and component-loss models (real8c, coupled11, search9b, problem14)

### D1. LM27402 current-trip headroom compares the wrong quantity [medium-high]

Where: `tools/research/buck/coupled11.py:177`, `tools/research/buck/search9b.py:73-76` (which feeds
`corners11.summarize` `trip_min_A`), and `tools/research/converter/problem14.py:153`.

The code trips when `DCR_hot × i_peak ≥ V_SET`, with `V_SET = 0.99·R11·9.5 µA − 5 mV`, where `i_peak` is the
actual inductor peak. The LM27402 never sees the DCR drop. It compares the voltage across the R10·C15 replica
(R10 from SW to CSP, C15 from CSP to OUT; `circuit9.py:113-128`) with `V_SET` (datasheet SNVS615K §8.1.9,
Fig. 33). That voltage is

`v_c = (s·L_act + DCR_hot)·i_L / (1 + s·τ_s)`, with `τ_s = R10·C15` matched to `L_rated/DCR_typ`.

- DC part: `DCR_hot·I_dc`. Using hot DCR here is correct: `I_CS` is 9.5-10.5 µA over −40…125 °C with no tempco
  compensation.
- Ripple part: `(ΔI/2)·L_act/τ_s = (ΔI/2)·DCR_typ·L_act/L_rated`, not `(ΔI/2)·DCR_hot`. Because
  `ΔI ∝ 1/L_act`, the sensed ripple does not depend on `L_act` at all.

The slow/HIGH card has `L_act = 0.8 × 0.925 × L_rated` and `DCR_hot/DCR_typ ≈ 1.10 × 1.3`, so the code
overstates the sensed ripple term by about 1.9×. The equivalent sensed peak is

`I_sensed = I_dc + (ΔI/2)·L_act/(R10·C15·DCR_hot)`.

Evidence: real8c with the HIGH card (5.6 µH, DCR 34.7 mΩ, L1 at 100 °C, 400 kHz, R11 = 12 k, R10 = 806 Ω,
C15 = 220 nF, 5 W at 3.32 V). The 11 V row is also reproduced by hand: ΔI = 1.398 A, 0.699 A × 4.144 µH /
(177 µs × 44.9 mΩ) = 0.364 A, so I_sensed = 1.506 + 0.364 = 1.87 A.

| Vin | code headroom | RC-replica headroom | code peak | sensed-equivalent peak |
|---:|---:|---:|---:|---:|
| 11 V | 183 mA | 525 mA | 2.22 A | 1.88 A |
| 13 V | 132 mA | 499 mA | — | — |
| 15 V | 95 mA | 479 mA | 2.31 A | 1.92 A |

`headroom_A` is a Pareto objective and a rejection reason ('current trip', 'hot DCR trip'). buck-engine.md:1599
records that "All original 208 trials failed" under this criterion. The method is stated there, but its physics
is wrong for RC-matched DCR sensing. The error is pessimistic: it rejects or down-ranks discrete designs that
have about 0.5 A of real trip headroom. `problem14.py:153` mixes the two errors: it overstates the ripple term
(0.8·L, max DCR) but uses cold DCR for the DC term.

Fix: reuse the probe phasors. Compute `v_c = DCR_hot·I_dc + wave((s·L_act + rd)·i_L/(1 + s·R10·C15))` and
`margin_A = (V_SET_min − max v_c)/DCR_hot`. In `problem14.py`, use hot max DCR for the DC term, and nominal-L
ripple × DCR_typ for the AC term.

### D2. SW-node board capacitance loss is counted twice [low]

Where: `buck/coupled11.py:143`, `w['overlap'] = switch_F*vin**2*fs`; stated the same way in buck-engine.md:1919.

In hard-switched CCM, high-side turn-on dissipates ½·C·V² per cycle (the supply delivers C·V², the capacitor
stores ½·C·V²). Turn-off is lossless because the inductor current takes the stored energy back. So the loss is
`½·C·V²·f`, which agrees with the repo's own docs/research/physics/domain-models.md:12 (`b = ½V²f`). It is also
the derivation behind real8c's correct `Vin·Qoss` commutation term. With a few pF this is about 0.2-3 mW.

Fix: multiply by 0.5 and correct buck-engine.md:1919.

### D3. R6 bias-filter loss is counted twice [low]

Where: `buck/coupled11.py:146` and `buck/search9b.py:77`, `(iq + 2·qg·fs)²·R6`.

`gate = Vin·2·Qg·fs` and `bias = Vin·Iq` already count all input power drawn through R6, so the I²·R6 drop
inside that path is counted again. About 0.3 mW.

Fix: drop the term from `loss_W`, or subtract it from `gate` and `bias` if it is needed only for thermal
placement.

### D4. Recovery charge of the HIGH and sampled cards is scaled past the datasheet test value [low]

Where: `buck/coupled11.py:102`, `qrr = c.qrr*current/IO`.

This is right for the nominal Corner (8.2 nC × I/16 A). But HIGH (verify8c) and Draws up to 8.2 nC already carry
the full 16 A test value at 1.506 A. Scaling them again by `I/1.506` gives 10.9 nC at 2 A, more than the 16 A
test charge. That adds roughly 15-20 mW (`Vin·ΔQ·f`) at 15 V and 500 kHz.

Fix: scale only the nominal Corner, or clamp the result to the test charge.

### D5. Ripple used for feed and transition loss differs from the solved inductor ripple [low]

Where: `buck/real8c.py:235`, `pp = vo*(1-duty)/L/fs`.

The harmonic drive is an ideal Vin square wave at the loss-raised duty, so the solved ripple is
`Vin·D·(1−D)/(L·fs)`. Measured: discrete 11 V, solved 1.0746 A against `pp` 1.0514 A (+2.2 %); integrated 13 V,
0.9745 A against 0.941 A (+3.6 %). The prescribed high-side current, input-cap RMS and transition loss use `pp`,
while `peak_A`, core loss and `ripple_V` use the solved value.

Fix: derive `pp` from the same SW-node levels as the drive, or put the on/off drops into the drive amplitude.

### D6. Duty input drop charges the full load current to the source resistance [nit]

Where: `buck/real8c.py:223` and `:233`, denominator `vin − io·(R[0,0] + source_R)`.

The input capacitors supply the AC current, so the source resistance carries only the DC `io·D`. With 45 mΩ at
11 V this overstates the drop by 47 mV (D 0.3090 → 0.3077 corrected). It matters only for a large user
`source_ohm`.

Fix: `io·R[0,0] + io·D·source_R`, solved by fixed point or in closed form.

## Checked and found consistent

- `switch15.operating`: state equations, periodic closure, Gauss-Legendre RMS matrix, extremum search, energy balance and switching-loss bookkeeping. With small parasitics it matches the analytic boost (`ΔI = Vin·D/(L·fs)`, `ΔV = Io·D/(fs·C)`) and buck (`ΔV = ΔI/(8·fs·C)`) results to within the effect of the 20 mΩ source.
- Crossing sequence `(.15+q, .70, .15−q)`: volt-second balance gives `q = 0.85·(vo − vin)/(vo + vin)`. Its ripple is at most `0.21·max(vin, vo)/(L·fs)`, so the `.18` ripple floor in `stage15` is conservative where crossing is actually chosen (near unity, ≤ 0.155).
- `spice15.deck` reproduces `switch15`'s switch states, port network, ESR, derating and initial conditions; `spice14.stage` duty is correct volt-second balance with separate on-resistances.
- `package15b.network`: boost current-mode crossover, RHP zero `R·D'²/(2πL)`, Type II `Rc`, `Cc = R·C/(2·Rc)`, `Cp = 1/(π·fs·Rc)`; TPS55340 `RFREQ = 57500·f^−1.03`, 360 µS, 15 mΩ sense, 6 µA to 1.8 V soft start and 5.25 A peak limit match SLVSBD4E. `control15b` loop and startup models match their `check15b` ngspice twins term by term.
- `broad15b.spectrum`/`joule`: affine-interval Fourier integral, √2 RMS factor, sinc edge factor, slab `x·coth x` skin factor and the DC-correction bookkeeping.
- Field kernels: `integrals`, `magnetic` (against Hoer-Love and Ruehli), `electric` (layered images), `field2`, `kernel12d`, `fast4`, `diffusion`, `prism`, `energy15f`, `loss8`; `thermal86` stiffness, convection on both faces, core link and source conservation; `fab11` unit conversions; mesh refinement area audits.
- Buck circuits: `reference`, `buck3`, `cycle45` (agree to 1e-6 in duty and loss), `banks5`, `joint_cycle5`, `network46`, `real8c` (Fourier ramp, Qoss, gate loss, Steinmetz, DC-bias interpolation, Type III loop), `coupled11` hot-resistivity scaling and corner directions. `problem14`: E96 divider, EN divider with pull-up current, worst-case L/f choices, CCM and pulse-width units. TPS62933 and LM27402 card values were checked against SLUSEA4D and SNVS615K.
- Search: objective directions everywhere, M14b witness rules with GUARD and strict efficiency, `pareto10.prune` weak dominance and tie retention, `search15`/`pipeline15b`/`joint16` fronts (0 mismatches in 400 randomised brute-force trials each), budget and generation loops, `route15c.path_mohm` duty weights.

## Not verified

- TPS61088 `R_FREQ = 4·(1/fs − 89 ns·Vout/Vin)/23 pF` (`package15b.py:83`), its FSW-to-SW connection, and whether its 9 A limit is a peak or valley limit; LTC3119 `RT = (1e8/fs − 8)·1e3/1.2` (`package15b.py:82`), switch resistances (4 × 30 mΩ), 7 A limit and 0.795 V reference. The datasheets could not be fetched in this session (TI 404, ADI 503). A wrong RT formula would make a built board run at a different clock from the one modelled; please confirm against the primary sources.
- High-side gate drive in `real8c.py:238` assumes 4.5 V. The bootstrap supply is VDD minus the D1 Schottky drop (about 4.1-4.2 V), which would lengthen `tr` by about 20 % and add a few mW. This is an assumption choice, not a confirmed error.
- Discrete trip (D1): a real comparator blanking time or the CSBY filter would only add headroom; not modelled either way.

## Reproduction

Run from `tools/research/converter` with numpy, scipy, numba and shapely (and `haslam/src` on `sys.path` for B1).

A1, crossing-mode screen against the solver:

```python
import sys, numpy as np
sys.path[:0] = ['.', '../buck']
from stage15 import synthesize, SPECS
from switch15 import operating
m = synthesize(SPECS['crossing'])[0]          # four, 10 uH, 400 kHz, 22 uF
field = dict(R=np.zeros((5,5)), L=np.zeros((5,5)), heat=np.zeros((1,5,5)),
             contacts=['U1','L1','C1','C6'])
for vin in m['lines']:
    r = operating(m, field, vin, 1.0, circuit_only=True)
    rr = min(vin, m['vo'])/max(vin, m['vo'])
    half = max(vin, m['vo'])*max(rr*(1-rr), .18)/(2*m['L']*m['fs'])
    print(vin, r['mode'], r['peak_A'], max(1, m['vo']/vin)*m['io'] + half)
```

C1, nominal headroom below stressed headroom in buck mode: the same `m`, with
`R = heat[0] = diag(.01, .01, .005, .005, .01)`, at `vin = 16`: `peak_A` is 2.35477 A at stress 1.0 and 2.35024 A
at stress 1.25.

B1, via plating units, from `tools/research/buck` with `haslam/src`, `tools/research/buck` and
`tools/research/converter` on `sys.path`:

```python
import numpy as np, shapely as sh
from shapely.geometry import box, Point
from thermal86 import Domain, Native, triangulate
from heat12d import presplit
class D(Domain):
    def __init__(self, plating):
        self.outline = box(0, 0, 20, 20)
        gap = 1.5; foil = np.array([.035, .035])
        self.gap_m = gap*1e-3; self.conductivity = 1.
        self.top = self.spacing_mm = gap + foil.sum()/2
        self.thickness = foil*1e-3
        disks = [Point(x, 10).buffer(.16, quad_segs=2) for x in (8, 9, 10, 11)]
        self.holes = sh.union_all(disks)
        self.rim = np.array([[a, b] for g in disks for a, b in
                             zip(g.exterior.coords, list(g.exterior.coords)[1:])]).reshape(-1, 2, 2)
        self.plating = np.full(len(self.rim), plating)
        self.foils = [box(4, 8, 12, 12).difference(self.holes), box(1, 1, 19, 19).difference(self.holes)]
        self.patches = [1, 1]
        self.contacts = {'U1': 18.}
        self.pads = [box(4.5, 9, 6.5, 11)]
        snap = lambda g: sh.set_precision(sh.set_precision(g, 1e-6), 0.)
        self.foils = list(map(snap, self.foils)); self.pads = list(map(snap, self.pads))
        self.holes = snap(self.holes)
        self.lines = [g.boundary for g in [self.outline, *self.foils, *self.pads, self.holes]]
    def transfer(self, tri):
        return None
for p in (.020, 20e-6):                        # board15 value, then metres
    d = D(p)
    tri = triangulate(d.lines, d.outline, .6, holes=d.holes, presplit=presplit)
    grid, parts = Native(d, tri, True).solve_j(np.zeros((2, len(tri.points))), np.array([1.]))
    print(p, grid[0].max(), grid[1].max(), parts[0])   # 1 W through 18 K/W, h = 40 W/m2K
```

C2 and C3 were shown with monkeypatched runs: C2 makes the raw witness fail `diagnostics` and the pruned board's
nominal `simulate` raise `ValueError('current limit')`, and `publish` aborts. C3 makes a full joint16 evaluation
come out better than its stressed bound; the record is saved as `{'status': 'unresolved', 'reason': 'broken bound'}`.
