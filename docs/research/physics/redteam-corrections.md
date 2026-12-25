# Red team: verdicts, 76 corrections and independent re-derivations

**Status:** worked (as a verification pass; it found and fixed errors). Everything checked is still model vs model (2026-12-25: none of the open points under [Verdict](#verdict) has been done).
**First published:** 2026-10-22, commit [91f22fa](https://github.com/magnetic-trowel/HaslamPCB/commit/91f22faad5ebda7c28519a13ba33511a2c67cad9) on branch `claude/vigilant-mayer-i91rrr`; corrections applied in [7fd127b](https://github.com/magnetic-trowel/HaslamPCB/commit/7fd127b819838f14a0be1e22327c6367a8ce68f9) and [287e1f2](https://github.com/magnetic-trowel/HaslamPCB/commit/287e1f23aa2ccc12b4e407db2990758395ff16cd); folded into [verification-and-limits](../../topics/physics/verification-and-limits.md) at [91671c8](https://github.com/magnetic-trowel/HaslamPCB/commit/91671c8dd253b6b08c5a5df98bd8f9acce5057c7).

Scope: third round that re-implemented each load-bearing physics claim by a method its author did not use: 15 claim verdicts, 76 verbatim text corrections, where rule-following beats physics-first. Canonical home for corrections; other pages in this area cite rows here. Not here: full write-up -> [verification-and-limits](../../topics/physics/verification-and-limits.md).
Keys: red team, re-derivation, corrections, `rt_*.py`, slit law, ℓ50, copper damping, tuned snubber, Z0 matching, world common mode, MS2, PEECN, VOI share, joint P&R, fill-gap Z0, steelman, falsification tests

**Checks are independent re-derivations, not measurements: "no [C] number here has met a measurement".**

## Idea and how it works

- Every number the architecture relies on must pass: (1) an independent method, (2) a refinement (convergence) study, (3) a reference validated where the optimizer actually selects (optimizers drift to the edges of validated domains).
- Per claim: a script `rt_*.py`; corrections as records {file, verbatim current text, problem, replacement}, applied to the owning docs.
- Outputs beyond the verdicts: a steelman for rules (at fixed stackup "minimise length × h/w" picks the best hot loop 82–99% vs 97–100% for MS2; [§3](../../topics/physics/verification-and-limits.md#3-where-competent-rule-following-beats-physics-first)), pre-registered falsification tests ([§4](../../topics/physics/verification-and-limits.md#4-falsification-tests)) and an independence audit: one idea under several ids, lens agreement = "four routes to textbook results" ([§5](../../topics/physics/verification-and-limits.md#5-independence-of-the-evidence)).

## Results

The nine re-derivations (scripts in `tools/research/physics/`):

| Script | Claim checked | Independent method | Verdict |
|---|---|---|---|
| `rt_cut_law.py` | slit law ΔR = (2/π)R_s·ln sec(πx/2), notch = exactly 2× | Galerkin crack-row, Chebyshev-U basis; exact rank-1 removal on lattices | holds to 6 digits (x = 0.02–0.9); the ×2 is grid-dependent (square 2, triangular 1.5, honeycomb 3), so the mesh-free statement is the polarization tensor |
| `rt_sheet_return.py` | ℓ50 = ℓ_m/2; "1 oz mirrors a 5 mm loop above 12 kHz"; "copper never damps" | spectral integrals + own 2-D PEEC | ℓ50/ℓ_m 0.42–0.53 holds for ℓ ≥ 6h; 12 kHz **wrong** (half-mirroring needs ~93 kHz); "never damps" **wrong** for plane pairs below ~30 MHz (Q 1.0/2.8/6.2/9.3 at 1/3/10/30 MHz, 0.1 mm, 1 oz); "1.3% outside" should be 18–27% |
| `rt_damping.py` | tuned snubber L_s·C_s ≈ L·C_oss; "damping is a 20–27 dB lever" | state-space eigenvalues + edge-plus-ring spectrum | Q values reproduce; lever **overstated 6–8 dB** (Q 10→1 buys 12.5–15 dB, 20→1 buys 18–21 dB) |
| `rt_impedance_match.py` | "invisible when Z0 = circuit impedance" | exact terminated line H/H0 = 1/(cos θ + jκ sin θ) | **wrong as stated**: first order is a pure delay for any Z0; only ~1–170 Ω nets can be matched; I²R moves the optimum width 2.3×. Foundations T1 restated |
| `rt_world_cm.py` | I_CM = −jωΣC_ext·V; "cables on one edge buy ~40 dB" | lumped charge-conservation circuit with Z_A | identity holds only with world-referenced V (circuit V over-predicts by the factor abs(1 + jωC_tot·Z_A), up to 10–29 dB); the 40 dB was a **script input**; real benefit 6–30 dB (24–48 dB parallel) |
| `rt_loop_proxy.py` | MS2 picks the PEEC-best loop 96–98%; "+64% winner error" | 2-D graded-filament and 61-filament cosine-graded 3-D reference | 7-equal-filament PEECN reads 11–21% low at w/h 10–60 (to 65% at ≥ 30); +64% was a reference artefact (+2.9 → +6.5%); MS2 96.8% on mixed stackups vs area 17.3%. **Partly holds** |
| `rt_voi_sensitivity.py` | off-board unknowns carry 33–84% of VOI | re-run with alternative priors | 84% under its own prior, **10–49%** under others; post-build pre-scan EVSI ≈ 0 for its own board |
| `rt_jpr_stats.py` | joint place-and-route beats sequential | sign tests + bootstrap on the published table | 10/10 vs its own start (p = 0.002, −18%) but **5/10 vs equal-CPU portfolio** (p = 1.0, ratio 0.96, CI 0.83–1.24); physics-term effect 0.99. Downgraded to "a refiner" |
| `rt_fill_z0.py` | fill-gap Z0 shift (−3.7% vs −6.5% conflict) | 20 cells per h FD over three copper thicknesses | −5.0% at g = h (thin) to −8.4% (t = 0.35h); ≤ 2.2% at g ≥ 2h; both earlier scripts under-resolved; "harmless at ≥ 2h" holds |

Checks without a new script (PEECN vs FastHenry, grid-dependent floors, wire-medium identity, thermal λ, rank-1 passports, under-resolved scripts): rows and scopes in [verification-and-limits](../../topics/physics/verification-and-limits.md#1-claims-verified-by-an-independent-method) and [§2](../../topics/physics/verification-and-limits.md#2-script-and-quantity-scopes); `pw_cells ring`'s Q values (31–173) belong to no single geometry.

**The 76 corrections**, text replacements in lens, foundations, solver and field docs, of four kinds:

| Kind | Examples |
|---|---|
| scope added to a claim that held | ℓ50 valid for ℓ ≥ 6h; band numbers only for a 50 mm plane; image results assume a perfect infinite plane; "transitions" move up to 10× with the observable |
| numbers replaced by converged ones | fill-gap Z0, damping dB, loop-proxy drift, VOI share |
| claims withdrawn as wrong | 12 kHz mirroring, copper never damps, Z0-matching invisibility, 40 dB cable benefit |
| results re-labelled as inputs | `same_edge_db` |

Re-run 2026-12-25: `rt_cut_law`, `rt_sheet_return`, `rt_damping`, `rt_impedance_match`, `rt_world_cm`, `rt_loop_proxy`, `rt_voi_sensitivity`, `rt_jpr_stats` and `rt_fill_z0` give the numbers of the table above.

What the corrections asked of haslam, state at `ff8ae7808`:

| Deduction | State |
|---|---|
| Reference with ≥ 31 graded filaments for wide strips | met: the package's PEEC splits a strip into filaments narrower than h/3, up to 60 (`haslam/src/haslam/physics/exact.py`) |
| Plain length × h/w is nearly as good as MS2 at a fixed stackup | not acted on: the placer keeps the MS2 family (`haslam/src/haslam/physics/kernels.py`) |
| Joint placement and routing is a refiner, not better than an equal-CPU portfolio | consistent with later runs on real boards, where a second independent start buys more than a finishing step for the same CPU ([physics-coverage](../physics-coverage-2612.md#changed-since-to-ff8ae7808)); state of the joint loop: [joint](../joint/README.md) |
| Off-board unknowns carry only part of the emission risk; absolute levels need a pre-scan | open: the evaluator reports `cable_cm.v`, nothing measured |
| Cables on one edge help by 6–30 dB, not 40 | not acted on: the placer does not group cabled connectors ([physics-coverage](../physics-coverage-2612.md)) |
| Damping by tuned snubbers | not built |

## Verdict

Did its job: ~1/4 of the load-bearing claims were wrong, overstated or circular; corrections are in the docs. Cannot say whether any of it is true of a real board. Left: measured boards (none exist); full-wave board-plus-cable run for the common-mode estimate; converged reference at w/h ≥ 30 (+4–7% from 31 to 61 filaments); the pre-registered ≥ 20-board joint P&R experiment; a regression suite that recomputes every [C] number.

## Code

`tools/research/physics/rt_*.py`, print-only: `OMP_NUM_THREADS=1 python tools/research/physics/rt_X.py [section]` (instant to ~4 min; `rt_fill_z0` slowest). `rt_loop_proxy`, `rt_voi_sensitivity`, `rt_jpr_stats` import `sl_loop_peec`, `in_decision_quality`, `in_emi_voi` and a table hard-coded from [joint-place-route-experiment](../../topics/physics/joint-place-route-experiment.md).

Related: [rule-genealogy](rule-genealogy.md), [first-principles-lenses](first-principles-lenses.md), [domain-models](domain-models.md), [physics-ir-and-core](physics-ir-and-core.md), [validation-program](validation-program.md).
