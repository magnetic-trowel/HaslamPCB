# Exact physics in haslam: `--physics-fidelity fast|exact|multi`

Scope: the shipped `haslam.physics.exact` module (PEEC for routed loops, FV thermal), its validation, CLI/hooks, and measured cost and decision changes on 5 boards. Not here: the design study that chose this -> [exact-physics-options](exact-physics-options.md); closed forms -> [place-terms](place-terms.md); rungs -> [solver-ladder](solver-ladder.md).
Keys: haslam.physics.exact, --physics-fidelity, fast, exact, multi, --physics-k, PEEC, multi-filament, image plane, Grover, Neumann integral, loop_hook, exact.pick, final_fidelity, exact.configure, ThermalFV, ex_fidelity.py, block cache

Tags: [C] one core of the shared 4-core VM; KiCad 10.0.7 route tasks of `haslam-work-v3`.

**Verdict** [C]: as [exact-physics-options](exact-physics-options.md) predicted, exact copper physics changes few decisions (§4); its value is the reported number, since the closed forms read high. Default is `fast`; `multi` against `fast` with the critical router on splits A+B (33 boards, k = 2) changed none of 50 decisions, cp1 0.667 both ([run](../../../bench/results/2026-10-24-physics-fidelity-92afed4.md)); `exact` has no suite run (§5). `multi` costs no more than the ±12% run-to-run noise of the module stage; `exact` adds 10–40%. Study context and A/B: [haslam-exact-physics-before-routing](../../research/placement/haslam-exact-physics-before-routing.md).

## 1. What is exact here

| Structure | Fast (closed form) | Exact (`haslam.physics.exact`) |
|---|---|---|
| Hot loop, power path, decap loop | `critical_physics.Loop.value`: fastloop partial inductances with images, Hammerstad–Jensen strip self terms, projected oblique pairs | `loop_value(lp)`: PEEC on the same pieces, KCL rows and active set |
| Surge path (chain) | L′(w, h)·length + via | `surge_path(pts, w, h)`, `chain_module_exact(ctx, m)` |
| Thermal (placement) | fin kernel with edge images | none: `ThermalFV` (2.5-D finite volume) was never wired into the placer and was removed 2026-11 ([last version](https://github.com/magnetic-trowel/HaslamPCB/blob/ca98570e/haslam/src/haslam/physics/exact.py)); the research reference is `tools/research/physics/ex_exact.FVThermal` |

**PEEC model** (filaments, Neumann partials, images, minimum-energy loop L, per-pair block cache): [haslam-exact-physics-before-routing](../../research/placement/haslam-exact-physics-before-routing.md#idea-and-how-it-works), fidelity switch.

Not removed: the plane is still ideal and per strip, so cut planes, far-side decaps and real stack effects stay as Loop models them; the next rung is the real-copper stack model of [suite-physics-results](suite-physics-results.md) ([solver-ladder](solver-ladder.md)). PEEC is a better model, not a measurement ([validation-program](validation-program.md)).

## 2. Validation [C]

`haslam/tests/test_physics_exact.py` (16 tests when measured, 25 collected at 2026-12-25; the two FV rows below were tested before `ThermalFV` was removed):

| Check | Reference | Result |
|---|---|---|
| Hot-loop validation geometry (pt_validate_kernels.cell_segments, A*-routed, 24 loops) | pw_peec | ≤ 10⁻⁹ (max seen 5·10⁻¹³) |
| Parallel ground return (surface track ∥ vias through the plane) | ex_exact.peec_L nodal solve | ≤ 10⁻⁹; shares sum to 1 |
| pw_peec.exp_validate: square wire over a plane, h 1 / 5 mm | 81.16 / 150.63 nH | to 0.006 nH |
| same: 10 mm strip, h 0.1 / 0.2 / 0.5 mm | 130.5 / 242.7 / 549.4 pH | to 0.06 pH |
| Filaments meeting at 30–135° | Grover's corner formula | ≤ 2·10⁻⁶ |
| Separated and crossing oblique filaments | adaptive quadrature | ≤ 2·10⁻⁶ |
| Loop with 45° hops turned by 45° and 0.3 rad | itself | ≤ 2·10⁻⁵ |
| Closed forms on the 24 routed loops ([place-terms §2](place-terms.md#2-loop-inductance-a-b): 5.0% median, 9.4% max on 324) | PEEC | kernels.loop_L 3.9% median (8.2% max); Loop.value 3.3% (7.8%) |
| FV operator, tm_board_thermal_fv E0 (uniform 2-layer board) | 11.59, 8.14, 4.87, 2.21 K at r = 5–40 mm | to 0.006 K |
| ThermalFV on the buck test board | ex_exact.FVThermal | rises to 10⁻⁹; a second evaluation solves nothing |
| Module stage, synthetic board, all three fidelities | — | same statuses; multi makes decisions; multi's exact L ≤ 1.02 × fast's |

`haslam/tests/test_route_critical.py` passed unchanged in fast mode when this was measured.

## 3. Using it

| Mode | Behaviour |
|---|---|
| `fast` (default) | unchanged closed forms |
| `exact` | PEEC for every routed-loop quote of the module stage and recheck |
| `multi` | search by closed forms; re-score decision's fast top K (default 4) by PEEC; finished boards evaluated by PEEC |

```bash
# critical router (module stage, bridge, recheck rounds)
haslam/.venv/bin/python -m haslam.route.critical_cli route IN.kicad_pcb OUT.kicad_pcb --rounds 2 \
    --physics-fidelity multi --physics-k 4
# routed physics of a finished board, by PEEC
haslam/.venv/bin/python -m haslam.route.critical_cli physics BOARD.kicad_pcb --physics-fidelity exact
# as a haslambench method
haslambench run --adapter haslam-crit --kinds route --command \
  "<venv>/bin/python -m haslam.route.critical_cli route {input} {output} --seed {attempt} --time {timeout} --physics-fidelity multi"
```

Route report field `physics_fidelity`: mode, k, decisions, changed, PEEC calls and seconds, failures (PEEC fell back to closed form), per decision kind.

**Hooks** (no-ops in fast mode):
- `critical_physics.Loop.value` calls `exact.loop_hook` first: PEEC when mode is exact or inside `exact_now()`.
- `critical_modules`: cell return-via pair, cell extra vias, decap cap/IC ground vias choose via `exact.pick(cands, rescore)`: first lowest value, or in multi the fast top K re-scored by PEEC.
- `critical_recheck.board_physics` carries `@exact.final_fidelity`: in exact and multi, stage values, recheck and retweak badness are PEEC.
- In-process: `exact.configure(mode, k)` once (or `with exact.scope(mode, k):`); `exact.add_cli_args(parser)` adds both flags.

**Joint loop.** `JointStages.evaluate` takes `Scorecard.modules` from `recheck`/`board_physics`, so `accept` compares exact routed physics once the process runs `exact.configure("exact")` (module stage then also quotes by PEEC); `scorecard.py` unchanged. `haslam.joint.cli` takes the same two flags.

**Thermal.** `ThermalFV(terms).cost()` priced the placer's thermal term by FV rises; source move = one solve (cached by pose), victim move = none. It was meant for multi-fidelity arbitration of placements (designs (b)+(h) in [exact-physics-options](exact-physics-options.md#4-designs)), was never wired into the placer, and was removed from haslam in 2026-11 ([last version](https://github.com/magnetic-trowel/HaslamPCB/blob/ca98570e/haslam/src/haslam/physics/exact.py)).

## 4. Measurements [C]

Measured before two later changes: the GMD floor of the closed forms and `multi` accepting a PEEC choice by its PEEC value rather than its closed-form one (`exact.decision_value`, commit `e01dcaf52`, 2026-12-18; synthetic buck 4.43 → 3.88 nH, equal to `exact`). So the `multi` columns are a lower bound on what it changes now; not re-measured.

`tools/research/physics/ex_fidelity.py` routes every loop module (cells, power paths, decaps, chains; no rails, no bridge) once per fidelity from one shared setup, K = 4; `ex_fidelity_report.py` makes the tables. Outputs: `haslam-work-v3/physics/exact-fidelity/` (not committed).

| Board | Loop modules | Closed form ms/quote | PEEC ms cold / warm | Module stage s: fast / multi / exact | PEEC calls multi / exact |
|---|---|---|---|---|---|
| libresolar bms-c1 | 15 | 0.41 | 21.9 / 0.9 | 3.9 / 4.1 / 4.3 | 24 / 193 |
| brenocq bldcm-power | 16 | 0.42 | 9.0 / 1.0 | 5.1 / 5.3 / 5.6 | 40 / 189 |
| justbuchanan oasis-pcb | 4 | 1.06 | 15.3 / 1.2 | 0.8 / 0.7 / 1.1 | 24 / 147 |
| tcsullivan noisecard | 4 | 1.26 | 10.5 / 1.8 | 0.5 / 0.5 / 0.6 | 34 / 172 |
| waterloo canhw-processor | 8 | 0.58 | 8.4 / 1.1 | 1.6 / 1.4 / 1.8 | 61 / 139 |

Medians over modules; a cell quote is up to 5 loops (cell variants); stage seconds include A* routing, which dominates.

| Board | Multi decisions (changed) | Modules with other vias: multi / exact | Σ exact L, nH: fast / multi / exact | Closed form ÷ PEEC − 1 on fast copper: median (range) |
|---|---|---|---|---|
| bms-c1 | 4 (0) | 0 / 0 of 15 | 133.21 / 133.21 / 133.21 | +4.4% (−9.1…+14.9%) |
| bldcm-power | 10 (1) | 1 / 1 of 16 | 46.41 / 45.50 / 45.44 | +6.4% (−20.6…+35.8%) |
| oasis-pcb | 5 (1) | 1 / 1 of 4 | 36.21 / 36.19 / 36.90 | +1.8% (+0.5…+3.1%) |
| noisecard | 6 (0) | 0 / 0 of 4 | 15.77 / 15.77 / 15.77 | +3.8% (+1.6…+10.0%) |
| canhw-processor | 16 (2) | 2 / 2 of 8 | 35.02 / 35.00 / 35.10 | +4.1% (+2.5…+15.0%) |

- **Direct effect:** the 4 changed decisions (decap cap or IC ground via sites) lower that module's exact L 0.2–1.0% (oasis L3 2.437 → 2.420 nH, bldcm U2 3.926 → 3.885, canhw U5 7.551 → 7.530, U4 2.184 → 2.179). Exact made the same choices as multi on every module whose own decision changed: K = 4 recalls the exact optimum.
- **Knock-on effect:** a different via changes copper later modules route around (Σ exact L −2.1% to +1.9% per board): bldcm U2 5 V decap −34 to −38% (2.61 → 1.73 / 1.62 nH), its U9 path and decap −1% to +4%; oasis Q1 power path +3.3% in exact; canhw U2 decap +2.4%. Route-floor effects of module order, not physics, of both signs.
- **Few decisions:** most modules make no via decision (pads already reach the plane, THT parts, single-site chains): 41 decisions over 47 modules, 10% changed, above the 0.3–3.3% of [exact-physics-options §4(e)](exact-physics-options.md#4-designs) on a small sample.

## 5. Open questions

- Full suite run (all qualified boards, multi vs fast, same KiCad, manifest, suite; cp1, cpk, completion, per-type DRC) is the Stage 1 acceptance test of [exact-physics-options §5](exact-physics-options.md#5-recommendation). Run only on splits A+B, by the critical router, before `e01dcaf52` (2026-12-25). Split C, with larger cells, is where `multi` could still change a choice. The mode acts only in the critical module stage, which the benchmark's staged control turns off.
- Chains in the recheck and crystals keep closed forms (physics floor ESD 0.3%, crystal 0%: [exact-physics-options §3](exact-physics-options.md#3-decision-flips)).
- Trim-width checks and joint-optimizer module moves stay fast in multi (no candidate list); PEEC in exact.

## Sources

- Code: [haslam/src/haslam/physics/exact.py](../../../haslam/src/haslam/physics/exact.py), tests [haslam/tests/test_physics_exact.py](../../../haslam/tests/test_physics_exact.py); scripts [ex_fidelity.py](../../../tools/research/physics/ex_fidelity.py), [ex_fidelity_report.py](../../../tools/research/physics/ex_fidelity_report.py); references [pw_peec](../../../tools/research/physics/pw_peec.py), [ex_exact](../../../tools/research/physics/ex_exact.py), [pt_validate_kernels](../../../tools/research/physics/pt_validate_kernels.py), [tm_board_thermal_fv](../../../tools/research/physics/tm_board_thermal_fv.py).
- Related: [joint-place-route](joint-place-route.md).
