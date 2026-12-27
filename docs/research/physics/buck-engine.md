<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Buck converter inverse design engine

**M18i** [Incremental extraction and saturation](converter-m18i.md) tests bounded worker-local reuse across generations. Keep the M18h control available. Track end-to-end wall time separately from matched field calls and measure how much copper survives mutation before increasing cache sizes.

**M18h** [Accelerated field extraction](converter-m18h.md) streams the magnetic projection, indexes shared mesh edges and keeps the unloaded DC system sparse. Recheck the full objective set before changing the quadrature or the mesh. The battery search still needs measured component and hardware qualification.

**M18g** [Battery-aware preset buck comparison](converter-m18g.md) covers fine-pitch escape routing, catalog capacitors, charge integration, persistent KiCad screening and TI transient checks. Keep hardware qualification open. Next, resolve TPS62840 startup, validate the alternate silicon and winding models and include host copper area in the objectives.

Scope: build and qualify a geometry-native electrothermal optimizer for a synchronous buck, from an exact reference to measured board selection. Existing converter estimates live in [converter currents](../../topics/physics/converter-currents.md).
Keys: buck inverse design, buck reference orbit, physical ports, buck validation coupons, feasible frontier, geometry-native PEEC, buck engine milestones

2026-12-16 · `physics/buck-first-principles` from `main` a6d5d149 · **not finished**. M0–M4.6 have executable numerical checks. The [accelerated search](#m45-numerical-evidence) preserves the audited ten-layout front with [spatial heat recovery](#m46-numerical-evidence). [M5 thermal feedback](#m5-thermal-experiment) runs on an assumed board. Component calibration, full-wave RF and measured hardware accuracy remain open. [M6.5a](#m65a-numerical-evidence) supersedes the M6 empty-land model. [M6.5b](#m65b-numerical-evidence) qualifies adaptive ranking on the fixed coupon. [M7](#m7-numerical-evidence) tests 23 synthetic geometries with a nearby victim. [M7.5](#m75-numerical-evidence) tests joint routing and sizing across three host positions. [M8a](#m8a-passive-coupon-preparation) has a draft bench packet. [M8b](#m8b-independent-numerical-comparisons) checks electrostatics, broadband response [lossy laminate builds](#m8b-lossy-laminate-builds) and [routed loops](#m8b-routed-loop-controls). Physical measurements remain open.

**Current work.** [M16b](converter-synthesis.md#m16b-joint-buck-search) extends joint search to integrated and discrete bucks with Kelvin routing and multiple steady loads. [M16a](converter-synthesis.md#m16a-joint-package-search) couples circuit selection, terminal placement, routing and direct verification for packaged boost and buck-boost stages. [M15g](converter-synthesis.md#m15g-ac-driven-refinement) adds AC mesh refinement, caching and uncertainty-aware selection with direct rechecks. [M15f](converter-synthesis.md#m15f-magnetic-energy-and-failed-diffusion-modes) checks magnetic energy and corrects strong coplanar coupling. [M15e](converter-synthesis.md#m15e-routing-recovery-and-heat-spreading) adds routing recovery, heat spreading and a fixed-budget adaptive electrical mesh. [M15d](converter-synthesis.md#m15d-current-density-and-buck-boost-thermals) feeds solved current density into four-switch placement and return copper. [M15c](converter-synthesis.md#m15c-routing-yield-copper-and-local-edits) reuses legal trees and reinforces power paths. [M15b](converter-synthesis.md#m15b-controller-packages-and-electrothermal-feedback) adds controller lands, averaged startup, compensation and broadband heating to boost and four-switch synthesis. M14b connects the [evolutionary layout search](converter-synthesis.md#m14b-evolutionary-placement-and-routing) to generalized buck requests. M12e remains the fixed buck control. The [M13–M18 general converter roadmap](converter-synthesis.md) starts with a [complete upfront LLM research request](converter-research-request.md). Track outstanding qualification in the [TODO list](#todo-after-the-first-end-to-end-pipeline).

## First deliverable and boundaries

Given a fixed outline, stack, connectors, electrical requirements and approved parts, return a set of routed, refillable KiCad boards with BOMs, per-case evidence, constraint margins and a reproducible comparison to controls. The first optimization changes the input capacitor location and feed/return geometry. Freeze every other choice until the engine predicts the effect of this change.

| Input | Initial research fixture | Required before hardware ranking |
|---|---|---|
| Power train | Single nonisolated synchronous buck, one phase, fixed PWM, positive CCM | Named controller, MOSFETs or integrated stage, package ports, drive timing, control law and operating modes |
| Operating points | 9, 12, 16 V crossed with 1, 3 A at 5 V mean, 500 kHz | Application line, load, transient, ambient and tolerance envelope, absolute and derated ratings |
| Passives | Ideal 4.7 µH, 44 µF effective output C. Ideal input source | Input network, actual part numbers, measured or vendor models, mounting plane and bias |
| Geometry | Start with two parallel copper strips and a defined return. Then one fixed board with the same connectors and stack for every variant | Fabricator stack and rules, copper tolerances, source and load fixture, thermal contacts, airflow |
| Observers | VIN at device pins, SW to local return, VOUT at load, quiet differential victim, input current, junction and case temperatures | Pin pairs, probe locations, termination, bandwidth, permitted excursions and measurement uncertainty |

These are synthetic regression inputs. An absent requirement stays unknown. A generic part or assumed cooling boundary can support exploration only. Initially defer DCM, burst mode, multiphase control, magnetics design, arbitrary schematic synthesis and enclosure radiation. Flag any required scenario outside the implemented domain.

## Data contracts and ownership

### Initial LLM request

At study creation, ask the driving LLM to gather the characteristics needed by the physical models. Start with the human brief. Use existing records first. Ask the human only about missing intent, acceptance criteria and constraints. Direct component research to manufacturer data, stack and fabrication questions to the fabricator, and fixture questions to the integration owner. Never turn a supplier's typical value into a user requirement. New physical models should declare their input questions here and in the [request generator](../../../tools/research/buck/intake.py) alongside implementation.

From `tools/research/buck`, the offline interface is

```sh
python -B study.py --intake > request.json
python -B study.py --intake --answers reply.json > remaining.json
```

Use `--study path.json` for another study. Before a schematic exists, a minimal input is `{"schema":"haslam.buck-study/1","brief":"Single synchronous buck from 11–15 V to 3.32 V at 5 W"}`. The LLM extracts known requirements and proposes the circuit. Record the selected references, part numbers and requirements in the study, then regenerate requests. The bundled [initial definition](../../../tools/research/buck/buck-332.json) already supplies these operating points, a candidate circuit and partial model evidence. Each request identifies its owner, affected prediction, references and exact response columns. Duplicate parts can share curves while contact and rating tables preserve individual references.

Return the supplied `reply_template` with a cumulative `answers` object. For example, an entry for `environment` could be

```json
{
  "kind": "assumed",
  "source": "M5 thermal experiment",
  "revision": "1",
  "conditions": "Open coupon",
  "uncertainty": "Unknown until installation is specified",
  "rows": [{"min_C": 25, "max_C": 25, "cooling_text": "10 W/(m² K) per face"}]
}
```

Missing, assumed and explicitly unknown inputs remain open. Return a reason for unavailable data. The study digest prevents applying stale replies after a BOM or brief change. Structurally valid evidence moves to review. Review the source, units, domains and completeness before importing into a solver. Intake alone never overrides a physical parameter, proves coverage or certifies a design. The regular M0 report includes the request alongside the ideal reference result. No model API or network access is required.

Keep experiments in `tools/research/buck/` until independently tested. Promote stable interfaces to a separate opt-in package under `haslam/src/haslam/`. Production placement, evaluator scoring and KiCad writers stay unchanged through M8. Use existing board readers, material constants, DRC, experiment storage and job budgets at the boundaries.

| Artifact | Mandatory contents and invariants |
|---|---|
| Study | Versioned requirements, units, source evidence, objective direction, hard/soft classification, cases, allowed variables and model validity. Reject missing references, duplicate IDs and nonfinite values |
| Geometry | Ordered physical layers, polygons with holes, arcs, widths, thickness, material IDs, plated barrels, pads and contacts. Preserve source feature IDs and exact manufacturing coordinates. Derive SI geometry once |
| Ports | Positive and negative contact sets, polarity, reference plane, load/source termination and orientation. Preserve separate return pins until tied by physical conductors or a documented package model |
| Operator | Geometry and stack hashes, basis and orientation, incidence, frequency and temperature domain, matrix application and transpose, residual estimator, field and loss recovery |
| Reduced model | Port order, passive realization, valid band, trained and withheld samples, signed transfer errors, loss recovery maps, neglected modes and boundary conditions |
| Evaluation | Board/refill hash, BOM/model hashes, case, solver version, mesh, residuals, convergence state, power ledger, objectives, uncertainty, missing evidence, CPU time and peak memory |
| Archive | Candidate ancestry, seed, controls, rejected designs and reasons, all case records, frontier membership, dominance witnesses, export hashes and verification scope |

Store raw case records before aggregation. Key caches by every input that changes the operator. A changed capacitor value can reuse fixed copper if footprints, terminal sets and boundary conditions match. Moving a pad invalidates its geometry and dependent reductions. Verify incremental reuse against fresh assembly on randomized edits.

## M0. Buck reference orbit

Run from the repository root with Python 3.11+. The M0 scripts use the standard library. M1 tests also require NumPy. Full test discovery includes M2 and needs SciPy and Shapely 2.1+.

```sh
python tools/research/buck/reference.py
python tools/research/buck/study.py
python -m unittest discover -s tools/research/buck -v
```

[Reference](../../../tools/research/buck/reference.py) and [tests](../../../tools/research/buck/test_reference.py) define a lossless switched LC with constant current sink. For switch potential u equal to Vin or zero, L di/dt = u − v and C dv/dt = i − Iload. Over one period, inductor voltage balance fixes duty D = Vmean/Vin.

With Z = √(L/C), the pair (Z(i−Iload), v−u) rotates by angle Δt/√(LC). Let h = 1/(2f√(LC)), a = Dh, b = (1−D)h. Matching the two arcs at the switching instants gives high and low radii Vin sin(b)/sin(h) and Vin sin(a)/sin(h). Restrict h < π/2 and reject nonpositive valley current or minimum output voltage.

At 12 V and 3 A the valley and peak are 2.379189386 and 3.620810614 A. Vmin = 4.996276368 V and Vmax = 5.003331805 V. Tests check periodicity, both differential equations, a half-duty closed form, invalid inputs, zero net capacitor charge, inductor volt-seconds and power balance. This fixture has no parasitics, losses, input capacitor or controller.

### First product study

[buck-332.json](../../../tools/research/buck/buck-332.json) records the human brief, nominal circuit, unresolved requirements and allowed changes. [study.py](../../../tools/research/buck/study.py) evaluates the ideal orbit with a 5 W / 3.32 V = 1.506024 A constant current sink. The output voltage is the nominal mean. The study does not simulate a dynamic constant-power load or guarantee a tolerance.

The provisional [TI TPS62933DRLR](https://www.ti.com/lit/ds/symlink/tps62933.pdf) has integrated synchronous switches. RT and EN float for 500 kHz nominal and automatic enable. Use the 3.3 V row of Table 10-2 as a starting point for 3.32 V. The 31.5 kΩ upper leg (30.1 + 1.4 kΩ) with 10 kΩ lower sets 0.8(1 + 3.15) = 3.32 V. Independent ±0.1% resistors and the 0.784–0.816 V full-temperature FB limits alone give 3.2487–3.3915 V. This excludes FB leakage, trace drop, ripple, drift and load/line regulation.

| Input V | Duty | Valley A | Peak A | Ideal output mV pp |
|---:|---:|---:|---:|---:|
| 11 | 0.30182 | 1.013 | 1.999 | 6.168 |
| 13 | 0.25538 | 0.980 | 2.032 | 6.578 |
| 15 | 0.22133 | 0.956 | 2.056 | 6.879 |

The table uses 4.7 µH and assumed 40 µF effective. The 54 samples cross these three lines with 450/500/550 kHz, 80/100/120% L and 15/40 µF effective. The largest sampled peak and ripple are 2.271 A and 28.355 mV pp at 15 V, 450 kHz, 3.76 µH and 15 µF. The 44 µF nameplate bank still needs bias, temperature, ESR and loop stability checks. Select L1 against temperature, saturation, startup and fault current before hardware use. Only L and effective C enter the ideal plant. The other circuit branches are proposals for M3 and M5.

## M1. Geometry and dense electromagnetic reference

**Status.** The [M1 evidence](#m1-independent-evidence) covers the five gates below. The 0.10 mm strips are regression coupons only.

1. **First change after M0** — define immutable strip, terminal and stack records. Implement rigid transforms and winding reversal. Specify SI units at the API boundary. Create 10 mm × 0.10 mm × 35 µm strips at 0°, 15°, 30°, 45°, 75° and 90° with rigidly transformed returns. Include lateral and broadside pairs, reversed terminal order, two separate nets with a sub-grid gap, and a true short.
2. **DC and connectivity** — derive incidence from physical contacts. Check open, short and floating components before solving. Fix one potential gauge per connected system. Test R = ρℓ/(wt), series/parallel identities, KCL, Joule heat and invariance under translation, rotation and subdivision.
3. **Dense magnetic operator** — start with finite cross-section uniform bars, signed basis directions, analytic parallel-bar terms and converged quadrature for skew pairs. Treat self and singular near terms explicitly. Compare against an independent quadrature implementation and published limits. Check Lloop = L11 + L22 − 2M for opposing parallel currents, including end connections when comparing closed loops.
4. **Charge operator** — solve for surface charge on conductor panels with explicit dielectric boundaries and a defined reference. Recover the Maxwell matrix by independent terminal excitations. Test parallel plates with controlled fringing, reciprocity, reference choice and electric energy. Preserve negative off-diagonal Maxwell coefficients.
5. **Exit** — analytic DC relative error below 1e−6 on straight uniform bars. Rigid transforms change reference loop L and C by less than 0.1% on nondegenerate fixtures. Check normalized reciprocity and smallest energy eigenvalue against solver precision. Use absolute floors near zero. Refuse dense jobs before allocation if predicted workspace exceeds the grant.

### M1 numerical qualification

Use Python 3.11+ with NumPy. The first command exercises invariants and error paths. The second runs the independent comparisons and raises on a failed threshold. One BLAS thread suffices. The two programs use small synthetic coupons. No KiCad installation, raster, FFT or network access is required.

```sh
python -m unittest discover -s tools/research/buck -v
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python tools/research/buck/qualify.py
```

| Entry point in [tools/research/buck](../../../tools/research/buck/) | Scope and conventions |
|---|---|
| `strips.dc` | Rectangles in metres, end electrodes, SI resistivity, one connected two-terminal DC system. Each new solve grounds the negative electrode. Reject opens, foreign-net contact, floating conductors and incomplete joins. |
| `magnetic.partial` | Signed partial L in H in directed strip order. Use iᵀLi for twice the magnetic energy. Aligned equal-width bars integrate length analytically with cross-section quadrature. Offsets use inclusion-exclusion. Skew and unequal bars integrate a prism potential over the other volume in both orders. Increase quadrature order until the change and directional discrepancy meet tolerance. |
| `magnetic.rectangle` | Closed loop with four ordered centreline corners. Concentric rectangular filaments turn at mitered corners, with uniform radial and thickness density. The two opposing side pairs include both end connections. Perpendicular legs have zero mutual. A Duffy change of variables resolves coincident filaments. |
| `electric.solve` | SI Maxwell C and charge per panel per independent 1 V drive. Ground at infinity, all other nets held at zero. Same net name means an ideal electrical tie. For a floating pair use `floating_F(i,j)`, which enforces equal and opposite charge with other nets floating. |
| `electric.refine` | Cosine-spaced constant-charge panels, exact rectangular source integral, collocation at receiver centres. Require two successive changes below an absolute floor plus relative tolerance per entry. Check raw reciprocity before averaging and normalized energy after. `coupling.matrices` remains the original single-panel comparison only. |

The charge geometry uses zero-thickness sheets at the specified elevations. `Interface` models two half spaces by direct, image and transmitted fields. `Slab` places the electrodes on the faces of one dielectric slab in air, 1 ≤ εr ≤ 20. Repeated reflections have ratio (εr−1)/(εr+1) with omitted weight below 1e−11. Only the declared medium and coupon regime are qualified.

### M1 independent evidence

2026-12-15, branch `physics/buck-first-principles`, Python 3.12, NumPy 2.3.5. [qualify.py](../../../tools/research/buck/qualify.py) compares the solver with [oracles.py](../../../tools/research/buck/oracles.py), which imports no new field kernels. Errors below are relative fractions. Additional comparison gates are regression criteria for these samples, not error bounds on arbitrary geometries.

| Test | Independent control | Result | Limit |
|---|---|---:|---:|
| Straight DC R, 20 °C | 1.72e−8 Ω m × ℓ/(wt) | 3.34e−16 max | 1e−6 |
| Self and parallel mutual | [Hoer–Love](https://nvlpubs.nist.gov/nistpubs/jres/69c/jresv69cn2p127_a1b.pdf) 64-term formula in the pre-existing [kernel](../../../haslam/src/haslam/em/kernels.py), including 1 µm gap and 3 mm axial offset | 3.27e−7 self, 5.82e−9 max mutual | 1e−6 |
| Crossing at 0.65 rad, 800 and 40 µm copper gaps | Direct six-dimensional Neumann sum. Refine axial nodes and grade about the centreline crossing for the close pair | 3.82e−9 max | 1e−5 |
| Closed 10 × 5 mm loop, 100 × 35 µm conductor | Independent product integration over two families of complete filament loops, unequal orders to avoid coincident samples | 27.81441 vs 27.81219 nH, 7.98e−5 | 2e−4 |
| Isolated 10 mm square | C/(4πε₀ side) = 0.3667896, [Table 3, row 28](https://arxiv.org/pdf/0805.1462#page=22) | 0.3665692 at 40 × 40, 6.01e−4 | 1e−3 |
| Two 10 mm squares, 1 mm air | Uniform Galerkin double area integration, 64 × 64 per sheet, differential drive | 1.15144 vs 1.14918 pF, 1.96e−3 | 6e−3 |
| Same pair with εr = 4 slab | Odd-mode slab Green function with independent uniform Galerkin integration | 4.04640 vs 4.03830 pF, 2.01e−3 | 6e−3 |

The narrow skew case failed to converge with one longitudinal interval. Splitting the receiver at projected source edges resolved the discrepancy. The volume reference uses independent geometric spacing and no source-face primitive. The closed-loop control changes by 9.44e−5 between orders 32 and 48.

For the two squares the solver uses 12, 16 and 20 panels per axis. The controls change by up to 0.52% from 32 to 64 per axis. Linear extrapolation in cell size gives 1.15516 and 4.05900 pF, within 0.33% of the solver. Both raw and extrapolated comparisons must pass. The small-gap test checks approach to ε₀A/d from above with progressively less relative fringing.

Rigid transforms use six angles and a (+21, −13) mm displacement. At 30 × 10, 36 × 12 and 42 × 14 cells per strip both lateral and broadside C pass two successive 0.5% refinement checks with a 1e−18 F floor. The final worst relative changes under rigid motion were below 3e−15 for L and 4e−14 for C against the 0.1% invariance gate. Raw C reciprocity error was below 4e−16 and excitation residual below 4e−15 V. Minimum eigenvalue divided by Frobenius norm exceeded 0.10 for both matrices on these fixtures.

Grants cover predicted incremental workspace. Tests exercise refusal before assembly. At 1,176 charge unknowns the traced peak was about 14 MiB against 229 MiB reserved. The order-48 skew check traced about 8 MiB against 27 MiB reserved. These conservative estimates include headroom. Python allocation tracing excludes untraced native memory and does not measure process RSS. Qualification uses 256 MiB grants except for the 40 × 40 square (512 MiB).

**Verdict.** M1 passes for the listed reference problems. The independent methods share the same physical assumptions. Real copper current crowding, arbitrary junctions, multilayer board extraction, frequency response and measured accuracy remain outside this result. No converter layout or hardware performance claim follows from the coupon tests.

## M2. Adaptive field and circuit assembly

- Mesh pours with conforming triangles and current-continuous edge functions. Couple strips, pad faces and barrel shells conservatively. Verify split/merge invariance at T junctions. Resolve thickness or use validated frequency-dependent surface admittance where current crowds.
- Assemble a coupled current/charge system. Enforce branch voltage balance including R and magnetic flux, charge continuity, and potential from charge. In DC remove the displacement-current term explicitly. Avoid counting capacitance again as a lumped parallel path.
- Introduce a common operator interface for dense, hierarchical multipole and auxiliary-grid implementations. Use the dense backend first. An accelerator may change evaluation cost but cannot define the geometry or decide connectivity.
- Refine by contributions to load voltage, victim transfer and loss. Track discretization error separately from iterative residual and material uncertainty. Require two successive refinements with less than 1% change in significant outputs and bounded absolute change on weak transfers. A memory stop records unresolved evidence.
- Validate one via transition, plane slot, paired loops and a sensitive victim. Compare against a separate solver on fixed port planes. Check electrical size, propagation delay and resonance against the fastest modeled edges. Route out-of-band cases to distributed/full-wave verification or mark unsupported.

### M2 implementation and independent evidence

[mesh2.py](../../../tools/research/buck/mesh2.py) takes polygons in metres, layer centre heights, resistivity, thickness, line or ideal face contacts and optional plated barrels. Use `build(copper, contacts, barrels, span=...)` with [coupons2.py](../../../tools/research/buck/coupons2.py) as examples. Boolean operations preserve holes and separate islands. Matching labels alone cannot close a DC path. Polygonize curves upstream and check their geometric tolerance separately. The initial mesh uses boundary segments and optional interior seeds. Local triangle splits propagate to both sides of an edge including sheet-to-barrel seams.

[field2.py](../../../tools/research/buck/field2.py) uses signed integrated normal edge currents (RT0), constant charge per triangle and ideal shared pad potentials. Additional junction potentials conserve current at multiway seams. With node incidence D, port conductance Y and RMS phasors the equations are

```text
(R + jωL)i − Dᵀv = 0
Di + Yv + jωAᵀq = i_ext
Pq = Av
```

A maps node voltages to panels. P includes the homogeneous permittivity. Eliminate q once, with no parallel capacitor stamp. DC skips the field kernels and fixes one gauge per connected component. Only voltage differences within a DC component are meaningful. The separate static Maxwell experiment explicitly ties sheets of the same label. The dense backend exposes operator and transpose products and reuses its AC factorization for reciprocal drives. It supports current excitation and positive resistive terminations.

Magnetic coupling uses cell-mean currents with a local variance correction, finite-thickness self and nearby integrals and a far-field expansion. The resistive mass uses the real part of the symmetric slab impedance. Static magnetic energy already includes internal flux. An independent 256-interval diffusion solve checked the slab ratio at thickness/skin depth 0.02, 0.5 and 1. Maximum complex discrepancy was 2.72e-6 relative to DC impedance. This does not verify asymmetric proximity through the thickness.

[adapt2.py](../../../tools/research/buck/adapt2.py) marks by heat, tangential current jumps, reciprocal probe sensitivity, charge and area coverage. Static capacitance uses charge per square root of area. Require two consecutive changes below 1% for each real and imaginary voltage component and total copper power, with absolute tolerances of 1 µV and 0.1 nW in this comparison. Static entries use a 1 aF floor. These changes measure mesh stability. Linear residuals, KCL and power imbalance are separate. Material uncertainty remains unevaluated. A failed budget or refinement returns incomplete evidence.

Use the greater of frequency and 0.35 divided by the supplied edge time for screening. Reject thickness above one skin depth, delay above 0.05 cycles or a band exceeding one third of the conservative bare LC resonance lower bound. The latter uses the largest incidence component size and infinity norms of L and C. This screening can reject usable meshes. It cannot qualify fast switched edges, component resonances or a layered dielectric. Those need further validation.

**M1 overlap.** For the 10 mm × 0.10 mm, 35 µm copper pairs, differential DC resistance matched 98.285714 mΩ after removing the 1 mΩ link. At 1 kHz lateral inductance was 5.9090 versus 5.9315 nH and broadside was 4.0136 versus 4.0358 nH. On 6 mm × 0.6 mm sheets, all Maxwell entries agreed within 0.57% with the M1 48 × 12 panel solution for lateral and broadside pairs. These compare separate discretizations under common assumptions.

**Beyond M1.** [fem2.py](../../../tools/research/buck/fem2.py) independently assembles continuous linear nodal potentials and two tangential current components per triangle with direct Neumann quadrature. It shares polygon meshing and physical ports, using two separately built resolutions. This low-frequency control omits displacement and skin redistribution. It checks conduction and magnetic coupling where those omissions are small. M1 cannot represent these cutouts directly.

Use 1 A RMS at 500 kHz, a 100 ns screening edge, homogeneous relative permittivity 1 and 18 µm sheets. The 6 × 0.6 mm trace runs 0.4 mm above a 6 × 4 mm return with a 1 mΩ far link. Rotate the 0.28 × 2.7 mm opening from transverse. The adjacent receiver has 50 Ω at both ends. The via has a 0.8 mm rise and 20 µm plating.

| Fixture | Final faces | M2 copper mW | Independent copper mW |
|---|---:|---:|---:|
| Solid return | 482 | 11.416 | 11.433 |
| Slot 0° | 499 | 12.117 | 12.069 |
| Slot 31° | 676 | 11.924 | 11.892 |
| Slot 65° | 489 | 11.556 | 11.573 |
| Diagonal notch and triangular clearance | 682 | 12.721 | 12.668 |
| Via | 532 | 4.469 | 4.419 |
| Paired loops | 272 | 15.300 | 15.318 |
| Slot 31° with receiver | 745 | 11.919 | 11.910 |

The independent voltage controls must stabilize within 2%. Compare complex input and load voltage within 2%, victim within 4% (2 µV absolute floor) and copper loss within 2.5%. Require KCL within 1 nA and power balance within 0.1 nW. Both methods ranked the four return planes identically. Receiver transfer was 921.57 + j590.78 µV versus 900.04 + j570.23 µV, a 2.8% complex difference. Mesh stability alone would understate that difference. The tests also cover rigid rotation, partial contacts, pad faces, split/merged tees, a fully severed plane, shorts, reciprocity and budget failures.

Reproduce from the repository root with Python 3.12, NumPy 2.3.5, SciPy 1.16.3 and Shapely 2.1.2. Set `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1`. The qualification uses an estimated 1800 MiB grant per solve. Dense storage scales quadratically.

```sh
python -B -m unittest discover -s tools/research/buck
python -B tools/research/buck/qualify2.py
```

These numerical checks cover the listed fixtures and model domain. They establish neither a global error bound nor measured converter performance.

## M3. First coupled buck simulation

1. Build a switched modified nodal analysis reference. Split time steps at switch events, solve for periodic state, and check time-step refinement. With ideal switches and vanishing parasitics recover M0 extrema and mean powers within 0.1% across all six cases.
2. Add source R/L, input bank, winding DCR, switch conduction and loaded output. Introduce one loss at a time. Verify each resistive loss against independent RMS integration. Keep a terminal power ledger for source wiring, board copper, passives, switches and delivered load.
3. Introduce finite edges, nonlinear charge, gate loop, dead time, reverse conduction and control. Choose either a device model or measured event energy for each switching mechanism. Test against an independent SPICE deck with identical terminations. Check startup and load steps separately from periodic ripple.
4. Compare three fixed layouts varying only the input loop. Report loss, SW stress, load ripple and victim transfer with solver uncertainty. Require energy mismatch below 0.1% of throughput and below the smallest loss difference used to order designs. Escalate unresolved ties.

### M3 switched circuit and SPICE evidence

**Scope.** The first coupled reference solves a synthetic synchronous stage at 11, 13 and 15 V with a 5/3.32 A sink, a 3.32 V mean voltage target and 500 kHz PWM. It tests circuit numerics. Component values, drive timing and control are research assumptions. In particular, this is not a TPS62933 device model.

[layout3.py](../../../tools/research/buck/layout3.py) meshes two 4 mm broadside pairs with 0.4 mm vertical spacing, 18 µm copper and 1 mm between pair axes. Only the width of both input conductors changes. The victim width is 0.4 mm with a 50 Ω termination. The differential loop currents from M2 DC solves give copper loss and the quadratic magnetic energy matrix IᵀLI, including signed mutual coupling. Remove the far-end test links. Check both port columns against the direct 500 kHz solution within 1% and require two successive mesh changes below 1% at spans 0.40, 0.30 and 0.22 mm.

**Bandwidth limit.** These experiments freeze the loop R and L at their low-frequency values. The 4 ns gate command corresponds to an 87.5 MHz screening band outside M2's thickness guard for 18 µm copper. Board displacement current, frequency-dependent crowding, package fields and electric pickup are omitted. SW extrema and victim signals describe the stated circuit only. Treat physical layout ranking as unresolved until broadband validation. The two circuit solvers use the same extracted loop values.

[buck3.py](../../../tools/research/buck/buck3.py) eliminates algebraic variables from switched modified nodal equations. The ideal path uses implicit midpoint maps with exact PWM boundaries. For the six M0 cases the worst relative error in current and voltage extrema, peak-to-peak ripple and mean powers was 9.23e-7 at 32 steps per interval, improving over 16 steps. The lossy path integrates ten states, restarting LSODA at every gate ramp boundary. Shooting enforces periodicity and solves duty for the target mean voltage. This trim assumes a known operating point.

| Element | Synthetic parameters |
|---|---|
| Input | 45 mΩ and 40 nH source, 20.1 µF bank with 6 mΩ ESR, extracted pair, 10 nF local capacitance |
| Switches | 75/45 mΩ at 5 V drive, square-law channel above 2 V, reverse paths with 0.65 V knee and 80 mΩ slope |
| Gates | Two independent 10 Ω and 1 nF loops, 25 ns command dead time, 4 ns ramps |
| SW storage | q = Q/(0.5 nF), Vsw = q + 0.002 q³ with q in volts |
| Output | 4.7 µH and 35 mΩ DCR, 44 µF and 4 mΩ ESR, constant current load |

[spice3.py](../../../tools/research/buck/spice3.py) generates an independent ngspice deck with coupled inductors, explicit ESR nodes, behavioral switch branches and a sensed current charging a separate capacitor for the SW charge coordinate. Periodic comparisons start at the shooting state with the same duty. SPICE integrates the next cycle with second-order Gear. Its power calculation uses terminal drops and exact RMS integration of piecewise-linear current samples. The research solver integrates instantaneous dissipation. Include drive power on the supply side and count device losses once. Perturb or introduce each resistance separately for one-cycle RMS checks at fixed initial state. Reserve the zero net storage balance test for periodic runs.

[qualify3.py](../../../tools/research/buck/qualify3.py) halves the LSODA step ceiling from 4 to 2 ns, tightens relative tolerance from 2e-8 to 2e-9 and halves the SPICE ceiling from 0.15 to 0.075 ns. Compare metrics within 0.1% with 0.5% for bank, board, reverse and receiver terms. At each line voltage the 0.4 mm case delivers 5 W at the trimmed mean. Across five periodic comparisons, maximum absolute differences were 5.14 µW total loss, 0.179 mV SW maximum, 0.069 µV load ripple and 31.7 µV victim peak-to-peak. These are differences between numerical solutions of the same model.

| Input width at 13 V | Total loss mW | SW range V | Load ripple mVpp | Victim mVpp |
|---|---:|---:|---:|---:|
| 0.25 mm | 336.069 ± 0.033 | −0.81360 to 13.5929 | 7.07034 ± 0.00019 | 64.158 ± 0.173 |
| 0.40 mm | 327.950 ± 0.050 | −0.81363 to 13.5943 | 7.07323 ± 0.00036 | 76.349 ± 0.521 |
| 0.60 mm | 322.887 ± 0.027 | −0.81364 to 13.5799 | 7.07778 ± 0.00011 | 87.718 ± 0.062 |

The ± values sum observed absolute changes from the last mesh and time refinements, SPICE refinement and cross-solver difference. SW endpoint spreads were below 0.84 mV. These are numerical sensitivity estimates, excluding model and manufacturing uncertainty. The largest periodic power mismatch was 11.5 µW or less, below 0.1% throughput and the smallest loss gap of 5.06 mW. Report a loss tie if the gap cannot cover both spreads and both balance errors. In the fixed model, wider conductors lower loss and raise magnetic pickup. This does not select a board.

**Transient controls.** Each solver updates PWM from its own sampled capacitor voltage and inductor valley current using the same trim, line feedforward and load command. At 13 V, enable begins with a precharged input and discharged output. Ramp the reference and load together for 36 cycles and observe 88 cycles. Peak current was 3.98 A. Separately release half the load at cycle 2 and reapply it at cycle 16 over a 52-cycle record. Output spanned 3.29057–3.35934 V. Compare each side of the ESR steps separately. Neither experiment qualifies current limiting, cold input inrush or the real controller.

Against the independent closed-loop SPICE traces, maximum output and inductor current differences were 5.56 µV and 25.2 µA during enable and 5.73 µV and 18.3 µA during the load change. SPICE restarts each PWM period with all ten stored states and recomputes duty from its own trajectory. Both transient runs used the 0.40 mm pair.

Reproduce with the M2 dependencies, NumPy 2.x and ngspice 41 on PATH or set `NGSPICE` to the console executable. Run from the repository root. The optional deck output requires a new path. Running the deck writes `result.dat` in its working directory. The automated checks use temporary directories.

```sh
python -B tools/research/buck/buck3.py --vin 13 --width-mm 0.4 --deck buck.cir
python -B -m unittest discover -s tools/research/buck
python -B tools/research/buck/qualify3.py
```

## M4. Passive reduction and acceleration

| Experiment | Control | Decision criterion |
|---|---|---|
| Passive projection of the coupled model | Direct terminal solves | Structure-preserving projection, stable passive port model, consistent DC limit. Test withheld frequencies, terminations, high-Q peaks, phase and victim transfer |
| Port selection | Full board with all relevant returns | Retain package pins, victim and exterior return modes until assembled and monolithic loaded responses agree. Include off-diagonal terms |
| Multipole or hierarchical low-rank blocks vs precorrected FFT | Identical physical basis with dense near integration | Select by measured end-to-end time and peak RAM at equal observable accuracy. Include setup and updates for changed geometry |
| Local edits | Cold rebuild after pad, via and pour edits | Match connectivity and loaded outputs within numerical tolerances. Record break-even number of evaluations per geometry |

Start with 1% relative tolerance on significant complex port responses and absolute noise budgets for small entries. Check loaded waveforms independently of matrix norms. Test DC, below-switching control band, harmonics, intervening modes and edge bandwidth. Increase the band until relevant outputs stabilize. Never claim convergence from a fit to training samples.

Measure dense memory as at least 8N² bytes per real N × N operator plus factors and scratch. Enforce a per-job memory grant, tile assembly, release full fields for passed checks, and cap simultaneous drives and threads. Benchmark sparse, plane-heavy and via-heavy boards separately. Report elapsed time, peak process-tree memory, iterations, basis count, rank and response error.

### M4 passive projection and direct evidence

**Decision.** Use dense panel products during projection for the tested small meshes. Keep the monolithic M2 solver as the independent check. The hierarchical and FFT prototypes met the numerical gates after calibration. Neither justified replacing dense setup at these sizes. Recheck the crossover before choosing a backend for a larger board.

[passive4.py](../../../tools/research/buck/passive4.py) takes an M2 surface mesh, band in Hz and byte grant. `project` keeps every terminal including return and victim pins. It constructs ten blocks of DC magnetic moments from voltage-driven interior solves. The separate real current and voltage bases U and V include DC responses, identity on the port voltages and an incidence lift of the voltage space. Keep the gauge of each connected DC component separate. Reject an island without a contact. A solve takes frequency, drive pair and (positive pin, negative pin, admittance in S) stamps. Outputs are RMS phasors, residual, power imbalance and per-net copper watts.

```text
Rr = Uᵀ Rdc U     Lr = Uᵀ L U     Cr = Vᵀ C V     Dr = Vᵀ D U
(Rr + s Lr) ir − Drᵀ vr = 0
Dr ir + (Yr + s Cr) vr = iport
```

The two incidence terms cancel in real power. The congruence preserves nonnegative storage and dissipation. Check positivity, incidence rank, finite poles, reciprocity and the sum of loss maps. DC uses one gauge per loaded component. The reduced realization retains DC resistance throughout its band. M2 retains its frequency-dependent slab dissipation. This difference contributes to the loss error. The reduced solver cannot extend M2's field validity.

[fast4.py](../../../tools/research/buck/fast4.py) provides three ways to multiply the electric and magnetic panel matrices. Dense uses M2 integration. The hierarchical path bisects spatial clusters and truncates separated blocks by SVD at 1e-6 relative singular value. The precorrected FFT uses adjoint trilinear spreading and gathering and zero-padded linear convolution. Explicitly subtract the grid contribution before restoring near integrals. A six-cell cutoff missed the quiet receiver tolerance at 1 MHz (1.06% error). Ten cells passed. An all-pin test also exposed a 1.34% weak per-net heat error at six moment blocks. The default now uses ten. These are regression experiments on known geometries, with no frequency-response fitting.

After an edit, regenerate the mesh, incidence, port maps and projection. Tree and FFT reuse only exact near integrals for pairs with identical triangle coordinates and thicknesses. [qualify4.py](../../../tools/research/buck/qualify4.py) compares these updates against cold builds after changing a pad, rotating an aperture and moving one of four vias. Require equal contact order and component partition, complex voltage agreement within 1e-7 relative plus 1 nV, and per-net loss agreement within 1e-7 relative plus 0.1 nW. Reuse avoids integrations without guaranteeing a faster edit.

**Independent checks.** [control4.py](../../../tools/research/buck/control4.py) stamps the external loads directly on the full mixed M2 system. It shares mesh geometry and physical kernels with the projected calculation. Withheld frequencies cover DC, 1 and 37 kHz, 500 kHz, harmonics and intermediate samples through 10 MHz with three termination sets. At 1 A RMS require 1% complex response or 1 µV absolute for weak entries, 0.6° phase above 100 µV and 1% total copper loss. The largest errors across the three standard sweeps were 0.112%, 0.033° and 0.316% respectively. The all-pin control excites each nonreference pin against the same return at 2.375 MHz and checks the full loaded matrix.

- On the angled-slot plane, a 5 nF input shunt and a far 200 nH plus 10 mΩ series path create a sharp parallel resonance. The full and three reduced peaks all landed at 5.004 MHz on a 2 kHz grid (estimated Q 278). Peak impedance was 1760.0 Ω direct versus 1760.7–1761.0 Ω reduced. Across the sweep the largest complex discrepancy was 0.202% and phase difference 0.091°.
- A separate 0.8 mm long, 2 µm thick paired-loop fixture admits the 4 ns edge test. Reconstruct a Gaussian-smoothed 12.5 MHz, 30% duty current pulse on 1024 phase samples. Expanding the band from 200 to 300 MHz still changed the receiver waveform by 1.92% of peak-to-peak. The next two increases to 400 and 500 MHz changed it by 0.160% and 0.00235%. At 500 MHz maximum pointwise receiver discrepancy was below 0.100% of its 10.697 mV peak-to-peak swing.
- [replay4.py](../../../tools/research/buck/replay4.py) applies the nominal 13 V M3 current to both sheet solvers with a 50 Ω receiver. The original replay used the 0.50 mm coupon. The corrected replay shares M3's 0.40 mm mesh builder. The 18 µm sheet limit is 13.447 MHz. Through harmonic 26 (13 MHz), maximum waveform differences relative to direct peak-to-peak swings were 0.0172% for input drop and 0.00054% for receiver voltage. Extending the direct calculation from 10 to 13 MHz changed those waveforms by 15.94% and 15.40%. Use the volume model below for the nominal buck edges.

### M4 benchmark

[bench4.py](../../../tools/research/buck/bench4.py) runs one fresh single-threaded worker per geometry and backend, with no worker descendants. Peak memory is the worker's peak resident set including the interpreter, excluding the orchestration process. A 768 MiB estimated workspace grant covers each job. Panel pairs are tiled, charge solves use up to eight right-hand sides together, and the returned model releases the full field operators. The sparse factor fill allowance remains quadratic. The grant is a preflight estimate, not an OS limit.

| Fixture | Method | Setup ms | Solve ms | Edit setup ms | Peak MiB | Break-even runs |
|---|---|---:|---:|---:|---:|---:|
| sparse | direct | 17 | 84.152 | 22 | 78.1 / 78.1 | — |
| sparse | dense | 114 | 0.771 | 208 | 73.4 / 73.4 | 2 / 2 |
| sparse | tree | 327 | 0.758 | 342 | 74.8 / 76.2 | 4 / 4 |
| sparse | fft | 855 | 0.841 | 631 | 80.9 / 84.1 | 11 / 7 |
| plane | direct | 22 | 204.101 | 17 | 85.3 / 86.0 | — |
| plane | dense | 186 | 0.499 | 141 | 73.5 / 75.0 | 1 / 1 |
| plane | tree | 981 | 0.374 | 858 | 75.0 / 77.0 | 5 / 5 |
| plane | fft | 2070 | 0.350 | 1701 | 81.6 / 86.1 | 11 / 9 |
| vias | direct | 22 | 808.630 | 20 | 113.2 / 114.0 | — |
| vias | dense | 718 | 0.096 | 696 | 76.4 / 77.9 | 1 / 1 |
| vias | tree | 4062 | 0.201 | 3405 | 92.1 / 105.6 | 5 / 5 |
| vias | fft | 1514 | 0.111 | 1281 | 100.5 / 112.4 | 2 / 2 |

Paired entries give original / edited. On the original sparse, slotted-plane and four-via cases the full mixed dimensions 336, 557 and 998 fell to 140, 105 and 35. The meshes had 146, 232 and 404 triangles. Maximum compressed block ranks were 14, 14 and 15. Dense projection needed up to 31, 36 and 49 preconditioned CG iterations for charge. The largest benchmark response or loss discrepancy was below 0.317%.

Elapsed times exclude interpreter startup. Direct rebuilds M2 for each new frequency. Each worker evaluates 0.5, 3.71 and 10 MHz with distinct loads. The projection workers repeat the three solves 40 times for timing. Break-even counts include mesh and projection setup relative to this direct baseline. They do not apply to reusing an already factored matrix for a new right-hand side. The edit follows the original solve in the same process, so its memory figure is a cumulative high-water mark. Time and memory vary by machine.

Reproduce from the repository root with M3 dependencies and one BLAS thread.

```sh
python -B -m unittest discover -s tools/research/buck
python -B tools/research/buck/qualify4.py
python -B tools/research/buck/replay4.py
python -B tools/research/buck/bench4.py
```

### M4 broadband copper diffusion

**Result.** The input pair and quiet receiver in the nominal M3 research circuit pass magnetic diffusion, edge bandwidth and independent numerical checks at 11, 13 and 15 V. These checks cover modeled 4 ns gate commands and the resulting simulated switching edges. They do not establish measured TPS62933 behavior or full-wave RF accuracy.

[diffusion.py](../../../tools/research/buck/diffusion.py) computes the current distribution instead of applying a scalar impedance correction to a sheet. Let i be volume branch currents, D independent KCL constraints, P the external current patterns and I the port currents. Enforce Di = PI. The minimum-loss DC map F satisfies DF = P. Choose circulating modes U in the null space of D with UᵀRU = 1 and UᵀLU = diag(τ). In this normalization UᵀRF = 0. The resulting equations are

```text
g = diag(1/τ) Uᵀ L F
L∞ = Fᵀ L F − gᵀ diag(τ) g
H(s) = diag(sτ / (1+sτ))
i(s) = F I − U H(s) g I
Z(s) = Fᵀ R F + s L∞ + gᵀ H(s) g
```

Each mode is passive with a real negative pole. Dissipation is DC loss at the instantaneous port currents plus the sum of squared modal high-pass outputs. This includes asymmetric proximity, eddies and internal magnetic energy once. Project the relaxation states together at ten real shifts, keeping the two external ports and signed mutual terms. The nominal compact realization has 20 internal states. Leave the M2 and M4 sheet guards in place.

Two geometry assemblies use the same constrained solver.

- **Parallel prisms.** Finite bars with arbitrary transverse positions, dimensions, resistivities and current patterns in a common local frame. Assume uniform longitudinal current along each filament and ideal end electrodes. Use cosine grading over width and thickness. Separate the volume integral of 1/r into Gaussian products and integrate both intervals on each axis analytically. The buck uses four 4 mm × 0.40 mm × 18 µm conductors, 0.40 mm layer separation, 1 mm pair spacing and 17.2 nΩ m copper.
- **General triangulated sheets.** [prism.py](../../../tools/research/buck/prism.py) extrudes M2 polygons, apertures and barrel shells. Each slice carries its own RT0 tangential currents. Linear normal currents connect adjacent slices. The outer faces are insulating except for the prescribed full-depth contacts. Connect equal fractional depths at folds and seams. Recover coincident-footprint mutual terms by second differences of integrated self energies. At 87.5 MHz the fixed 31° slot mesh gave 16.152, 16.246 and 16.306 mΩ with 8, 10 and 12 slices. This tests depth refinement only. In-plane convergence, seam and landing details need separate checks for any specific layout. Low-frequency tests also exercise a solid return, split plane, tee and plated via.

#### Independent field verification

[depth_reference.py](../../../tools/research/buck/depth_reference.py) uses voltage excitations and reflection symmetry of the nominal two pairs. It integrates along the length first, evaluates the logarithmic singularity with a rectangular primitive, and uses a moment-matched rule for the remainder. Its generalized eigenadmittance calculation shares neither the production kernels nor the reduction. Both methods assume the same finite longitudinal basis and magnetoquasistatic physics.

[qualify_depth.py](../../../tools/research/buck/qualify_depth.py) checks DC and every 500 kHz harmonic through 1 GHz. Require two successive changes below 1% for complex impedance entries and driven resistance separately. The absolute tolerance for very weak entries is 10 nΩ. The width × depth grids per conductor were 24 × 12, 28 × 14 and 32 × 16 versus independently graded 28 × 14, 40 × 20 and 52 × 26. The final production refinement changed resistance by at most 0.355%. Increasing Gaussian quadrature from 160 to 200 points changed it by less than 0.001%. Worst cross-method differences were 0.0186% in complex impedance and 0.196% in driven resistance.

| Frequency | Input pair mΩ | Independent mΩ | Current in facing half for 1 A, open receiver |
|---|---:|---:|---:|
| 500 kHz | 19.142 | 19.142 | 0.50001 + j0.00117 A |
| 87.5 MHz | 37.720 | 37.777 | 0.59959 + j0.07536 A |
| 500 MHz | 89.140 | 89.218 | 0.64481 + j0.00310 A |
| 1 GHz | 125.258 | 125.436 | 0.63357 − j0.00234 A |

The half-current phasors agreed within 0.098%. [Tests](../../../tools/research/buck/test_depth.py) also compare a one-sided slab with the analytical diffusion solution and check KCL, passivity, reciprocity, unequal conductor sections and RMS power. The dense reference has quadratic storage and cubic eigensolve cost. Qualification uses a 900 MiB estimated grant per field build.

#### Switching waveform verification

[broadband.py](../../../tools/research/buck/broadband.py) solves periodic duty, circuit state and diffusion states together at 5 W and 3.32 V. Replace the static loop inductance with L∞ and insert the modal voltages in both loop equations. Retain the M3 source, gate loops, nonlinear SW charge, dead time, 50 Ω receiver and load. For a separate transient integration, [spice3.py](../../../tools/research/buck/spice3.py) realizes each modal residue with a transformer-equivalent controlled source pair and a parallel RL branch in ngspice 41. The deck shares the compact realization, periodic initial state and duty. The independent field calculation separately reconstructs the input drop and receiver voltage from the simulated feed current.

| Line V | Duty | Input copper drop Vpp | Receiver mVpp | Copper mW | SW max V | Output mVpp |
|---:|---:|---:|---:|---:|---:|---:|
| 11 | 0.330401 | 1.6158 | 75.286 | 17.427 | 11.523 | 6.516 |
| 13 | 0.280896 | 1.6574 | 76.053 | 15.403 | 13.559 | 7.074 |
| 15 | 0.244697 | 1.7270 | 79.350 | 14.070 | 15.594 | 7.521 |

Use maximum pointwise differences divided by each signal's peak-to-peak swing. On 32,768 samples per period, retaining only 87.5 MHz missed up to 12.42% of the loaded waveform. The independent 500, 750 and 1000 MHz reconstructions agreed with the coupled transient within 0.115%, 0.026% and 0.011% respectively. The final two band extensions changed the waveforms by at most 0.106% and 0.018%. Independent copper loss agreed within 0.017%. The ngspice comparison covered input current, victim, device input, SW and output with maximum error below 0.021%. The periodic ledger closed within 0.15 µW.

**RF boundary.** A 1 GHz harmonic cutoff is specific to these small magnetic fixtures. Screen extent × frequency × √εr / c against 0.05. Electrical size alone cannot rule out loaded resonance. These runs exclude displacement current, dielectric loss, radiation, propagation, real package transitions and capacitive pickup. Before RF use, couple volume diffusion to charge continuity with layered dielectric and retarded interactions. Verify port reference planes, power-wave normalization, passivity, causality and mesh convergence against independent full-wave results and de-embedded S parameters. No physical board ranking follows from this check.

Run with the M3 dependencies and single-thread settings. The first command runs the nominal case. The full gate requires ngspice.

```sh
python -B tools/research/buck/broadband.py
python -B -m unittest discover -s tools/research/buck
python -B tools/research/buck/qualify_depth.py
```

## M4.5. Design-loop acceleration

Keep switching feedback in candidate scoring. Use one broadband magnetic model per geometry and fidelity, reusable across line voltages. Measure setup, cold and repeated evaluations separately. Include extraction in timings for a geometry change. Use one CPU thread, record startup costs and retain exceptional results.

| Stage | Target per layout at one line | Decision |
|---|---:|---|
| Geometry check | <1 ms | Reject shorts and invalid dimensions. Defer unsupported physics. No performance pruning |
| Coupled screen | <50 ms | Prioritize candidates and flag overlapping uncertainty intervals |
| Refinement | <500 ms | Recheck competitive layouts, outliers and near ties |
| Finalist | <2 s | Resolve the coupled periodic state with finer field and time discretization |
| Independent audit | Uncapped | Compare with the existing 32 × 16 volume and adaptive LSODA shooting path on every finite test candidate |

For this experiment minimize total converter loss and receiver peak-to-peak voltage at the same 5 W output. Record copper loss, maximum SW and load ripple separately. Check all five quantities within 1% against the independent control. Require identical audited frontier membership and zero missed reference winners in the retained set. Preserve ties. No guessed thermal, cost, ripple or stress limits. Empirical uncertainty bands can prioritize work but cannot certify an exclusion. Report a provisional set until every contender is resolved by direct evaluation or a sound bound.

### M4.5 implementation and reproduction

[cycle45.py](../../../tools/research/buck/cycle45.py) uses an event-split implicit midpoint integrator with exact RC gate updates on linear ramps. Eliminate the source, the two mutually coupled loops, copper relaxation currents, output filter and channel conductances at the midpoint. Solve the remaining monotone nonlinear SW charge equation by safeguarded Newton iteration. Integrate power at the same midpoints. The coupled solution retains changes in the switching waveform caused by the new layout.

The periodic solver differences four slow states and duty, then updates the Jacobian by secant corrections. Convergence requires maximum absolute cycle and mean voltage residual below 2e-7 in the solver's coordinates, positive inductor current and less than 0.1 mW power mismatch. Each line has its own warm start. Only physical states and duty carry over. Reset modal coordinates on a geometry change and solve again. Cache compact fields by immutable geometry, discretization and band within one process. The default capacity is 32 entries. Material, device and PWM assumptions are fixed by the M3 fixture.

[design45.py](../../../tools/research/buck/design45.py) takes named [layouts](../../../tools/research/buck/cases45.py) in mm. They are rectangular paired conductors, with independently variable widths, spacing, return offset, common length and receiver position. The three stages use 6 × 3, 12 × 6 and 20 × 10 cells per bar, 7, 8 and 10 projection shifts and 0.40, 0.15 and 0.05 ns maximum step respectively. Quarter the step during the first 48 ns of each gate interval. A geometry check computes DC resistance and rejects invalid dimensions and receiver shorts. It does not substitute for DRC.

For each layout calculate the maximum total loss and maximum receiver swing across the requested lines separately. An interval dominates another only if its upper endpoints are no greater than the other lower endpoints and one is strictly smaller. The loss and receiver scheduling margins are ±0.2% and ±1% at screen, ±0.08% and ±0.5% at refinement, ±0.03% and ±0.3% at final. A sorted sweep keeps the best eligible receiver upper endpoint as the loss threshold increases. This gives O(n log n) classification time and O(n) storage. Reconsider deferrals when the witness changes. Preserve candidate IDs, case records, witnesses, unresolved failures and the full direct audit queue. A standalone search always reports provisional results.

[Audit](../../../tools/research/buck/audit45.py) runs the existing broadband reference without candidate warm starts or the new stepping code. [Qualification](../../../tools/research/buck/qualify45.py) compares independent solver paths with common geometry definitions, device equations and volume kernels. It rejects missing, failed, duplicate or mismatched control records. It checks stage errors and deferral witnesses, then recomputes nondominance by exhaustive pairwise differences. The subset check uses the independently scored final tier for every layout, not a rerun of the adaptive scheduler for every subset.

[Endpoint audit](../../../tools/research/buck/lines45.py) adds the remaining controls at 11 and 15 V. The full-order field is shared between these two lines. A nominal LSODA reference supplies initial root Jacobians within each line. Each trial must still satisfy periodicity and refinement checks and falls back to cold shooting when needed. The 13 V audit also includes separate 11 and 15 V checks on the offset pair. The three-line audit compares worst-case objectives across all 30 points. These are synthetic layouts, without device ratings or fabrication checks.

Reproduce in the M4 environment with NumPy 2.3.5, SciPy 1.16.3, Numba 0.63.1 and llvmlite 0.46.0. Use Python 3.12 and one BLAS thread. The JSONL and benchmark outputs below are local experiment records. Use a new path for the saved benchmark. The search defaults to the ten fixtures. For custom input supply `--layouts` followed by a JSON file mapping unique names to objects with required `feed` and `return_width` and optional `spacing`, `offset`, `length`, `receiver_y`.

```sh
cd tools/research/buck
python -B design45.py --lines 11 13 15
python -B audit45.py > control45.jsonl
python -B qualify45.py control45.jsonl --save trial45.json
python -B lines45.py > endpoints45.jsonl
python -B qualify45.py control45.jsonl --endpoints endpoints45.jsonl --save trial45-lines.json
python -B slot45.py
python -B -m unittest discover
```

### M4.5 numerical evidence

**Result.** For this ten-layout control the accelerated worst-case front and the independent front both contained `tight` and `wide`. Every stage retained both and also kept `short` for review. At 11 V alone `short` belongs on the front. It dissipates 0.082 mW less than `tight` at that line but has more pickup. The individual 13 V and 15 V fronts both contain only `tight` and `wide`. No deferral witness contradicted the control. Final-tier nondominance agreed on all 1,023 nonempty subsets for the nominal and worst-case objectives separately. Each row below gives the independent maximum of each metric over 11, 13 and 15 V.

| Layout | Total loss mW | Receiver mVpp | Worst-case frontier |
|---|---:|---:|---|
| nominal | 329.915 | 79.344 | No |
| narrow | 338.276 | 64.394 | No |
| wide | 325.677 | 100.762 | Yes |
| offset | 328.850 | 103.381 | No |
| reverse | 330.716 | 65.872 | No |
| tight | 326.634 | 39.223 | Yes |
| tall | 332.228 | 115.362 | No |
| long | 334.567 | 97.787 | No |
| short | 326.767 | 73.808 | No |
| near | 329.896 | 79.368 | No |

The set includes feed and return width changes, positive and negative return offsets, stack spacing and length changes and a 1 µm width perturbation. The next table gives the separate tier timing distribution for one 13 V line, including field extraction on each layout. Errors are the largest absolute relative differences across the 30 layout and line combinations and staged records. Check all stages independently, including layouts deferred in a staged search.

| Tier | Median ms | Max ms | Total loss | Receiver | Copper loss | SW peak | Output ripple |
|---|---:|---:|---:|---:|---:|---:|---:|
| Screen | 36.6 | 49.4 | 0.0136% | 0.709% | 0.596% | 0.0563% | 0.00129% |
| Refine | 195.9 | 394.2 | 0.00219% | 0.125% | 0.0400% | 0.00553% | 0.000255% |
| Final | 753.6 | 1813.3 | 0.00111% | 0.0361% | 0.0121% | 0.00258% | 0.000066% |

The cheap geometry check averaged 0.023 ms. With the compiled kernel loaded, three alternating repetitions of `search(CASES, lines)` with fresh engines took 2.94–3.54 s for the ten nominal cases (median 3.41 s) and 3.37–4.66 s for the 30-point experiment (median 4.53 s). The corresponding sums of direct worker times were 439.11 s and 858.64 s. The latter includes separate builds for nominal and endpoint jobs and reuse between endpoint lines. These measurements imply approximately 129× and 190× throughput ratios for staged estimates on this host. The direct workers shared the host with other work, so these single control sweeps are indicative. Peak worker resident memory including the interpreter was about 174 MiB accelerated and 318 MiB direct. First kernel invocation with an existing compiled cache took about 0.6 s. Initial compilation took about 5 s. Timings exclude imports, compilation and independent verification. The full audit still incurs the direct cost.

[Plane and slot control](../../../tools/research/buck/slot45.py) checks the circuit integrator separately on a trace over a solid plane and a 31° slot with a separate receiver pair. With identical coarse four-slice prism operators, the accelerated circuit took 81 and 107 ms after field setup versus 55.7 and 42.6 s for the cold adaptive circuit. All five metrics agreed within 0.0013%. This comparison isolates the integrator. The prism discretizations have no broadband accuracy claim. They are outside the ten-layout frontier.

The gates establish numerical behavior only on the named synthetic fixtures. Preserve the provisional label on new searches. Repeat the control for a new geometry family, material, device, objective or operating range. This experiment does not qualify temperature, cost, arbitrary PCB routing or physical designs.

## M4.6. Electrical losses as thermal sources

The handoff to M5 is a conservative source distribution in watts for one frozen electrical operating point. Keep three independent questions visible. Did the periodic solve converge? Are device and material inputs measured? Does the design satisfy manufacturing and rating constraints? Here only the first has numerical checks. An unknown uncertainty or feasibility value stays unknown.

### Loss recovery

[HeatEngine](../../../tools/research/buck/thermal46.py) adds heat recovery to M4.5. For port currents I, circulating basis U, DC map F and the retained orthonormal projection Q, reconstruct physical current as F I − U Q h. The entries of h are the high-pass modal currents in square-root watts. Keep the signs and cross terms. Squaring the DC and individual modal contributions separately would lose spatial redistribution even when the total is correct.

For each cell store a factor A taking [I, h] to orthogonal loss channels. For a filament this is the current map times √R. For each triangular prism use the mean tangential vector and its within-face variance, plus the mean and slope of normal flux. Project these factors once. Accumulate the time-weighted second moment S of [I, h] over one replay of the converged period. The cell receives tr(A S Aᵀ) watts. The full field solve and periodic root search are never repeated for deposition. Memory scales with cells times retained coordinates plus steps times retained coordinates. No cells-by-timesteps current array is required.

Each source carries its centre, volume, local depth slice and region in extraction order. Filaments use conductor indices in the local frame. Prisms use mesh net and sheet, pad contact or plated barrel. A neck or relief stays spatially resolved. Ideal electrodes dissipate zero inside the constrained face. Resolve the copper around a smaller contact to model pad spreading. The contact itself needs a separate physical model if resistive.

Integrate both channel losses, both reverse paths, driver resistances, winding and input/output ESR at the same midpoints. Track external source and receiver watts separately. Require cell sum and whole ledger agreement to 1e-10 relative plus 1e-13 W absolute. The existing supply balance check remains independent. `Heat.deposit(sites)` needs a thermal contact for every onboard reference and sums shared contacts. The nominal M3 input and output banks are equivalent components. No assumed split across physical capacitors enters that ledger.

The authoritative heat is time integrated. A separate diagnostic interpolates the periodic midpoint records onto 8192 samples and computes one-sided RMS coefficients including DC up to the field band. `Heat.harmonic(k)` gives watts per cell. The signed difference between integrated and in-band heat remains visible. It includes interpolation, discretization and spectral truncation. It cannot bound missing RF physics.

### Passive branches and temperature

[Harmonic assembly](../../../tools/research/buck/network46.py) stamps ordered electrical terminal pairs of the reduced copper multiport and passive component blocks into modified nodal equations. Use SI units, unique segment owners, distinct heat contacts and one explicit return reference. Ports may already include their return. Keep land, package and field ownership disjoint. Shared names are rejected, physical overlap under different names still needs a model review. The positive-frequency solver accepts reciprocal positive semidefinite R, L, inverse C and stable high-pass resistance terms. It reports complex currents, per-frequency owner losses, component heat by site and a cell map. Check real input power and copper closure. Out-of-band, floating and invalid models fail.

`replay_bank` uses the accepted buck's AC bank current as a prescribed drive. It resolves unequal sharing on independently routed feed and return paths including mutual package coupling. This is a **one-way sensitivity study**. Do not add its losses to the equivalent bank, or claim that a substituted bank leaves the switching trajectory unchanged. Close that feedback and validate actual part models before selecting a physical population.

Bar geometry, band and discretization identify one retained dense magnetic assembly. Compact maps additionally key on conductor temperatures. Prism assemblies accept temperature by depth and face. Reuse geometry and magnetic interactions, rebuild resistance, diffusion and loss factors. Re-evaluate component coefficients and solve the operating point again. The synthetic range is −40 to 150 °C with linear resistance coefficients relative to 20 °C. Copper and winding use 0.00393/K, channels 0.004/K and bank ESR 0.002/K. These are test assumptions. Other M3 parameters stay fixed. No temperature prediction is made.

`scenario_front` compares total loss and receiver swing using supplied absolute uncertainties over common sampled cases. Only confirmed feasible, bounded records can defer a competitor. Keep incomplete and overlapping cases for audit. The ordinary M4.5 search remains a provisional numerical ranking. Neither sampled envelopes nor the test temperature interval establish tolerance coverage.

### M4.6 reproduction and gates

Use the one-thread M4.5 environment and its two direct JSONL controls. From `tools/research/buck` run

```sh
python -B -m unittest discover
python -B audit46.py
python -B qualify46.py control45.jsonl endpoints45.jsonl
```

```python
from cases45 import CASES
from thermal46 import HeatEngine

row, heat = HeatEngine().solve(CASES['nominal'], 'final', 13.)
xyz, watts, contacts = heat.deposit(dict(Cin='input', Cout='output', L1='choke',
                                         QH='high', QL='low', GH='driver', GL='driver'))
```

[Adaptive audit](../../../tools/research/buck/audit46.py) solves the unreduced 6 × 3 filament system with LSODA at offset/15 V, tight/11 V and near/13 V. Square full physical currents before integration. Independently resample those currents with cubic interpolation at 16384 points. Compare cell and spectral absolute differences summed over cells or bins and divided by reference copper watts. Compare nine component groups including combined reverse and combined gate losses. Require each error below 1%.

[Qualification](../../../tools/research/buck/qualify46.py) solves the unreduced complex branch and continuity equations directly. An independent quadrature integrates squared physical currents at triangle edge midpoints and two depth Gauss points. Require under 1% normalized cell error from DC to 990 MHz on twelve three-slice meshes. Compare fronts for total copper watts and maximum cell W/m³ within the plane and via families separately. These are fixed-mesh numerical tests. Peak density depends on refinement and electrode idealization.

The capacitor control solves a two-loop voltage equality and current sum independently of nodal stamping. Compare 25 synthetic capacitor placements including swapped values and a near tie at 20 and 90 °C component temperatures with fixed copper. Use eight harmonics of the offset 15 V final-tier bank current. Check total network loss versus hottest capacitor watts by exhaustive nondominance for each population set and all 300 pairs per temperature. Require normalized cell error, relative owner error and absolute branch current error in amperes each below 0.001.

Time three alternating runs of each engine with fresh caches after kernel warmup. Include field construction, every accepted heat recovery and all line changes. Require median time below twice M4.5, all five M4.5 observables and in-band heat discrepancy within 1%, correct dominance witnesses and no lost winners against the saved 30-point direct control.

### M4.6 numerical evidence

| Independent comparison | Largest observed difference |
|---|---:|
| Adaptive buck vs midpoint, sum of absolute cell errors / copper loss | 0.106% |
| Adaptive buck vs midpoint, component group relative error | 0.111% |
| Adaptive buck vs midpoint, sum of harmonic errors / in-band copper loss | 0.245% |
| Direct prism quadrature vs compact map, normalized absolute cell error | 0.0260% |
| Bank control, normalized cell and relative owner errors | <9e-9 |
| Bank control, absolute branch current error | <9 nA |

The hardest mesh in this test was the four-spoke thermal relief. Other fixtures include a solid return, random oblique slots, a rotated trace and slot, a notched plane, a floating island, two narrow necks, a plated transition and a via pair. The raw plane front differed from the direct one at DC and 500 kHz. At DC the uniform top traces had identical analytical peak density and differed only at floating-point precision. At 500 kHz the reduced estimate included one extra candidate. Treat the raw optimum as provisional. `audited_front` retains overlapping ±0.1% boxes, verifies each proposed deferral against the direct controls, restores any invalid deferral and reranks survivors with direct values. This retained seven of ten plane cases at both low frequencies. All twelve audited family/frequency fronts matched exhaustive direct comparisons. This procedure needs full controls and confers no free exclusion guarantee. The bank fronts matched directly at both temperatures, including all 600 pair checks.

The three-line buck search retained `tight` and `wide` against the M4.5 direct controls. Across evaluated stages the largest errors were 0.0136% total loss, 0.709% receiver swing, 0.596% copper watts, 0.0563% SW peak and 0.00129% output ripple. Maximum in-band discrepancy was 0.0188% of integrated copper heat. A nominal 13 V final-tier example dissipated 327.78 mW total, including 15.40 mW copper. Excluding the source resistance and receiver leaves 320.04 mW onboard.

On this host the median three-line staged sweep took 2.98 s with heat (2.82–3.34 s) versus 2.22 s without (2.15–2.39 s), about 34% overhead. Peak resident memory of the combined qualification process was 184.3 MiB. The earlier independent direct sweep took 858.64 s under different host load. Timings exclude imports, kernel startup, capacitor studies and independent audits. The search computes heat at every evaluation and retains summaries. Use `solve` to retain a specific cell map.

These checks isolate reduction, assembly and integration errors with shared physical assumptions. They do not establish mesh convergence of hotspots, measured device accuracy, manufacturing yield, safe temperature or an RF operating range.

## M5. Components and heat

1. Store part number, source, revision, bias, temperature, frequency band, mounting plane and tolerance per model. Import complex capacitor impedance and bias curves. Reject double bias correction, overlap of package and land parasitics, and extrapolation beyond data. Fit passive causal transient models and withhold samples near resonance.
2. Include L(I,T), saturation, AC and DC winding losses, core loss, device Rds(on), charge and switching behavior. Compute individual capacitor heating from RMS harmonic currents and Re Z at each frequency for linearized operating points. Use time-domain dissipation for nonlinear models.
3. Map copper and component heat into a layered thermal model with contacts, package paths, convection and boundary conditions. Iterate temperature and electrical loss together. Refine near junctions and barrels. Test a known slab, heat conservation, source superposition in the linear limit, and a divergent feedback case.
4. Require repeatable convergence from hot and cold starts or report the ambiguity. Track model uncertainty where only family priors exist. Reject a design claim when a required rating, thermal boundary or device model is missing.

### M5 thermal experiment

[Electrical feedback](../../../tools/research/buck/electro5.py) couples the nominal M4.6 bar fixture to [Haslam's finite-volume solver](../../../haslam/src/haslam/em/thermal.py). The study specifies no routed board or cooling environment. Use a 24 × 16 mm thermal coupon with two 18 µm foils separated by 382 µm of laminate, a bottom spreader with strip clearance, top islands, four 0.25 mm drilled plated vias, insulated edges, 25 °C ambient and 10 W/(m² K) effective surface cooling per face. The thermal copper mask is illustrative. Extra spreading copper and vias are absent from the magnetic extraction. This experiment cannot qualify a routed layout.

Assign heat by exact overlap of the four uniform-length filament sets with the surface grid. Collapse foil thickness and sample area-averaged strip temperature in return. Distribute each barrel's axial conductance around its circumference. Use shared internal heat and a single thermal node for channels, reverse paths and drivers. Assume 18 K/W from IC to contact, 24 K/W for the winding and 35 K/W per equivalent capacitor bank, with conductance split across covered copper. No package-to-air shortcut. Re-solve the switching orbit with updated local resistances until the eight temperature updates are below 0.002 K. Reject a range escape, unresolved iteration, heat imbalance above 1e-8 W or disagreement exceeding 0.005 K or 10 µW between ambient and 120 °C starts.

| Input | Onboard W | Peak surface °C | IC °C | Winding °C |
|---:|---:|---:|---:|---:|
| 11 V | 0.3833 | 91.3 | 94.3 | 82.6 |
| 13 V | 0.3845 | 91.7 | 94.7 | 82.9 |
| 15 V | 0.3882 | 92.4 | 95.5 | 83.5 |

Final electrical tier, 0.1 mm thermal pitch. Hot and cold solutions agreed to 0.00024 K across these lines. The paired runs took 5.0–5.9 s per line on this host with the thermal factor already built. The [screen-tier refinement and sensitivity checks](../../../tools/research/buck/qualify5.py) at 13 V found successive maximum state changes of 0.1031 and 0.1029 K at 0.2, 0.1 and 0.05 mm pitch. The finest check brought process peak memory to 813 MiB. These differences measure discretization sensitivity only. Removing the four vias raised the IC estimate to 103.0 °C. Increasing cooling to 15 W/(m² K) per face with vias lowered it to 75.5 °C. Neither is a physical bound.

[Tests](../../../tools/research/buck/test_m5.py) check an analytic slab, linear superposition, junction flux, face heat rejection, source overlap and divergent or oscillating feedback. Use the M4.5 environment with the repository's `haslam/src` on PYTHONPATH. The [figure](../../../tools/research/buck/map5.py) additionally needs Pillow and a TrueType font, optionally supplied as the second argument.

```sh
cd tools/research/buck
python -B -m unittest discover -v
python -B qualify5.py
python -B map5.py buck-temperature.png
```

Keep this synthetic control unchanged for paired comparisons. Only winding DC resistance varies with temperature in its inductor model.

### M5 component sensitivity

[Candidate](../../../tools/research/buck/parts5.py) uses the same thermal coupon. Only the indicated electrical constitutive laws change. The study still targets 3.32 V at 5 W. This candidate has no validated hardware or manufacturing status.

* [TI TPS62933DRLR, SLUSEA4D](https://www.ti.com/lit/ds/symlink/tps62933.pdf), section 8.5 and figures 8-3 and 8-4. Anchor to typical 25 °C channel resistances of 76 and 32 mΩ. Normalize approximate readings of the two temperature curves to those anchors because the plotted low-side value at 25 °C is slightly lower. Assume the relative temperature dependence at 12 V carries across the line range. Gate charge, switching times and reverse paths remain synthetic.
* [Coilcraft XGL4030-472MEC](https://www.coilcraft.com/en-us/products/power/shielded-inductors/molded-inductor/xgl/xgl4030/xgl4030-472/), electrical table accessed 2026-12-15. Use 4.7 µH ±20%, 28.5 mΩ typical or 31.5 mΩ maximum DCR at 25 °C and the assumed copper slope. Interpret the 10%, 20% and 30% inductance drops at 2.1, 3.2 and 4.4 A as incremental inductance points. Linearly interpolate in absolute current, integrate to flux and analytically invert each quadratic segment in the implicit midpoint solve. Refuse current outside the curve. Assume the 25 °C bias curve holds at other temperatures. The peak can enter the first 10% drop region. This is a sensitivity case, with no fitted core or AC winding loss.
* The [TI evaluation board BOM](https://www.ti.com/lit/ug/sluuch1/sluuch1.pdf) motivates the two TDK pairs. Its 5 V operating point differs from this study. [Input sheet](https://product.tdk.com/info/en/documents/chara_sheet/CGA5L1X7R1H106K160AC.pdf) and [output sheet](https://product.tdk.com/info/en/documents/chara_sheet/C3216X5R1V226M160AC.pdf) identify the parts. Approximate read-offs in [caps5.py](../../../tools/research/buck/caps5.py) use the [2018 input copy](https://www.rxelectronics.sg/datasheet/9b/cga5l1x7r1h106k160ac.pdf) and [2016 output copy](https://uploadcdn.oneyac.com/attachments/files/brand_pdf/tdkcorporation/C3216X5R1V226M160AC.pdf). The input pair retains about 13.4 µF at 13 V and the output pair about 33.9 µF at 3.32 V. Add 100 nF to the input aggregate. Assume identical sharing, negligible bypass loss and constant bias characteristics with temperature.

Re-solve the switching orbit with each bank's current-squared weighted mean ESR until both fractional resistance changes are below 0.0002. Use one-sided RMS currents from the input and output banks. Require at least 99.9% of sampled squared current inside the digitized 0.1–980 MHz band and agreement within 1% between integrated ESR heat and spectral heat. Count the watts once. The two per-part numbers are equal-sharing estimates. A scalar power-equivalent ESR omits reactive dispersion, unequal mounting and ESL effects on waveform shape. No complex phase is inferred from a magnitude plot.

[Complex sweep importer](../../../tools/research/buck/impedance5.py) accepts CSV columns `Hz,real_ohm,imag_ohm` with separate part, revision, source, reference plane, tolerance, bias and temperature metadata. Fit a series sum of passive RLC, parallel RL and parallel RC impedances with nonnegative coefficients. Withhold the minimum-impedance point, its neighbors and regularly spaced samples. Reject excessive residuals, duplicate mounting and operation outside measurement conditions. A synthetic RLC control exercises this path. The illustrative parts lack validated complex sweeps at operating conditions, so the switching study uses the ESR approximation.

| Line | Onboard mW | IC °C | Winding °C | Peak A | Ripple mV pp |
|---:|---:|---:|---:|---:|---:|
| 11 V | 324.5 | 84.2 | 73.3 | 2.052 | 8.00 |
| 13 V | 323.5 | 84.1 | 73.3 | 2.092 | 8.58 |
| 15 V | 325.8 | 84.6 | 73.6 | 2.121 | 9.01 |

At 13 V the estimated input pair ESR was 2.22 mΩ over the switching spectrum versus 0.755 mΩ at 500 kHz alone. The change from the original 94.7 °C IC result measures model sensitivity. A second case combines 80% nominal inductance, maximum DCR, 450 kHz and a 15 µF output override applied once. It reached 2.369 A and 31.27 mV pp at 15 V. This sampled case does not bound all tolerances. No allowable ripple is specified.

The [component audit](../../../tools/research/buck/audit_parts5.py) verifies six full-tier hot and cold equilibria. Maximum disagreement was below 0.00044 K. At 15 V in both scenarios, separately check the integrator on the screen mesh with 0.05 ns midpoint step. Initialize one adaptive LSODA cycle from the solved orbit using quadrature and root finding to recover initial current. Independently advance current using differential L instead of flux. The five electrical observables and both current extrema agreed within 0.0024% at fixed temperatures and ESR. This checks the integration, not the underlying part assumptions. The M4.6 synthetic control frontier still passed its independent audit. No candidate layout frontier is claimed.

```sh
python -B audit_parts5.py
python -B map5.py --candidate candidate.png
```

M5 stays open for measured switching and magnetic loss, complex capacitor and mounting behavior, temperature-dependent bias data, actual contacts, boundary calibration and rating checks. No physical feasibility or temperature limit is inferred.

### M5 reviewed evidence

The [review adapter](../../../tools/research/buck/review5.py) connects five [intake](#initial-llm-request) tables to the reference buck. Use the current study digest. Earlier replies from before the model identifier was added require a new request. The LLM supplies data and citations. A separate review selects evidence for a simulation. Keep the review outside the LLM reply.

```sh
python -B study.py --intake > request.json
python -B review5.py --answers reply.json > review.json
# After checking the original sources and selecting applicable tables in review.json
python -B review5.py --answers reply.json --review review.json --level final > result.json
```

Each eligible vendor or measured answer starts with `apply` set to false. Check part identity, test conditions, units, uncertainty and coverage against the source before setting it true. Digests detect changes to the study or selected records. They cannot establish authenticity or reviewer identity. Unknowns and assumptions cannot be selected. A changed reference BOM, empty approval set, edited answer, duplicate or incomplete Cartesian grid, or out-of-domain lookup fails the run. The report names used sources, supplied but unused answers and remaining defaults. Other intake topics remain pending. No field in this workflow grants hardware approval.

| Request | Use in the coupled solution |
|---|---|
| channels | Typical high and low channel resistances at 5 V drive interpolated at junction temperature and mean load current |
| L1.bias | Incremental H versus winding temperature and current. Recover zero-bias L and integrate a new normalized flux curve at each thermal step |
| L1.loss | DCR, additional AC winding watts and core watts versus winding temperature, mean current, peak-to-peak ripple and switching frequency |
| C1.bias, C6.bias | Per-device effective F at line or output bias and local bank temperature. Apply pair multiplicity once and retain the 100 nF input bypass |

Use multilinear interpolation within complete grids. Bias sweeps use one test frequency and one capacitor stimulus. The reviewer must establish their applicability. The capacitor ESR assumptions remain in effect. For magnetic losses iterate a series resistance equal to DCR plus additional watts divided by mean squared winding current. Recompute ripple and electrical power each time. Split the converged loss into DC winding, AC winding and core heat at one thermal node. This approximates cycle energy and does not reproduce hysteresis waveforms.

[Synthetic tests](../../../tools/research/buck/test_review5.py) exercise five generated tables, interpolation, SI conversion, digest checks, power closure and both thermal starts at all three lines. They establish numerical behavior only. M5 still needs measurements before claiming physical accuracy.

### M5 capacitor banks in the switching solve

[Switching](../../../tools/research/buck/switch5.py) is the opt-in replacement for power-equivalent ESR. It uses the M5 device and nonlinear choke with two [passive banks](../../../tools/research/buck/banks5.py). The former aggregate models remain available as controls. A provider takes line voltage, target output voltage and both local bank temperatures. Return the complete input and output banks at those conditions, including the bypass. The standalone example uses synthetic values at fixed temperatures. Never interpret them as fitted TDK data.

Each two-terminal capacitor has series C, ESR and ESL plus any number of series relaxation sections. A parallel RL section contributes R sτ/(1+sτ) and a parallel RC section contributes R/(1+sτ). Land and return paths contribute separate series R and L with signed mutual inductance within each bank. Require passive path matrices. Include a physical segment once. The M4.6 magnetic loops remain in the circuit. Their copper must be disjoint from the supplied mounting paths.

[Midpoint integration](../../../tools/research/buck/cycle45.py) forms a small branch impedance matrix Z once per constant step segment. With history voltage e, solve Z i + e = v 1 subject to sum(i) = I. The scalar impedance seen by the switching stage is 1/(1ᵀ Z⁻¹ 1). History changes at every step. Reconstruct unequal branch currents at the coupled midpoint and advance all stored charge, inductive current and relaxation states. The last branch current in each bank follows from KCL at the start of the period. Periodic shooting includes the other independent states. No harmonic replay or outer ESR iteration determines the switching trajectory. The replay for deposition checks KCL and power and reports each RMS current, internal resistor loss and mounting loss. Both losses go to the corresponding bank's existing shared thermal contact. The fixture still lacks separate land temperatures.

#### Supplying complex capacitor data

Use the [review workflow](#m5-reviewed-evidence). Submit `C1.impedance` for C1/C2, `C3.impedance` for the bypass, `C6.impedance` for C6/C7 and `capacitor_paths` for the five references. Select all four together. Leave the two separate capacitor bias corrections disabled. The LLM request gives exact columns. Use `terminal` as the plane. Provide each signed mutual once, with `none` and zero for unused entries. Include unequal feed and return paths in the branch mount values. The input and output banks may not share mutual entries.

[Surface import](../../../tools/research/buck/sweep_banks5.py) requires a rectangular bias and temperature grid covering the evaluations and both thermal starts. Each grid point uses the same frequencies spanning resonance and at least 500 kHz through 1 GHz. Check complex residuals including withheld resonance samples and the real part separately to 5%. Interpolate nonnegative coefficients on common poles, preserving passivity. Conversion uses the already biased C, without further derating. These real rational models have tails outside the measured band. Switching transients use that continuation and have no validation claim outside the supplied band. Neither the nominal characterization sheets nor magnitude alone provide the required phase and temperature sweeps.

#### Independent controls and reproduction

Use the M4.5 environment, HaslamPCB on PYTHONPATH and ngspice on PATH or in NGSPICE. Run from `tools/research/buck`.

```sh
python -B -m unittest discover -v
python -B full_banks5.py > banks-full.jsonl
python -B qualify_banks5.py banks-full.jsonl
```

The [full reference](../../../tools/research/buck/full_banks5.py) uses 32 × 16 cells per conductor, 2044 unprojected field modes and 0.025 ns maximum step. It shares the midpoint circuit and uses the complete branch networks. The [ngspice control](../../../tools/research/buck/spice_banks5.py) independently stamps individual R, L, C and K elements, nonlinear flux, gate and channel equations, and the final-tier magnetic operator. Run one period from the converged states and duty with Gear integration at 0.1 and 0.05 ns maximum steps. This isolates integration and branch assembly. It does not independently discover the PWM operating point or validate the magnetic extraction. Compute net loss from supply minus load and branch heat from SPICE resistor drops and currents. Independently excite each bank at 1001 logarithmic frequencies from 10 kHz to 1 GHz and compare complex port impedance and all current ratios.

The [qualification](../../../tools/research/buck/qualify_banks5.py) crosses five specific line, copper and mounting combinations. Use tight at 11 V, nominal at 13 V and offset at 15 V with C2 mount inductance multipliers 0.6, 1 and 2. Hold out wide at 15 V and long at 11 V with multipliers 0.35 and 3. Fixed IC, winding and bank temperatures are 80, 70 and 65 °C respectively. At 13 V the nominal input branch currents are approximately 0.418, 0.392 and 0.314 A RMS. A small bypass can carry appreciable high-frequency current. Never add these RMS magnitudes as if the currents were in phase.

#### M5 bank numerical evidence before screen acceleration

The previous 6 × 3 field screen missed the branch loss target by a wide margin on the tight pair (3.44% error). The 8 × 4 trial still missed at 1.02%. Use 10 × 5 with 140 quadrature points, seven shifts and 0.4 ns maximum step for swept banks. Keep the original M4.5 screen for the equivalent circuit. The refinement and final settings are unchanged. Require under 1% relative error on each of 22 metrics in every case and on repeated evaluations.

| Tier | Cold ms | Warm ms | Speed ratio | Worst RMS current error | Worst individual loss error | Worst copper error | Worst receiver error |
|---|---:|---:|---:|---:|---:|---:|---:|
| Screen | 128.6 | 78.6 | 138× | 0.288% | 0.576% | 0.113% | 0.255% |
| Refine | 258.8 | 203.4 | 69× | 0.155% | 0.309% | 0.067% | 0.152% |
| Final | 1116.5 | 577.4 | 16× | 0.065% | 0.130% | 0.019% | 0.039% |

Across tiers, maximum total loss error was 0.0054%, SW peak 0.0063%, ripple 0.0044% and current extrema below 0.0004%. Cold includes extraction, periodic solution and heat recovery. Warm reuses the field and starting point and still solves the orbit. Times are medians of three runs per case, then across cases on one CPU thread after JIT warmup. The full reference median was 17.78 s including extraction, shooting and branch replay. It omits the spatial heat map to avoid storing all modal histories. Peak process working sets were 391 MiB for the reference and 289 MiB for combined accelerated qualification including ngspice trace analysis. Host load varied. The screen exceeds the original 50 ms design-loop target. Timing excludes thermal iterations, sweep fitting and the independent audit. These fixtures establish no general error bound or new Pareto certification.

The largest relative final-tier discrepancy against matched transient ngspice was 0.0123% for the scalar metrics. Maximum waveform RMS error was 0.0612% of reference branch RMS current or output peak-to-peak ripple. Halving the SPICE step changed individual metrics by at most 0.0408%. The fine SPICE period took 2.70–3.32 s with output and trace processing. In the AC comparison the maximum complex relative discrepancy was below 2.3e-11. In the nominal synthetic input bank a pronounced antiresonance occurs around 14.45 MHz. The bypass current reaches 3.44 A per ampere of AC test drive near 14.62 MHz as the parallel currents partially cancel. This is an AC transfer ratio, not the buck's operating RMS current.

#### M5 routed mounting paths and faster screening

Run `python -B qualify_mount5.py` from `tools/research/buck` with the dependencies above, Haslam on the Python path and ngspice configured. The [audit](../../../tools/research/buck/qualify_mount5.py) rebuilds its controls and fails on discrepancies. Run the previous bank qualification as well to check the lumped fallback.

**Geometry contract.** The [extractor](../../../tools/research/buck/mount5.py) reads an explicitly stacked, refilled KiCad PCB. Define a bus supply and return land and ordered capacitor pad pairs. Each drive runs from the supply land to the positive capacitor terminal and back from the negative terminal to the return land. Use `extract(path, bus, refs, ...)` once per bank and pass `Mounted(terminal_provider, mounts)` to `Switching`. The snapshot retains the PCB digest and reduced port spectra. Rebuild it after a copper, port, stack or extraction setting change. Dispose of the dense audit models after construction in a design loop.

For the reviewed workflow, pass `--mount-board banks5.kicad_pcb` to `review5.py` with reviewed terminal sweeps. J1 and J2 pins 1 and 2 are the input and output bus pairs. C1/C2/C3 and C6/C7 use pins 1 and 2 in matching polarity. Set lumped mounting R, L and mutual to zero and coupled references to none. The report includes the board SHA-256. Custom land names, insulating cut windows and contact inset are available through the Python API. Refill before saving. The reader cannot detect a stale saved fill.

The mesher uses track and arc outlines, lands, filled polygons and via shells. Default controls use 1 mm span, 15 µm simplification, two depth cells, eight barrel sides and assumed 20 µm plating. Specify fabrication values when known. Each bank uses a signed impedance matrix with shared DC resistance, mutual inductance and passive diffusion modes. Start with four shifts and increase until the relative matrix Frobenius errors in both Z and Re Z are below 0.1% at 101 sampled frequencies from 10 kHz to 1 GHz, falling back to full order. The time solver advances these modes alongside the capacitor states. Dissipation is the shared DC quadratic form plus the sum of squared mode voltages across unit resistors. Charge shared copper once per bank in the heat ledger.

**Controls.** The [routed coupon](../../../tools/research/buck/banks5.kicad_pcb) has five paths including diagonal runs and a two-via return. It supplies mounting geometry for the synthetic 3.32 V study. The target converter has no complete routed layout here. At 13 V the input capacitor currents are about 0.442, 0.378 and 0.393 A RMS. C1 and C2 share 5.765 mΩ. J2 to C6 gives 2.293 mΩ, matching two 0.6 mm long, 0.5 mm wide, 18 µm thick exposed legs. A separate existing BME280 board check uses U2.6/U2.5 to C1, a 7.6 × 7.5 mm cut window and 50 µm contact inset. This local model gives 21.94 mΩ and 8.31 nH instantaneous L. It describes a different regulator and depends on the cut boundary.

Check the two coupon matrices and the existing board against direct constrained complex solves at DC, 0.5, 1.5, 13, 21, 100 and 1000 MHz. The coupon uses 7 and 8 modes from 36 and 196. The existing board uses 6 from 636. Worst sampled relative errors across the three are 0.009% for Z and 0.029% for Re Z. These comparisons share a mesh. Halving the coupon span changed nominal switching mount losses by at most 0.330%. Going from two to six depth cells changed them by up to 0.111%. Broadband resistance still depends strongly on depth near the upper band edge. Require separate mesh convergence for RF.

**Timing and accuracy.** Fuse the Gaussian corner integrals and reuse quadrature nodes. Estimate only the initial shooting Jacobian on a coarser grid. The bank screen keeps 0.1 ns steps for the first 48 ns after events and uses up to 0.7 ns elsewhere. Check periodicity, power and CCM on the accepted grid. A 1.2 ns trial missed the lumped loss gate at 1.94%. On the original five lumped cases the median screen fell from 128.6 to 45.9 ms fresh and from 78.6 to 31.4 ms repeated. Worst error rose from 0.576% to 0.933%.

The next table uses the same five line and feed layouts with one fixed routed coupon replacing all lumped paths. Times use one BLAS thread after JIT warmup. Fresh means rebuilding the feed field. Repeated means reusing that field. Both reuse the mounting extraction, about 0.49 s separately for both banks. The full control uses all 2044 feed modes plus 232 mount modes at 0.025 ns. Compare the previous metrics with two shared mounting losses replacing five separate ones, giving 19 scalar checks per case.

| Tier | Fresh median | Repeated median | Worst error vs full | Worst branch RMS error |
|---|---:|---:|---:|---:|
| Screen | 51.4 ms | 40.7 ms | 0.441% | 0.221% |
| Refine | 318 ms | 274 ms | 0.223% | 0.112% |
| Final | 1114 ms | 751 ms | 0.074% | 0.037% |
| Full | 23.22 s | — | reference | reference |

The ngspice circuit stamps coupled inductors, controlled sources and explicit parallel RL cells from the final reduced model. It starts from the final periodic state. The worst screen discrepancy against ngspice was 0.362%. Final scalar discrepancy was below 0.006%, normalized waveform RMS error below 0.046% and step sensitivity below 0.018%. Fine SPICE runs took about 3.3–4.3 s per period including I/O. AC complex impedance and sharing errors were below 2e−11. This tests circuit integration with a shared field model. It cannot establish physical accuracy or certify rankings.

The separate-bank path uses fixed mounting resistivity and bank-level heat contacts. It omits coupling between banks and to the feed. Keep windows disjoint on common returns and exclude mounting copper from the feed model. Use the joint experiment below for overlapping regions. The importer requires single SMD terminals and excludes plated component pads in the selected region.

#### M5 joint switching paths and local temperatures

Use the [joint model](../../../tools/research/buck/joint5.py) when the banks and power stage share returns. Run from `tools/research/buck` with the M5 dependencies, Haslam on the Python path, ngspice configured and one BLAS thread.

```sh
python -B qualify_joint5.py
python -B -m unittest discover -v
```

For one operating point, construct `job = Joint()` and call `job.run(13., 'screen')`. Reuse the job for other voltages on the same board. Rebuild after a layout, stack, material, cooling or contact change. [joint5.kicad_pcb](../../../tools/research/buck/joint5.kicad_pcb) is a routed numerical coupon with synthetic devices and a 0.4 mm wide bottom-layer return. It is not a fabrication design. The topology is the 11–15 V synchronous CCM study at 3.32 V and 5 W.

**Electrical reference planes.** The eight columns of `DRIVES` define the positive current directions. J1 supplies U1, J3/J4 form the loaded differential pickup, three branches run from J1 to C1/C2/C3 and two from J2 to C6/C7. The last column runs from U1 SW through the two L1 lands to J2 and back from J2 ground to U1 ground. The winding sits electrically between the L1 lands. All eight columns use one copper mesh. This retains signed resistance, mutual inductance and diffusion between all paths and counts the shared return once. At 20 °C the feed and choke share about −3.40 mΩ in this orientation. The feed and C1 share +5.77 mΩ.

The [midpoint solver](../../../tools/research/buck/joint_cycle5.py) eliminates the eight linear branch currents subject to output KCL and a trial choke current. The resulting two multipliers give output voltage and the voltage required to drive the winding path. Solve the nonlinear switch charge with the incremental choke curve and reconstruct endpoints by conserving total flux. Resolve the first 48 ns following gate events at a quarter of the nominal step. A 0.4 ns trial missed the 1% bypass loss gate. The joint screen uses 0.2 ns. Periodic closure, positive valley current and power balance are required for acceptance.

**Heating and feedback.** Each prism uses the local resistivity multiplier 1 + 0.00393 (T − 20 °C). The accelerated model forms the hot resistance matrix from the stored current basis and solves for a new DC split and diffusion modes. The full control rebuilds the prism resistance and uses every mode. Recover Joule heat from the current second moment with all cross terms. [Thermal transfer](../../../tools/research/buck/joint_heat5.py) uses triangle overlap on the two copper sheets and splits barrel heat by height. Use the transpose of the same conservative map for local copper temperatures. The seven separate junctions are U1, L1 and the five capacitors. Internal device heat goes to those junctions. Shared copper heat stays on the board.

The example assumes 25 °C ambient and **40 W/(m² K) on both faces**. Do not interpret this as ordinary still-air cooling. Assumed internal-to-pad resistances in K/W are 18 for U1, 24 for L1, 50 for C3 and 35 for the remaining capacitors. The synthetic capacitor series R slope is 0.2%/K. For reviewed inputs pass `--joint-board joint5.kicad_pcb` to `review5.py` with reviewed `joint_contacts`, terminal sweeps and zero lumped mounts. Evaluate even identical parts at their own temperatures. The report records the PCB digest, contact temperatures, component losses and RMS currents. This opt-in path supports the reviewed channel and incremental inductance tables. It rejects the separate L1.loss iteration. Existing bank-only experiments remain available.

**Independent controls.** [Qualification](../../../tools/research/buck/qualify_joint5.py) compares 19 metrics per point covering total and copper loss, pickup swing, SW peak, output ripple, choke extrema, five RMS currents and seven device losses. Test 11, 13 and 15 V at 0.1 mm thermal pitch and repeat 13 V with a 0.6 mm return and 0.05 mm thermal pitch. The reference keeps all 389 modes on the original board and 384 on the variant. Both use two depth cells. The reduced basis starts with four shifts per port. At the nominal hot state a separate constrained matrix solve at DC, 0.5, 10, 100 and 1000 MHz found maximum relative matrix errors of 0.00034% for impedance and 0.00337% for its real part.

| Tier | Step | Nominal 13 V time | Worst scalar difference from full across four cases |
|---|---:|---:|---:|
| Screen | 0.2 ns | 0.69 s | 0.217% |
| Refine | 0.1 ns | 1.38 s | 0.051% |
| Final | 0.05 ns | 2.55 s | 0.011% |
| Full | 0.025 ns | 33.01 s | reference |

Times include eight electrothermal iterations after JIT warmup and exclude the reusable 1.65 s setup. Nine additional screen runs across the three line voltages had median 0.635 s. Timings fluctuate under concurrent work. A separate run including first-use compilation took 9.14 s for the screen and 24.36 s for the subsequent full solve. Peak process memory during the full controls reached 664 MiB on the original and 692 MiB on the finer thermal variant. The thermal refinement experiment at 0.025 mm requires extra sparse factorization memory.

[ngspice](../../../tools/research/buck/spice_joint5.py) independently stamps eight coupled inductors, controlled voltage drops, RL modes and component networks. It starts from final periodic states and duty with the final reduced field and frozen temperatures. The 0.05 ns Gear period including trace processing took 9.2–10.1 s. Worst scalar differences against ngspice were 0.153% for screen, 0.054% for final and 0.064% for full. Maximum normalized waveform RMS error was 0.309%. Halving the SPICE step changed metrics by up to 0.115%. A separately stamped ngspice DC thermal network at 0.2 mm pitch reproduced all junction rises within 1e−6 K for the same deposited powers and masks. These are numerical controls, independent of any hardware calibration.

The screen and full temperature fields agreed within 0.0033 K on matched grids. Both hot and cold starts agreed within 0.005 K. Thermal discretization matters more. At 13 V the largest junction change from 0.1 to 0.05 mm was 1.71 K and from 0.05 to 0.025 mm was 0.21 K. On the 0.05 mm grid C1 and C2 reached 68.46 and 88.45 °C. Use a finer grid for close thermal decisions.

The supported domain is a rectangular two-layer coupon, modeled current paths and SMD contacts, one prescribed switching topology and assumed package heat paths. Unmodeled copper, additional package pins and connectors may change heat spreading or coupling. These results do not qualify arbitrary layouts, RF convergence, measured device losses, actual cooling or Pareto rankings. M5 remains open for calibration and wider validation.

#### M5 accelerated electrothermal layout loop

The [design loop](../../../tools/research/buck/loop5.py) holds one previous geometry and at most three temperature starts. Use it for a sequence of saved, refilled versions of the eight-port coupon with fixed material, device and cooling options.

```python
from loop5 import DesignLoop

loop = DesignLoop()
for path in layouts:
    loop.update(path)
    rows = [loop.run(v) for v in (11., 13., 15.)]
```

A changed board triggers a new mesh and connectivity check. Reuse a scalar magnetic integral only when both ordered triangles, foil thicknesses and depth partition match exactly. Recompute every interaction touching a new face, including both sides of the near-field quadrature. Retain triangle-to-cell overlap fractions on the same thermal grid. Rebuild the current basis, port projection, contact sets and thermal factorization. An unchanged file digest skips setup. A failed edit leaves the last successful snapshot intact. Only the integral matrix and overlap data for the latest snapshot survive.

For each line and ambient, transfer the previous temperature surface back to the new faces with the transpose heat map. Use a short Anderson history of thermal residuals within each solve. Limit extrapolation and clear history when the residual grows. Require an actual coupled evaluation to meet the same 0.002 K fixed-point tolerance, electrical power, periodicity and heat-balance checks. Restart the ordinary iteration if acceleration fails. Use `Joint(path).run(v, accelerated=False)` for the original screen and a fresh `Joint(path).run(v, 'full')` for the unprojected reference. Neither uses a predecessor.

Run [the audit](../../../tools/research/buck/audit_loop5.py) under the same dependencies and single-thread settings as the joint controls. Write the JSON lines as UTF-8 and regenerate them when solver settings or code change.

```sh
python -B audit_loop5.py > loop-full.jsonl
python -B audit_loop5.py loop-full.jsonl
```

**Finite comparison.** Six layouts share the same populated BOM and measurement termination. Solve every layout at 11, 13 and 15 V. Independently minimize the maxima of board dissipation, hottest device and pickup swing. Add all component losses to copper loss within each corner before taking its maximum. Exclude external harness and termination loss. Fixed BOM cost and a common positive pickup normalization leave the ordering unchanged. Preserve ties. The 1 µm return-width perturbation deliberately exercises near ties and makes no manufacturing precision claim.

| Layout | Return / U1 supply width (mm) | Full board mW | Peak device °C | Pickup mV |
|---|---|---:|---:|---:|
| base | 0.4 / 0.4 | 458.352 | 117.866 | 24.29433 |
| wide | 0.6 / 0.4 | 443.158 | 116.712 | 24.35718 |
| near | 0.601 / 0.4 | 443.106 | 116.707 | 24.35789 |
| feed | 0.4 / 0.55 | 455.953 | 115.583 | 25.00512 |
| both | 0.6 / 0.55 | 440.721 | 114.422 | 25.00995 |
| exposed | 0.35 / 0.4 with wider pickup spacing | 464.607 | 118.186 | 31.38594 |

The raw accelerated screen and the independently enumerated full front both retained **base, wide, near, feed and both**. The exposed layout was dominated. Full pickup on wide and near differed by 0.70 µV, smaller than their individual screen errors. This observed agreement is specific to these layouts. The audit separately requires full confirmation of any proposed dominance before exclusion and reranks survivors with full values. Missing controls, stale board digests, incomplete corners and mismatched fronts fail the audit. No production pruning guarantee follows from this test.

**Timing.** Across the five edits, 81–88% of faces matched exactly. Incremental and fresh R, L, incidence, drive and thermal transfer matrices matched within the audit tolerances. Median setup fell from 1.689 to 1.040 s. Median three-line screening fell from 2.106 to 1.093 s. Median total per edit fell from 3.762 to 2.104 s (1.79×). Medians are computed independently. Thermal iterations fell from eight to five on cold starts and two to five after edits, without fallback.

Control batches ran concurrently, so a separate sequential comparison used base → wide at 13 V after JIT warmup. The accelerated solve took 0.343 s versus 0.623 s for ordinary screening and 31.816 s for full order. Including the edit, the respective times were 1.34, 2.24 and 33.43 s. New connectivity, global projection and thermal factorization still limit throughput.

**Accuracy.** Over the 18 operating points the worst relative discrepancy on the 19 scalar metrics was 0.00103% against the original screen and 0.252% against the uncompressed control. Maximum device temperature disagreement with full order was 0.0042 K on matched grids. The ngspice comparisons used base at 11 V, near at 13 V and exposed at 15 V. Screen, final and full differed from the fine transient by at most 0.179%, 0.062% and 0.074% respectively. The fine ngspice period took 9.26–9.87 s including file I/O. It uses the final periodic start, reduced field and frozen temperatures and does not time a coupled thermal solve. This is the M5 coupon experiment, with no feasibility certification or hardware validation.

## M6. Exhaustive optimization control

Use the same board outline, footprint library, fill rules, harness and BOM accounting on every candidate. Start with four legal input capacitor sites, each empty or populated by one of two approved parts. Cross the 81 populations with two feed/return layouts. Keep every candidate ID including the all-empty cases and record invalidity explicitly.

1. Fix copper and pads for population sweeps. Re-extract each changed routing. Solve all named operating points for each legal candidate. Use direct solves to audit the reduced front and nearby losers. Before claiming an exact finite-set result, resolve every potentially competitive case by direct evaluation or sound exclusion bounds.
2. Reject DRC, assembly, connectivity and hard rating violations before feasible ranking. Separate failed, unsupported, unresolved, infeasible and feasible states. A candidate passes a bound only when the relevant uncertainty interval is inside the permitted side. Preserve a diagnostic archive even if none pass.
3. Minimize worst-case board loss, peak junction temperature, normalized victim disturbance and populated cost. Keep ripple and stress as constraints when limits are given. Compute total loss within each case before maximizing. Store raw R, L, C, coupling, component stresses and the worst-case witness for each metric.
4. Regression cases include an empty feasible set, changing a hard limit, a source resistor dissipating outside the board, nearly tied fronts, memory-limited solves and different worst cases per loss term. An infeasible solution cannot become the selected fallback.
5. Report the exhaustive Pareto set for the enumerated model and declared cases. With unresolved candidates label the front provisional. Continuous optimality and robustness outside sampled cases require separate evidence.

### M6 implementation and control protocol

The [coupon](../../../tools/research/buck/coupon6.py) generates two versions of the same rectangular two-layer research board. Both use 18 µm copper with a 382 µm dielectric, fixed top-layer routing, no fills or drilled holes and the same M5 electrical harness. The straight VIN feed and shared input return are 0.4 mm on `thin` and 0.7 mm on `wide`. The four identical sites C1 through C4 run from source to switch. Each ID encodes that order. Copper, including the full-depth equipotential land faces, stays fixed within each routing. An empty port has zero injected current, retains its copper and eddy paths and has no package or thermal junction. Rebuild the thermal contact network when the occupied set changes.

| Code | Synthetic part allowed in this experiment | Effective C | R at 20 °C | ESL | Incremental cost |
|---|---|---:|---:|---:|---:|
| 0 | Empty | — | — | — | 0 |
| A | Bulk | 6.7 µF | 3 mΩ | 0.65 nH | 5 |
| B | Bypass | 1 µF | 9 mΩ | 0.40 nH | 2 |

The branch models also include frequency-dependent loss cells and the M5 series resistance temperature coefficient. Prices are synthetic integer units. All candidates have the same fixed BOM offset. Neither part is approved for hardware. The [coupon checks](../../../tools/research/buck/rules6.py) require 0.2 mm track width, 0.15 mm copper clearance, 0.25 mm edge setback, nonoverlapping pad envelopes expanded by 0.1 mm, connected nets and independent signed drives. These rules apply only to this fixture and its declared land library. A production design still needs actual component courtyards, masks, fabrication DRC, validated ratings and assembly review.

Each legal candidate runs the 5 W, 3.32 V, 500 kHz CCM study at 11, 13 and 15 V with 25 °C ambient, 40 W/(m² K) cooling and 0.2 mm thermal pitch. Use a common 2.5 mm panel span and two copper depth cells. The screen uses three projection shifts and a 0.2 ns maximum step. The full solve rebuilds hot prism resistance with only populated drives, retains every mode and uses 0.025 ns. Both recompute the periodic orbit and heat feedback. The full pass starts at the screen temperature, with no transferred electrical state or reduced magnetic operator. Require 0.002 K thermal closure and the joint solver's electrical and thermal balances. An additional control starts both tiers from ambient and disables Anderson mixing for full order.

The [optimizer](../../../tools/research/buck/optimize6.py) minimizes worst board W, hottest device °C, worst pickup swing divided by 50 mV and added part cost. Compute board watts within each case as shared copper plus device powers, excluding external wiring and receiver dissipation. Each objective stores its own maximizing corner. Retain actual values, limits, intervals and the hottest reference.

Default experiment ceilings are 125 °C, 15 mV output ripple, 18 V switch peak, 2.4 A choke peak, 1.2/0.8 A input RMS for A/B, 0.5 A output capacitor RMS and 25/10 V input/output dielectric bounds. Guard bands are 0.1 K, 50 µV for ripple, 20 mV for other voltages and 5 mA for currents. The dielectric bound adds DC coupling and period times RMS current divided by capacitance. These are explicit numerical scenario assumptions, not measured tolerance distributions. Crossing an interval boundary is unresolved unless another constraint already proves infeasibility. Only fully feasible records can rank. Missing or duplicate IDs and changed board digests invalidate replay. Failed, unsupported and unresolved records keep the result provisional. A failed fallback cannot win.

From `tools/research/buck` with M5 dependencies and a single BLAS thread, choose unused output paths. The first step writes a diagnostic JSON line for each ID including raw hot R and L matrices, signed coupling, component C and loss cells, RMS currents, switching stress, device powers, temperatures, timing and residuals. The second step replays the records, optionally with `--limits overrides.json` to change the declared numerical limits. Its JSON contains both rankings, witnesses and bound checks. The [independent audit](../../../tools/research/buck/qualify6.py) reconstructs feasibility and objectives from the unprojected records, then compares every feasible pair without the optimizer's running skyline.

```sh
python -B sweep6.py m6.jsonl
python -B optimize6.py m6.jsonl report.json --csv candidates.csv
python -B qualify6.py m6.jsonl --cold
python -B -m unittest discover -v
```

### M6 numerical evidence

The [complete table](buck-m6.csv) includes both frontier flags, every device population, worst-case operating points and rejection reasons. Of 162 IDs, 152 passed the declared numerical constraints. All eight single-B populations exceeded the 0.8 A input capacitor RMS ceiling. Both empty banks were invalid. All 480 populated operating points completed at both tiers. No base-case result was unresolved, unsupported or failed.

The screen and full control agreed on every feasibility decision and the same **27 nondominated designs**. The independent all-pairs audit also recovered these 27. There were no false additions or missed members. This exhausts only the defined finite numerical model. Small objective differences can be much smaller than hardware uncertainty. Keep raw screen results provisional on new experiments and use the full controls for decisions.

| Example on the full front | Worst board loss | Peak device | Pickup swing | Added cost |
|---|---:|---:|---:|---:|
| wide-B0AA, lowest loss | 359.84 mW | 90.46 °C | 66.18 mV | 12 |
| wide-BAAA, coolest | 360.09 mW | 90.42 °C | 68.38 mV | 17 |
| thin-000A, lowest pickup | 376.84 mW | 98.05 °C | 23.26 mV | 5 |
| wide-000A, one bulk near the switch | 363.08 mW | 91.27 °C | 26.04 mV | 5 |
| wide-B00B, minimum-cost tier | 372.85 mW | 92.17 °C | 60.30 mV | 4 |

At nine feasible designs 11 V set worst board loss while 15 V set hottest device. The nominal line set worst pickup for three other designs. With a zero ripple ceiling the verified front was empty. Changing the ceiling to 9.5 or 11 mV produced unresolved intervals and correctly marked the report provisional.

The largest scalar screen error was 0.540% on C4 heat at wide-AAAA, 15 V. Worst device temperature difference was 0.00421 K. The maximum relative errors in worst board watts and pickup were 0.00633% and 0.132%. Both solvers share the same mesh, midpoint formulation and synthetic device data. This audit checks reduction, integration resolution, thermal convergence and ranking, not physical accuracy.

The full sweep took 735.45 s including both tiers, layout setup and archive writing on this host with one BLAS thread. The 480 screen solves summed to 183.75 s, median 0.317 s. The subsequent full checks summed to 548.10 s, median 0.890 s. Of these, 434 closed in one thermal iteration and 46 needed two. These incremental checking times benefit from the preceding screening work.

Separate ambient-start controls at thin-000A / 11 V, wide-AB0B / 13 V and wide-BBBB / 15 V required seven unmixed full iterations each. Median screen and cold full times were 0.289 s and 6.196 s respectively after kernel warmup. Warm and cold full results differed by at most 0.00034% and 0.00019 K. Timings are local observations, including some concurrent regression-test activity during the main batch.

## M6.5a. Numerical integrity and design-loop latency

### M6.5a implementation and gates

Treat the original M6 table as historical. Its open ports left equipotential electrodes on bare copper. That shortcut bypassed part of the path through each empty land. The [corrected experiment](../../../tools/research/buck/coupon6.py) keeps every triangle, demotes each empty land to ordinary finite-conductivity copper, restores the in-plane and through-thickness current unknowns and removes the package and its thermal contact. Populated contacts still use ideal full-depth electrodes. Require the `sheet-v1` boundary tag on solved records. Replay pre-change evidence at commit `9bddd8a5`.

- Reuse the magnetic integral matrix exactly for identical ordered triangles, thickness and depth. Rebuild incidence, losses, projection and contacts for each occupied set. Part substitutions at fixed occupancy share this extraction. For routed edits reuse the thermal factor only if the grid, stack, copper raster, vias, cooling and junction links agree exactly. Always update heat weights.
- In the reduced solve, reuse the physical block of the shooting Jacobian within one operating point. Discard modal coordinates when hot copper rotates the field basis. Use the prior line's temperatures and up to three thermal secants for the first update within one population. Bound the correction and restart cold if acceleration fails.
- Allow two 0.8 ns predictor cycles of thermal iteration. Require a fresh 0.2 ns or finer final orbit and measured closure within 0.0015 K for the accelerated path (0.002 K on cold fallback). The unprojected control uses 0.025 ns and 0.002 K. It receives only temperatures. Check the full mode count for each occupied set.
- Reconstruct the four objectives and all hard decisions independently, including every screen loser. Require identical full and screen fronts, no status differences, less than 1% maximum relative scalar discrepancy and less than 0.02 K device discrepancy. Also rerun three unmixed ambient-start controls. A different mesh is a separate experiment.
- Measure serial latency against the same corrected board with the original Anderson iteration. Time extraction separately. Aspirational budgets are 100 ms per geometry update, 50 ms per screen and 250 ms for a three-line layout. Parallel throughput alone cannot demonstrate these budgets.

Use the M6 commands above with a new archive path. For independent worker processes add `--workers 8` to the sweep and keep each BLAS library single-threaded. Budget one solver workspace per worker. Run the [additional checks](../../../tools/research/buck/audit65.py) separately.

```sh
python -B audit65.py m65.jsonl --timings
python -B audit65.py m65.jsonl
```

### M6.5a numerical evidence

The [corrected 162-ID table](buck-m65.csv) supersedes the M6 table. Both tiers completed all 480 operating points. The independent full-order reconstruction found 145 feasible, 12 infeasible, three unresolved and two invalid. The raw screen matched every status and all **41 eligible front members**. Keep the result provisional.

At 11 V the 0.8 A limit falls inside the ±5 mA interval for wide-0B0B (C4, 803.14 mA), wide-0BB0 (C3, 797.10 mA) and wide-BB00 (C2, 801.56 mA). Across all eight hypothetical eligibility assignments both tiers gave identical fronts of size 41–43. Their intersection has 41 members and their union 44. The optimizer returns this larger review queue separately. An uncertain candidate cannot eliminate another candidate or win selection. Across meshes retain the union of review queues. These checks cover the tested discretizations only.

The largest relative scalar error was 0.5393% on wide-AAAA at 15 V. Maximum temperature difference was 0.00421 K. Maximum relative objective discrepancies were 0.00633% in loss, 0.00452% in peak °C, 0.2721% in pickup and zero in cost. Warm full checks took one thermal iteration at 424 corners and two at 56. The three independent ambient starts each took seven full iterations, median 5.55 s. Their largest discrepancies from the warm controls were 0.00038% and 0.00022 K. These are numerical comparisons within the assumed device and thermal models.

| Serial median on this host | Previous method | Accelerated | Reduction |
|---|---:|---:|---:|
| One screened point | 215 ms | 151 ms | 30% |
| Three lines, extraction already done | 662 ms | 486 ms | 27% |
| Routed geometry update | 1,457 ms | 716 ms | 51% |

The first two rows alternate timing order on six corrected populations after kernel warmup. The third uses five successive M5 return-width edits, including three small enough to leave the thermal network unchanged. Compare against previous incremental assembly with dense QR and fresh thermal factorization. Fresh extraction took 1,773 ms median. Timings varied considerably. The accelerated edit path solves Kirchhoff constraints on a spanning tree, then solves for circulating currents in the remaining independent loops. Compare against dense QR on fresh geometry, including the impedance matrix at 21 frequencies and local AC heat at five. The full controls always use dense QR. The eight-worker control took 300.7 s including setup and writing. This measures batch throughput. All three serial latency goals remain open.

### M6.5a mesh sensitivity

At 0.8 mm maximum panel span the independent full and reduced reruns on six layouts at all three lines preserved the same five-member subset front as 2.5 mm. Maximum full-order changes on this subset were 1.46 mW and 0.158 K. The largest refined screen discrepancy was 0.490%.

Screening **all 160** populated layouts at 0.8 mm exposed changes that the six-layout sample missed. The screen front grew to 42. Full checks confirmed that wide-0BB0 and wide-BB00 cleared the guard at this resolution, and that wide-BABA dominated wide-ABAA. Repeat the sensitive comparisons at 0.65 mm. The signs below are for BABA minus ABAA. Negative favors BABA.

| Span | Full pickup difference | Screen pickup difference | Full C3 RMS on wide-0BB0 at 11 V |
|---|---:|---:|---:|
| 2.5 mm | +17.52 µV | +24.51 µV | 797.10 mA |
| 0.8 mm | −14.09 µV | −1.81 µV | 794.23 mA |
| 0.65 mm | −5.06 µV | +6.31 µV | 797.24 mA |

The 0.65 mm screen therefore keeps an extra member in this pair. The direct rerank retains only wide-BABA. The primary sweep still checks every ID at full order. The refined sweep checks selected cases at full order and cannot certify the whole refined front. The 44-member review queue retains all observed contenders. Neither mesh-independent membership nor a general screen-only pruning rule has been established. **Hold M7** until refinement resolves the sensitive cases or explicit bounds protect decisions across meshes. Keep the synthetic ratings and guard bands unchanged.

```sh
python -B audit65.py m65.jsonl --mesh-screen
python -B audit65.py m65.jsonl --close
```

## M6.5b. Adaptive refinement and uncertainty-aware Pareto ranking

The [adaptive driver](../../../tools/research/buck/adaptive65.py) takes the same finite experiment as M6.5a. It changes the in-plane mesh separately for each candidate. Copper depth, thermal pitch, contact model, converter device data, control settings, input voltages, objectives and numerical rating guards stay fixed. This is candidate-level remeshing. A smaller maximum panel span does not guarantee a nested discretization or monotone improvement.

1. Screen all nonempty banks at 2.5 mm. Revisit every possible Pareto member and every uncertain constraint at 0.8 mm. On each mesh, compute each corner's board loss before choosing its maximum. Track the worst case of every individual upper-limit check, including individual capacitor currents.
2. Form a decision interval for each objective and each check. The first screen uses the pilot allowances below. The second uses the larger of its allowance and the absolute change since the preceding screen. Add the check allowance **outside** the original rating guard. Cost has zero radius. Scale the pickup allowance by the same voltage used for its objective.
3. Only a definitely feasible candidate can eliminate a rival. Require its upper objective endpoints to be no worse than the rival's lower endpoints in all dimensions and strictly better in at least one. Store that witness. Recompute comparisons from scratch after every round, so an earlier loser can re-enter if the witness moves or fails. Uncertain designs cannot win by default.
4. At the 0.65 mm cap, run all three corners of both the screen and unprojected solve for remaining contenders and ambiguous constraints. Keep the hull of the last two screens and the final full result for each objective and guarded limit. Preserve conflicting outcomes. Use full-order values alone for the nominal fine-mesh ranking.
5. Challenge **every** proposed early exit with a fresh 0.65 mm screen. For positive measurements use the fine-screen qualification threshold of 1% relative to the full value. A measurement x gives the interval [x/1.01, x/0.99]. Use ±0.02 K for temperatures and retain all rating guards. These are empirical allowances even on derived values, so the audit checks actual coverage. Reopen comparisons and refine again until no active work remains. Every completed layout gets fine screening. Only the intermediate mesh and full-order work are selective.
6. Report the **review set** of possible members and the **interior** of feasible designs that even an optimistic rival cannot dominate within these boxes. Keep both separate from the nominal finite-mesh front. A full-solve budget counts complete layouts. An exhausted budget leaves a pending queue and suppresses the nominal front. A failed solve aborts the run. Never turn that failure into a dominated or infeasible decision.

| Screen span | Loss | Peak or device temperature | Pickup | Current checks | Voltage checks | Output ripple |
|---|---:|---:|---:|---:|---:|---:|
| 2.5 mm | 3 mW | 0.35 K | 2 mV | 40 mA | 250 mV | 0.5 mV |
| 0.8 mm | 1 mW | 0.10 K | 0.75 mV | 15 mA | 100 mV | 0.2 mV |

These are empirical scheduling allowances chosen before the fine-mesh comparison. They do not bound continuum error. Keep an adaptive-only run provisional. For qualification, [the separate audit](../../../tools/research/buck/verify65b.py) reconstructs constraints, objective values and the all-pairs skyline from all 480 full operating points, including parked candidates. It checks the number of unprojected modes for each occupied set, repeatability, exclusion witnesses, status agreement and the interval ranking independently. Report any fine objective outside a pilot interval. Require identical nominal membership, no lost possible member of the reference front, no incorrect exclusion witness, less than 1% fine-screen scalar discrepancy and less than 0.02 K device discrepancy.

From `tools/research/buck` with the M5 dependencies and one BLAS thread per worker, use fresh paths. Run the two jobs separately for wall-clock comparisons. The adaptive job has no reference file input.

```sh
python -B adaptive65.py adaptive.json --workers 8
python -B sweep6.py full.jsonl --workers 8 --span 0.65
python -B verify65b.py adaptive.json full.jsonl --cold --csv candidates.csv
```

For a limited run add e.g. `--budget 20` to the first command. A budget-limited result with pending cases cannot pass the audit.

### M6.5b numerical evidence

The [162-candidate comparison](buck-m65b.csv) uses the full reference for its numeric objective columns. All 160 nonempty banks ran at 11, 13 and 15 V. At 0.65 mm the unprojected control yields 145 feasible, 12 infeasible, three unresolved and two invalid. **All 41 nominal Pareto IDs matched** the independent all-pairs calculation. No status differed. Every recorded domination witness was valid on the full control.

| Method | Fine full layouts | Fine full corners | Wall time |
|---|---:|---:|---:|
| Fixed 0.65 mm screen then full for every populated bank | 160 | 480 | 432.08 s |
| Selective intermediate mesh and full solves with fine exit checks | 59 | 177 | 271.75 s |

These were separate eight-worker runs with single-threaded BLAS on this host. The reference timing is through the last streamed record. The adaptive timing includes worker shutdown. Both include extraction and the thermal screen used to seed the full solves. The adaptive run used 63.1% fewer full solves and 37.1% less elapsed time (1.59× throughput). Batch timing varies with host load.

The initial policy hit the same nominal front, but a 2.5 mm screen could misestimate pickup by 16.99% on discarded layouts. That comparison motivated the mandatory fine exit check. The revised run screened 160 at 2.5 mm and 72 at 0.8 mm, then solved 54 at full order. Challenging the other 106 reopened five for full order. This is a regression on the same control, not a blind validation on new board families.

- Across the 145 full-feasible layouts the largest adaptive objective discrepancies were 0.00522% in loss, 0.00317% in peak °C, 0.2785% in pickup and zero in cost. All full-feasible objectives and all 160 sets of guarded rating checks fell inside the final empirical intervals.
- The fixed fine screen differed by up to 0.5071% on individual metrics and 0.00397 K on device temperatures. It added wide-ABAA to the nominal front. The adaptive direct comparison retained wide-BABA over wide-ABAA. The latter remains in review because the intervals overlap. All 177 repeated full corner metric vectors matched the reference exactly.
- Four independent unmixed ambient starts at wide-ABAA and wide-BABA at 15 V and wide-0BB0 and wide-0B0B at 11 V differed from the warm full checks by at most 0.000537% and 0.000319 K. The cold pickup comparison favored wide-BABA by 5.06 µV.
- The interval interior contains 26 designs and the review set 47. At 11 V thin-BB00 (C2, 799.60 mA), wide-0B0B (C4, 803.12 mA) and wide-0BB0 (C3, 797.24 mA) overlap the 800 mA limit with its original ±5 mA guard. Across the eight possible assignments of those flags, 41 IDs always survive and 43 appear at least once. The review set covers all of them.

This qualifies the finite reference comparison for the stated coupon and operating points. Keep the guard cases unresolved. Treat the boxes as local empirical evidence. Repeat the independent audit on new geometries before relying on exclusions. The full solver shares the discretization and device assumptions. This experiment does not establish continuum convergence or measured accuracy.

## M7. Geometry optimization and host integration

- Add continuous capacitor translations, trace widths and via positions inside a fixed topology. Derive adjoints for loaded objectives. Compare directional derivatives with centered finite differences over multiple step sizes away from topology changes. Target 1% agreement for significant smooth derivatives.
- Use constrained trust-region updates. Reject overlaps, preserve clearances and re-evaluate the actual objective after snapping, refill and remeshing. Reset gradients after contact or routing changes. Compare against equal-budget random and coordinate search.
- Add discrete orientation, layer, via count and routing alternatives. Explore copper topology only after legal shape edits work. Enforce minimum features and clearances on projected manufacturing polygons. Re-solve after removing slivers and islands.
- Reopen every finalist in KiCad, refill, run independent DRC, re-extract final geometry, and bind results to its hash. Repeat with the surrounding host and nearby victim. Compare isolated, composed and monolithic results. Reject mismatched port order or stale board evidence.

### M7 implementation and scope

The [geometry driver](../../../tools/research/buck/geometry7.py) uses the M6.5b two-layer coupon, 11/13/15 V, 3.32 V at 5 W and synthetic BAAA bank. The four input sites stay populated. Fixing the BOM isolates geometry effects. The reference host is the adjacent terminated P/N victim pair and the common thermal substrate. Assembly uses independent module and victim meshes, reindexes the electrodes and evaluates all self and mutual prism integrals together. Compare against one extraction of the saved board. In the isolated control, zero only the cross-partition magnetic block. The receiver and substrate remain in place. Shared electrical nets across partitions require a monolithic solve.

- Vary C4 position from 7.75 to 8.25 mm, feed and return width from 0.40 to 0.74 mm and return position from 0.35 to 1.05 mm. Snap trials to 10 µm. The discrete family includes top-only, bottom, parallel top and bottom, doubled bottom returns and a quarter-turn bank variant with relocated adjacent parts. Use 0.60 mm vias with a 0.30 mm drill. Add one synthetic cost unit per via to the fixed 17-unit input BOM.
- Generate copper from connected track, pad and via primitives. Reject overlaps, detached islands, narrow necks, undersized tracks or insufficient clearance before simulation. This family has no zone fills. No automatic repair of arbitrary pours or removal of slivers is attempted. The [control](../../../tools/research/buck/control7.py) asks KiCad to refill, save and check each board. Use the saved bytes for all fields and bind the ordered port contract and SHA-256 to the evidence. A board change invalidates the run.
- The [loaded AC adjoint](../../../tools/research/buck/adjoint7.py) proposes directions at 5 MHz with a 1 V source, a 45 mΩ and 2 nH harness, 50 Ω pickup termination, dispersive capacitor models and a 40 mΩ and 4.7 µH choke load. For A x = b and dJ = Re(gᴴ dx), solve Aᴴ λ = g. Then dJ = −Re(λᴴ dA x). Use input conductance and squared pickup voltage. Centered operator perturbations estimate dA on a fixed local triangle stencil. Translate the paired via seams together. Check the loaded derivatives against centered objective differences along the three axes and two mixed directions. This is a hybrid sensitivity calculation. It does not differentiate the nonlinear switching cycle or the thermal fixed point.
- The [search](../../../tools/research/buck/search7.py) projects a scaled descent step into the feasible box and varies its radius after acceptance or rejection. Poll coordinates if the stencil changes or a step fails. Discard the local model after an accepted move. Rebuild and solve every actual trial. Compare with seeded random and coordinate searches at seven unique proposals each including a shared starting board. The preference score is 100 times board watts plus 0.2 times peak °C plus normalized pickup plus 0.05 times cost. Use this only for exploration. The [ranking](../../../tools/research/buck/rank7.py) keeps all four objectives separate.
- [Audit](../../../tools/research/buck/verify7.py) the complete union of proposals, including screen losers, on both 0.9 and 0.65 mm meshes. As in M6.5b the 0.2 ns screen seeds only temperatures for the 0.025 ns unprojected solve. Use the fine monolithic values for nominal decisions. Compute review and interior sets over both meshes and tiers. Reject missing corners, unbalanced solutions, stale boards, port mismatches and incomplete trials. The current audit requires all cases in this finite comparison to pass the rating guards.

Use the M6 dependencies with one BLAS thread per worker and KiCad CLI 10.0.9 on PATH or in `HASLAM_KICAD_CLI`. From `tools/research/buck` choose a new output directory. An interrupted search can resume with `--resume` while the same model and options remain in effect.

```sh
python -B adjoint7.py
python -B search7.py trial
python -B search7.py trial --control --workers 5
python -B verify7.py trial --run fine --workers 5
python -B verify7.py trial --fine --run host --workers 5
python -B rank7.py trial candidates.csv
python -B release7.py trial evidence.zip
```

The [exporter](../../../tools/research/buck/release7.py) reopens the saved boards, repeats KiCad DRC with all track errors, rejects any reported violations or unconnected items and omits local preferences. To replay an unpacked archive use `python -B verify7.py trial --fine --hosts`. These are synthetic numerical coupons without a production footprint library, schematic parity or manufacturing release.

### M7 numerical evidence

The [trial ledger](buck-m7.csv) covers 23 distinct KiCad boards and 69 line cases at each resolution. All boards passed the independent saved-board DRC with no reported violations or unconnected items. All passed the M6.5b numerical guards. The control checks all trial IDs with the direct solver. This verifies a finite search result without assuming screen-only pruning is safe.

| Panel span | Screen front | Full front | Maximum relative metric error | Maximum device difference |
|---|---:|---:|---:|---:|
| 0.90 mm | 10 | 10 | 0.472% | 0.00358 K |
| 0.65 mm | 9 | 9 | 0.453% | 0.00342 K |

The ID sets agree within each row. Changing mesh shifted some direct scalar metrics by up to 3.45% and temperatures by 0.0596 K. The finer front dropped g016. The interval review retains 10 IDs, with eight in its interior. Only g006 and g016 were outside that interior among the review IDs. Do not infer mesh convergence from agreement between tiers.

All 10 review designs were re-extracted and solved at 0.65 mm in isolated, composed and monolithic configurations. The isolated control produced less than 9 × 10⁻¹⁵ V of pickup. Composed worst-line pickup ranged from 54.86 to 61.61 mV. Relative electrical differences between composed and monolithic full runs stayed below 5.70 × 10⁻⁷, with at most 0.000037 K device difference. The replay checks relative metrics and absolute K separately, allowing 10⁻⁵ and twice the 0.002 K closure tolerance respectively.

The smooth derivative tests passed the 1% criterion at the starting board with 0.1 and 0.2 µm probes, and at x = 8.05 mm with 0.2 and 0.8 µm probes. At the starting board a 0.8 µm x probe instead changed the pickup derivative by 6.24%. The adjoint is local and depends on the discrete stencil and operator. The AC proposal is not a verified gradient of the switched, thermally converged objectives.

| Seven-board search | Best fine score, lower wins | ID |
|---|---:|---|
| AC-guided trust region | 57.4486 | g005 |
| Seeded random | 57.1040 | g011 |
| Coordinate | 56.9922 | g017 |

The comparison fixes board evaluations. AC probes add field work. Coordinate search won this trial. The separate four-board topology check produced the lowest score, 55.9485 for g021. Its doubled bottom return used four vias and yielded 356.97 mW, 89.87 °C and 61.40 mV worst pickup. The two-via starting board g000 gave 371.34 mW, 90.87 °C and 61.93 mV. These synthetic values support retaining discrete routing alternatives. They do not demonstrate global optimality or hardware performance.

For serial replay of the default ledger run `python -B verify7.py trial --serial`. Across g000, g019 and g021 after kernel warmup the nine paired fine-mesh corners had median screen time 0.257 s and median subsequent full time 5.094 s. Their full metrics and temperatures reproduced exactly. Setup took 1.04–2.59 s per board. These medians exclude setup, KiCad, derivative work and search overhead. Do not use the interrupted search wall clock as a benchmark. Keep M8 separate until physical coupons, calibrated models and the validation protocol are ready.

## M7.5. Joint sizing and switching sensitivity

Before physical qualification, vary the return route, via position, bottom width, rail width, feed width and C4 position together. Keep the M7 BAAA population, board outline, connector model and cost weights. The [finite neighborhood](../../../tools/research/buck/optimize75.py) has two repeat controls and eleven proposals. Eight additional boards repeat four designs with the same differential pair translated +0.8 or −1.2 mm. Compare designs within a fixed host. Take componentwise maxima across hosts only for the four repeated designs.

The [switching adjoint](../../../tools/research/buck/shoot75.py) eliminates a redundant output current by KCL. It differences one period with respect to initial state and duty, includes mean output regulation and solves the transposed system for onboard loss and peak-to-peak victim voltage. A candidate field uses aligned relaxation coordinates and one residual correction. A mode count change triggers a fresh periodic solve, as happened on the front-only return. The proposal uses 15 V, a 0.90 mm mesh, frozen component temperatures and mean copper temperature. It omits the temperature objective. It can order work but cannot exclude candidates.

Differencing across an integer time subdivision spoiled the original 0.2 ns sensitivity test. Use 0.19973 ns for proposals, check each interval's subdivision count and shrink duty probes or reject a changed grid. The screen and full controls retain their existing time steps. Independent periodic re-solves on the anchor used two perturbation scales for each of R, L, relaxation times and modal factors. Maximum scaled disagreement was below 0.005% with a denominator floor of 0.0001 times the base objective. This checks local electrical derivatives at frozen temperatures. Geometry changes, active peak changes and thermal feedback still need direct controls.

### M7.5 numerical evidence

The [ledger](buck-m75.csv) records 21 saved boards. All passed a second KiCad DRC without violations or disconnected items. The full monolithic 0.65 mm controls covered 11, 13 and 15 V. Independent reconstruction of constraints and objectives and all-pairs dominance agreed with the full rankings. Maximum incremental composed screen discrepancy across 63 cases was 0.468% in period metrics and 0.00352 K in device temperatures. Screen and full fronts agreed by ID on all three hosts, with 8 of 13 nominal and 3 of 4 each at the other distances. Seven nominal IDs were certain under the paired screen/full intervals. Retain double for review. These intervals omit mesh convergence and component uncertainty.

| Nominal layout | Loss (mW) | Peak (°C) | Pickup (mV pp) | Vias |
|---|---:|---:|---:|---:|
| M7 g021 repeat | 356.97 | 89.87 | 61.40 | 4 |
| Balanced | 347.25 | 89.19 | 60.84 | 2 |
| Quiet | 350.17 | 89.57 | 57.07 | 2 |
| Power | 343.14 | 88.75 | 69.81 | 2 |

Balanced uses C4 x = 7.75 mm, feed width 0.56 mm, via x = 1.00 mm, 1.15 mm lower return and 0.78 mm rails with parallel returns. It beat the incumbent on every objective at all three placements. Moving the pair closer raised its pickup to 118.93 mV pp. Quiet, balanced and power remain on the worst-host front. The combined nominal full front retains g007, g009 and g019 from M7 alongside all eight new nominal front members.

The proposal ranked power first, which the exhaustive control confirmed with score 54.4096. Ordering took 12.10 s including setup under concurrent load. No search wall-time advantage is established. In a separate serial paired benchmark excluding the unchanged warmup board, five geometry changes took 8.72 s fresh versus 4.44 s incremental for setup and 11.86 s versus 7.57 s including all three screen voltages. Reuse matches prism interactions and thermal overlaps, reuses identical thermal systems and uses the cycle-space field solve. Relative metric differences against fresh screens stayed below 0.00019% and temperatures within 0.00009 K. Timings exclude KiCad, proposal generation and full confirmation.

From the buck tools directory run `python -B optimize75.py trial75 --archive control.zip` with the M7 dependencies. Use `--replay` with an unpacked trial to repeat DRC, binding and ranking checks on stored solver outputs. The earlier M7 ledger supplies historical objectives. Results are finite synthetic coupon comparisons. Physical performance and global optimality remain unverified.

## M8. Physical qualification

Design coupons during M1 and capture measurement plans before inspecting predictions. Reserve independent geometries and at least one complete layout for blind validation. Use four-wire DC measurements, de-embedded impedance and transfer measurements, and identical source, load and probe fixtures. Log instrument settings, bandwidth, ambient, lot, stack measurements and uncertainty.

| Holdout | Initial comparison target |
|---|---|
| Rotated traces, return spacing, via pair and plane discontinuity | 5% DC R and loop L, 10% meaningful C and mutual terms |
| Mounted capacitor network and loaded transfer | 5% resonance frequency and 3 dB significant transfer magnitude. Check phase and absolute victim voltage separately |
| Converter controls and optimized alternatives | 10% board loss and 5 °C temperature rise error. Check ripple and stress against declared limits including uncertainty |
| Ranking | Report pair counts, confidence intervals and reversals outside measurement uncertainty. A single winner pair cannot establish population accuracy |

Compare a human layout, current main and generated alternatives under the same constraints. Include real component spread and multiple specimens. Separate calibration data from blind runs. Record failure causes and repeat on new holdouts after recalibration. Numerical convergence alone grants no hardware qualification.

### M8a. Passive coupon preparation

Run `python -B coupons8.py M8a-passive` from the buck research directory with the M7 KiCad environment and a fresh destination. The [generator](../../../tools/research/buck/coupons8.py) saves and reopens each board, checks DRC, verifies filled plane area and imports the signed loop into the field mesh without calculating electrical predictions. Use the resulting ZIP for review. Preserve the exact board files because regenerating KiCad IDs can change their hashes.

The [bench protocol](../../../tools/research/buck/protocol.md) reserves straight and solid-plane controls for calibration. Four new holdouts vary rotation, return separation, a via pair and an angled copper notch. The six saved boards passed DRC and mesh import. Three specimens per geometry and measurements of loop DC resistance and series inductance at 1 and 10 MHz give 54 planned records. These counts and frequencies are initial experiment choices. Review the actual stack, fixture, contact model, excitation and uncertainty budget before freezing predictions.

The [comparison tool](../../../tools/research/buck/bench8.py) separates calibration and blind CSVs and hashes the evaluator, board manifest, protocol, model and predictions. Store the commitment independently before revealing captures. Synthetic tests exercise current reversal, conversion from reactance, 5% interval decisions, missing and duplicate rows and changed evidence. No bench readings have been collected. DRC and a passing parser test do not authorize fabrication or qualify a model.

Remaining work includes capacitance and mutual controls, mounted banks and loaded transfer, independent complete converter holdouts, human and main baselines, component lots and uncertainty-aware ranking. M7.5 layouts already have visible predictions and can only serve as known comparisons.

### M8b. Independent numerical comparisons

Use separate synthetic problems to preserve the M8a holdouts. Run `python -B qualify8.py --csv sweep.csv` from the buck research directory with single-thread BLAS and NGSPICE pointing to ngspice. The [driver](../../../tools/research/buck/qualify8.py) prints matrices and maximum errors as JSON. The optional CSV contains complex input and victim voltages for a unit AC current. These tests establish cross-method agreement only.

**Electrostatics.** The [independent volume solver](../../../tools/research/buck/volume8.py) discretizes Laplace's equation in a grounded box with nonuniform nodal control volumes. It diagonalizes the three one-dimensional operators and restricts the inverse to the sheet nodes. Even and odd excitations reconstruct both columns of the Maxwell matrix. This method assumes reflection symmetry and a dielectric varying only with height. It shares no image expansion, panel quadrature or mesher with the M1 boundary-element calculation.

The electrodes are ideal 4 × 0.6 mm sheets separated vertically by 0.4 mm or laterally by a 0.4 mm edge gap. The slab case places the two sheets on opposite faces of an infinite 0.4 mm dielectric with relative permittivity 4.2 and air outside. Compare every signed entry with a 1% gate. Refine panel grids from 36 × 12 to 48 × 16 and volume grading from 16 to 20 at 192 mm box half-width. Then double the half-width. Entries below are mutual coefficients in fF and maximum relative changes across the matrix.

| Geometry | Panel C12 | Volume C12 | Panel refinement | Volume refinement | Box change | Final difference |
|---|---:|---:|---:|---:|---:|---:|
| Broadside in vacuum | −79.088 | −79.548 | 0.239% | 0.154% | 0.057% | 0.578% |
| Coplanar in vacuum | −43.236 | −43.545 | 0.310% | 0.199% | 0.132% | 0.711% |
| Broadside on slab | −298.856 | −300.799 | 0.244% | 0.167% | 0.031% | 0.646% |

**Magnetic and circuit checks.** Reuse the M4 four-bar geometry and its [independent volume integral](../../../tools/research/buck/depth_reference.py). Sweep 101 logarithmic samples from 10 kHz through 1 GHz. Refine production cross sections from 24 × 12 to 32 × 16 and independent ones from 28 × 14 to 40 × 20. Maximum complex impedance changes were 0.0229% and 0.0154% respectively. Final complex entry disagreement was 0.0134% and self resistance differed by at most 0.133%. A ten-shift reduction changed the full field impedance by at most 0.00097%.

An ngspice 41 AC deck realizes the reduced two-port using coupled inductors and reciprocal controlled sources driving parallel RL branches. Check input and signed victim voltages against direct termination of the independent field matrix. Maximum complex relative differences use the magnitude of the complex error divided by reference magnitude.

| Victim termination | Worst relative voltage difference | Maximum victim phase error | Maximum victim error at 1 A |
|---|---:|---:|---:|
| 0.1 Ω | 0.0176% | 0.00275° | 0.84 µV |
| 5 Ω | 0.0166% | 0.00372° | 36.93 µV |
| 50 Ω | 0.0128% | 0.00197° | 41.25 µV |

The ngspice realization alone matched the reduced model within 1.4 × 10⁻¹¹ relative. Gates are 10⁻⁷ for circuit realization, 0.1% for reduction, 1% for field and loaded response and 0.5° for victim phase. Both magnetic methods assume longitudinally uniform conduction and neglect wave propagation. Capacitance is checked separately. These results cannot set an RF operating limit. The [openEMS control](#m8b-openems-comparison) adds a separate propagation check on a broadside sheet pair. M8a and converter hardware qualification remain separate gates.

### M8b openEMS comparison

Run `python -B wave8.py trial-wave` in the buck tools directory with the research dependencies, single-thread BLAS and OPENEMS_BIN pointing to the [openEMS 0.37.0 executable](https://github.com/thliebig/openEMS-Project/releases/tag/v0.37.0). The [driver](../../../tools/research/buck/wave8.py) writes XML directly and calls the CLI with two threads. Use a fresh destination. Add `--replay` to recompute the [signed sweep](buck-m8b-wave.csv) and summary from the five saved runs. Replay checks the XML, solver logs, time bases, incident spectrum, receiver mismatch and power. The openEMS executable is only required to generate traces.

Use the M8b vacuum pair with two perfectly conducting 4 × 0.6 mm sheets separated by 0.4 mm. Full-width vertical lumped ports bridge the gap at both ends, with reference planes at x = ±2 mm. Excite the left port with a Gaussian pulse and terminate both ports in 150 Ω. Follow the [openEMS lumped port convention](https://github.com/thliebig/openEMS/blob/master/matlab/AddLumpedPort.m) for voltage and current orientation. Transform each trace at its own timestamps to retain the half-step current offset. Symmetry and reciprocity give the even and odd admittances from the sums and differences of the two port currents divided by the corresponding voltages. Convert those to S11 and S21 at 150 Ω. This single-excitation reconstruction requires a symmetric structure.

The M1 sheet matrix gives 102.42 fF differential capacitance. The high-frequency inductance term of the prism model gives 1.761 nH along the plates and 0.176 nH for the two orthogonal end currents together. A 1 µm numerical thickness approximates the conducting sheet. The comparison uses the lossless limit only and never extrapolates the calibrated copper loss spectrum. Use the same extracted elements without fitting for a symmetric lumped π circuit and a uniform lossless line with half the end inductance at each port. The line approximation distributes all extracted capacitance, including fringing, over the 4 mm length.

| Check | Maximum absolute complex S change | Maximum S21 phase change |
|---|---:|---:|
| 100 to 50 µm local mesh | 0.039543 | 0.612° |
| 50 to 33.33 µm local mesh | 0.013354 | 0.203° |
| Increase air margin parameter from 4 to 7 mm at 50 µm | 0.000015 | 0.000158° |
| Double record length at 100 µm | 0.00000111 | 0.000047° |

The grid expands outside the plates with eight PML cells per face. All runs hit their step budgets before the −60 dB energy criterion. The nominal record is about 404 ps. Boundary and duration tests use cheaper grids. Refinement still shifts the apparent differential capacitance at 500 MHz from 112.18 to 108.75 to 107.62 fF. The finest value is 5.1% above the isolated sheet calculation. At the same frequency the apparent inductance is 1.916 nH. Both are finite-frequency port quantities and include launch and grid effects.

Use 40 samples spaced 0.5 GHz from 0.5 to 20 GHz. Require absolute change below 0.02 on the final mesh refinement, 0.005 each for boundary and duration and less than 1° phase change per check. For each frequency add the three observed changes to the model discrepancy and require less than 0.05 absolute complex error on both scattering coefficients and 3° transmission phase error. This empirical allowance is not a rigorous error bound. Stop at the first failed sample.

| Model | Last consecutive passing sample | First failed sample | Worst absolute S error at 1 GHz |
|---|---:|---:|---:|
| Lumped π | 6.5 GHz | 7 GHz | 0.00296 |
| Distributed | 19 GHz | 19.5 GHz | 0.00287 |

These are coupon-specific results. The comparison excludes dielectric and copper losses, vias, slots, asymmetry and switching devices. It leaves the buck solver's production limits unchanged. More geometries and physical measurements remain necessary.

### M8b lossy laminate builds

Run `python -B build8.py build-trial` with the openEMS environment above. Add `--replay` to use saved XML and traces while recalculating the field models. Run `python -B stack8.py build-trial/boards` with the KiCad environment to emit and reopen the [review boards](../../../tools/research/buck/stack8.py). Use a fresh board directory. The [comparison](../../../tools/research/buck/build8.py) and KiCad files share nominal build definitions. KiCad stores the 1 GHz table entries. The solver uses a dispersive fit. These coupons are separate from the M8a blind set.

| Build | Nominal construction | Core | Copper per side | Total | Dk / Df at 1 GHz |
|---|---|---:|---:|---:|---:|
| fr | FR408HR 3×1652, 45% resin | 406 µm | 18 µm | 442 µm | 3.91 / 0.008 |
| hr | 370HR 2×7628, 46% resin | 406 µm | 35 µm | 476 µm | 4.28 / 0.018 |
| thin | 370HR 2×1652, 51% resin | 305 µm | 35 µm | 375 µm | 4.17 / 0.019 |

Use the core rows in Isola’s [FR408HR table, revision H](https://www.isola-group.com/wp-content/uploads/data-sheets/fr408hr-laminate-and-prepreg__Dk_Df_Tables.pdf) and [370HR table, revision I](https://www.isola-group.com/wp-content/uploads/data-sheets/370hr-laminate-prepreg__Dk_Df_Tables.pdf). Copper thickness is an experiment choice. Each comparison changes multiple properties. Fit nonnegative Debye strengths to complex permittivity at 0.1, 0.5, 1, 2, 5 and 10 GHz. The maximum relative discrepancies from the input tables are 0.785% for Dk and 6.57% for Df. Only compare the 20 samples from 0.5 through 10 GHz. The fit has no measured support above that band.

Each board has a 10 × 6 mm core with 4 × 0.6 mm centered broadside electrodes. openEMS uses finite conducting sheets with smooth copper resistivity 1.72 × 10⁻⁸ Ω m and a finite Debye core in air. Keep 150 Ω vertical ports at the electrode ends. Review boards have exposed pads and no modeled launch hardware. They passed KiCad DRC and dimensional checks. Confirm the actual finished copper, dielectric, roughness, weave, mask, surface finish and fixture before correlating hardware. The fixture model excludes those process details, vias and connector parasitics.

The reduced model uses a laterally infinite slab, linearizing sheet capacitance at the mean real permittivity with a ±0.15 stencil. The admittance includes dielectric conductance. Use the lossless plate and end limits from the magnetic model and add the excess copper impedance of a 1 mm local magnetic section scaled by length. Resolve skin and proximity effects using the defined foil thickness. The magnetic section uses the free-space kernel. Distributed propagation enters through the complex series impedance and shunt admittance. The lumped π and distributed predictions share these elements.

Two meshes per build use nominal central steps of 66.7 and 50 µm with cell counts rounded to hit the electrodes. A larger air margin, doubled duration and separate ideal-metal and lossless-dielectric controls use the coarser hr mesh. Compare the lossless core only at 1 GHz where its real permittivity matches. At that frequency removing copper loss changes insertion loss by 0.00231 dB and removing dielectric loss changes it by 0.02325 dB. These differences include mismatch. All ten runs reached their step limits. Treat the hr boundary and duration changes as shared sensitivity allowances. They do not bound the other builds. Apply the preceding scattering and phase criteria, plus separate 1% capacitance and 10% resistance sensitivity checks.

| Build | Lumped π through | Distributed through | Max distributed S error | Max phase error | Max insertion loss difference |
|---|---:|---:|---:|---:|---:|
| fr | 3 GHz | 10 GHz | 0.03141 | 1.692° | 0.159 dB |
| hr | 3 GHz | 10 GHz | 0.03203 | 1.814° | 0.175 dB |
| thin | 3 GHz | 10 GHz | 0.03094 | 1.513° | 0.223 dB |

The first exploratory 100 µm FR408HR sweep to 20 GHz exceeded the 0.02 receiver reflection gate. The reported suite uses the two finer meshes and only the material data band. Mesh refinement changed complex S by at most 0.00961. Enlarging the air margin changed S by less than 0.000001 and doubling duration by 0.000406. Changing the panel grid from 24 × 8 to 36 × 12 changed complex capacitance by at most 0.64%. Copper resistance changed by up to 3.82% between 32 × 28 and 36 × 32 cross sections and 4.89% for 0.7 versus 1 mm local sections at 28 × 24.

The [signed sweep](buck-m8b-materials.csv) includes separate complex predicted and openEMS coefficients, model R, G and C, mesh differences, total allowances and individual sample decisions. The intervals above end at the first failing sample. A pass at 10 GHz means the sweep ended there. This comparison does not qualify loss partition, thermal accuracy or general PCB bandwidth. Production limits are unchanged.

### M8b routed loop controls

Run `python -B routes8.py routes --benchmark` from the buck tools directory with a fresh destination, single-thread BLAS and the same openEMS environment. The [routing driver](../../../tools/research/buck/routes8.py) invokes the CLI with two threads. Use `--replay` on saved traces to recompute PEEC and the comparisons without rerunning openEMS. The optional benchmark requires new timing directories. All dimensions below are in mm.

**Fixtures.** Keep the M8a holdouts separate. Measure the input impedance of a shorted loop using one active lumped port and a far return. Analyze five frequencies from 100 MHz to 1 GHz. Report effective L as Im(Z)/(2πf) and resistance as Re(Z). The loaded transfer is the complex voltage at a 50 Ω receiver divided by the drive current, including sign. This does not assume a symmetric two-port.

* A 0.8 wide top trace runs from x = −2 to 2 above a finite 4.4 × 3.2 return. A plated return at x = 1.6 closes the loop. The slot cuts the bottom edge at an angle, terminating at y = 0.8 beyond the trace center. The transition uses two signal vias at x = ±0.8, a bottom tongue inside a plane clearance and a return at x = 1.8. The first transition drawing placed that return tangent to the clearance. The barrel containment check rejected it before comparison.
* Two traces at 1.2 center spacing share the return plane. Drive the second port separately for a reciprocity check. The four synthetic fixtures use the FR408HR dispersion above, a 0.406 core and 18 µm copper.
* Import the [balanced M7.5 board](../../../tools/research/buck/balanced8.kicad_pcb) and verify the ledger hash with original KiCad line endings. Use all tracks, lands, vias and the adjacent pair. Retain the original 0.382 core and 18 µm foil. A nominal Dk of 4.2 and a constant dielectric conductivity matching Df 0.02 at 500 MHz approximate the board file. For each input loop drive across U1 VIN/GND and bridge just C1 or C4. For the output loop drive U1 GND/SW and bridge L1 and C6. The other parts are open. These AC measurements isolate routed paths on a synthetic buck board. They exclude the package, switches, control, actual passives and their operating waveforms.

**Methods.** openEMS uses finite-conductivity sheet polygons, staircased edges, ideal solid via cylinders and eight absorbing cells per face. The PEEC calculation uses a geometry-native triangle mesh, 20 µm barrel plating, two copper depth cells and a separate current strip closing the launch with a 1 µm separation at each terminal. The field prediction omits dielectric displacement and propagation. Both methods share geometry and drive conventions, with separate discretization and solvers. No fitting to openEMS.

Compare nominal 0.2 and 0.1 local FDTD grids, adding a 0.0667 grid for slot, transition and coupling. PEEC panel spans are 0.34 and 0.28 for synthetic fixtures and 0.47 and 0.42 on the larger buck board. Reduce time truncation error on C1 and the output loop by doubling the record, narrowing the excitation from 30 to 10 GHz and increasing the source resistance from 50 to 200 Ω on both meshes. The original short launches produced nonphysical negative apparent resistance. Keep the original launch on the short C4 path, whose alternative launch also gave negative resistance at some frequencies. All final runs hit step limits before the −70 dB criterion. Check sensitivity to tapering the last 35% of the record. Real-part accuracy remains unresolved.

**Interpretation.** A provisional L pass requires positive final input resistance and at most 5% each for model discrepancy, both last mesh changes and taper sensitivity. These are separate checks without a guaranteed combined error bound. Compare signed transfer against 10% with the same relative threshold for both mesh changes. Use the [frequency ledger](buck-m8b-routes.csv) to inspect real and imaginary parts before applying these results. The production solver and its validity limits are unchanged.

| Loop | PEEC nH at 500 MHz | openEMS nH at 500 MHz | Max L difference | Last FDTD change | Last PEEC change | L screen |
|---|---:|---:|---:|---:|---:|---|
| Plane | 1.161 | 1.178 | 1.99% | 3.66% | 1.54% | Pass |
| Angled slot | 1.819 | 1.783 | 2.49% | 1.52% | 0.32% | Pass |
| Via transition | 2.740 | 2.669 | 3.21% | 1.92% | 1.65% | Pass |
| Coupled drive | 1.159 | 1.188 | 2.92% | 0.42% | 1.68% | Pass |
| U1 to C1 | 6.813 | 6.743 | 1.05% | 4.18% | 2.38% | Pass |
| U1 to C4 | 2.241 | 2.362 | 5.40% | 5.76% | 4.56% | Review |
| U1 via L1 to C6 | 10.251 | 10.221 | 2.62% | 0.36% | 2.30% | Pass |

The slot duration and boundary changes were 0.046% and 0.025% in complex input impedance. Reversing the coupled drive changed loaded transfer by 0.000225%. PEEC transfer differed by up to 8.18% and 0.663°, with 3.03% FDTD and 2.36% PEEC mesh changes. The short C4 loop exceeded both the L discrepancy and FDTD mesh gates. No conclusion about hardware follows from these screens.

On a fixed 0.65 mm plane mesh, 2, 4 and 8 depth cells gave 10.76, 24.81 and 32.37 mΩ at 1 GHz versus 40.00 mΩ for openEMS. Even at eight cells the discrepancy was 19%. Some buck reference resistance values are also sensitive to the probe window. Keep loss and thermal ranking outside the verified scope.

**Speed.** After the concurrent sweeps, rerun each openEMS case once and PEEC three times serially. Compare wall time including mesh setup, simulation and readout of five frequencies, excluding common geometry preparation. PEEC uses a single BLAS thread after library warmup. The openEMS clock includes launching its two-thread CLI. Reruns reproduced the saved responses. These compare specified meshes, without establishing equal error or universal speed ratios.

| Case | FDTD grid / PEEC span mm | openEMS s | PEEC median s | Ratio |
|---|---|---:|---:|---:|
| Plane | 0.1 / 0.28 | 23.87 | 1.62 | 14.73× |
| Coupled | 0.1 / 0.28 | 23.97 | 2.70 | 8.88× |
| C4 | 0.2 / 0.42 | 16.25 | 2.33 | 6.96× |

The timed coupled and C4 meshes are coarser than the final openEMS references. Only use these times for sizing the research workflow.

### M8b. Adaptive broadband conductor loss

**Decision.** Hold M8c. Use this path as a research control. Keep it out of production ranking, thermal sign-off and RF claims. The two-cell copper model loses frequency dependence as its depth cells saturate. The new calculation removes that particular error. Independent comparisons still expose material uncertainty in absolute resistance.

**Implementation.** [loss8.py](../../../tools/research/buck/loss8.py) reuses the grounded prism constraints and circulation basis. Each copper triangle has a conserved total sheet current K. The estimated difference D between its two surface currents is twice the surface normal crossed with the mean H field. Integrate Biot–Savart exactly over each other constant-current source triangle using its signed solid angle and edge integrals. Test at the target centroid. The tangential principal value vanishes for coplanar sources. This is a thin-foil approximation near folds, contacts and edges. It omits explicit edge sidewalls and transverse diffusion.

Use the two limiting currents (K ± D)/2 on opposite surfaces to calculate external magnetic energy, with a separate autocorrelation integral for coincident footprints. Require positive magnetic energy. Represent internal diffusion analytically for each local sheet resistance Rs and thickness t. For x² = jωμ₀t/(4Rs), the even and odd impedances per square are Rs x coth(x) and Rs x tanh(x). Apply these to the respective area integrals of |K|² and |D|². Include the magnetic field of the ideal launch and exclude its dissipation. Include the 20 µm barrel wall. Solve the coupled circulation equations anew at each frequency. Verify summed face heat at 1 A RMS against real input power after subtracting |Vreceiver|²/50 for the coupled case. Test reciprocity, positive loss, exact panel integration against Gaussian quadrature and warm versus fresh matrix assembly.

**Adaptation.** Start at 0.5 mm, rank faces by their largest fraction of dissipated power across the five frequencies, mark 20% of the cumulative score with 12–40 faces per step and subdivide conformingly. Reuse unchanged magnetic interactions. Require at least four refinements and two successive ≤4% changes in resistance at every frequency. Stop at 12 solves or the memory guard with an unresolved result. Freeze the prediction before taking an extra refinement. Repeat the entire solve with a 0.65 mm seed. Changes are empirical indicators with no rigorous error bound.

**Reference.** The [openEMS conducting-sheet operator](https://github.com/thliebig/openEMS/blob/master/FDTD/extensions/operator_ext_conductingsheet.cpp#L188-L249) selects [coefficients](https://github.com/thliebig/openEMS/blob/master/FDTD/extensions/cond_sheet_parameter.h) using the simulation bandwidth. Run openEMS 0.37.0 with a 1 GHz Gaussian, oversampling 40, 50 Ω synthetic and 200 Ω buck launches. Retain the seven geometries and materials above. Compare nominal 0.2 and 0.1 mm grids at 100, 250, 500, 750 and 1000 MHz, recording 9600 and 19200 steps respectively. Use actual staggered time stamps. Repeat the Fourier sums with a cosine taper on the last 15%, after excitation. Check geometry, launch, trace length, receiver and warnings on readback. These records end before the −70 dB target. The prior wideband launches also differed in duration and sometimes source resistance. The comparison does not isolate bandwidth alone.

openEMS measures total input loss including dielectric and radiation effects and treats via cylinders as perfect conductors. A scalar sheet and a plated wall with two-sided proximity loss describe different physical systems. No loss coefficient was fitted to the FDTD response. The buck cases are bridged passive paths on the balanced board. They do not include the active IC or installed component losses.

**Independent numerical controls.** For 18 and 20 µm copper, solve the one-dimensional magnetic diffusion equation with finite differences and recover complex power from surface derivatives. Test both symmetries at 500 kHz, 10 MHz, the five routing frequencies and 3 GHz. With 256, 512, 1024 and 2048 depth cells the worst relative discrepancies over resistance and complex impedance are 0.302%, 0.0771%, 0.0195% and 0.00490%. A second control uses opposing 4 × 0.8 mm foils, 18 µm thick and 0.406 mm apart. Independently resolve width and thickness with graded longitudinal volume filaments and full end electrodes. The 64 × 32 and 96 × 40 volume grids agree within 0.04%. The adaptive surface calculation gives 16.49–55.90 mΩ versus 20.40–65.00 mΩ on the finest volume grid. The 14–19% shortfall survives the local stopping test. At a 1% refinement target the last successful mesh had 2162 triangles and gave 17.99–64.31 mΩ. The next refinement exceeded the 4 GiB budget estimate. The remaining discrepancy ranges from 1.1% at 1 GHz to 11.8% at 100 MHz. The filament control assumes longitudinally uniform current. It cannot validate corners or contact spreading.

**Checks.** [Frequency data](buck-m8b-loss.csv) compare both the preceding two-depth-cell calculation and this solver against the same new fine openEMS result. Percentages are maxima over the band. The provisional model check requires both seeds to pass the extra refinement and agree within 5%. The reference check requires ≤10% grid change and ≤5% taper sensitivity. The comparison check requires ≤15% resistance disagreement. These are separate diagnostics. None substitutes for a fabricated coupon.

**Refinement stress test.** Run separately at a 1% target for up to 14 solves, plus the extra check when applicable. The tight column is the change from the standard prediction to the tighter prediction or the last available estimate if the solver ran out of resources. The tight check requires the 1% run to pass its extra refinement and agree with the standard prediction within 5%. A local `stable` result still needs the independent checks. An `unstable` result failed the extra mesh. `limit` means the refinement count was exhausted and `MemoryError` means the grant could not cover a deeper mesh. Both are inconclusive.

Old and new refer to resistance disagreement with fine openEMS. Audit and seed measure sensitivity to extra refinement and starting mesh. Grid and taper refer to openEMS. X is reactance disagreement with fine openEMS.

| Route | Old | New | Audit | Seed | Tight | Grid | Taper | X | Tight status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| plane | 66.1% | 28.6% | 2.8% | 4.9% | 5.8% | 8.1% | 2.2% | 2.3% | unstable |
| slot | 75.9% | 8.5% | 3.0% | 0.9% | 12.3% | 1.7% | 3.1% | 1.2% | limit |
| transition | 77.8% | 6.1% | 3.2% | 5.4% | 11.4% | 11.7% | 4.5% | 2.4% | limit |
| coupled | 66.9% | 26.6% | 2.3% | 3.8% | 5.7% | 6.3% | 2.2% | 2.6% | stable |
| buck_c1 | 84.1% | 19.5% | 2.3% | 1.5% | 2.3% | 8.4% | 3.1% | 6.7% | MemoryError |
| buck_c4 | 77.9% | 45.0% | 2.0% | 4.6% | 4.9% | 16.6% | 1.6% | 15.5% | limit |
| buck_output | 85.4% | 37.0% | 2.3% | 1.5% | 6.0% | 12.9% | 4.1% | 6.7% | MemoryError |

All seven cases pass two 4% steps and an extra mesh at both seeds. None clears all the checks. The 1% test on the coupled pair reaches local stability but moves 5.7% from the standard prediction. C4 has the largest R and X disagreement. The finest C4 reference gives 16.6% grid sensitivity in R. The initial fine buck processes timed out before the requested final step. Repeated runs completed all steps. Tapered resistance from the shorter records differed from the completed tapered records by at most 2%. That observation does not rule out slower modes.

**Speed and decomposition.** Include mesh setup and extraction of all five frequencies, after common route preparation. Time a two-thread openEMS CLI run on the 0.2 mm grid. Use the individual synthetic runs and repeat the buck runs separately after the concurrent work. Compare the median of three serial single-BLAS-thread adaptive solves after library warmup. Check the repeated responses. Exclude the extra audit mesh, second seed and strict run from prediction time. Fine 0.1 mm openEMS runs used concurrent jobs and took 646–825 s each. The ratios below compare workload at fixed settings. They do not imply equivalent accuracy.

For the final four columns, hold the standard adaptive mesh fixed and recompute at 1 GHz. Flat uses symmetric diffusion only and zero barrel resistance. Ideal barrel restores asymmetric proximity currents while keeping the barrel lossless. Full includes the plated barrel. The last column gives the fine openEMS estimate. These differences include current redistribution. All four resistance values in each row are in mΩ.

| Route | Faces | openEMS s | Adaptive s | Ratio | Flat | Ideal barrel | Full | Fine openEMS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| plane | 915 | 49.30 | 2.61 | 18.9× | 33.1 | 42.0 | 45.4 | 37.9 |
| slot | 776 | 55.91 | 2.10 | 26.6× | 58.0 | 65.8 | 68.9 | 65.3 |
| transition | 1005 | 53.32 | 3.36 | 15.9× | 87.6 | 94.0 | 102.6 | 105.9 |
| coupled | 1001 | 52.50 | 3.53 | 14.9× | 33.7 | 42.8 | 46.2 | 39.6 |
| buck_c1 | 1919 | 108.53 | 14.71 | 7.4× | 160.6 | 160.6 | 160.6 | 171.0 |
| buck_c4 | 1506 | 109.73 | 8.22 | 13.3× | 80.2 | 80.2 | 80.2 | 56.2 |
| buck_output | 1556 | 108.83 | 7.64 | 14.2× | 192.4 | 195.5 | 197.6 | 263.9 |

The plane result moves by 9.0 mΩ when enabling proximity and a further 3.3 mΩ with lossy barrels. The C1 and C4 changes round to zero at this precision. A common multiplier would obscure both the geometry dependence and the opposite signs of the buck errors. Investigate contact spreading, launch representation and unresolved lateral currents before using absolute R in optimization.

**Reproduction.** From `tools/research/buck`, set `OPENEMS_BIN` to the CLI, use single-threaded BLAS and run the following in order with a fresh results directory. The optional concurrent fine sweep only serves as a numerical reference. Keep its cost separate from serial speed tests. Run the control suite with `python -B -m unittest test_loss8 test_routes8`.

```sh
python -B loss8.py coarse results
python -B loss8.py fine results --jobs 7
python -B loss8.py controls results
python -B loss8.py predict results
python -B loss8.py tight results
python -B loss8.py bench results
python -B loss8.py report results
```

**Next experiment.** Resolve lateral edge and corner currents in the volume control and compare the same port and barrel models in each solver. Check finer openEMS grids and longer records wherever the reference is sensitive. Before using the results to prune designs, repeat the comparisons with different copper weights and inspect ranking reversals. Retain hardware qualification as a separate requirement.

### M8b.2. Conductor edges, corners and contacts

**Decision.** Keep M8c on hold. The new [surface reference](../../../tools/research/buck/edge8.py) is a second research model for interrogating current crowding. It can prioritize some width changes for evaluation. Do not discard candidates, compute a certified Pareto set or sign off thermal margins from it.

**Geometry.** Use the seven M8b routes including the three bridged paths on the saved balanced board. Offset the conforming triangles onto both exterior faces of each 18 µm foil. Close free edges and corners with conducting sidewalls. Miter both skins into the 20 µm plated octagonal barrel, keeping shared landing vertices identical. Require exactly two incident panels along each exterior edge. Terminate the contact end walls at a common potential per electrode, allowing the incident currents to redistribute. Keep the launch magnetically coupled and lossless. Contacts are ideal, without solder, package or interface resistance.

**Formulation.** Independently solve for conserved surface current on the closed conductor, including all sidewall triangles. The prior M8b estimate of face imbalance from the mean magnetic field is absent here. Retain the common RT0 flux basis, KCL constraints and panel kernel. Use the singularity-resolved integral for aligned opposite panels and near-field triangle integration elsewhere. Apply the local surface impedance (1+j)√(π f μ₀ ρ) on real copper. This half-space approximation omits transmission through the foil and diffusion around sharp edges. For this copper the skin depth is about 6.6 µm at 100 MHz and 2.1 µm at 1 GHz. The approximation is weakest at the low end and at the corners being investigated. This is a magnetoquasistatic model without the dielectric and radiation losses included in openEMS. The openEMS via is a perfect conductor. Neither result is hardware ground truth.

**Speed and checks.** On each mesh factor the real generalized loss and inductance eigenproblem on circulating currents once. Evaluate the shifted diagonal systems at the five M8b frequencies. Check positive energy and integrated face power including subtraction of power delivered to the coupled receiver. An independent complex factorization at every frequency on all seven initial meshes reproduced resistance to within 3 × 10⁻¹⁴ relative error. Both paths share the same physical matrices.

Start at a 0.7 mm mesh span. On each refinement mark 22 parent triangles with the largest fractional dissipation at any test frequency and subdivide with conforming neighbors. Cache only unchanged panel integrals. Initial 4 GiB workspace estimates stopped the three buck ladders early. Run nine levels with an 8 GiB conservative allocation guard and compare each overlapping level against its first run. This guard is not a measured peak. The last-two column is the worst relative change over both final steps, both geometries and all frequencies. The provisional local stability criterion is 4%. Successive changes do not bound the remaining error.

**Independent field comparison.** Use completed M8b 0.1 mm openEMS records for absolute baseline comparisons and the 0.2 mm records for grid sensitivity. Repeat openEMS at 0.2 mm for seven width edits, preserving stack, launch, time base, receiver and via locations. Check the generated XML against each run. Compare paired changes using the same grid, after removing receiver power, with separate tapered readbacks. The edited absolute comparison has only one FDTD grid. No material coefficients were adjusted. The [per-frequency data](buck-m8b2.csv) retain the signs and magnitudes.

| Case | R baseline | R edit | Baseline FDTD grid | Last two | X baseline | Signs / 5 | Resolved / 5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| plane | 17.9% | 46.4% | 8.1% | 0.6% | 4.0% | 5 | 5 |
| slot | 15.5% | 21.8% | 1.7% | 1.2% | 3.7% | 5 | 5 |
| transition | 10.3% | 29.9% | 11.7% | 1.5% | 2.2% | 5 | 5 |
| coupled | 17.8% | 29.7% | 6.3% | 0.8% | 4.9% | 5 | 5 |
| buck_c1 | 29.5% | 37.2% | 8.4% | 2.9% | 8.5% | 0 | 5 |
| buck_c4 | 41.1% | 29.3% | 16.6% | 1.7% | 16.6% | 5 | 5 |
| buck_output | 26.7% | 42.4% | 12.9% | 2.3% | 9.5% | 5 | 5 |

All errors are worst absolute fractional disagreements over 100–1000 MHz. Signs count raw agreement between the nine-level and openEMS changes. A difference is marked resolved for this diagnostic when both magnitudes exceed 1% of their own baselines and each is larger than its sensitivity to the last two refinements or the FDTD taper respectively. This diagnostic does not include grid uncertainty on the edit. Frequencies on one route are correlated.

**Direction and throughput.** Change a single connected polygon per route. Widen the plane coupon signal from 0.8 to 1.2 mm, narrow the slot and coupled drive segments to 0.4 mm, widen the transition tongue locally to 1.2 mm, widen the C1 bridge to 1.2 mm, narrow the C4 bridge to 0.4 mm and widen part of the buck output return from 0.56 to 1.0 mm. These are diagnostic edits, including the artificial component bridges. They do not constitute a manufacturability review.

Use `before = solve(route(key), levels=3)` once and `decision, history = rank_edit(before, candidate)` for each edit. Return −1 for lower resistance, +1 for higher and 0 to defer. Require disjoint ±4% bands at every frequency and the same direction on two consecutive meshes, with at most three solves. This retrospective heuristic borrows the earlier local tolerance. It needs prospective holdouts. Repeat with a 0.6 mm seed as a sensitivity check. No candidate is pruned automatically.

Serial single-BLAS-thread wall times include meshing, assembly and all five frequencies, excluding shared route preparation. Use one complete nine-level rerun per geometry and the median of three live early-exit calls per edit with the original baseline available. The speed ratio compares the full edited solve with the early exit. The two ΔR columns are edited minus baseline at 1 GHz, in mΩ.

| Case | ΔR surface | ΔR openEMS | Screen | Reseed | Full base s | Full edit s | Screen s | Ratio |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| plane | -3.92 | -7.05 | -1 | -1 | 7.14 | 7.33 | 0.89 | 8.2× |
| slot | +21.86 | +15.39 | 1 | 1 | 14.33 | 8.62 | 0.35 | 24.8× |
| transition | +8.27 | +2.16 | 0 | 1 | 9.11 | 9.52 | 1.07 | 8.9× |
| coupled | +21.71 | +15.47 | 1 | 1 | 8.41 | 9.31 | 0.55 | 17.0× |
| buck_c1 | +6.85 | -2.67 | 0 | 0 | 20.80 | 21.00 | 3.10 | 6.8× |
| buck_c4 | +14.11 | +7.61 | 0 | 1 | 19.14 | 21.06 | 3.22 | 6.5× |
| buck_output | -40.14 | -44.47 | -1 | -1 | 21.16 | 19.73 | 1.75 | 11.3× |

**Interpretation.** The nine-level solver agrees with the openEMS direction on six of seven edits at all five frequencies. All paired changes exceed the local sensitivity checks, including C1 where the solvers disagree. C1 is a useful falsification case. Widening its bridge decreased the 0.2 mm FDTD estimate by about 1.5% but increased the surface estimate. The baseline grid sensitivity alone reaches 8.4%. Rerunning the edit at 0.1 mm still gives a 1.0–1.2% decrease across the band, with the same sign after tapering. At 1 GHz the fine openEMS difference is −1.86 mΩ. Independently remeshing both surface geometries at a 0.6 mm starting span changes the predicted increase from 6.85 to 11.69 mΩ. The disagreement persists across both mesh checks.

The fast path called four edits correctly and deferred three including C1. Changing the seed added two calls, both consistent with openEMS. The seven edits took 10.92 s to screen versus 96.55 s to solve in full. Adding the measured cost of restarting the three deferred solves brings this estimate to 62.50 s, or 1.54× throughput with baselines available. These are correlated research examples. Repeated candidate families, changed contacts and independent holdouts remain necessary.

Against the separate 96 × 40 M8b volume-filament control the eight-level parallel-foil surface calculation gives 17.01–59.82 mΩ, 16.6% low at 100 MHz and 8.0% low at 1 GHz. Its final mesh step changed R by only 0.94%. Local mesh stability does not establish physical accuracy. The new model improves some prior comparisons and worsens others. Keep the earlier controls alongside it. The next high-value tests are finite-thickness diffusion at corners, independent remeshing of both members of each pair and matching the C1 launch and bridge current distribution between solvers.

**Reproduction.** From the same research directory and environment as M8b, retain the M8b raw records under `.loss8` next to the new `.edge8` directory. Run in this order. The launch command requires fresh case directories. Timing and replay should run without concurrent solver jobs.

```sh
python -B edge8.py launch .edge8
python -B edge8.py diagnostics .edge8
python -B edge8.py bridge .edge8
python -B edge8.py bridge_seed .edge8
python -B edge8.py check .edge8
python -B edge8.py study .edge8
python -B edge8.py timing .edge8
python -B edge8.py replay .edge8
python -B edge8.py report .edge8
python -B -m unittest test_edge8
```

### M8b.3. Incremental field updates and placement diversity

**Decision.** Keep M8c on hold. Reuse on a fixed discretization is accurate enough for these numerical controls. Changing the mesh introduces larger uncertainty. Preserve ambiguous designs for refinement. The study measures passive electrical objectives, not complete switching, thermal, manufacturing or hardware performance.

**C1 differential control.** [bridge83.py](../../../tools/research/buck/bridge83.py) removes and reconstructs only the rectangular bridge in the original saved C1 geometry. Use identical triangulation outside the edit. The changed member adds two 0.2 × 1.2 mm wings to the 0.8 mm conductor. Each wing ends 0.12 mm before the 0.56 mm rail. That step creates corners and leaves a narrow shoulder. A mesh that changes elsewhere, a changed edge representation and a real change in current crowding can all move this small difference. Keep the original test geometry, including the artificial copper connection across the unpopulated capacitor lands.

At 1 GHz the original separate meshes gave +6.85 and +11.69 mΩ for two starting spans. Six paired levels with identical refinements outside the wings reduce the spread to +5.52 and +4.62 mΩ. Next, split the edited domain by the largest absolute change of local dissipated power and restrict that mesh to the original copper for the baseline. Two nine-level runs with different subdivisions and diagonal orientations give +3.70 and +3.47 mΩ. The last step moves the difference by 0.07 and 0.03 mΩ respectively. The symmetric sheet with ideal barrel control oscillates through zero and ends at +1.21 mΩ. It provides no independent sign guarantee.

**Local FDTD test.** Keep the same planar GND and VIN shapes, material, 1 GHz pulse and 200 Ω port. In the 0.2 mm grid resolve x = 2.7–3.3 and 3.7–4.3 mm at 0.05 mm, and y = 2.0–2.6 and 3.4–4.0 mm at 0.04 mm. This resolves each 0.12 mm shoulder with three cells. Run 40,800 steps. The smaller time step also changes time discretization. Both runs reached their step limit before the −70 dB target. Repeat the old and new Fourier extractions on native staggered time stamps with the same 3.156 ns physical endpoint and a cosine taper on the final 8%, after the pulse. The earlier 15% taper would overlap the excitation on these shorter records.

| MHz | 0.2 mm | 0.1 mm | Locally refined | Surface A | Surface B |
|---:|---:|---:|---:|---:|---:|
| 100 | −0.79 | −0.66 | +1.38 | +0.79 | +0.72 |
| 250 | −1.07 | −0.82 | +2.95 | +1.52 | +1.41 |
| 500 | −1.77 | −1.26 | +6.25 | +2.40 | +2.24 |
| 750 | −2.16 | −1.56 | +7.83 | +3.10 | +2.90 |
| 1000 | −2.59 | −1.81 | +10.24 | +3.70 | +3.47 |

Each entry is edited minus original resistance in mΩ. The apparent disagreement in direction is grid sensitive. Only local refinement reverses the openEMS sign across the entire band. The untapered local result also gives an increase, +10.71 mΩ at 1 GHz. Treat the previous C1 sign as unresolved on the uniform grids. The refined comparison supports a resistance penalty from widening this stepped bridge. Its magnitude is still uncertain, with only one locally refined FDTD pair. Do not generalize that penalty to smooth traces or a mounted capacitor.

**Incremental implementation.** [update83.py](../../../tools/research/buck/update83.py) anchors one board per family. Keep the geometry-native surface interactions and a complex inverse of the circulating-current block per frequency. Allow triangulation and connectivity changes. Compare each circulation by its exact sparse current moments, triangle identities and resistive weights. Never reuse a mode touching a new panel. Recompute interactions for changed triangles and assemble only rows incident on new modes or ports. If the retained and dropped subblocks of the old inverse are E, F and H, the inverse on retained modes is E − F H⁻¹ Fᵀ. Eliminate those modes and solve the remaining small system. Use complex symmetric transposes. Trials are independent siblings of the same anchor. The dense inverse costs quadratic storage per frequency and the geometry kernel still needs dense workspace.

The updated [edge solver](../../../tools/research/buck/edge8.py) also supports ideal area electrodes. Cut out the pad interior and label the adjoining end walls as contacts. The resulting model omits currents under the equipotential lands. The new terminal guard checks passivity and reciprocity at the sampled frequencies. Independently rebuild the full operators and solve the complex linear systems directly with LU. On all seven earlier one- and two-port M8b.2 edits the largest absolute terminal difference is 3.03 × 10⁻¹⁰ Ω or less. This checks reuse and reduction on the same mesh.

**Population.** [layout83.py](../../../tools/research/buck/layout83.py) generates snapped 18 × 16 mm, front-copper M7 control boards. Vary the package ordering, spacing, switch location, input and output banks, inductor direction, ground corridor and pickup pair. Use seven accepted families in each combination of inductor side, return corridor and C4 orientation. The 56 families have 56 distinct horizontal orderings of U1, J1 and the four input capacitors. U1 occupies 39 locations, L1 occupies 54 and the two output capacitors each occupy 56. This is still a two-bank template with a fixed U1 orientation and synthetic control footprints.

Each starting arrangement has six independent single-segment edits across VIN, ground, SW, output and returns. Sample widths of 0.28, 0.40, 0.52, 0.64 and 0.74 mm independently. Rotated C4 stubs use 0.32 mm. Every board uses at least three widths. Reject entire families if any member fails. Out of 254 starting attempts, reject 130 for rotation space, 31 for output room, 28 for component overlap, six for polygon clearance, two for KiCad clearance and one for a nonmanifold shell. Reopen the 392 accepted boards with KiCad CLI 10.0.9. All had zero reported violations and zero unconnected items. These checks apply to the numerical coupons only.

**Electrical comparison.** Use the M7 nine ports with the BAAA input capacitor population, two output capacitor models including their dispersive branches, source impedance, nominal load and 50 Ω receiver. At 100, 250 and 400 MHz impose separate 1 A RMS input and output disturbances, solving passive branch currents with the other driven port open. Minimize the maximum over frequencies of summed copper loss per squared ampere, larger effective magnetic inductance and larger receiver voltage. Also minimize planar copper area. Area is shared across solvers. This frontier does not include efficiency, ripple, capacitor temperature or transient constraints. [All board results](buck-m8b3.csv) include seeds, coordinates, widths, board hashes, objectives and timing.

**Accuracy and direction.** Independent fresh solves and incremental updates agree on every one of the 336 edit directions per objective at **each** mesh span. Maximum fractional objective discrepancies are 1.03 × 10⁻¹¹ at 1.4 mm and 5.03 × 10⁻¹² at 0.9 mm. Reverse the edit order in the fine replay. Across spans, assume the finer calculation is the numerical comparator. It is not a converged hardware reference. Changes below 10⁻⁸ relative are treated as ties.

| Metric | Median disagreement | 95th percentile | Maximum | Direction matches | Matches for >1% fine change |
|---|---:|---:|---:|---:|---:|
| Copper loss | 1.32% | 4.12% | 8.89% | 318/336 | 130/131 |
| Inductance | 0.071% | 0.446% | 0.786% | 335/336 | 99/99 |
| Receiver voltage | 0.146% | 2.02% | 4.08% | 333/336 | 58/58 |
| Copper area | 0 | 0 | 0 | 336/336 | 126/126 |

**Frontiers.** Compare vectorized dominance with an independent incremental nondominance oracle. Direct and updated membership is identical on both spans, 93 and 92 designs respectively. The raw coarse and fine sets overlap at 83. Calibrate error margins on the first two accepted families per stratum only, using 1.25 times the maximum fine-to-coarse fractional discrepancy per objective. Margins are 6.06%, 0.61%, 2.49% and zero for area. A candidate can be screened out only if another candidate dominates it even at adverse interval endpoints. On the remaining 280 boards this retains 131 for refinement and recovers all 72 holdout frontier members with no extras. Combining those refined survivors with the 112 calibration boards recovers the complete 92-member frontier. The holdout contains 12, six and seven violations of the estimated loss, inductance and pickup intervals respectively. These empirical margins are not safe pruning bounds. Recheck on new families before trusting exclusions.

**Performance.** Across the 336 edits, the median trial retains 96.3% of triangles and 96.2% of modes. With other simulations running, 336 field updates total 69.50 s versus 139.20 s for complete solves. Building the 56 anchors takes 22.12 s and edit mesh preparation 37.63 s. Use those as workload totals only. For serial timings, replay the last accepted family per stratum, 48 edits, three measurements each, alternating solver order on the same parsed mesh. The median across per-edit medians is 78.8 ms incremental and 173.8 ms fresh. Summed medians are 3.98 and 8.62 s, a 2.17× field speedup. Adding 2.20 s of edit mesh preparation to both and charging the incremental method 1.50 s for its eight anchors gives 1.41× overall for that workload. Exclude board generation, initial baseline meshing, DRC, downstream circuit metrics and independent validation. These times are for the 1.4 mm span. The finer replay measured a median 198 ms incremental field time under concurrent load.

**Reproduction.** From `tools/research/buck` use the M8b environment with single-threaded BLAS, the openEMS and KiCad CLIs, and a fresh results directory. The comparison needs the prior C1 records in sibling .loss8 and .edge8 directories. The optional seven-route replay also expects the M8b.2 records in `.edge8` next to `.m83`. Run serial timings on an otherwise idle machine.

```sh
python -B bridge83.py panels .m83
python -B bridge83.py launch .m83
python -B bridge83.py compare .m83
python -B bench83.py study .m83/boards
python -B bench83.py refine .m83/boards
python -B bench83.py verify_fine .m83/boards
python -B bench83.py report .m83/boards
python -B bench83.py serial .m83/boards
python -B bench83.py routes .m83
python -B gallery83.py .m83/boards
python -B -m unittest test_update83 test_edge8 test_loss8
```

### M8b.4. Free placement and two-layer routing

**Decision.** Use exact incremental updates for sibling edits. Rebuild the anchor after global moves. Keep M8c on hold. Absolute AC resistance, hardware validation and the effect on complete converter performance remain open. These are synthetic M7 coupons. A layout on this frontier may be a poor functional buck.

**Population.** [Free placement](../../../tools/research/buck/layout84.py) puts each of the 12 packages independently on a 1 mm lattice inside the same 18 × 16 mm outline. Keep the pad pitches, including a half-cell escape from L1.2. Reserve disjoint package envelopes. All four cardinal orientations occur for every part. U1 uses 139 distinct first-pad locations and L1 uses 135. Route terminals to growing trees by shortest paths with turn penalties, randomized net order, starting terminal and via cost. Allow orthogonal runs on both foils and 0.60/0.30 mm vias. This samples routable trees on a grid. It excludes pours, redundant parallel paths, oblique tracks and back-side components.

Among seeds 0 through 288 inclusive, the greedy router fails to complete 89. Keep the first 200 distinct placements and power trees, without selecting for electrical performance. Each uses 38–57 runs and 2–16 vias. Every board uses all five widths from 0.28 to 0.74 mm. For each baseline change one randomly chosen power run by at least 0.20 mm. The 200 edits cover 56 VIN, 87 ground, 42 output and 15 switch runs. All 400 serialized boards pass polygon inspection and KiCad DRC with zero violations and zero unconnected items.

**Diversity audit.** Compare sorted pairwise squared distances of power-package centers, ignoring designators, translation, rotation, reflection and the two host packages. There are 200 distinct signatures. Compare the terminal splits obtained by cutting individual edges on power nets, ignoring lengths, widths, bends and degree-two vias. [Reconstruct](../../../tools/research/buck/audit84.py) these splits independently by flooding the saved copper graph from both sides of each cut. All 200 fingerprints differ between families and match within pairs. Canonical rooted trees remain distinct in all 200 cases even with capacitor identifiers erased. Width variants contribute zero additional placements or trees.

**Field verification.** The [paired study](../../../tools/research/buck/bench84.py) uses the same nine-port loads, disturbances, three frequencies and electrical objectives as M8b.3. Sum the planar copper area on each foil separately and subtract drilled holes. Compare the complete terminal matrices against independently assembled fresh LU solves for all boards at 1.60 and 0.95 mm mesh spans. The largest absolute discrepancy is 8.84 × 10⁻¹² Ω. Maximum relative objective error is below 6 × 10⁻¹². Both spans give exact same-mesh agreement on all 200 edit signs and 19,900 baseline pairs per objective. The full solves share the surface physics model with the updates. Refinement here is a sensitivity check. It establishes neither convergence nor measured accuracy.

| Coarse incremental versus fine direct | 95th percentile absolute relative error | Worst | Correct starting-board comparisons | Correct width edits | Correct edits over 1% on fine mesh |
|---|---:|---:|---:|---:|---:|
| Copper loss per A² | 3.14% | 4.92% | 19,733/19,900 | 188/200 | 29/29 |
| Effective L | 0.405% | 0.852% | 19,878/19,900 | 200/200 | 25/25 |
| Host pickup | 3.96% | 8.83% | 19,835/19,900 | 198/200 | 46/46 |

**Pareto replay.** [Per-board evidence](buck-m8b4.csv) includes hashes, signatures, edited net and width, area in mm², direct objectives, timings and membership. Use strict four-objective minimization and a separate insertion-based dominance oracle. Both solver paths on both meshes recover the same 20 boards. This is sample-specific. Calibrate 1.25 times maximum absolute fine/coarse ratio deviation on the first 50 families. The resulting fractional margins are 6.47%, 0.948%, 6.82% and zero for area. On the remaining 300 boards, interval dominance retains 16. Fresh finer solves of those 16 recover all 16 held-out frontier members and the combined frontier exactly. The pickup margin misses some individual values. These empirical margins cannot certify safe pruning. Keep small changes unresolved until refinement.

**Speed.** With parallel sweep load, aggregate edit-only field speedups were 3.43× coarse and 3.21× fine. Updates won 197/200 trials at each span. Charging each pair for building its anchor and both meshes versus two fresh solves gives 1.28× and 1.24× respectively. For a separate serial measurement take the first family in every consecutive group of 25, alternate solve order and use medians of three repeats on each coarse edit. Median field time drops from 2.823 s to 0.819 s. Summed per-edit medians drop from 25.34 s to 7.24 s, **3.50×**. The eight anchors cost 33.29 s and edit meshing totals 0.65 s. Use the update when evaluating siblings of a needed baseline. Building an anchor for just one stand-alone trial costs more than solving that trial directly. Timings exclude routing, DRC, objective computation and verification.

**Reproduction.** Use a new results directory, single-threaded BLAS, the M8b Python environment and KiCad CLI. The study runs three workers with a 9 GiB dense workspace limit per solve to accommodate via-heavy cases. Normal solver defaults remain 4 GiB. Run serial replay without other jobs. The gallery opens offline.

```sh
python -B bench84.py study .m84
python -B audit84.py .m84
python -B bench84.py serial .m84
python -B gallery84.py .m84
python -B -m unittest test_layout84 test_update83
```

### M8b.5. Oblique routes, copper pours and parallel paths

**Decision.** Use fine incremental surface updates for local research trials and keep M8c on hold. Coarse-only pruning loses 9 of 115 seven-objective frontier members. Grid sensitivity, open shells on some routes, independent AC resistance validation and hardware qualification remain unresolved.

**Geometry.** The [router](../../../tools/research/buck/layout85.py) starts with M8b.4 free placements and power trees. Shorten degree-two corners by cutting across them between independently sampled points on a 1 µm grid. Preserve branch points and via endpoints. Add a three-segment parallel path on a power run, requiring a new hole in the planar union before drilling. Use a separate power net for the local pour. Refill and save the zone in KiCad with direct pad connection, 0.25 mm clearance and 0.20 mm minimum thickness. Feed the actual saved fill to both field models. Check attachment, clearance and setback. [Reopen and audit](../../../tools/research/buck/audit85.py) tracks, holes, displayed fill polygons, hashes and summed copper area on both layers. These are local shortcuts, rectangular pour windows clipped by obstacles and single bypasses. Global routing still starts on a rectilinear lattice.

Out of 351 consecutive seeds, 110 did not route, 15 failed DRC, five would move a bypass endpoint, 18 produced open or nonmanifold conductors and one exceeded the 9 GiB dense-solve budget. Two more edits were masked by a same-net fill. Retain those as negative controls and exclude them from the timed population. Before adding the equality check, independently remeshing unchanged copper on seed 205 moved fine pickup by 0.087%. Compare per-net, per-layer copper symmetric differences before remeshing equal-area siblings and reuse identical results.

The [400-board data](buck-m8b5.csv) cover 200 distinct placements and starting trees. Each pair changes one routing decision. Add a parallel path in 71 pairs, cut another corner in 67 and shrink a pour in 62. Every board has oblique copper, an actual fill and zero reported KiCad violations or unconnected items. There are 642 directed headings modulo 180° rounded to 0.01°, including axis-aligned runs. Added pour copper spans 0.64–42.65 mm². Front pours occur on 318 boards and back pours on 82.

**What the axes measure.** Keep M8b.4's passive R, L, host pickup and area. The [gallery](../../../tools/research/buck/gallery85.py) also plots onboard loss in mW, peak-to-peak output ripple in mV and maximum component or board temperature in °C. It can highlight any of three unconstrained frontiers. At 13 V in, 3.32 V out, 5 W and 25 °C ambient, only 19 boards clear the guarded 14.95 mV ripple ceiling. The gallery flags it. This benchmark deliberately includes poor layouts and does not qualify any candidate against the complete converter requirements.

The [switching axes](../../../tools/research/buck/buck85.py) use M7's BAAA population, dispersive capacitor branches, load and receiver, coupled steady-period solve, thermal contacts, 40 W/m²K heat transfer and temperature feedback. Sum copper and device powers excluding external source and receiver loss. Use a separate nine-port volume extraction with one through-thickness cell and 400 MHz model band. The closed-surface model supplies the passive objectives only. The volume approximation does not resolve broadband skin depth. The two paths share the same saved geometry. The finer buck calculation changes mesh span from 1.60 to 0.95 mm, projection order from 3 to 6, cycle elimination to independent QR, nominal step from 0.2 to 0.1 ns and thermal pitch from 0.25 to 0.20 mm.

**Accuracy and directionality.** [Fresh LU versus updates](../../../tools/research/buck/bench85.py) at each span agree within 1.38 × 10⁻⁸ Ω across all terminal entries and 5.63 × 10⁻¹⁰ relative across the passive objectives. All 200 local edit signs and 19,900 baseline comparisons agree per passive objective. Both same-mesh rankings share the corresponding switching values. The following comparison varies resolution and takes the fine calculation as comparator. Ignore fine relative changes at or below 10⁻⁸. One edit ties on all three switching axes.

| Objective | 95th percentile error | Worst error | Correct edit directions | Correct baseline comparisons |
|---|---:|---:|---:|---:|
| R | 6.13% | 17.35% | 172/200 | 19,423/19,900 |
| L | 1.29% | 3.30% | 195/200 | 19,862/19,900 |
| Pickup | 4.81% | 14.39% | 196/200 | 19,822/19,900 |
| Area | 0 | 0 | 200/200 | 19,900/19,900 |
| Onboard loss | 3.07% | 4.27% | 189/199 | 19,556/19,900 |
| Ripple | 8.01% | 34.87% | 182/199 | 19,732/19,900 |
| Maximum temperature | 20.11 °C | 28.12 °C | 190/199 | 17,408/19,900 |

Pour changes account for 16 of 28 R direction misses. Even above 1% fine change, coarse R agrees 60/68 times and ripple 114/122. All fine switching points close the power balance within 1.79 µW and converge within 0.002 K. On the first pair of each kind, [unprojected QR replay](../../../tools/research/buck/verify85.py) with 0.05 ns steps and the same thermal grid differs by at most 0.00040% in loss, 0.00821% in ripple and 0.00031 °C in temperature. All nine edit signs match. Halving thermal pitch alone to 0.10 mm shifts peak temperature by up to 8.50 °C on these six boards. Small iteration residuals do not establish spatial convergence.

**Pareto replay.** Independent incremental insertion and vectorized dominance checks agree exactly for the same mesh on both passive and seven-objective sets. Across meshes, raw coarse ranking keeps 18/19 passive, 24/30 switching and 106/115 combined fine members. Use M8b.4's interval calibration on 50 complete families and test on 150 others. The passive screen keeps 24/300 and recovers 17/17 held-out passive members. The combined screen keeps all 300. An exploratory alternative solves fine switching first and screens only passive uncertainty. It retains 122/300 and recovers 100/100 held-out and 115/115 overall after refinement. This is an empirical replay with no universal guarantee.

**Speed.** The first pair per kind, three serial coarse repeats each, gives summed per-edit median field times of 8.79 s fresh and 3.02 s updated (2.91×). Across 200 paired edits under parallel load, total field-only speedups are 3.07× coarse and 2.94× fine. Including mesh and anchor costs gives 1.20× and 1.14× respectively. Replaying measured work totals across 400 boards, including switching and mesh costs, takes 5,587 worker-seconds for fine fresh solves and 5,173 for fine updates. The exploratory hybrid costs 5,858 worker-seconds including calibration and fresh solves for lone survivors. It saves fine field calls but increases total cost by 13% versus fine updates. These estimates exclude routing, DRC and validation overhead.

**Reproduction.** Use a new directory, single-threaded BLAS, the M8b Python environment and KiCad CLI. The paired sweep uses three workers. Run serial replay alone.

```sh
python -B bench85.py .m85
python -B audit85.py .m85
python -B verify85.py .m85 control
python -B verify85.py .m85 serial
python -B gallery85.py .m85
python -B -m unittest test_layout85 test_layout84 test_update83
```

### M8b.6. Geometry-native electrothermal screening and refinement

**Population and scope.** Retain every M8b.5 board, including all 71 parallel-path, 67 corner and 62 pour pairs. Hash-check each saved KiCad board. Use 13 V input, 3.32 V output, 5 W, 25 °C ambient and the same M7 components and thermal contacts. The three switching objectives change. Hold passive R, L, pickup and area fixed at their finer M8b.5 values to isolate the electrothermal change. Seven-objective rankings include designs violating converter limits. No hardware or full-line qualification follows from dominance.

**Geometry.** [Thermal FEM](../../../tools/research/buck/thermal86.py) uses the actual foil, hole and land boundaries from the electrical mesh. Overlay both foils and the package contacts on a common triangulation. Recover material edges by bisection down to a 2 µm stopping tolerance at acute intersections. Check the area of each foil and contact to 0.0001 mm² and compare nodal connected component counts to the input mesh. Bound grid size and reject unresolved geometry. This retains M8b.5's electrical polygon simplification. An insulating gap no longer disappears merely because both sides intersect one thermal cell.

Use two linear finite-element sheets. Integrate in-plane copper plus half the laminate on each face. Couple them through the 0.382 mm dielectric and distributed plated rim links. Apply 40 W/m²K on each outer surface and distribute package conductance over actual pad area. Transfer triangle watts by positive three-point quadrature with linear interpolation between foils for barrel sources. The transpose returns local temperatures for copper feedback. Reuse a sparse symmetric factor for every subsequent load on the same mesh. This is a steady two-sheet approximation with no explicit internal dielectric temperatures.

**Adaptive solve.** [Screen](../../../tools/research/buck/bench86.py) from 0.40 mm thermal spacing. Estimate normal heat-flux jumps under the first switching load. Mark up to a quarter of faces in descending squared jump order, targeting 85% of the indicator. Bisect selected longest edges and retriangulate once. Use cycle elimination, 27 reduced modes, predictor orbits, reused shooting derivatives and Anderson acceleration. Require a final 0.2 ns nominal-step orbit and a measured fixed point. The reference starts independently at 0.20 mm with a cotangent conduction stencil, fresh QR, 54 modes and 0.1 ns steps. Both start from the 0.95 mm electrical span, with the previous one-cell 400 MHz volume approximation. [Current refinement](../../../tools/research/buck/current86.py) ranks planar non-electrode triangles by recovered cycle-average Joule heat and splits the top 24 with conforming neighbors. Rebuild the electrical and thermal operators and solve again at reference settings.

**Numerical integrity.** On the unconditioned v0125-0 board, a nearly flat output triangle next to L1 dissipated 130 mW. Ordinary midpoint refinement changed the predicted peak by 34.99 °C. For current triangles with maximum angle above 179°, project the opposite vertex onto the longest edge and split both sides of the seam before solving. Three of 400 original meshes triggered the rule. The corrected v0125-0 peak is 96.362 °C before and 96.361 °C after current refinement. Keep this failure in the record. The fixed passive M8b.5 axes were not recomputed with this guard.

**Independent checks.** [Analytic tests](../../../tools/research/buck/test_thermal86.py) exercise laminate-only slits of 40, 150 and 350 µm against exact series resistance, uniform heating, source reciprocity and a conforming off-center pad split. On the first pair of each edit type, [unprojected replay](../../../tools/research/buck/verify86.py) at 0.05 ns agrees with the 54-mode reference within 2.37 µW, 0.066 mV and 0.00025 °C. Changing only thermal pitch from 0.20 to 0.125 mm shifts the peak by up to 0.351 °C. All nine signs survive both checks. These six controls test discretization and reduction, without establishing full spatial or broadband convergence.

On a separate contact check, regenerating v0125-0 at 0.95, 0.80 and 0.65 mm electrical spans gives 96.362, 96.359 and 96.441 °C. Ripple changes from 31.07 to 31.43 to 43.52 mV. Local heating refinement alone cannot certify ripple convergence.

**Results.** [All 400 measurements](buck-m8b6.csv) include baseline, finer and current-refined membership. Against the 0.20 mm reference at fixed electrical mesh, adding thermal refinement reduces median peak error from 0.798 to 0.419 °C and the 95th percentile from 1.277 to 0.718 °C. The comparison before refinement replays the same final heat vector on the initial grid. The peak moves closer to the reference in all 400 cases. Largest fast-versus-reference errors are 1.14 mW, 2.95 mV and 1.35 °C. Median node counts per sheet are 3,371 initially, 3,711 after marking and 9,683 in the uniform reference.

The following table compares the fast solve with the separately current-refined and thermally refined result. Correct directions include every local edit and every pair of distinct initial boards. For material edits use greater than 1% of the reference baseline, with temperature measured in °C.

| Objective | Median absolute error | 95th percentile | Maximum | Correct edits | Correct material edits | Correct initial-board comparisons |
|---|---:|---:|---:|---:|---:|---:|
| Onboard loss | 0.55 mW | 2.28 mW | 10.76 mW | 198/200 | 64/64 | 19,811/19,900 |
| Output ripple | 0.315 mV | 6.19 mV | 39.62 mV | 194/200 | 125/125 | 19,880/19,900 |
| Peak temperature | 0.346 °C | 0.681 °C | 1.098 °C | 196/200 | 70/70 | 19,826/19,900 |

**Ranking.** The [audit](../../../tools/research/buck/audit86.py) uses independent insertion and vectorized dominance implementations. The raw fast front retains 26/27 switching and 113/114 combined members. Use the first 50 families to calibrate interval half-widths of 1.25 times the maximum relative discrepancy, using rise above ambient for temperature. Hold out the remaining 150 complete families. Against current refinement the empirical margins are 0.731% loss, 3.403% ripple and 1.361% temperature rise. The four shared passive values have zero uncertainty in this replay only. The three-objective screen retains 37/300 and recovers 25/25 held-out frontier members. The seven-objective screen retains 107/300 and recovers 96/96. After including calibration boards both frontiers match exactly. Calibration cannot guarantee preservation elsewhere. Only 21/400 current-refined boards pass the nominal 14.95 mV ripple guard.

**Cost.** Rotate fast, finer and previous M8b.5 fine raster runs three times on each of the six controls in isolation, excluding shared mesh preparation. Sum per-board median times for the coupled buck solve including construction. Fast takes 9.00 s, finer 20.06 s and raster 17.12 s, giving 2.23× and 1.90× speedups. Across the full concurrent workload including mesh preparation, fast costs 1,519 worker-seconds versus 3,426 for the fixed-electrical-mesh reference. It wins 393/400 solves. Replaying the seven-objective interval schedule against current refinement costs 3,142 worker-seconds versus 4,580 for refining every board, a 1.46× reduction in work including the initial screen, marking and calibration. These are measured stage sums, not elapsed times. Exclude prior passive field extraction, routing, KiCad and independent verification.

**Decision.** Keep M8c on hold. Use the adaptive electrothermal solve for screening, then refine ambiguous and leading candidates. Resolve ripple sensitivity and recheck passive axes with the new contact conditioning before relying on joint rankings. Hardware, realistic package materials and the full operating envelope remain open.

**Reproduction.** Use the M8b.5 source manifest, saved KiCad boards and pair records, a fresh output directory and one BLAS thread per process. Run serial checks without other workloads.

```sh
python -B bench86.py .m85 .m86
python -B current86.py .m85 .m86
python -B verify86.py .m85 .m86
python -B verify86.py .m85 .m86 --contact
python -B verify86.py .m85 .m86 --serial
python -B audit86.py .m85 .m86
python -B -m unittest test_thermal86 test_layout85
```

### M8c. Real components and datasheet validation (research in progress)

**Question.** Can a discrete, nonisolated synchronous buck deliver 3.32 V at 5 W from 11, 13 and 15 V? Model the parts separately from layout synthesis. Hardware correlation (M8a), open M8b resistance errors and the final parts qualification remain independent gates. No production path changes.

[Component model](../../../tools/research/buck/real8c.py) and [machine-readable evidence requests](../../../tools/research/buck/evidence8c.py) cover the following candidate. Run `python evidence8c.py` to obtain the initial questions for the LLM, part numbers, counts, source gaps and rectangular land coordinates. An LLM must request missing conditions and identify data sources. Only the deterministic solver makes numerical decisions.

| Part | Evidence used | Outstanding evidence |
|---|---|---|
| [LM27402MH/NOPB](https://www.ti.com/lit/ds/symlink/lm27402.pdf) | 0.6 V feedback, 20 kΩ frequency setting, 500 kHz nominal, line feedforward gain 7, 4.5 V supply, 4.5 mA idle current | Delay, measured gain/phase, bias while switching, current sense, startup and protection |
| Two [CSD17577Q3AT](https://www.ti.com/lit/ds/symlink/csd17577q3a.pdf) | 30 V FETs, 5.3 mΩ at 4.5 V, temperature ratios from Fig. 8. Page 3 gives 13 nC gate charge, 2.8 nC Miller charge, 6 nC output charge and 208 pF at 15 V | Actual low-current recovery charge, Miller plateau, driver and dead-time waveforms |
| [XGL4030-472MEC and -562MEC](https://www.coilcraft.com/getmedia/032d9c73-4222-482f-b6bc-7808590e27c9/xgl4030.pdf) | 4.7 or 5.6 µH ±20%, DCR 28.5 or 31.5 mΩ typical, SRF 26 or 25 MHz, incremental L interpolated at DC load using 10/20/30% drop currents | AC copper and core watts versus ripple, bias, temperature and frequency, measured damping around SRF |
| Four [CGA5L1X7R1H106K160AC](https://product.tdk.com/info/en/documents/chara_sheet/CGA5L1X7R1H106K160AC.pdf), two [C3216X5R1V226M160AC](https://product.tdk.com/info/en/documents/chara_sheet/C3216X5R1V226M160AC.pdf) | M5 digitized TDK bias and zero-bias ESR curves, individual terminals and unequal sharing, input temperature plot and ~1.5 MHz resonance giving 1.15 nH | Joint temperature/bias/aging and complex sweeps. Output uses 0.65 nH and −0.1%/K scenarios. Enforce 125/85 °C respectively |

The divider is 13.6 kΩ over 3 kΩ. Combining 0.1% resistors, 0.594–0.606 V reference and ±50 nA input current gives 3.2807–3.3594 V before load regulation and finite gain. Specify an acceptance window before release. Type III uses 330 Ω in series with 2.7 nF across the upper leg and 1 kΩ in series with 27 nF shunted by 100 pF from COMP to FB. Solve the feedback node with finite 50 dB gain, an assumed 2 MHz unity-gain frequency and half-cycle PWM delay, resistive incremental load and common-mode approximation for the output loop. Check crossings through half the clock. Require a single crossing below or at one tenth of the clock, ≥45° phase and ≥6 dB gain margin. The first 2.2 kΩ/2.2 nF, 3.3 kΩ/15 nF/220 pF trial had poor margin. All compensation values are design choices.

**Procurement and lands.** Recorded US single-piece page snapshots during the study. [Controller](https://www.digikey.com/en/products/detail/texas-instruments/LM27402MH-NOPB/3478634) $4.35, [switch](https://www.digikey.com/en/products/detail/texas-instruments/CSD17577Q3AT/4968303) $2.12, [4.7 µH](https://www.coilcraft.com/en-us/products/power/high-voltage-inductors/xgl/xgl4030/xgl4030-472/) or [5.6 µH](https://www.coilcraft.com/en-us/products/power/high-voltage-inductors/xgl/xgl4030/xgl4030-562/) $2.21, [input](https://www.digikey.com/en/products/detail/tdk-corporation/CGA5L1X7R1H106K160AC/9555471) $1.05 and [output](https://www.digikey.com/en/products/detail/tdk/C3216X5R1V226M160AC/2792165) $0.89 each. Partial subtotal $16.78 excludes passives around the controller, PCB and assembly. Controller and both MLCC listings showed zero stock. Refresh quotes and availability before selection. Copper rectangles follow TI PWP0016A, TI Q3A section 7.2, Coilcraft document 1575-4 and [KiCad metric 3216](https://github.com/KiCad/kicad-footprints/blob/master/Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod). Add pad shape details, net ties, solder mask, paste, thermal vias, tolerances and courtyards before fabrication.

**Model boundary.** Replay the hot nine-port R and L matrices and contact temperatures from the prior coupon solve. U1 temperature proxies both FETs. The coupons use test pads. This preserves mutual terms and placement variation but omits dynamic copper modes, real-package feedback into temperature, and new pin geometry. A prescribed PWM source uses a triangular on-current and Gaussian edges from Miller charge, nominal driver impedances and assumed 2.5 V plateau. Fit a monotone cubic V(Q) to both Coss and Qoss at 15 V. Include hard commutation V·Q, recovery scaled from the 16 A test, gate charge drawn through the linear regulator, overlap, 12 ns dead times, winding losses, capacitor loss and copper. AC excess winding resistance defaults to 28.5 mΩ times the square root of frequency relative to 500 kHz. Core loss defaults to 8 mW at 1 A peak-to-peak and 500 kHz, scaling with ripple and frequency to powers 2.4 and 1.5. These two coefficients are uncalibrated sensitivity inputs. Include the parallel self-capacitance implied by SRF. Interpret high-frequency peaks cautiously, especially above the extraction band.

**Independent comparisons.** [Sweep](../../../tools/research/buck/verify8c.py) 400 frozen boards in 200 pairs, three lines per board. Four exceed the output MLCC temperature range under inherited conditions. Keep their rows blocked. Measure peak-to-peak ripple through a fourth-order 20 MHz Butterworth response and report unfiltered peaks separately. Screening limits of 15 mV and 2.4 A are study choices. Minimize worst loss, filtered ripple and maximum individual capacitor RMS current. Temperature stays in the separate electrothermal control. Screen with 128 harmonics and eliminated constraints. Reference uses 512 harmonics, a separately remeshed network and an augmented current/voltage system. Compare skyline code against an independent exhaustive implementation.

| 4.7 µH nominal | p95 relative error | Maximum | Matched edit directions |
|---|---:|---:|---:|
| Loss | 0.252% | 0.531% | 195/198 |
| Filtered ripple | 1.725% | 5.027% | 193/198 |
| Highest capacitor RMS | 0.499% | 1.284% | 196/198 |
| Unfiltered ripple | 72.02% | 82.66% | 166/198 |

[Ledger](buck-components.csv). After warmup, on cached networks, 2.934 s for screening versus 9.590 s reference (3.27×), excluding extraction, I/O and refinement. Isolating harmonic truncation on the same reference networks gives 0.426% p95 filtered ripple error. Both initial paths admit 50 and agree on 13/13 frontier members. Keeping candidates up to 18 mV plus blocked cases queues 72. [ngspice](../../../tools/research/buck/spice8c.py) matches three averaged control circuits over 1,619 AC samples within 7e−14 relative complex error. Independently stamp coupled inductors and controlled resistance sources for each finalist at all lines and 0.5, 5, 20, 26 and 100 MHz. Across 195 AC checks, maximum deviations were below 4.2e−14 A and 1.2e−15 V. Shared parameters and imposed sources limit these checks to equation and implementation agreement.

[Targeted checks](../../../tools/research/buck/finish8c.py) include both frontiers and layouts within 1.5 mV of the ripple limit. Compare 512 to 1,024 harmonics on the finest mesh and compare 0.65 and 0.55 mm at 1,024. Check every line, flag limit crossings and differences above 2% loss, max(0.25 mV, 5%) ripple, max(5 mA, 3%) capacitor current, max(5 mA, 1%) choke peak or 1° phase. Of 32 checked, six show filtered ripple mesh drift, five remain close to a limit and 21 show unfiltered harmonic drift. v0051-0 and both v0182 variants move into the preliminary pass set. The mixed-resolution frontier drops v0144-0 and v0181-0, leaving 11, all retained by the initial screen. Only v0295-1 among the original 13 clears both final drift checks including unfiltered peaks. No exhaustive finest-mesh claim.

**Sensitivity.** Repeat at 400 kHz with minimum L and C, maximum DCR, gate charge, channel resistance and idle current, full test recovery charge, tripled AC excess and core coefficients and −0.15%/K output drift. At 600 kHz use maximum L and C, +0.1%/K drift, zero recovery, core and excess winding terms. These are two correlated probes. They cannot bound all component combinations. With 4.7 µH the slow case reaches 2.467–2.528 A, eliminating every candidate. The fast-clock case admits 63 and shares nine of its 15 leading layouts with nominal.

[Same-package substitution](../../../tools/research/buck/alternate8c.py). Repeat the entire comparison for the XGL4030-562MEC, aggregating worst values over all nine line/scenario combinations. [Ledger](buck-562.csv). Cached-network time was 4.45 versus 13.54 s. Direction matches were 194/198 for loss, 192/198 for filtered ripple and 195/198 for capacitor current. Respective p95 errors were 0.201%, 1.666% and 0.524%. Screening admitted eight, enumeration seven. The 28-member review queue retained all three reference leaders. Recheck every initial pass and near miss, including v0329-1, which passes on refinement. Ten reviews yield eight preliminary passes. All ten show wideband harmonic sensitivity. The three leading layouts remain unchanged. Additional ngspice checks cover these three on the finest mesh at nominal clock and five frequencies per line.

| Provisional leader | Worst loss | Filtered ripple | Peak choke | Highest capacitor RMS | Minimum phase margin |
|---|---:|---:|---:|---:|---:|
| v0291-0 | 898 mW | 11.12 mV | 2.337 A | 0.348 A | 58.24° |
| v0291-1 | 889 mW | 11.75 mV | 2.336 A | 0.342 A | 58.18° |
| v0329-0 | 868 mW | 14.17 mV | 2.343 A | 0.553 A | 60.63° |

Both v0291 variants exceed the filtered mesh drift budget on at least one line. v0329-0 has less than 1 mV filtered headroom. Unfiltered swings are approximately 32–34 mV. Preserve alternatives and require measured impedance, magnetic loss, controller and package validation before sign-off. Keep wideband peaks out of fast rejection decisions. A screen can preserve the reference frontier while the reference itself remains uncertain.

**Separate numerical control.** [Electrothermal ledger](buck-m8c.csv) includes the original synthetic bank models, 400 boards and 23 M7 controls. [Screen](../../../tools/research/buck/search8c.py) uses M8b.6 at 0.95 mm electrical span. Remesh the reference at 0.80 mm, 0.20 mm thermal pitch and 0.10 ns step. Rebuild 31 selected boards at 0.65/0.16 mm and 0.075 ns, then 23 at 0.55/0.125 mm and 0.05 ns. Include all 23 prior controls through the finest level. Check each line individually and repeat passive extraction at each targeted level. Six 9 GiB workspace refusals passed on serial retry with an 11 GiB allowance. Count both attempts. [Independent audit](../../../tools/research/buck/audit8c.py) found 18 preliminary passes at each of the first two levels. The raw screen captured 6/6 switching leaders plus two extras and 15/15 seven-axis leaders. Direction matched 197/200 loss, 190/200 ripple and 196/200 temperature changes. Nine selected boards cleared all convergence gates, 14 remained unresolved and eight failed limits. All 23 prior controls exceed the resistance drift budget. Summed worker times for the 400 were 1,639 s screen and 5,081 s reference, or 2,019 s screening plus selected audits before another 2,193 s of targeted checks. Cached part timings above exclude these costs. No temperature, production feasibility or broadband accuracy claim follows from the discrete replay.

Reproduce from `tools/research/buck` with single-threaded BLAS and `NGSPICE` pointing to the batch executable. Use the frozen M8b.5 population, M7 controls and a fresh output directory. In the commands below replace SRC, OUT and M7 with those directories. The serial retry is for hosts with sufficient memory.

```sh
python bench8c.py SRC OUT
python target8c.py SRC OUT
python gate8c.py SRC OUT
python target8c.py SRC OUT --serial-retry
python target8c.py M7 OUT --control
python gate8c.py M7 OUT --control
python audit8c.py SRC OUT M7
python verify8c.py SRC OUT
python verify8c.py SRC OUT --refine
python finish8c.py SRC OUT
python finish8c.py SRC OUT --spice
python alternate8c.py SRC OUT
python alternate8c.py SRC OUT --review
python ledger8c.py SRC OUT
```

## TODO after the first end-to-end pipeline

Proceed through M9–M12 with research models. Earlier hold decisions above record what each experiment established at the time. The following work can run in parallel or resume after the pipeline works. **Keep release disabled** until applicable checks pass. Retain missing evidence, rejected designs and numerical failures in each run.

### Electrical and component accuracy

- [ ] **M0–M3, M8c.1, switched operation.** Replace imposed edges with both nonlinear devices, real driver and bootstrap, package ports, source impedance and measured timing. Include gate charge, recovery, diode conduction, dead time and ringing. Compare node waveforms, RMS and loss partitions to an independently assembled switching SPICE circuit at line and load corners. The M8c AC stamp checks cannot establish switching accuracy.
- [ ] **M5, M8c.1, magnetics.** Obtain bias- and temperature-dependent incremental L, AC winding resistance and core loss for both XGL4030 options. Fit separate DC, AC and core losses without double counting. Hold out frequency and ripple points. Recheck the 4.7 µH slow-clock peak failure and the 5.6 µH headroom.
- [ ] **M5, M8c.1, capacitors.** Replace estimated output temperature drift and ESL with de-embedded complex sweeps across DC bias, temperature, AC amplitude and aging. Check passivity, resonance, antiresonance, unequal current sharing, individual contact heating and RMS limits. Keep the four out-of-range cases blocked until reevaluated.
- [ ] **M8c, M9, regulation and protection.** Confirm the required output window, measurement pins and bandwidth. Exercise line/load steps, startup into prebias, light load, DCM, mode transitions, fault recovery, current-limit tolerance and hot DCR tracking. Verify all loop crossings and stability with the actual control law, delay, capacitor corners, source and load. Include auxiliary power and divider errors.

### Field, thermal and numerical performance

- [ ] **M1–M4, M8b, conductor loss.** Resolve absolute AC resistance and contact sensitivity against independent mesh-converged methods across all seven geometries. Revisit thin diagonals, oblique slots, edges, corners, vias, shared returns, planes, pours and parallel paths. Track open shells, near-degenerate triangles and contact-model differences explicitly. Keep C1 and v0125-0 as regressions.
- [ ] **M4, M8b, broadband limits.** Refine through thickness and across width independently. Cross-check inductance, capacitance, mutual pickup, phase and damping against openEMS and independent quasi-static solvers on matched stackups and ports. Publish the frequency range supported for each observable before extending claims to RF.
- [ ] **M8b.6–M8c, edge convergence.** Vary mesh, reduction order, timestep and harmonic cutoff independently on finalists and borderline designs. Preserve v0144, v0182, v0291 and v0329 pairs. Report raw spikes separately from filtered ripple. Require the inferred design choice and limit classification to settle under further refinement, including individual lines.
- [ ] **M4.6, M5, M8b.6, thermal closure.** Replace inherited coupon temperatures with actual footprints, solder, package thermal paths, vias, board stack and cooling. Recompute local copper and device losses to a fixed point. Check conservation, hotspot movement, ambient extremes and transient heating.
- [ ] **M4.5–M6.5, speed and RAM.** Profile cold extraction, incremental edits, circuit solve, thermal feedback and verification separately. Reduce dense workspace peaks that exceeded 9 GiB. Benchmark matrix-free or hierarchical products and reusable sparse factors against direct controls. Invalidate cached operators on geometry, material, port or model changes. Report peak RAM and end-to-end feasible designs per hour.
- [ ] **M6–M7.5, optimization integrity.** Repeat exhaustive controls with genuinely different placements, widths, topology, stackups and host locations. Audit rejected samples, direction reversals, ties, correlated corners, uncertainty bands, hypervolume and missed feasible/frontier members. Recheck all selectable axes together, including temperature, coupling, cost and area. Preserve ambiguous candidates until resolved.

### M11 follow-up during and after M12

- [ ] **Circuit diversity.** Repeat blind tolerance search and ranking checks with new controllers, capacitor counts, routing families and eventually other circuit types. Keep pilot selection separate from evaluation. Report missed extrema and Pareto members by family.
- [ ] **Manufacturing yield.** Collect measured distributions and correlations by process, lot and component. Validate predicted yield and confidence intervals against unseen lots. Keep targeted adverse samples separate from probability estimates.
- [ ] **Continuous worst cases.** Bound unsampled regions where possible. Report residual gaps, numerical uncertainty and unresolved regions per objective. Keep sampled robustness distinct from guaranteed bounds.
- [ ] **Acceleration.** Profile geometry setup, reuse across nearby builds and incremental solves on end-to-end workloads. Compare wall time, memory, direction changes and missed frontier members against independent controls.
- [ ] **Hardware correlation.** Feed M8a measurements and holdout errors back into M12 coverage reports by model revision. Retain the simulated results separately from measurements.

### Physical evidence and delivery

- [ ] **M8a, when hardware arrives.** Freeze blind predictions before measurement. Record as-built geometry, fixture calibration, de-embedding, bandwidth and uncertainty. Separate calibration and holdout boards, then rerun electrical, thermal and ranking gates.
- [ ] **M9–M11, fabrication.** Replace staging patterns with verified library footprints, pin maps, paste, mask, courtyards, vias and connector constraints. Check stackup, refill, clearances, current paths and assembly limits. Refresh stock, substitutes, lead times and complete BOM cost at the target quantity. Run independent ERC, DRC and connectivity checks after export and reimport.
- [ ] **M12, evidence and deployment.** Ask the LLM for missing operating conditions and sourced component data before ranking. Record provenance, units, model revisions and assumptions. Reject unsupported briefs and stale evidence, preserve privacy hooks, and keep the qualified engine opt-in with comparison and rollback.

## M9. Complete converter synthesis

**Policy change after M10.** Treat all numerical ceilings in earlier experiment controls as historical assumptions. The original M9 and M10 ledgers below used those controls. They do not define electrical requirements for future synthesis. Use the [joint search](#m10-joint-search) for the current interpretation. The original M9 and M10 reproduction commands require commit 9f6d66ae to reproduce the historical selections.

Start with the current research models and keep the TODO gates visible. Enumerate discrete and integrated implementations, switching frequency, inductors and capacitor banks, compensation and feedback, input supply, sensing, protection, connectors and stackup. Produce a complete pin-level netlist with verified parts, qualified land patterns, source evidence and explicit gaps. Return trade-offs across efficiency, price, area, thermal limits, EMI, ripple and robustness.

### M9a. First executable synthesis and placement handoff

[Run the search](../../../tools/research/buck/synthesis9.py) from `tools/research/buck` with the research Python environment. Provide a new output directory. The default [study](../../../tools/research/buck/buck-332.json) supplies the brief and required quantities. The legacy proposed circuit is ignored. Other electrical requirements are rejected explicitly.

```sh
python synthesis9.py results-m9 --study buck-332.json
python -m unittest test_m9
```

The [circuit template](../../../tools/research/buck/circuit9.py) maps the [LM27402 HTSSOP](https://www.ti.com/lit/ds/symlink/lm27402.pdf) and [Q3A switches](https://www.ti.com/lit/ds/symlink/csd17577q3a.pdf) to numbered lands. It adds input filtering, bootstrap, EN divider, VDD bypass, soft start, power-good pull-up, DCR sensing and wire terminals. Select sense resistance for 220 nF to match L/DCR within 2% at nominal temperature. The approximate 3 A protection setting differs from the 2.4 A design screening limit. Nominal soft start is 2 ms. Check both functions under real tolerances before use.

Enumerate 4.7 and 5.6 µH, Type III series resistors of 820, 1000, 1200 and 1500 Ω, and shunt capacitors of 68, 100 and 150 pF. Use the component values from the generated circuit in the control solver. Test three [frozen M8c boundaries](../../../tools/research/buck/ports9.json) across three lines and three scenarios with 1,024 harmonics. Regenerate these inputs with `python ports9.py OUT` using the M8c results directory. These are selected routing proxies with inherited temperatures. The staging board has no solved geometry.

Of 24 circuits, nine passed the provisional M8c limits. Minimize worst loss and filtered ripple while maximizing minimum phase margin and minimum crossover. All three leaders use the 5.6 µH choke and 68 pF shunt. Their worst modeled loss, ripple and peak current are identical at 898 mW, 14.17 mV and 2.343 A because compensation does not change the imposed switching waveform in this approximation.

| Series resistor | Minimum phase margin | Minimum crossover |
|---|---:|---:|
| 820 Ω | 60.60° | 16.13 kHz |
| 1 kΩ | 58.55° | 17.60 kHz |
| 1.2 kΩ | 55.36° | 19.33 kHz |

`search.json` retains every score and case. Each frontier directory contains `circuit.json` with nets, evidence requests and per-part lands, `bom.csv` with unselected parts identified, and `staging.kicad_pcb` for M10. Check all 32 references, 19 nets and 93 pad assignments after reimport. The staging grid, two-layer coupon stack and provisional footprints serve only as a layout interface. Expect library warnings and unrouted connections. No fabrication or purchase authorization follows.

### M9b. Expand the candidate space

- [x] Generate integrated and discrete circuits under the same brief, separate oscillator settings from tolerances, and enumerate divider, compensation, current sense and capacitor choices.
- [x] Attach research part records, copper lands, price and stock snapshots, candidate stackups, auxiliary checks, unsupported conditions and rejection evidence. Keep missing purchasing and footprint data explicit.
- [x] Export placement inputs, reimport routed KiCad boards, check design identity, extract the circuit ports, rescore and retain ranking reversals. The first end-to-end control uses fixed integrated routes.
- [ ] Before release, bind the unselected support parts, validate protection and loop behavior, verify the layout library and rerun on host-routed discrete and integrated candidates with thermal feedback. Carry these into M10–M11 and the TODO gates.

**Search contract.** [Catalog](../../../tools/research/buck/catalog9b.py) and [enumeration](../../../tools/research/buck/search9b.py) target the original 11–15 V, 3.32 V, 5 W brief only. There are 288 LM27402 and 24 TPS62933 circuits. Each sees 27 cases, the Cartesian product of three frozen networks, three lines and the M8c nominal, slow and fast probes. These probes correlate tolerances. A complete corner sweep remains open. Two or four input MLCCs and one or two output MLCCs are populated. Open missing current paths exactly, retaining mutual impedance among active paths. Compare original and doubled feedback resistances. The discrete stage explores three series compensation resistances, two shunt capacitances and three DCR trip resistors per inductor.

| Stage | Program | Low / nominal / high clock | Choke options |
|---|---|---|---|
| LM27402 | 20 kΩ FADJ | 400 / 500 / 600 kHz | 4.7 or 5.6 µH |
| TPS62933DRLR | RT open | 450 / 500 / 550 kHz | 4.7 or 5.6 µH |
| TPS62933DRLR | RT grounded | 1000 / 1200 / 1350 kHz | 2.2 µH |

The [TPS62933 sheet](https://www.ti.com/lit/ds/symlink/tps62933.pdf) supplies DRL0008A lands, internal channel ratings, clock settings, timing limits, SS charging current and the 3.3 V guidance in Table 10-2. Use the M5 temperature curves, a 0.8 V divider reference, 33 nF soft start, a 100 nF bootstrap capacitor and internal current limiting. Test minimum effective output capacitance, nominal inductor ripple, on/off times, and high and low current limits. The 5.6 µH trial departs from the typical 4.7 µH recommendation. Internal compensation, actual switching losses and off-table loop stability remain unverified. Use explicit sensitivity assumptions of 5 ns edges, 6 nC total gate charge and 2 nC effective commutation charge. These are separate from the discrete MOSFET model. [Coilcraft XGL4030-222MEC](https://www.coilcraft.com/en-us/products/power/high-voltage-inductors/xgl/xgl4030/xgl4030-222/) adds 13.5/15 mΩ typical/maximum DCR, 40 MHz SRF and bias points at 3.1/5/7 A.

Check nominal enable divider voltage, soft start, feedback tolerance, bootstrap sag and bias filter drop where applicable. Include enable divider and filter dissipation. Compare hot DCR drop at peak current to a low trip threshold including 1% resistor tolerance and comparator offset. All original 208 trials failed. Keeping the thresholds fixed, add the off-table integrated option and another discrete sense option. The discrete survivors use 12 kΩ and 5.6 µH, giving a nominal 3.81 A trip. The high-offset estimate at typical DCR reaches 4.199 A, close to the last 4.2 A bias point. Cold protection remains unresolved. The integrated 100 nF local bypass and auxiliary transients are present in the circuit but outside the six-site harmonic bank model.

**Results.** [Full ledger](buck-m9b.csv). Eight provisional passes, six discrete and two integrated, all at 500 kHz nominal with 5.6 µH and all six bank sites populated. Require 15 mV filtered ripple and 2.4 A peak, retaining the M9a margin checks for discrete control. Unknown integrated margins are never assigned a numerical pass. Minimize loss, filtered ripple, partial unit-price subtotal, summed copper land area and static divider span. Preserve ties. Keep stage-specific frontiers alongside this exploratory comparison. Additional discrete objectives maximize minimum phase margin and minimum crossover. Three discrete and two integrated choices survive the respective stage frontiers.

| Template | Worst modeled loss | Filtered ripple | Partial USD | Unselected support positions |
|---|---:|---:|---:|---:|
| Discrete | 901 mW | 14.17 mV | 16.78 | 22 |
| Integrated | 698–699 mW | 13.71 mV | 9.69 | 10 |

Use these figures for prioritization only. Prices include the M8c main parts and a [TPS62933 listing](https://www.digikey.com/en/products/detail/texas-instruments/TPS62933DRLR/15853991) at $1.50. No cost is imputed for unselected parts. Both templates flag capacitor stock gaps. Land area omits spacing and routing. Internal compensation evidence, supported BOM, completed layout and temperature checks are required before choosing a winner.

[Verification](../../../tools/research/buck/verify9b.py) independently enumerates nondominated sets. On the recorded run 128 harmonics with eliminated constraints took 9.36 s, versus 22.73 s at 512 harmonics with augmented equations, excluding exports and routed extraction. All 312 screening decisions and three frontier sets agree. Maximum relative differences were 0.034% loss, 1.37% filtered ripple and 0.076% peak current. After collapsing duplicate pairs, signs matched 640/640, 177/178 and 144/144 respectively for reference differences above 1% of the larger value. Raw ripple differed by up to 50.6%. This compares numerical implementations with shared assumptions.

**M10 handoff.** Each exported candidate has numbered pins, a BOM, detailed cases, two staging boards and a manifest with limitations. The [routing control](../../../tools/research/buck/route9b.py) exercises the 500 kHz integrated path. The [feedback reader](../../../tools/research/buck/feedback9b.py) checks the circuit, land sizes, net mapping, stack, KiCad DRC and file hash. Permit only the recorded library warnings. Use representative source/drain terminals for the discrete bridge. Extract populated branches only, remove the synthetic pickup and apply the dispersive impedance at each harmonic. Keep inherited device temperatures, room-temperature copper and one cell through thickness. Limit the field model to 120 MHz with relative permittivity 4.2. Compare both paths at 80 harmonics to stay inside the band.

Both integrated divider variants were routed on each stack. All four boards have zero unconnected items and 18 library warnings each. Compare 1.6 and 1.15 mm span. Both levels preserve the decision reversal. The common proxy gives 13.72 mV, the 18 µm copper / 0.382 mm core gives 15.61 mV, and the 35 µm copper / 1.53 mm core gives 14.46 mV. Both foil and spacing change together. Retain all four for review, including the two that lose eligibility. The staging geometry, library, inherited temperatures and assumed dynamic parameters prevent release.

Reproduce with single-thread BLAS, the research Python environment, `HASLAM_KICAD_CLI` and `NGSPICE`. Use empty output directories. For the routing control, run the route command for both exported integrated candidate directories in FULL.

```sh
python search9b.py QUICK --screen
python search9b.py FULL
python verify9b.py QUICK FULL
python route9b.py FULL/integrated-500-562-4-2-1-0-0-internal
python route9b.py FULL/integrated-500-562-4-2-2-0-0-internal
python feedback9b.py FULL
python -m unittest test_m9b
```

## M10. Autonomous placement and routing

**Historical control.** The [evolutionary search](../../../tools/research/buck/evolve10.py) produced 120 distinct placements and 240 distinct DRC-checked layouts. See the [paired ledger](buck-m10.csv). Its discrete rejection count depended on experimental ceilings that the brief never requested. No layout is cleared for manufacture.

### Package escape before global routing

HaslamPCB already has two useful pieces. Its [BGA escape planner](../../../haslam/src/haslam/route/escape.py) assigns sides, layers and candidate dogbones using tile capacities. Its [placement logic](../../../haslam/src/haslam/place/escape_band.py) keeps space for exits. Earlier [negotiated window repairs](../routing/bga-window-repair.md) found no repeatable improvement. [Altium's fanout controls](https://www.altium.com/documentation/altium-designer/pcb/routing/interactive) distinguish direct access, via selection and escape to the package edge. [Matching-based escape research](https://scholars.lib.ntu.edu.tw/entities/publication/374611b8-bf3c-4d55-9575-b19a0826c641) motivates assigning scarce exits together.

Use a common package boundary contract. Supply the pad, net, rules, layer pairs, nearby obstacles and destination sector. Return legal copper to an exit, a reserved area, remaining layer choices and any binding constraint. Keep the grid planner for BGAs. For the two opposing rows on these buck controllers use [bounded matching](../../../tools/research/buck/escape10.py). Test pitch first. Enumerate straight, staggered and spread exits in pin order. Include virtual via disks in collision checks, try the most constrained pin first, cap search at 1,024 trials per side and cache the local pattern. A timeout means unknown feasibility. Place neighbors outside the escape band. Emit a via only where a route changes layers.

The [two-layer router](../../../tools/research/buck/maze10.py) grows trees using A* with bend, via and neck penalties. Use a 0.1 mm grid, 0.2 mm signal width and clearance, 0.6/0.3 mm through vias, and exclude holes on pads. On failure retry with temporary passive access corridors, then prioritize a blocked net and repeat both modes. After four attempts move the parts. The archived paired electrical control used the earlier blocked-net-only retries. Run the newer policy in a fresh directory.

| Fresh placements, same circuits and seeds | Integrated / 50 | Discrete / 50 |
| --- | ---: | ---: |
| Direct maze from lands | 0 | 0 |
| Controller escape | 44 | 17 |
| Controller plus passive reservation alone | 43 | 19 |
| Either reservation policy | 47 | 24 |
| Four attempts including reprioritization | 49 | 34 |

The [paired experiment](../../../tools/research/buck/fanout10.py) uses 0.65 mm preferred power traces on the standard stack. Success requires KiCad connectivity and DRC with only library warnings. Including failures, controller escape averaged 0.23 / 0.57 s routing per integrated / discrete placement. The retry policy averaged 0.25 / 1.39 s, or 1.13 / 2.03 s including export and inspection. A quick failure can make direct routing look cheap. No BGA was in this benchmark.

### Search and audit

Use the two integrated and three discrete M9b frontier circuits. The [placer](../../../tools/research/buck/place10.py) scores pin distances and power neighborhoods on a fixed 60 × 50 mm outline with provisional body envelopes and fixed orientations. Each architecture starts with 20 independently placed families. Each next generation takes six parents from the accumulated pool by rotating weights on loss, filtered ripple, length and via ranks with feasibility penalties. Move one to four parts for 16 descendants and introduce four fresh placements. Stop after two such rounds. Preserve both stack options and compare narrow and wide siblings on identical centerlines. Each family has up to 18 placement trials. The ledger includes accepted boards only. Family clocks include 165 unsuccessful routing attempts, two DRC failures and eight rejected numerical attempts.

Reimport the boards, verify pins, lands, stack, connectivity and hashes. Each integrated / discrete board has 18 / 32 library warnings. Compare 80 harmonics and a 2 mm cycle-space field solve with separately remeshed 1.5 mm QR extraction, 128 harmonics and constrained circuit solve. Both use a 78 MHz field band, one thickness cell, representative bridge contacts, ambient copper and inherited device temperatures. This checks numerical agreement within the same model. It does not establish physical accuracy, control stability, RF performance, or layout-specific thermal safety.

| 120 boards per architecture | Integrated | Discrete |
| --- | ---: | ---: |
| Reference passes by generation out of 40 | 4, 11, 23 | 0, 0, 0 |
| Loss absolute relative error, median / p95 / max (%) | 0.034 / 0.38 / 2.05 | 0.127 / 0.69 / 1.07 |
| Filtered ripple relative error (%) | 0.30 / 1.84 / 3.47 | 0.73 / 2.41 / 4.66 |
| Peak current max absolute error (mA) | 1.56 or less | 2.90 or less |
| Width direction, loss and ripple | 60/60 each | 60/60 each |
| Child vs parent direction, loss / ripple | 64/64, 64/64 | 64/64, 62/64 |
| Raw screen overlap ignoring feasibility | 20/20 | 35/37 |

Child comparisons include rerouting and width changes. All changes over 1% of the larger reference value agreed in direction for loss and filtered ripple. No pass/fail mismatches. The independent pairwise oracle and production frontier agree on the reference scores. Both the raw screen and rescoring all 69 boards within 18 mV and 2.45 A recover exactly the 14 eligible integrated tradeoffs. An empty discrete feasible set gives no preservation evidence. For an exploratory unconstrained comparison, require separate ±2.5% loss and ±5% ripple intervals to be strictly ordered with no worse length and via count before pruning. Rescoring 40 integrated and 57 discrete layouts recovers both entire unconstrained fronts. These retrospective guards require fresh holdouts. No claim extends to unseen placements.

The [finer 1.2 mm solve](../../../tools/research/buck/refine10.py) covered all finalists and boards within 0.5 mV of 15 mV, 25 in total. Maximum changes were 0.181% loss and 1.97% ripple with no eligibility changes. The discrete near miss d01-000-0 stayed at 15.15 mV. A separate [sizing study](../../../tools/research/buck/size10.py) tried 12 narrower and 24 mixed-width discrete boards. None passed all limits. Two narrower variants below 15 mV violated peak and hot DCR protection.

[Serial paired timing](../../../tools/research/buck/time10.py) sampled every fifth family, alternated solver order and warmed both paths. The screen won 24/24, taking 24.61 s versus 59.74 s including field setup (1.82× integrated, 2.70× discrete, 2.43× combined). Across the concurrent control the screen used 414.8 worker-seconds, reference 972.9, and placement through screening 804.7. Replaying the eligibility shortlist adds 194.4 worker-seconds. That projects 999.1 versus 1,362.8 worker-seconds including common placement and routing, assuming identical proposals. This is a work estimate, not measured end-to-end wall speed. Timing excludes independent audit reruns and later sensitivity studies.

### Reproduction and remaining work

Run from tools/research/buck with the M9b FULL output, KiCad CLI, Numba, the Haslam Python package and single-thread BLAS. Use a fresh RUN. Omit --control to use the passive retry policy. For the archived study, replay accepted seeds from its manifest. A numerical fix excludes exactly absent ports before the passivity eigenvalue check, so fresh generation may accept formerly rejected seeds. The replay checks every emitted track and via. For a selective run use audit10.py RUN 3 --shortlist or --guard. The complete report requires exhaustive references.

```sh
python evolve10.py FULL RUN --control
python replay10.py RUN
python audit10.py RUN 3
python report10.py RUN
python refine10.py RUN
python size10.py RUN
python size10.py RUN --mixed
python fanout10.py FULL RUN
python fanout10.py FULL RUN --extended
python fanout10.py FULL RUN --repair
python time10.py RUN
python -m unittest test_m10
```

- [ ] Connect the package contract to the host BGA planner. Include board-specific mask and fab constraints, rotation, adjacent packages, paired signals, actual exit demand and legal layer pairs. Recheck translated cached patterns against external obstacles. Separate proven capacity failures from exhausted search. Test real BGA grids and four-sided fine-pitch devices on held-out boards.
- [ ] Return failed corridors to placement, optimize continuous ground returns and pours, retune discrete sense and component choices within fault limits, and rerun thermal and stability verification. Compare evolution against equally budgeted independent starts. Include failed seeds in a holdout speed and recall study with the retry policy enabled.

### M10 joint search

**Scope.** Develop the physics submodule independently. Use the discrete converter as a regression fixture for placement, return continuity, branch currents and tradeoff selection. No changes to the host placer or router. The original brief leaves ripple, measurement bandwidth and other performance preferences unresolved. Report both 20 MHz filtered and modeled wideband ripple. Do not infer a ripple ceiling, peak current budget or desired control margins. Report the modeled operating limits separately, including protection trips and nonpositive margins. Multiple loop crossings require review. Keep all cases in the exhaustive audit. A simulation without flags is not a hardware qualification.

**Reusable pieces.** A [return requirement](../../../tools/research/buck/return10.py) specifies the net, layer, polygon, stitch positions and routing anchor. Before routing, keep competing bottom copper and vias outside its envelope. After KiCad refill, require one connected piece covering the interior and the stitch annuli. Check actual holes on the requested net and layer, then reimport the saved copper. The interior check allows 0.1 mm at the boundary for rounded corners. The [fixture](../../../tools/research/buck/pour10.py) supplies a rectangular 5 or 7.2 mm wide bottom pour beneath the power path. This protects a local return corridor. It does not ensure continuous reference for every signal.

[Pruning](../../../tools/research/buck/pareto10.py) compares objective vectors in native units. Exact ties survive. With supplied error radii, discard only when the worst case of one candidate dominates the best case of another. The caller owns error bounds. Point pruning offers no guarantee on a different mesh. Select parents from successive fronts using normalized crowding distance, with at most one parent per geometry family. Keep this search budget separate from the reported frontier.

**Joint experiment.** Compare 18 distinct placements with two pour widths each. Vary input count (2 or 4), output count (2, 3 or 4), placement, trace width and stack. Reuse each extracted field with six R4/C10 pairs. Additional capacitor pads each get a separate port, ESR, ESL, bias response and solved branch current. Use the hotter inherited output capacitor temperature for added parts. The prescribed PWM model permits sharing the switching solution across compensation variants on one layout. Recompute the averaged loop for every network. Changing the power stage or adopting a closed-loop switching model invalidates that reuse.

[Ledger](buck-m10-joint.csv) covers 216 circuit/layout combinations, 27 cases each. All 36 routed layouts passed connectivity and DRC apart from library warnings. Six placement seeds were rejected before the study filled its slots. No modeled current trip, nonpositive margin or multiple crossover was reported. The two extremes illustrate why a scalar cutoff was inappropriate. The lowest loss is 0.682 W at 15.80 mV. The lowest filtered ripple is 11.50 mV at 0.742 W. Both remain selectable.

| Minimize unless marked ↑ | Reference candidates | Fast overlap | Layouts retained for verification |
| --- | ---: | ---: | ---: |
| Loss, filtered ripple | 66 | 66 | 11/36 |
| Add length and vias | 96 | 96 | 16/36 |
| Loss, filtered ripple, partial cost, phase ↑, gain margin ↑, minimum crossover ↑ | 108 | 108 | 36/36 |

The reference uses exhaustive pairwise dominance, QR field reduction and a constrained circuit solve with fresh switching calculations. The screen uses cycle-space reduction, condensed constraints and compensation reuse. Both use 128 harmonics, a 78 MHz field band and 1.5 mm target span. Worst relative difference across measured loss, ripple, peak and margins was below 4 × 10⁻¹¹ percent on this shared discretization. Both loss and ripple direction agreed on 18/18 width changes. Phase and gain direction each agreed on 180/180 comparisons across widths and compensation changes. The original 2 mm, 80-harmonic pilot missed two of eleven loss/ripple layouts and reached 33.4% wideband error. Matching harmonics alone still missed those layouts. Do not use the coarse mesh alone to prune.

**Speed and accuracy.** [Six warmed serial pairs](../../../tools/research/buck/serial10p.py) alternating solver order took 20.94 s versus 73.45 s, 3.51× for extraction plus six component choices per layout. Timing excludes placement, routing, KiCad and verification. Pruning counts above replay the exhaustive control. They are not wall time savings. [Three independent rechecks](../../../tools/research/buck/check10p.py) at 1.2 mm changed filtered ripple by at most 0.030 mV, loss by 0.74 mW and phase by 0.055°. For those boards ngspice agreed within 1.1 × 10⁻¹⁵ V and 1.2 × 10⁻¹³ A at harmonics 1, 3, 11, 40, 100 and 128 at nominal clock and 15 V. This checks AC circuit assembly using the same excitations and extracted impedance. Component data, inherited temperatures, assumed edges, startup, transients, switching stability, EMI, fabrication and hardware remain open.

**Reproduce.** Use the M10 environment and a fresh RUN. Omit --pilot to skip the two historical screens. The final command below is a separate selective run. Pass the desired axes explicitly. The ledger's board column identifies shared copper, with R4 and C10 specified by the circuit column. The check command regenerates matching component values and verifies unchanged routing.

```sh
python study10p.py RUN --pilot
python trade10.py RUN
python serial10p.py RUN
python check10p.py RUN p07-1-1000-68 p13-0-1200-68 p02-0-820-100
python study10p.py SELECTIVE loss_W filtered_V
```

### M10 automatic returns

The [geometry planner](../../../tools/research/buck/paths10.py) accepts arbitrary single-polygon terminal shapes in board coordinates. The electrical input maps each return net to its associated forward nets. Specify this mapping from the netlist and current intent. Geometry alone cannot tell which reference a signal needs. The KiCad adapter reads a two-layer board's outline, front SMD lands, existing copper and keepouts. Supply fabrication clearances and widths explicitly.

Grow shared signal trunks in free space. Use direct visibility where possible, otherwise traverse a constrained triangulation and shorten the path across visible portals. Sample via sites on offset pad boundaries. Reject blocked annuli and launches, then backtrack over competing sites with the most constrained pad first. Join the projected trunks and stitches on the reference layer. Clip neither the requested corridor width nor the fabrication clearance to force a solution. Reserve prior return domains before planning subsequent ones. The converter can also use [terminal-driven returns](../../../tools/research/buck/pour10.py) via `generate(d,seed,width,planner=automatic(d,half))`. The converter adapter supplies the modeled return terminals, then the existing maze routes the remaining nets. This adapter protects a bounding box and does not guarantee an uninterrupted reference beneath every later maze segment.

**Evidence.** The [controlled study](../../../tools/research/buck/loops10.py) exercised 100 distinct terminal configurations with paired 1.4 and 2.3 mm corridor widths. Each family varied terminal positions, rectangular, oval and circular lands, orientations and forward width. The slot is an angled reference-layer exclusion. All 200 saved boards passed KiCad refill, connectivity and DRC apart from library warnings. Reopened polygons covered the projected forward traces and stitch annuli. The vectorized site search reproduced all recorded segment endpoints and vias. A separate discrete buck smoke test routed the power returns and passed KiCad. These are routing and impedance fixtures, not functional qualifications of five products.

| Topology | Boards | 1 mm reference front | Recovered from 1.4 mm first front | Recovered from first two layers |
| --- | ---: | ---: | ---: | ---: |
| Point to point | 40 | 3 | 3 | 3 |
| Series element with shunt branch | 40 | 7 | 6 | 7 |
| Multidrop supply | 40 | 8 | 8 | 8 |
| Separate analog and digital returns | 40 | 4 | 4 | 4 |
| Angled reference exclusion | 40 | 3 | 3 | 3 |

[Ledger](buck-m10-loops.csv). Rank within each topology by maximum self resistance, maximum self inductance, maximum absolute mutual inductance at 10 MHz and saved return area. Those are experiment axes. Use the generic vector functions for other selections. Compare impedance matrices by maximum relative Frobenius error over 0.1, 1, 10 and 30 MHz. Each field uses one through-thickness cell. A 0.05 mm contact inset avoids boundary errors on simplified curved pads. Changing the inset to 0.075 mm changed impedance by up to 3.56% on ten controls.

- On the same 1 mm mesh, cycle-space reduction and QR agreed to within 1.5 × 10⁻¹⁴ relative matrix error. Independent exhaustive dominance recovered the same 25 front IDs. All 100 self-resistance, 100 self-inductance and 60 mutual comparisons agreed in direction. Ten direct complex constrained solves also agreed with QR at 10 MHz on the original 1.4 mm meshes to within 4 × 10⁻¹⁵.
- Remeshing from 1.4 to 1 mm changed impedance by 2.98% median, 11.30% p95 and 24.45% maximum. Self directions held but four of twenty mutual changes on the separate returns reversed. Across six targeted controls, including the largest error and the missed filter layout, moving from 1 to 0.7 mm changed impedance by up to 2.45%. These are sensitivity checks, not error bounds.
- Replaying [two-layer pruning](../../../tools/research/buck/pareto10.py) retained 84 of 200 for refinement and recovered 25/25 in this sample. The single coarse front retained 35 and missed one. Treat two layers as an optional workload policy. Use matched resolution for direction-sensitive comparisons. Test unseen circuit families before relying on pruning.
- Planning from loaded boards took 10.75 ms median and 20.36 ms p95 in replay. Ten serial matched 1 mm field pairs alternated order and took 3.54 s screen versus 5.19 s reference, 1.47× including extraction. Across all 200 boards, separate concurrent runs used 96.86 and 168.48 worker-seconds. Neither timing includes KiCad. The ledger's plan_s records the initial non-vectorized generation.

**Reproduction.** Run with Shapely 2.1 or newer and the earlier research environment. The optional fourth argument of refineloops10.py accepts a front count for selective reference work. The full audit requires every row.

```sh
python loops10.py RUN 20
python refineloops10.py RUN 20 1
python refineloops10.py RUN 20 1 screen
python auditloops10.py RUN 20 --dense
python auditloops10.py RUN 20 --matched
python replayloops10.py RUN 20 1
python -m unittest test_paths10
```

**Open work.** Replace sampled stitch locations with continuous optimization where needed, negotiate conflicting return domains, support multilayer transitions and pours with interior cutouts, and refine meshes near contacts and narrow branches. A blocked search is not proof of infeasibility. The current adapter assumes unique front SMD terminals, straight stitch launches and through vias. Keep placement priors in fixtures. No host integration.

### M10 adaptive current mesh

**Decision.** Use local refinement as an opt-in screening step and independently remesh contenders before reporting tradeoffs. On the [200-layout control](buck-m10-adaptive.csv) this recovered all 25 reference front IDs after rechecking 62 layouts. Screening alone missed point-10-1 and included filter-14-1. These are numerical comparisons within the single-depth field model. The 0.7 mm reference is a comparison mesh, not physical truth.

**Algorithm.** [amr10.py](../../../tools/research/buck/amr10.py) solves the sparse resistive saddle-point problem for every port before spending work on dense magnetic interactions. From edge flux and triangle geometry it estimates four contributions per face.

- Joule loss adjacent to contact boundaries and on via walls.
- Current in slender triangles, using the longest edge relative to its altitude as a local proxy for narrow branches.
- Local Joule loss throughout the board.
- Tangential sheet-current jumps across shared edges.

Normalize each contribution per excitation so strong ports cannot mask weak ones. Rank by the largest normalized contribution times diameter. Bisect the longest marked edges and conform their neighbors, including barrel seams. The default per-pass growth budget is 18% of the current face count. A conservative allowance for neighboring splits limited actual mean growth to 8.0%. Further passes recover complex currents at each supplied frequency, re-mark and reuse unchanged magnetic interaction blocks. The optional relative stopping criterion requires two consecutive small changes in both resistive and reactive matrices. A budget stop provides a usable estimate with no assertion of convergence. Even stability is not an error bound.

The [board adapter](../../../tools/research/buck/feedback9b.py) accepts a refinement dictionary with frequencies in Hz, levels, face_limit, fraction and optional rtol. The adaptive path owns its cycle-space solver and returns refinement history. The prior fixed-mesh solver remains available. In a separate smoke test the automatically routed discrete buck grew from 1,759 to 1,920 faces on one pass.

**Validation.** Use the same saved copper, contact inset and frequencies as the automatic-return experiment. Compare a single sparse-guided pass from a 1 mm mesh with a fresh 0.7 mm triangulation solved by dense QR. Use the maximum relative impedance matrix error across frequency for each layout. The 1 mm baseline had median / p95 / maximum differences of 1.07 / 3.21 / 8.49 percent. Adaptive differences were 1.02 / 2.53 / 5.25 percent. Only 98 of 200 layouts moved closer individually. The benefit was concentrated in the tail.

| Topology | Median / p95 error (%) | Raw overlap | Rechecked | Final overlap |
| --- | ---: | ---: | ---: | ---: |
| Point to point | 0.90 / 1.94 | 3/4 | 8 | 4/4 |
| Series and shunt | 1.63 / 5.07 | 6/6 | 20 | 6/6 |
| Multidrop | 1.14 / 2.35 | 8/8 | 13 | 8/8 |
| Separate returns | 0.88 / 1.53 | 4/4 | 16 | 4/4 |
| Angled exclusion | 0.94 / 1.61 | 3/3 | 5 | 3/3 |

All 100 maximum self-resistance, 100 maximum self-inductance and 60 nonzero maximum mutual-inductance changes at 10 MHz had the correct sign on paired corridor widths. This includes the four previously reversed mutual comparisons. Replay the first two adaptive Pareto layers per topology against all independent reference scores using the previous four axes. No scalar performance limits. This sample does not guarantee recall on unseen layouts.

**Convergence.** [Seven targeted controls](buck-m10-sensitivity.csv) include the six earlier mesh outliers and the newly missed point-to-point layout. Rebuild each at 0.5 mm and independently solve with QR. Three nested adaptive passes moved closer to that reference than one pass in five cases. The maximum difference after three passes was 2.29%. Filter-15-1 moved from 2.10% to 2.29% despite just 0.245% change on the last pass. Separate returns also ended slightly farther from the reference. Uncached QR on each final adaptive mesh agreed within 5.6 × 10⁻¹⁵ relative error. This isolates mesh sensitivity from solver and cache discrepancies. Investigate independent remeshing at constrictions, stronger error estimators for contacts, and sensitivity to contact size and through-thickness resolution.

**Speed.** [Ten serial comparisons](../../../tools/research/buck/checkamr10.py) used both widths of the first placement in each family, reversing order between widths. Board read through extraction and sweep took 3.61 s for the base cycle solver, 4.15 s adaptive and 12.35 s for the finer QR reference. Adaptive cost 15% more than the base and was 2.97× faster than the finer solve, winning 10/10. An earlier two-way run took 5.65 and 17.60 s respectively. Concurrent study sums were 222.8 adaptive worker-seconds plus 164.6 for the retained controls versus 553.9 for the exhaustive 0.7 mm solves. This is a replayed work estimate with varying contention. It excludes routing and KiCad.

**Reproduction.** Start with the prior RUN containing the 200 hashed boards and 1 mm reference files. Use one BLAS thread. The first command evaluates all adaptive candidates. For a selective run append `adaptive 2` to the 0.7 mm command. The complete audit requires all references.

```sh
python studyamr10.py RUN 1 1 2
python refineloops10.py RUN 20 0.7
python auditamr10.py RUN
python checkamr10.py RUN
python -m unittest test_amr10
```

## M11. Robust optimization

**First control.** The [224 candidate ledger](buck-m11.csv) reuses the 36 M10 joint search boards with six R4/C10 options each and eight integrated boards from four M10 placement pairs. Each SHA identifies the base board. The circuit key identifies the simulated population. The same lands and routes serve all six compensation networks. This is a finite reoptimization of existing layouts. It cannot recover designs rejected during earlier synthesis.

**Operating envelope.** [Sweep](../../../tools/research/buck/corners11.py) the original 5 W load at 11, 13 and 15 V across three inherited temperature profiles. Each has a nominal case plus 32 combinations. Driver columns identify the profile, line voltage and five endpoint bits in order.

| Variable | 0 | 1 |
| --- | --- | --- |
| Clock, discrete / integrated in kHz | 400 / 450 | 600 / 550 |
| Inductance multiplier | 0.8 | 1.2 |
| Input capacitor multiplier | 0.9 | 1.1 |
| Output capacitor multiplier | 0.8 | 1.2 |
| Remaining M8c parameters including DCR, temperature coefficient and switching losses | LOW | HIGH |

Take each metric's adverse extreme separately. Driver combinations can differ. The paired control uses nominal, 00001 and 11110. Nominal here still sweeps line and temperature. The 297 cases per candidate are sampled bounds. Intermediate resonances, independent variation within the remaining card, component mismatches, load transients and actual layout temperatures remain open. The model gives no yield probability.

**Selection.** [Generic ranking](../../../tools/research/buck/robust11.py) accepts candidate metrics, min/max directions, explicit bounds and modeled violations. Keep missing data separate and retain equal vectors. The [study](../../../tools/research/buck/study11.py) accepts an optional JSON profile. For example, this selects three objectives without adding performance limits.

```json
{"objectives":{"loss_W":"min","ripple_V":"min","headroom_A":"max"}}
```

Use optional minimum and maximum maps on the recorded aggregate values. For example, constrain divider_low_V from below and divider_high_V from above. Selecting phase_deg leaves integrated candidates unscored because internal compensation is unknown. The loop view covers discrete designs only. Review warnings and model limits in the individual run files. All 224 passed the existing electrical screens. The smallest modeled current headroom was 62.8 mA.

**Fabrication.** [Process model](../../../tools/research/buck/process11.py) measures straight round-ended tracks, rectangular SMD lands, through vias and saved zone fills on these checked boards. The optional variation map accepts nonnegative radial deviations in mm named etch, registration, drill_radius, edge_error and thickness_error. The optional requirements map specifies minima for width, space, ring, drill, edge, hole_space and hole_to_pad and a maximum for aspect. For example, two opposing copper edges consume twice the etch allowance. Track width excludes pour necks. Aspect uses modeled stack thickness and minimum drill diameter. Refill and run KiCad checks before extraction. The study records limiting feature IDs and signed slack. With no profile the ledger shows nominal geometry and assumes no vendor rules.

All boards have 0.20 mm minimum track width and different-net clearance and 0.15 mm nominal via rings. Every board lacks paste apertures on 42–97 SMD lands. The archived catalog reports 10–22 unselected parts, two or three shortage lines and one unknown stock line per candidate. Partial USD excludes unselected parts. These are historical sourcing inputs. Every row remains unreleased.

**Independent numerical audit.** [Exhaustive comparison](../../../tools/research/buck/check11.py) evaluated 66,528 cases per path. Both use the M10 1.5 mm field setting and 128 harmonics. The fast path uses fundamental cycles, cached exact harmonic grids and shared switching solutions across compensation options. The reference uses dense QR and fresh reference circuit solves. Both share geometry, excitations and component assumptions. The paired reference reproduced all eight archived discrete metrics exactly. Expanding the corners increased worst loss by up to 133.86 mW and filtered ripple by 10.56 mV and lowered minimum phase by up to 2.01 degrees.

| Objectives | Reference candidates | Boards | Fast missing / extra | Missed by paired | Missed by nominal |
| --- | ---: | ---: | ---: | ---: | ---: |
| Loss and 20 MHz ripple | 68 | 13 | 0 / 0 | 1 | 20 |
| Same plus partial cost, current headroom, edge and hole spacing | 128 | 28 | 0 / 0 | 0 | 6 |
| Loss, filtered ripple, phase and gain margins | 57 | 29 | 0 / 0 | 6 | 13 |

Maximum differences were 2.0e-15 W loss, 5.36e-14 V filtered ripple and 3.56e-14 degrees phase. Every pairwise direction including ties agreed across six common axes and three discrete loop axes. These differences measure numerical reuse on a shared model. Hardware accuracy and mesh convergence require separate evidence.

Alternating serial order on p00-0, p16-1, i00-000-0 and i00-003-1 took 7.94 s fast versus 46.65 s reference (5.87×), including extraction and excluding board generation, KiCad inspection and file I/O outside the solver. Summed worker times for the entire population were 125.3 and 1217.4 s under different concurrent loads. Geometry measurement took 6.60 s and three rankings together took 0.73 s on that run.

**Replay.** Use single-threaded BLAS and the M10 study10p pilot directory JOINT and evolve10 control directory RUN. Pass a profile path after RUN to study11.py for a custom view. Use a fresh output directory for each change to the electrical inputs.

```text
python corners11.py OUT JOINT RUN
python corners11.py OUT JOINT RUN --reference
python study11.py OUT JOINT RUN
python check11.py OUT JOINT RUN
python corners11.py TIMING JOINT RUN --serial
python -m unittest test_m11
```

### M11 robust evolution

**Search.** [Seed scheduling](../../../tools/research/buck/seeds11.py) prioritizes the union of endpoint fronts, then visits every remaining board. [Parent selection](../../../tools/research/buck/breed11.py) rotates objective sets, uses Pareto layers and crowding, and excludes sibling seed widths from the same parent batch. The benchmark allocates four discrete and two integrated parents per generation to keep both architectures in play. Offspring inherit a stack and circuit, perturb placements and preferred widths, reroute, refill discrete returns and run KiCad checks. After 18 unsuccessful moves retry routing from the original placement. Retain failed attempts for review. Sweep all six discrete compensation choices again. The physics submodule owns the entire search.

**Safe early exits.** [Adaptive evaluation](../../../tools/research/buck/adaptive11.py) bisects the clock interval near observed extrema, then fills gaps. Every additional case can only worsen or preserve an adverse envelope. For each eligible option and requested view, require a complete incumbent at least as good on every coordinate and strictly better on one before dropping that board. Different views can have different witnesses. Ties survive. A partial candidate never certifies a rejection or becomes a parent. The guarantee applies to the sampled grid, requested views and modeled checks. Rerun screening if the objectives change. Pass a JSON map of named objective sets to seeds11.py to change them. For example, use `{"power":{"loss_W":"min","ripple_V":"min"}}`. The supported directions follow the adverse envelopes in adaptive11.py.

**Population.** The [verification ledger](buck-m11-evolution.csv) contains 224 initial and 52 evolved circuit/layout combinations across 56 boards. Ten children changed placement and two used the routing fallback. Both architectures contributed a child to the next parent pool. Replaying selection on the independent exhaustive results chose all 12 parents in the same order. Evolution improved the intermediate tradeoffs while preserving the original minimum loss and minimum ripple extremes.

| Requested view | Seed front | Evolved candidates on final front | Displaced seeds | Final front | Missing / extra |
| --- | ---: | ---: | ---: | ---: | ---: |
| Loss and filtered ripple | 68 | 26 | 24 | 70 | 0 / 0 |
| Same plus current headroom | 97 | 28 | 30 | 95 | 0 / 0 |
| Loss, ripple, phase and gain margins | 57 | 17 | 4 | 70 | 0 / 0 |

**Accuracy and direction.** Nine evenly spaced clocks cover 400–600 kHz discrete or 450–550 kHz integrated. With 16 component combinations, a separate nominal case, three temperature profiles and three input voltages this gives 1,305 cases per candidate. The [audit](../../../tools/research/buck/auditbreed11.py) independently enumerated all 360,180 reference cases using dense QR and KKT and compared the fast cycle and condensed solves. Both paths cache each board's harmonic grids and reuse the power solution across compensation networks. The control recomputes each loop. Both use the same physical assumptions. Replaying all eight early exits for verification gave maximum differences of 2.45e-15 W loss, 9.03e-14 V filtered ripple and 3.56e-14 degrees phase. There were zero direction disagreements including ties across 37,950 pairs per common metric and 34,716 pairs per discrete loop metric.

**Clock resolution.** Relative to M11 endpoints, two seed designs gained up to 59.81 µV worst ripple and 211 had lower minimum crossover frequency by up to 4.29 Hz. An independent 33-clock sweep of the affected integrated pair and two discrete layouts (14 candidates) exposed another 12.71 µV and 2.01 Hz. [Local refinement](../../../tools/research/buck/polish11.py) follows limiting component combinations at successively smaller frequency steps. For crossover it also scans the entire limiting clock slice because interpolation has multiple extrema. This took four extra clock/component combinations per integrated board and 26 per discrete board versus 384 for exhaustive refinement. It matched dense ripple within 6.50e-15 V and reproduced minimum crossover on this sample. These probes are diagnostic. The reported fronts use the uniform nine-clock grid. No continuous worst-case guarantee follows from either check.

**Speed.** Early exits saved 43,344 of 360,180 candidate cases (12.0%). Six compensation options share each discrete power solve. With four workers the seed pass took 100.41 s starting from cached M11 endpoints and evolution took 37.94 s including routing and KiCad. Summed worker solver times were 416.6 s plus 125.3 s for existing endpoints versus 790.4 s direct under varying concurrent load. For a matched comparison, alternate solver order serially with no prior endpoint cache. All four timing boards ran the whole grid. Extraction and electrical evaluation took 15.49 s versus 24.27 s (1.57×). The previous 5.87× control used a more expensive reference that repeated the power solve across compensation choices.

| Board | Adaptive seconds | Direct seconds |
| --- | ---: | ---: |
| p00-0 | 4.53 | 6.29 |
| p05-0 | 5.98 | 12.41 |
| i00-000-0 | 2.16 | 2.85 |
| i00-003-1 | 2.82 | 2.71 |

**Replay.** Use the M11 endpoint directory OUT, original JOINT and RUN, a fresh EVOLVE directory and single-threaded BLAS. The first two commands produce selection.json without needing the verification runs. Use the default objective sets for the following benchmark controls.

```text
python seeds11.py EVOLVE OUT JOINT RUN
python breed11.py EVOLVE JOINT RUN
python clock11.py EVOLVE JOINT RUN
python breed11.py EVOLVE --control
python replay11.py EVOLVE JOINT RUN
python replay11.py EVOLVE JOINT RUN --time
python polish11.py EVOLVE JOINT RUN
python auditbreed11.py EVOLVE JOINT RUN OUT
python -m unittest test_evolve11 test_m11
```

### M11 fabricated boards

**Scope.** [Process geometry](../../../tools/research/buck/fab11.py) reconstructs the two-layer staging board from saved copper, lands, zones and holes. It offsets the copper boundary on each net, keeps via lands fixed during drill registration shifts, cuts the plated shells, recomputes foil elevations and checks annuli, shorts, contacts and connected port drives. The thermal domain includes signal copper outside the electrical ports. A zero-area point touch on p09-0 would have created a spurious thermal mesh connection. Separate such vertices by removing a 2 µm radius around the point in the thermal domain.

Use Process to define a build. All dimensional changes below are study inputs. The original M10 stack is 18 µm foil on a 0.382 mm core or 35 µm foil on a 1.53 mm core. Plating denotes radial wall thickness at fixed finished bore. Registration is one translation of all drills relative to the artwork. Positive etch removes copper from each edge.

| Build | Foil factor | Etch µm | Drill shift µm | Plating µm | Core factor | Relative permittivity | Laminate conductivity factor |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 0 | 1.00 | 0 | 0, 0 | 20 | 1.00 | 4.20 | 1.00 |
| 1 | 0.90 | 12 | 30, −20 | 16 | 1.08 | 3.95 | 0.90 |
| 2 | 1.10 | −12 | −30, 20 | 24 | 0.92 | 4.45 | 1.10 |

**Component inputs.** [PartCase and coupled solver](../../../tools/research/buck/coupled11.py) cross each build with all six study cases and 11, 13 and 15 V at 5 W. Fractions interpolate the 400–600 kHz discrete and 450–550 kHz integrated clocks. The M8c HIGH and LOW cards bundle temperature coefficient, DCR, discrete switch, core and gate assumptions. The integrated bridge uses its own channel curves. Capacitor mismatch alternates signs in each bank, starting with the marked sign. The two mixed cases substitute these individual tolerances for the bank multiplier. The shunt capacitor sweep is a sensitivity assumption. The divider window remains an independent M9 check and the PWM model still regulates to nominal voltage.

| Case | Card | Clock fraction | L factor | Input / output C | ESR factor | Internal switch R factor | R4 / C10 change |
| --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| nominal | nominal | 0.50 | 1 | 1 / 1 | 1 | 1 | 0 / 0 |
| slow | HIGH | 0 | 0.8 | 0.9 / 0.8 | 1.2 | 1.15 | +1% / −5% |
| fast | HIGH | 1 | 0.8 | 0.9 / 0.8 | 1.2 | 1.15 | −1% / +5% |
| low | LOW | 1 | 1.2 | 1.1 / 1.2 | 0.8 | 0.85 | +1% / −5% |
| mixed+ | HIGH | 0.75 | 0.8 | ±10% / ±20% | 1.2 | 1.15 | −1% / +5% |
| mixed− | LOW | 0.25 | 1.2 | ∓10% / ∓20% | 0.8 | 0.85 | +1% / −5% |

**Feedback.** Rebuild the magnetic port model per fabricated board. Estimate the extra hard-switching loss of broadside SW overlap with VIN, OUT and GND from ε₀εᵣA/g times ½V²f for a hard turn-on with energy recovery on turn-off. The historical run used V²f before the [post-M16b review](converter-synthesis.md#post-m16b-model-corrections). Fringing, coplanar coupling and dielectric dissipation remain open. Use 128 harmonics and the M10 single-depth field setting. Compute spatial copper watts from the joint DC and AC current second moment, preserving mutual terms. Integrate individual capacitor ESR losses. Place inductor loss at L1, controller and auxiliary heat at U1, and discrete switch heat at Q1 and Q2. The model partitions discrete conduction by duty and uses mean switch temperature for the channel curve. It assigns switching transitions and commutation to Q1 and freewheeling diode loss to Q2.

The contact model assumes 18 K/W for U1 and each switch, 24 K/W for L1 and 35 K/W for each capacitor, with 25 °C ambient and 40 W/(m² K) on both faces. Solve a conforming two-sheet thermal FEM including plated walls and anisotropic laminate. Feed back component temperatures and the Joule-weighted mean copper temperature. For uniform resistivity factor a, use Zₐ(f) = a Z(f/a) so magnetic diffusion shifts with resistance. Spatially varying resistivity within one board remains open. The algorithm requires heat balance and temperature convergence. Outside characterized component temperature ranges it stops instead of extrapolating.

**Optimization.** [Manufacturing search](../../../tools/research/buck/searchfab11.py) accepts board jobs, process cases, component cases, cooling assumptions and named objective sets. Try build 1 first in the benchmark. Each partial worst-case score is an optimistic bound. Drop a board only after a completed candidate dominates each eligible compensation option in every requested view. Store the witnesses. Completed envelopes can select parents using the M11 layout mutations. The population control optimizes over the original 44 boards, with the same six networks per discrete layout. It isolates changes from fabrication and temperature feedback. Reusing the power solve assumes that these pin-compatible compensation choices affect only the averaged loop.

**Exhaustive control.** The [candidate ledger](buck-m11-builds.csv) records both memberships, direct extrema, nominal comparisons and screen witnesses. The [independent audit](../../../tools/research/buck/auditfab11.py) checks 224 combinations × 54 conditions = 12,096 candidate cases per solver. These share 2,376 power-stage solves per path on 132 fabricated geometries. The fast path uses fundamental cycles, four magnetic projection shifts, condensed circuit equations, gradient FEM and a 1e-5 K iteration residual. The control uses dense QR, eight shifts, constrained KKT equations, cotangent FEM and 1e-8 K. Both share the same geometry, material assumptions, prescribed excitation and thermal mesh. All 224 passed the modeled electrical screens. Integrated stability remains unknown.

| Objectives | Direct front | Fast missed / extra | Missed using nominal only | Missed with part variation only | Builds skipped when requested alone |
| --- | ---: | ---: | ---: | ---: | ---: |
| Loss and filtered ripple | 68 | 0 / 0 | 14 | 0 | 37 |
| Same plus maximum temperature | 74 | 0 / 0 | 8 | 6 | 30 |
| Same three plus current headroom | 86 | 0 / 0 | 6 | 1 | 20 |
| Loss, ripple, maximum temperature, phase and gain margins | 77 | 0 / 0 | 2 | 3 | 17 |

Screening all four views together skipped one of 132 board builds. The individual counts replay the same input order. Maximum pointwise solver differences were 12.38 µW loss, 5.16 µV ripple and 0.000702 °C hotspot temperature. Heat balance errors stayed below 6.2e-13 W. Every direction including ties agreed. Per common axis this covered 24,976 candidate pairs, 8,064 process deviations and 10,080 component deviations against respective nominal inputs. Per discrete loop axis the corresponding counts were 23,220, 7,776 and 9,720.

The largest changes from adding fabrication variation to the component envelope occurred on integrated layouts. On i00-000-0 the worst temperature rose from 121.78 to 141.91 °C and worst loss rose by 249 mW. Those extrema occurred on different component cases. On i00-003-0 worst ripple rose by 12.70 mV. Across discrete designs the largest corresponding shifts were 3.71 °C, 23.51 mW and 0.518 mV. These are simulated sensitivities of staging layouts.

**Evolution holdout.** [Two new routed boards](../../../tools/research/buck/childfab11.py) used parents p02-0 and i00-001-1 selected independently by both solvers for loss, ripple and temperature. The discrete child was dominated after its first build. The integrated child joined the thermal frontier. Full evaluation of all six child builds and exhaustive ranking over the resulting 231 candidates reproduced both decisions.

**Resolution.** [Full magnetic modes and independent triangle quadrature](../../../tools/research/buck/resolution11.py) on three fast-card cases at 15 V agreed with the reference on the same mesh within 3.18e-9 W and 3.51e-7 °C. Thermal discretization is a much larger uncertainty. The predicted maximum temperatures in °C below use the unprojected field. Treat close thermal rankings as unresolved until refined.

| Board and build | 1.5 mm pitch | 0.9 mm | 0.6 mm |
| --- | ---: | ---: | ---: |
| p00-0 build 1 | 70.16 | 70.47 | 70.69 |
| p07-1 build 0 | 55.62 | 55.74 | 55.82 |
| i00-000-0 build 1 | 141.91 | 143.05 | 144.89 |

**Speed.** [Serial paired runs](../../../tools/research/buck/timefab11.py) alternated solver order and reassembled both fields and thermal models on each pass. All 18 operating points per fabricated board included. Fast versus reference took 3.32 / 8.50 s on p00-0, 5.64 / 14.19 s on p07-1, 3.29 / 7.69 s on i00-000-0 and 2.14 / 4.21 s on i00-003-1. Total 14.40 / 34.60 s (2.40×). Excludes placement, routing, KiCad and verification. The four-worker exhaustive batch shared geometry and field assembly. Summed worker time including common setup was 1,620 s fast versus 4,314 s reference under concurrent workloads. These sums do not measure wall time.

**Replay.** Use single-threaded BLAS, the M10 JOINT and RUN directories and a fresh BUILD directory. The paired study includes both solvers. The optimizer can also accept an optional profile with objectives, minimum, maximum and per-axis numerical errors in physical units. The error-aware shortlist covers objective uncertainty among eligible candidates. Feasibility limits are evaluated at the computed envelope. Use searchfab11.py without --replay and a separate empty output directory to generate children without the control files.

```text
python buildstudy11.py BUILD JOINT RUN pair
python optimize11.py BUILD JOINT RUN
python searchfab11.py BUILD JOINT RUN --replay
python auditfab11.py BUILD JOINT RUN
python resolution11.py BUILD JOINT RUN
python timefab11.py BUILD JOINT RUN
python childfab11.py BUILD JOINT RUN
python -m unittest test_fab11
```

### M11 adaptive electrothermal refinement

**Sampling.** [Independent Latin hypercubes](../../../tools/research/buck/sample11.py) generate fabrication and device populations from separate random streams. Each column independently permutes and jitters equal strata. The control uses seed 1107 and crosses three process draws with four device draws and 11, 13 and 15 V. Every design sees the same draws. Using the same capacitor designator across populations preserves the comparison when a bank grows. The 224 combinations span 44 boards, with six compensation choices per discrete layout sharing one switching solution. A separate seed tests sensitivity to the sample set.

The eight manufacturing coordinates vary foil, radial etch, horizontal and vertical drill registration, plating, core thickness, permittivity and laminate conductivity separately within the preceding study ranges. The 22 device coordinates vary clock, L, DCR, temperature coefficient, reverse recovery, excess winding loss, core loss, bias current, switch resistance, gate charge, internal channel multiplier, capacitor ESR, R4, C10 and eight individual capacitances. Unpopulated parts and topology-specific parameters are inactive. These ranges are configurable sensitivity assumptions. Independent columns do not model common production lots or establish statistical yield. Keep prescribed endpoint and fault checks alongside sampled screening.

**Adaptive solve.** [Mesh generation](../../../tools/research/buck/adaptfab11.py) first converges the coupled temperatures on a 1.5 mm grid. For each load it computes the triangle contributions to in-plane thermal conduction energy and convective dissipation. Take the maximum of the normalized contributions over loads. Mark the cells covering 90% of the combined indicator and add two rings of neighbors. Use 0.6 mm interior points there and every third grid point along each axis elsewhere. Recover all material boundaries, contact edges and plated rims. The area check uses the same 1 nm coordinate precision as the thermal interface mesh. Reuse the magnetic model and warm-start each coupled solve from its own coarse temperatures. The field geometry and magnetic depth setting stay fixed across thermal refinement.

**Ranking and refinement.** [Decision checks](../../../tools/research/buck/decide11.py) use coarse-to-adaptive shifts as empirical error indicators in physical units. Resolve overlapping dominance comparisons and changes near modeled trip or stability limits using the uniform mesh. Preserve ties for shared power axes. [Search](../../../tools/research/buck/searchadapt11.py) accepts caller-selected views, optional absolute numerical targets and decreasing finer pitches. With a supplied sequence it revisits leaders, disputed layouts and designs exceeding the targets until successive changes meet the requested budgets or levels run out. Recheck entrants after reranking. Read history and unresolved alongside the resulting selection. These indicators do not certify untested designs or limit permissible ripple.

**Independent checks.** On the full population the control uses a uniform 0.6 mm thermal grid, cotangent conduction assembly, KKT circuit solve, eight magnetic projection shifts and 1e-8 K iteration tolerance. Adaptive runs use gradient assembly, condensed currents, four shifts and 1e-5 K. Both share magnetic geometry and the underlying cycle decomposition. Separate serial controls rebuild the geometry and use dense QR. [Resolution sweeps](../../../tools/research/buck/controladapt11.py) use all unprojected modes and independent heat quadrature at 15 V and the highest sampled clock.

| Board and process | 1.5 mm | 0.9 mm | 0.6 mm | 0.4 mm | 0.3 mm |
| --- | ---: | ---: | ---: | ---: | ---: |
| p00-0 draw 1 | 60.10 | 60.34 | 60.51 | 60.63 | 60.73 |
| p07-1 draw 0 | 51.92 | 52.03 | 52.10 | 52.20 | 52.25 |
| i00-000-0 draw 2 | 123.96 | 124.85 | 126.34 | 127.12 | 127.74 |
| i00-003-1 draw 1 | 62.81 | 63.13 | 63.47 | 63.80 | 63.99 |

Temperatures in °C rise on all four finer grids. The last change reaches 0.62 °C. Treat thermal rankings inside the observed resolution uncertainty as provisional. Agreement on the 0.6 mm control does not establish mesh independence.

**Population results.** The [224-candidate ledger](buck-m11-adaptive.csv) and [exhaustive comparison](../../../tools/research/buck/auditadapt11.py) cover 8,064 candidate conditions per mesh and 132 fabricated geometries. Against the uniform fine grid, the maximum hotspot discrepancy fell from 2.4213 to 0.01413 °C, the mean from 0.2801 to 0.00488 °C and the 95th percentile from 0.5798 to 0.00952 °C. Every sampled temperature error decreased. Maximum loss discrepancy fell from 6.497 mW to 67.47 µW and filtered ripple discrepancy from 272.68 to 5.51 µV. Mean thermal nodes per sheet were 6,091 coarse, 9,436 adaptive and 14,114 uniform. Peak heat imbalance was below 5.6e-10 W.

| Objectives | Uniform front | Boards flagged for review | Adaptive missing / extra |
| --- | ---: | ---: | ---: |
| Loss and ripple | 74 | 8 | 0 / 0 |
| Loss, ripple and maximum temperature | 86 | 23 | 0 / 0 |
| Same three plus current headroom | 91 | 22 | 0 / 0 |
| Loss, ripple, maximum temperature, phase and gain margins | 65 | 10 | 0 / 0 |

All four coarse fronts also matched in this population. Coarse maximum temperature reversed 540 of 24,976 candidate comparisons, loss reversed six and current headroom reversed 324. The adaptive envelopes agreed on all 24,976 pairs per common axis and 23,220 pairs per discrete loop axis. Mixing reviewed and unreviewed scores produced six reversals on the auxiliary mean copper temperature axis. No requested frontier changed. Within designs, comparing each process or device draw with draw zero gave six ripple, six headroom and one gain margin direction disagreements. The largest reversed differences were 0.181 µV, 2.64 µA and 8.43e-6 dB. Matching a frontier does not imply that every small sensitivity has a reliable sign.

**Speed and review costs.** Alternating independent serial runs on the four boards in the resolution table took 20.63 s adaptive versus 37.36 s dense QR reference, 1.81× including geometry, both adaptive meshes and all operating points. This measures screening. Rebuilding the two flagged boards in that subset would add 20.25 s. The population run used a shared cycle decomposition and concurrent workers. Summed worker times including common setup were 1,831 s for both adaptive stages and 2,112 s uniform. The union of all four review sets covered 25 boards. Cold replay at the recorded uniform cycle-solver costs would add 1,288 s. These estimates are neither wall times nor measurements of the production QR rechecks.

An optional pilots argument uses maximum per-axis envelope discrepancies from specified layouts as empirical radii. The retrospective timing-board pilot covered 14 candidates and requested no further uniform solves on the other 40 boards. It preserved all fronts and would add 141 s of recorded uniform replay cost. The pilot radii are sample-specific and can underestimate local errors. The default retains the more conservative per-candidate mesh change indicator.

**Tolerance holdout.** [Separate seed 91107](../../../tools/research/buck/checksample11.py) crosses four new builds and 64 new part draws at 15 V on p00-0 and i00-001-1. Of 261,120 within-board pair comparisons over temperature, loss, ripple and headroom, 22 reversed. The largest reversed temperature gap was 0.00530 °C. Comparing the first 8, 16, 32 and all 64 part draws across the four builds, the discrete board's worst filtered ripple rose through 9.55, 9.98, 11.83 and 14.15 mV. The integrated board moved from 57.28 to 57.49 mV. These prefixes are nested subsets of one sample. The discrete ripple tail remains unresolved. Do not use the sampled extremes as guaranteed operating limits.

**Replay.** Use a fresh ADAPT directory, the M10 JOINT and RUN inputs and single-threaded BLAS. Use searchadapt11.py separately for selective optimization. The control computes every reference case to audit all pruning decisions.

```text
python adaptfab11.py ADAPT JOINT RUN
python auditadapt11.py ADAPT JOINT RUN
python controladapt11.py ADAPT JOINT RUN timing
python controladapt11.py ADAPT JOINT RUN resolution
python controladapt11.py ADAPT JOINT RUN holdout
python checksample11.py ADAPT
python -m unittest test_adapt11
```

### M11 adaptive tolerance exploration

**Search.** The [bounded explorer](../../../tools/research/buck/explore11.py) accepts measured adverse scores and either a finite pool of unevaluated points or continuous parameter ranges. Higher scores are worse. Normalize active coordinates to the unit box. Fit a linear trend plus a Gaussian kernel to each requested response and use the predicted adverse value plus one posterior standard deviation to order probes. The candidate set includes single-coordinate endpoints, a trend-selected corner, perturbations of the current worst observed point, random interiors and corners. Coverage probes maximize distance from prior samples. The trend is a proposal heuristic. Only solver evaluations enter the envelope. The controller can request multiple objectives without combining watts, volts and temperature in one utility function.

**Transfer to new layouts.** The [pilot study](../../../tools/research/buck/stress11.py) starts with the previous three builds and four component draws. Use p00-0 and i00-001-1 as discrete and integrated pilots. Select the first process by integrated hotspot temperature, measure it on both pilots, then refit and select the next by discrete ripple. Both proposals used 90% foil, 12 µm etch, −30 and +20 µm drill shifts, 16 µm plating, relative permittivity 4.45 and 90% laminate conductivity. The selected core multipliers were 0.92 and 1.08. Independent coordinates can still steer toward the same edges. These are targeted stress cases without probability weights.

For each new process, use the four common component draws to place thermal nodes. Propose six sequential device challenges targeting loss, ripple, peak temperature, current headroom, phase and gain margins in turn. Fit only populated and electrically active parameters. Two additional Latin hypercube draws per build remain unseen during proposal selection. [Frozen challenge set](buck-m11-challenges.json) records the physical inputs, pilot board hashes and scores. These two architectures and compensation networks are fixtures. Circuits with different sensitivities need their own pilots.

**Pruning.** The [population search](../../../tools/research/buck/racestress11.py) starts from archived M11 envelopes and orders boards by membership of the original fronts. Within an architecture, prioritize conditions that frequently set adverse extrema for completed candidates. Evaluate all three line voltages together and reuse each assembly across its component draws. A partial envelope is an optimistic bound. Eliminate a board only with strict dominance witnesses from completed candidates for every eligible network in every requested view. Equal vectors survive. The guarantee is relative to the same finite scenario set, solver and objective choices. Adaptive proposal scores never serve as rejection evidence.

**Population verification.** The [candidate results](buck-m11-exploration.csv) cover 36 discrete layouts with six compensation choices each and eight integrated layouts. The two pilots account for seven choices, leaving 217 choices on 42 layouts outside proposal fitting. Cross the original 12 process and device combinations and 24 new combinations with three input voltages. Each solver covers 24,192 candidate conditions through 4,752 shared power solves, including the archived original cases.

| Objectives | Original front | With two new builds and four seed draws each | With two more probes per build | Exhaustive reference | Screen misses / extras |
| --- | ---: | ---: | ---: | ---: | ---: |
| Loss and ripple | 74 | 74 | 44 | 44 | 0 / 0 |
| Add peak temperature | 86 | 74 | 56 | 56 | 0 / 0 |
| Thermal objectives plus headroom | 91 | 85 | 67 | 67 | 0 / 0 |
| Thermal objectives plus phase and gain margins, discrete only | 65 | 59 | 58 | 58 | 0 / 0 |

The reference fronts stabilized after two probes per new build. Worst values took longer. The table gives the largest absolute gap to the exhaustive reference envelope across candidates as each build gains probes. The last column isolates numerical error by comparing the two solvers at matched conditions.

| Metric | Seed draws | +2 | +4 | +6 | Max solver difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Loss (mW) | 75.139 | 0.137 | 0 | 0 | 0.117 |
| Ripple (mV) | 3.891 | 0.987 | 0.0482 | 0 | 0.00701 |
| Peak (°C) | 6.503 | 0.00472 | 0 | 0 | 0.0210 |
| Headroom (mA) | 234.106 | 121.403 | 0 | 0 | 0.234 |
| Phase (°) | 3.295 | 0.439 | 0.199 | 0 | 0.00103 |
| Gain (dB) | 1.786 | 0.0971 | 0.0748 | 0 | 0.000166 |

Neither blind draw per new build extended any six-probe envelope. The [audit](../../../tools/research/buck/auditstress11.py) compares the adaptive mesh and condensed current solver with uniform 0.6 mm thermal and direct KKT solves. All changes relative to the first draw at matched build and line voltage had consistent direction. Of 146,344 pairwise envelope comparisons, 36 differed on headroom (reference separation up to 0.180 mA) and one on phase (0.000013°). Pruning also preserved all four fronts. Replay visited 848 of 1,056 new board and draw batches and avoided six of 88 geometry setups. Estimated worker time fell from 1,357 to 1,217 seconds (10.3%) using recorded batch costs, excluding proposal generation and prior work.

Four [serial cold comparisons](../../../tools/research/buck/timestress11.py) including setup, 12 draws and three voltages per board took 26.90 s adaptive versus 60.56 s direct (2.25×). Regenerating the direct cycle basis independently reproduced the archived controls within 1.71e−13 °C and 2.23e−15 V. Both paths share physical models. Agreement measures numerical consistency at this reference resolution. Prior mesh checks showed up to 1.41 °C change on finer integrated meshes. Unseen failure modes, including sensitivity to extra capacitor positions absent from the pilots, remain open.

**Separate pool study.** On the two previous 15 V holdout boards, hide outcomes and expose only the parameter coordinates of four builds crossed with 64 device draws. [Sequential replay](../../../tools/research/buck/pool11.py) compares eight paired random orders, with identical first eight observations per pair. Rotate response axes and insert a coverage probe after each cycle. The adaptive predictor sees only selected screen results. Measure gaps using independent uniform thermal and KKT results. Each gap is the difference from the worst value anywhere in that pool divided by the axis range for that board. The 80 comparisons per budget are four integrated and six discrete metrics times eight starts. They share the same pools.

| Evaluated per 256 | Random mean gap | Adaptive mean gap | Random exact extrema | Adaptive exact extrema |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 23.98% | 23.98% | 3 | 3 |
| 16 | 17.11% | 6.08% | 3 | 23 |
| 32 | 9.41% | 1.08% | 8 | 55 |
| 64 | 4.27% | 0% | 23 | 80 |

The [live serial comparison](../../../tools/research/buck/timepool11.py) took 18.23 versus 30.44 s discrete and 15.17 versus 29.38 s integrated, including geometry setup with the same screening solver. Sampling 64 of 256 combinations on each pilot found all ten reference extrema in 33.40 versus 59.82 s (1.79×). This measures search savings on two pools. The cold solver comparison above measures a different workload and the factors cannot be multiplied.

At 16 probes the single largest adaptive gap was 49.07%, slightly worse than random's 47.50%. The largest adaptive gap fell to 9.76% at 32. Finite pool recovery says nothing about a continuous maximum outside the pool. The archived holdout thermal mesh used all card loads for marking. The separate live run builds each process mesh from its first selected card only.

**Replay.** Use the previous ADAPT directory including holdouts, M10 JOINT and RUN, single-threaded BLAS and a fresh EXPLORE directory. The population search can use the plan without exhaustive controls. Run serial timings separately.

```text
python stress11.py EXPLORE ADAPT JOINT RUN
python racestress11.py EXPLORE ADAPT JOINT RUN
python sweepstress11.py EXPLORE JOINT RUN
python auditstress11.py EXPLORE ADAPT JOINT RUN
python pool11.py EXPLORE ADAPT JOINT RUN
python timepool11.py EXPLORE ADAPT JOINT RUN
python timestress11.py EXPLORE JOINT RUN
python -m unittest test_explore11
```

**M11 follow-up.** Calibrate distributions and correlations against lot data. Expand pilot diversity, test additional independent challenge pools and new architectures, refine the electrical field mesh and check closed-loop load sweeps. Retain prescribed endpoint and fault checks. Validate plating conventions, etch, mask, stencil and assembly against a specified fabricator and assembler. Resolve sourcing and complete hardware correlation. All staging boards remain unreleased.

## M12. Autonomous design

M12 translates a human brief into the engineering contract, requests missing inputs, and interprets independently checked results. The deterministic engine owns feasibility and optimization. Complete M8a hardware calibration and holdouts when measurements arrive.

### M12a. One recommendation from an engineering brief

Use the [offline design adapter](../../../tools/research/buck/design12.py) from `tools/research/buck`. Give the LLM the contract once. The [example request](../../../tools/research/buck/intent12.json) records just the brief and its operating requirements.

```text
python design12.py --contract
python design12.py intent12.json
python design12.py intent12.json --detail
python -m unittest test_design12
```

**LLM responsibilities.** Preserve the human's words and extract explicit intent in SI units as specified by the contract. Use known context first. When intent is missing, ask one focused question covering only unresolved fields. A stated priority is optional. Do not solicit objective weights, a ripple ceiling, a controller, stackup or solver settings by default. Carry unmodeled hard requirements in `required.other`. The adapter checks a subset of explicit statements before searching. The LLM remains responsible for preserving the complete intent.

**Chip selection.** Research promising parts and identify manufacturer evidence. Use `suggested_controller` for a lead. The engine reports the change in sampled performance if restricted to that part when a comparison is available. Only a mandatory part goes in `required.controller`. A mandatory unknown chip returns `needs_model`. Route model gaps through the [evidence intake](#initial-llm-request) and engineering review. A suggestion alone cannot qualify a model.

**Engine responsibilities.** M12a replays the frozen M11 study for the one supported buck specification. It verifies both artifact hashes, applies explicit ceilings to sampled extrema and recomputes the Pareto front over loss, filtered ripple and peak temperature. A stated priority minimizes the corresponding metric first. Otherwise minimize the largest distance from each metric's best value divided by its range on the eligible frontier. Constant metrics contribute zero. Break ties by summed distance, then greater headroom, phase and gain margins where available (missing margins score zero for tie breaking), then stable identifier. This policy selects one representative without adding acceptance limits. Preserve the complete study for reranking.

**Report.** Return one candidate, its driver chip, separate adverse extrema, coverage, assumptions, unverified behavior and any change from the balanced selection. Give the human the main trade-off and the material uncertainties. Use `--detail` only for investigation, including component provenance, geometry hash and per-metric screen differences. Shared solver assumptions limit what numerical agreement establishes. Every result keeps release disabled. A missing sampled match leaves feasibility open outside this study.

For the example, 224 choices give 56 frontier members. The default selects p10-1 with LM27402MH/NOPB, 0.774 W loss, 13.76 mV peak-to-peak ripple and 60.14 °C peak across separate sampled extremes. Prioritizing efficiency selects TPS62933DRLR with 57.70 mV ripple and unverified internal compensation. The [tests](../../../tools/research/buck/test_design12.py) reconstruct the front by pairwise enumeration and check priorities, limits, part mandates and stale evidence.

**Optional layout comparison.** Start with one recommendation. Explain one concrete trade-off and offer to show more layouts. For this brief the lowest-loss alternative saves 63.75 mW, while peak ripple rises by 43.95 mV and peak temperature by 14.16 °C. The best individual improvements in the report generally occur on different boards.

Repeat the same request with one optional top-level field. Keep the original candidate as the comparison baseline. Positive changes mean increases in the named quantity.

| Added field | Other layouts returned for this brief |
| --- | --- |
| `"alternatives": 2` | Two diverse alternatives, here the lowest loss and lowest ripple |
| `"alternatives": "front"` | All 10 other Pareto layouts |
| `"alternatives": "all"` | All 43 other eligible layouts with Pareto membership marked |

Group by board hash and keep the highest ranked compensation choice on each board, preferring frontier members. The 56 Pareto configurations represent 11 boards. For a small count, repeatedly choose the frontier layout farthest from its nearest presented layout in normalized objective space. Larger counts fill remaining slots with ranked dominated layouts up to the available number. Missing loop margins remain unknown. This interface returns identifiers and comparisons. Board files remain a separate handoff.

### M12b. Fresh synthesis, routing and verification

Keep the [intent](../../../tools/research/buck/intent12.json) and LLM tool contract unchanged. The host supplies the working directory and chooses the execution mode. Give the agent the JSON report on stdout. Worker progress goes to stderr. Use the M10 environment (KiCad CLI in `HASLAM_KICAD_CLI`, Haslam Python package, numerical dependencies and single-thread BLAS). Run from `tools/research/buck` with a new directory for each generation.

```text
python design12.py intent12.json --fresh RUN
python design12.py intent12.json --run RUN --detail
python design12.py followup.json --run RUN
python -m unittest test_fresh12 test_design12
```

Use `--run` to investigate a trade-off, change a ceiling or retrieve alternatives without rebuilding copper. Keep the operating point and topology unchanged. The host can also call `design(request, fresh=path)` or `design(request, run=path)`. Set `HASLAM_M12_RUN` to a completed two-architecture run for the optional handoff test. Omitting both switches preserves the M12a archived comparison.

**Generation.** The [driver](../../../tools/research/buck/fresh12.py) uses the M9 component catalog, auxiliary checks and pin maps. The coupled model currently covers a 5.6 µH choke and 500 kHz nominal clock on this brief. A mandatory supported controller restricts generation to its family. Otherwise synthesize both. Vary input banks of two or four, discrete output banks of two to four, integrated divider scale, placement, trace width, stack and discrete return width. Each discrete board serves six land-compatible compensation choices. The 40 discrete and eight integrated seeds use the M10 placement and maze routers. Discrete layouts reserve a return corridor, stitch and refill saved ground copper. Reimport each board and check the stack, component values, lands, nets, connectivity and KiCad DRC. Retain library footprint warnings. Retry failed seeds up to 24 attempts and keep failure records.

**Verification scope.** Use nominal fabrication with a nominal component case and three independent draws, then the first M11 stress build with six targeted component cases. Only the physical inputs of the [challenge set](buck-m11-challenges.json) carry forward. All placements, routes and solver outputs are generated afresh. Each design has 30 operating conditions including 11, 13 and 15 V at steady 5 W output and 25 °C ambient. This smaller study does not recertify the 108-condition M11 archive. Stack and output count covary in this seed schedule. Do not infer an isolated stack effect.

Both solvers rebuild geometry and fields. Alternate their order by layout. The adaptive path uses four shifts, a cycle basis and two seed cases to mark the thermal mesh. The direct control uses eight shifts, independent field reduction, direct constrained currents, uniform 0.6 mm thermal resolution and tighter feedback convergence. The two paths share the geometry definition, material data and component equations. The [audit](../../../tools/research/buck/audit12.py) independently aggregates the raw conditions, checks direction at fixed input and build, compares all pairs of design envelopes and applies exhaustive dominance tests on four objective sets. For each distinct single-axis upper bound, filter the exhaustive frontier and compare against recomputation on eligible designs. A surviving design keeps every dominator when the ceiling applies to a minimized objective. This gives a separate oracle for the constrained frontiers.

**Handoff.** [Run handling](../../../tools/research/buck/run12.py) uses direct results for eligibility, ranking and selection. Each manifest binds source and artifact hashes, the supported domain, model challenges and permitted architectures. The response includes an intent digest. Reuse checks the run before ranking. Each chosen package contains a KiCad board, BOM, circuit and checks. Only the two compensation value properties may change from the solved base layout. Reimport the selected board, rerun DRC and compare every modeled copper shape, contact, drill and stack in both builds. Treat the exported packages as research artifacts. Library warnings, unselected auxiliary parts, production review and hardware checks remain open.

**First fresh control.** Seed 124000, four workers and single-thread BLAS produced 48 routed layouts after 30 retries. The [candidate ledger](buck-m12-fresh.csv) contains 240 discrete and eight integrated configurations. The [independent audit](buck-m12-audit.json) covers 7,440 candidate conditions from 1,440 power solves per method. Compensation variants share each power solution. Both paths agreed on electrical eligibility for every candidate.

| Objective set | Exhaustive members | Screen misses | Screen extras |
| --- | ---: | ---: | ---: |
| Loss and ripple | 51 | 0 | 0 |
| Add peak temperature | 70 | 0 | 0 |
| Thermal objectives plus headroom | 74 | 0 | 0 |
| Thermal objectives plus phase and gain margins, discrete only | 75 | 0 | 0 |

Maximum matched discrepancies were 0.0696 mW loss, 3.335 µV ripple, 0.03691 °C temperature, 0.237 mA headroom, 0.00136° phase and 0.000323 dB gain margin. The paths agreed on all 35,328 changes from the first component case at matched line and fabrication. Among 179,872 pairwise rankings there were 36 disagreements on headroom and two each on phase and gain margin. Both methods chose the same balanced, minimum loss, minimum ripple and minimum temperature candidates.

The fast path alone changed constrained frontier membership at two of 48 loss boundaries and nine of 48 ripple boundaries. All 48 temperature boundaries agreed. The interface recomputed from direct metrics and matched the independent oracle for all 144 limits. These deliberately exact boundary probes measure sensitivity to rounding and solver error. They are not estimates of failure probability.

The default selected i007 (TPS62933DRLR) from 15 distinct Pareto layouts. Separate simulated extrema were 0.6531 W, 15.48 mV peak-to-peak and 70.50 °C. The board retained 16 library warnings. A separate integrated-only request regenerated all eight board hashes and direct envelopes exactly. Its 188.35 s elapsed time overlapped the main run.

**Timing.** Generation including both solver passes took 1,249.72 s wall time. The separately invoked audit, sealing, ranking and first export took another 4.07 s. Summed worker times were 567.30 s generation and retries, 1,369.79 s adaptive solves and 2,964.30 s direct solves. These concurrent times include contention. A subsequent serial rerun of `fresh12.solve` on i007 and d010 alternated method order and reproduced both sets of envelopes exactly. Adaptive took 4.90 and 16.88 s versus direct 9.88 and 35.27 s (2.07× combined). Ten warm calls to `design` requesting all alternatives from the same verified run had a median duration of 0.153 s including artifact validation. This is a reranking time. A fresh run still pays for both solvers.

### M12c. Screening, evolution and selective verification

The agent supplies the same intent and receives one recommendation. The host can now use `python design12.py intent12.json --accelerated RUN` or `design(request,accelerated=path)` with a new directory. Revisit that directory with `--run RUN`. Keep `--fresh` for the exhaustive M12b comparison. These are separate populations once evolution adds children.

**Screen and evolve.** Start from the M12b synthesis and routing policy. The [screen](../../../tools/research/buck/screen12.py) solves the six targeted component cases across three line voltages on the adverse fabrication build. The other 12 conditions remain unseen at this stage. Every additional measurement can only worsen or preserve the adverse envelope for the same solver. Use two draws for thermal marking. Select diverse parents separately by architecture via Pareto layers and crowding distance. [Two generations](../../../tools/research/buck/evolve12.py) each take up to four discrete and two integrated parents without reusing parents. Children compete with the incumbents. Move components and reroute or edit the width of a ground pour or power trace. Recheck DRC, connectivity and saved return copper. Keep failures and retry within the run budget.

**Incremental extraction.** Cache the scalar prism interaction matrix with the ordered triangle coordinates and thicknesses for each parent during search. Reuse entries only when both triangles match exactly at the same depth. Recompute rows and columns touching changed faces. Rebuild topology, contacts, resistance, inductance projection, thermal mesh and feedback. A parent cache miss is equivalent to a cold extraction. The cache uses temporary disk space during generation and is discarded when the host finishes the search.

**Direct verification.** The [verifier](../../../tools/research/buck/verify12.py) first checks each controller family's predicted frontier. Solve all 30 conditions from fresh geometry and compare matching stressed points to estimate the largest screen discrepancies. Skip a board only when a directly feasible candidate from its own controller family strictly improves all three objectives even after subtracting each observed error from the board's partial envelope. Recompute that test after every new batch, including boards previously skipped. A failed circuit cannot eliminate another design. These radii are empirical. An unseen numerical error can invalidate a dominance decision.

The default covers loss, ripple and temperature. Strict dominance in all three also protects power-only ties and arbitrary upper limits on those objectives within the observed error model. For other objectives use the additional verification pass via `refine(pool,evaluate,views=...)`. It checks every compensation option against the requested objective combinations, including margin maxima. The LLM-facing adapter retains its three primary objectives. Display direct metrics only. Asking for all layouts or a count beyond the checked frontier completes outstanding direct solves in the requested family and caches those results against the immutable manifest. The same fallback applies when no checked candidate qualifies.

**Independent comparison.** Run in the M12b environment. Use the previous two-family RUN with all base boards, a fresh BENCH directory, and single-thread BLAS. The [benchmark](../../../tools/research/buck/bench12c.py) transfers geometry and synthesis metadata without scores to the workers. It does not rerun placement on the initial 48 boards. New children require actual routing and verification. The [audit](../../../tools/research/buck/audit12c.py) opens the held-out seed controls after selection, checks board identities and scenario values, and completes direct controls for skipped children. Keep BENCH/cache for cold matrix checks. The [serial test](../../../tools/research/buck/time12c.py) alternates solver order on matched retained and skipped layouts.

```text
python bench12c.py RUN BENCH
python accelerate12.py BENCH
python audit12c.py RUN BENCH
python time12c.py BENCH
python -m unittest test_accelerate12
```

**M12c results.** The [ledger](buck-m12c.csv) contains 300 circuit variants on 60 boards. The [audit](buck-m12c-audit.json) compares 5,400 screen conditions with the corresponding subset of 9,000 direct conditions. The 48 original boards were the M12b cohort used to identify the stress build. Their scores were withheld from the search. Only the 12 children (52 variants) are new geometry holdouts. All four recommendation policies chose the same candidates as enumeration.

| Objective set | Direct frontier | Missed with primary checks | Missed with extended checks |
| --- | ---: | ---: | ---: |
| Loss and ripple | 82 | 0 | 0 |
| Add temperature | 101 | 0 | 0 |
| Add current headroom to thermal objectives | 108 | 7 | 0 |
| Add phase and gain margins to thermal objectives | 87 | 39 | 0 |

There were no extra members in these comparisons. The default verified 21 layouts and 101 variants, preserving both primary fronts and all 180 single-axis boundary decisions. Use the host flag `--verify-margins` with `--accelerated` when protection and loop fronts matter. Replaying the additional checks on the exhaustive controls required 41 layouts and preserved all four fronts. Find the verified fronts in the generated audit. The LLM still sees a single recommendation. The 21-board primary set is insufficient for subsequent margin optimization.

Matched maximum errors were 0.0696 mW, 3.335 µV, 0.03913 °C, 0.237 mA headroom, 0.00136° phase and 0.000323 dB gain. All 26,640 matched changes from the first stressed component case agreed in direction. The partial screen and full envelopes agreed on all 134,550 pairwise comparisons of the primary objectives. There were 36 disagreements on headroom, 527 on phase and three on gain. Omitting nominal fabrication can shift the minimum phase margin by 1.158° despite close agreement at matched points. Do not use that partial margin as a release test.

Nine children entered the thermal frontier. Both extreme designs improved. Minimum sampled ripple fell from 8.239 to 8.096 mV and the lowest peak fell from 57.97 to 57.21 °C on different boards. The balanced recommendation stayed i007. The search cannot establish global optimality.

**Cost.** The seed screen took 200.98 s, two generations took 81.57 s and direct verification took 331.31 s with four workers. The 613.86 s total excludes original seed routing, the independent audit and package export. A separate end-to-end integrated-only request including extended verification and export took 71.61 s. The [serial comparison](buck-m12c-serial.json) measured 62.48 s for four direct solves versus 45.18 s for screening all four plus the two required direct solves (1.38×). Replaying paired worker costs over all 60 boards gives an estimated 1.62× for primary checks or 1.08× with extended verification. These estimates combine solver timings from runs with different contention. They exclude routing and do not measure a full fresh-run wall-clock speedup.

Incremental interactions retained 11,481 of 21,850 child triangles. Cold and updated scalar matrices differed by at most 3.64e−12 in absolute kernel values. Kernel computation took 14.05 versus 19.70 s, excluding file I/O and the rest of assembly. The measured speedups for two trace edits, four pour edits and six placement changes were 4.50×, 1.70× and 1.16× respectively. Full extraction and solve savings depend on the unchanged geometry.

### M12d. Faster field and electrothermal solves

The host still calls `python design12.py intent12.json --accelerated RUN`. M12d replaces the M12c screen and completion backend. The LLM contract stays the same. Use `--verify-margins` for the extra protection and loop objectives, and `--fresh` for the original exhaustive cold QR path. The historical M12c comparison used commit fa430e5b. Reuse assumes the same solver revision.

**Profile first.** On discrete d007, cProfile attributed 9.69 s of a 28.49 s reference solve to dense field reduction, 6.17 s to thermal model construction, 5.54 s to geometry and inductance assembly and 7.00 s to coupled conditions. Converting currents to watts accounted for 4.26 s within the last item. On integrated i001 the entire solve took 11.72 s. Iteration and thermal setup together took 8.08 s. Both boards already shared field models across component draws. Reusing a single nominal factor blindly across etched or displaced copper would change the electrical problem.

**Field extraction.** [Cycle assembly](../../../tools/research/buck/field12d.py) expresses admissible branch currents as a particular tree flow plus free circulations. Project local mass and flux operators onto those coordinates before assembling magnetic energy. For d007 this gave 361 free currents for 2,129 branches on the adverse build. A single Cholesky factor solves the DC correction and whitens magnetic energy. The small generalized eigenproblem yields diffusion poles. Project at eight shifts before lifting current modes back to the physical cells. Retain passivity checks. This avoids the dense branch inductance, full constraint QR, explicit inverse whitening and constraint-rank SVD. The original QR algorithm supplies the independent control.

For a changed layout, reuse an exactly equal leading principal mass block and factor the remaining Schur complement. This is a bordered dense update. [Davis and Hager](https://epubs.siam.org/doi/10.1137/S0895479899357346) treat the related sparse update problem. Only 266 pivots carried over in this study, including all 123 on each of two trace edits. The whole factorization stage cost 1.12 worker seconds across 120 assemblies. Most of the benefit came from reducing the system dimension. The [parametric reduction literature](https://arxiv.org/abs/0710.4654) motivates further work on nearby material changes. Here exact scalar temperature scaling and component variation share the solved field. Changed geometry uses new projected operators.

**Magnetic integrals and memory.** [Compiled quadrature](../../../tools/research/buck/kernel12d.py) computes a symmetric pair once, evaluates both near-field directions and applies depth integration directly where required. Reuse unchanged triangle pairs across edits. [FastHenry](https://www.rle.mit.edu/cpg/publications/pub01.pdf), [adaptive cross approximation in circuit extraction](https://ieeexplore.ieee.org/document/8065481/) and [hierarchical compression](https://epubs.siam.org/doi/10.1137/080720693) informed a second [hierarchical kernel](../../../tools/research/buck/hierarchy12d.py). It recursively partitions the scalar operator, retains dense near blocks and applies fully pivoted cross approximation to separated tiles. Each compressed tile must meet a relative Frobenius residual of 1e−8 and save payload bytes. Symmetric products reuse transposes. Pass `kernel=Hierarchy` to a cold `solve12d.stage` without a parent cache. This research backend still forms dense cycle matrices and expands one tile at a time. It has no measured RF qualification.

**Thermal and harmonic work.** The [thermal path](../../../tools/research/buck/heat12d.py) uses nearest-point witnesses to rule out empty circles through both segment ends before triangulation. See [Shewchuk on Delaunay refinement](https://www.cs.cmu.edu/~quake-papers/delaunay-refinement.pdf). Retain the original final triangulation, interface, area and connectivity checks. Contract all nonzero loss channels in one matrix operation. Solve 13 V first and warm-start nearby points on the same mesh. Use a short [Anderson mixing](https://users.wpi.edu/~walker/Papers/Walker-Ni%2CSINUM%2CV49%2C1715-1735.pdf) history with restart on residual growth and bounded corrections. The first cold temperature estimate uses enough harmonics to cover 20 MHz with a minimum of 32. It cannot terminate the iteration. All reported points use the original 128 harmonics, KKT circuit equations, uniform 0.6 mm thermal pitch and 1e−8 K residual criterion. Keep the fixed 78 MHz field validity check. The adaptive harmonic work is restricted to warmup.

**Search policy.** Schedule larger banks first with three workers and single-thread BLAS. Solve the adverse build once at full resolution. [Completion](../../../tools/research/buck/solve12d.py) reuses its 18 points and adds the 12 nominal-build points only when needed. Reusing identical values gives no independent error estimate. Keep empirical guards from the M12c cold comparisons for dominance decisions and run an independent cold QR solve when a requested ceiling is within its historical numerical guard. A guard changes the amount of work, never the requested ceiling.

**Numerical defect found during profiling.** Board d004 had a ground triangle with a 6.94e−18 m edge that produced a negative magnetic self term in the original quadrature. Collapse only existing same-net edges within eight coordinate ulps, remove collapsed triangles and check terminal retention. Reject nonpositive kernel entries. The mesh scan found one such face on d004 in each build. Regenerating its direct control changed the sampled ripple envelope by less than 1e−15 V.

**Verification.** The [300-variant ledger](buck-m12d.csv) covers 60 layouts and 9,000 candidate conditions. The [audit](buck-m12d-audit.json) independently aggregates cold QR controls on matching copper. It uses the M12b and M12c archives plus the two-build d004 repair. Both algorithms share the constitutive laws, circuit and stack assumptions. Results quantify numerical agreement within this finite study.

| Quantity | Maximum matched absolute difference |
| --- | ---: |
| Loss | 1.20 µW |
| Filtered ripple | 28.6 nV |
| Peak temperature | 0.00152 °C |
| Current headroom | 4.29 µA |
| Phase margin | 0.0000108° |
| Gain margin | 0.00000747 dB |

All 262,056 pairwise comparisons and 42,624 within-build changes agreed in direction. All four recommendations matched the control. Primary verification completed 21 layouts and retained the exact 82-member power and 101-member thermal frontiers. Adding the margin checks completed 41 layouts and recovered the 108-member protection and 87-member loop frontiers. The primary set alone omits seven protection and 39 loop candidates. Of 180 ceilings placed exactly on reference values, 37 changed membership without numerical adjudication. Applying the boundary fallback in replay recovered all 180. Sampled checks cannot guarantee correctness outside the tested population.

**Timing.** The [matched serial measurements](buck-m12d-serial.json) alternate solver order on d007, i001 and d100. The same two-build work took 75.00 s cold QR and 15.74 s optimized, a 4.76× speedup. The three-worker full re-extraction of 60 existing geometries took 248.57 s, including both builds even for skipped layouts. The sum of worker clocks was 711.31 s. Replaying primary selection used 490.26 worker seconds and extended selection used 598.35. Worker sums are not elapsed times. The hierarchical matrix payload was 37–46% of the dense scalar matrix with relative product differences below 6.5e−10 on four random vectors per board. Its construction took longer on all three. Keep compiled dense interactions as the default for these sizes.

**Fresh generation.** The [live control](buck-m12d-live.json) began with the two-architecture intent and no seed layouts. The request took 211.82 s including 170.14 s for synthesis, placement, routing and seed evaluation, 20.46 s for evolution and 16.0 s for nominal completion. The remaining time includes setup, audit and export. Of 60 boards, 14 received immediate nominal checks and one more required promotion. A total of 65 of 300 configurations received both builds. The screen solved the adverse build for every configuration.

Three seed routes changed and their descendants differed from the frozen comparison. Check the saved copper, contacts, stack and holes at both builds even when route metadata matches. Regenerate direct results for every changed route or geometry. Twenty boards required fresh QR controls. The remaining 40 used matching direct controls. Exhaustive ranking recovered the same 52 power and 59 thermal frontier members and the same balanced, efficiency, ripple and temperature recommendations. The balanced i007 board still has 16 library warnings. Release stays disabled.

The fresh run spent about 313 worker seconds on routing, retries and related checks, 112 on operating-point iteration and 80 on thermal setup. The corresponding Cholesky factorization work was under half a second. Prioritize placement and routing throughput and thermal reuse for the next speed study. Compare fresh-run elapsed times only at matched scope. M12c's 613.86 s benchmark reused seed boards.

**Reproduction.** From `tools/research/buck`, use the M12c benchmark directory as BENCH and its matching M12b source directory as RUN. Use new directories for FAST and REPAIRS. In the historical cohort the only repaired geometry is d004. Regenerate its QR control with this Python snippet. For another cohort repeat the mesh scan and refresh all changed controls.

```python
from pathlib import Path
from catalog9b import Choice
from fresh12 import solve, write
from run12 import read

bench, repairs = Path('BENCH'), Path('REPAIRS')
repairs.mkdir()
row = read(bench / 'd004.json')
job = (bench / 'd004.kicad_pcb', row['sha'], row['stack'], Choice(**row['choice']))
write(repairs / 'd004.json', solve(job, True))
write(repairs / 'changed.json', [('d004', 0, 1), ('d004', 1, 1)])
```

```text
python bench12d.py BENCH FAST
python audit12d.py RUN BENCH FAST REPAIRS
python profile12d.py BENCH FAST/serial.json
python profile12d.py BENCH FAST/profile.json --profile
python -m unittest test_speed12d
```

### M12e. Placement, routing and saved geometry

The control is the M12d checkout at `cecc0944ac52396e86786b19295ae2cd115aaa30`. Use the same intent, seed 124000, 40 discrete and eight integrated seeds, two rounds of six children, three workers and single-threaded BLAS. Both branches start with no layouts or scores. The public entry point remains `python design12.py intent12.json --accelerated RUN`. The electrical and thermal solvers, verification guards, objectives and trial budgets are unchanged.

- Scan placement rows against overlapping body envelopes. Keep the original coordinate order, floating point boundary tests, proximity objective and randomized choice among legal sites.
- Keep the M12d Manhattan heuristic. A lateral step increases the estimated total cost by at most 29 plus the bend penalty. A via adds at most 360. This permits a ring of 512 priority buckets. Inside each bucket use a heap ordered by accumulated cost and then vertex ID, since incoming direction affects subsequent bend costs. Share stamped labels across branches. For a single target, a bounded reverse search can prove disconnection. If it runs out of space, run full A*.
- Probe only the three launch rays for reserved escape vias. Build clearance once per net and update the via exclusion after each new same-net drill. New same-net segments leave the clearance test unchanged. Rebuild on net changes and after component moves. Pour and width mutations retain the parent centerlines.
- Use the KiCad refill and DRC report for the discrete trial. Reimport the saved board once, check the stack, parts, pins, connected pour and stitches, and pass its geometry to stressed extraction with a file digest guard. A separate DRC still runs on the exported package. The audit runs an additional independent DRC on every saved trial survivor. Library warnings remain visible. Release stays disabled.

**Measurements.** The [alternating comparison](buck-m12e-paired.json) covers 200 new placements, equally split between architectures, with five widths and both escape reservation settings. Placement fell from 3.03 to 1.24 s and routing from 47.21 to 23.69 s. Combined throughput improved 2.02× (48.16 to 23.72 CPU seconds). All 132 routed geometries and 68 failure nets matched, including 61 failed discrete and seven failed integrated first attempts.

The [full profiles](buck-m12e-profiles.json) time fresh jobs. An exploratory pair before deterministic geometry ordering measured 307.16 s for M12d and 149.35 s for the prototype. Treat it as a diagnostic only. After the ordering fix we reversed execution order. The 267-test regression suite overlapped the beginning of the M12e run. The final repeat ran separately and reproduced all 60 route files, all 60 stressed metric sets and both online frontiers exactly. Profile keys d1/e1 denote the exploratory pair, e2/d2 the reverse pair and e3 the standalone repeat. The audit helper changed between e2 and e3, which changes the source digest.

| Time or count | M12d | M12e reverse pair | M12e standalone |
|---|---:|---:|---:|
| Request including package, s | 211.86 | 204.49 | 200.56 |
| Including imports, s | 213.87 | 206.48 | 203.18 |
| Seed phase, s | 152.13 | 147.28 | 160.06 |
| Two generations, s | 32.82 | 35.18 | 20.41 |
| Selective verification, s | 24.28 | 19.8 | 17.43 |
| Geometry worker sum, s | 290.42 | 241.96 | 209.29 |
| Maze worker sum, s | 173.48 | 82.52 | 92.93 |
| Stressed solves worker sum, s | 240.35 | 287.08 | 311.01 |
| Trial subprocess worker sum, s | 109.47 | 151.46 | 107.79 |
| Trial subprocess launches | 112 | 64 | 64 |

The M12d run also varied substantially between trials. The machine ran unrelated work and KiCad startup varied even on unmodified boards. Do not extrapolate a single end-to-end factor. The most reliable effects are the alternating kernel measurements, exact equality of the 260 maze calls and the reduction from 112 to 64 trial KiCad calls. The export DRC is separate. The two-generation elapsed time actually increased in the reverse pair despite faster maze work.

**Verification.** The [audit](buck-m12e-audit.json) compares the reverse pair. It verifies manifests, trial errors, route tuples and reimported geometry on both processes using the same deterministic reader. Each checkout completed 45 withheld nominal builds after its own 15 online checks. All 60 boards passed separate saved-board DRC with library warnings. All 300 candidate IDs had the same eligibility over 9,000 conditions. Each implementation's online loss–ripple and thermal frontiers exactly matched its own exhaustive enumeration. Exhaustive protection and stability comparisons use every board. Enable `--verify-margins` for those objectives online.

KiCad writes items in varying order. Sorting footprints, lands, tracks and vias before polygon operations prevents that order from perturbing simplification and meshing. The physical routing input is unchanged. Maximum absolute differences from M12d across all conditions were 54.08 µW, 26.33 µV filtered ripple, 0.02007 °C, 52.39 µA of headroom, 0.00411° phase and 0.000077 dB gain. These measure software differences under shared physics. They do not establish absolute accuracy against hardware or provide bounds for new layouts.

The d111 pour edit recreated d035 with the same routes, stack and copper. Six network variants are duplicated. Removing these aliases for comparison leaves 294 designs on 59 distinct layouts. The physical frontiers matched exactly (52 power, 59 thermal, 78 protection and 85 loop). All four recommendations matched. The raw M12e fronts retained six extra IDs each for power, thermal and protection, and three for loop, with zero misses. All 36 strict ordering changes involve the duplicate ripple values (maximum prior gap 4.17e−17 V). All 251,526 distinct comparisons, 42,624 tolerance directions and 304 mutation directions matched. Direction triples in the audit give disagreement count, comparisons and largest discrepant gap.

**Deferred performance TODOs**

- [ ] Benchmark persistent KiCad workers against fresh CLI processes. Measure startup separately and verify project isolation, saved fills, DRC and recovery after a failed job.
- [ ] Detect equivalent designs before simulation, including mutations that recreate older layouts. Preserve lineage and distinct networks. Verify cache invalidation on geometry, stack, component, model and scenario changes.
- [ ] Profile thermal mesh construction and electrothermal iteration separately. Accelerate both and compare convergence, hotspots, directionality and frontiers with the current full-resolution solver.
- [ ] Recheck numerical guards for hard constraints on broader board families. Reader order alone moved some values more than the historical solver-only guard.

**Reproduction.** Use a sibling copy of the M12d buck source and fixtures at the same depth under tools/research. Run each command separately with the same KiCad CLI, PYTHONHASHSEED=0, OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1. Warm the compiled kernels on both versions before timing. The full profile starts before imports and stops after the design package returns. It records nested worker totals, so fill includes its subprocess and route includes placement, maze, refill and failed attempts. The paired study alternates version order and compares placement, all track and via tuples, or the failing net on each attempted route. Its free placements exercise the router without the fixed discrete corridor or recovery loop. They are separate from the verified converter population.

```text
python profile12e.py ../.control12e OLD
python profile12e.py . NEW
python audit12e.py --complete ../.control12e OLD
python audit12e.py --complete . NEW
python audit12e.py OLD NEW audit.json
python bench12e.py ../.control12e paired.json 200
python -m unittest test_speed12e
```

### M12 intent verification

Before loading evidence or starting a new study, compare explicit English voltage ranges, labeled output values, power, selected ripple and loss ceilings, topology and controller mandates with the extracted request. Return `needs_intent` with `review` listing suspect fields. Recheck the original words first. Keep any unresolved hard constraint in `required.other`. Existing checks for missing or unsupported structured fields still run first. The check never supplies a missing value or invents a ceiling.

Run `python -m unittest test_brief12 test_design12` for paired prose and structured requests. This is a limited consistency check. It does not verify arbitrary language, evaluate an LLM or establish that all requirements survived extraction.

### Next M12 work

- [ ] Test brief extraction against paraphrases, omissions, contradictory units and unsupported constraints. Check that the structured intent preserves every mandatory condition before running an expensive study.
- [ ] Connect reviewed chip proposals to model onboarding and compatibility checks. Let the engine select passives, compensation, stackup, placement, return paths and routing.
- [ ] Automate cache dispatch and selective refinement. Expand the fresh model domain, decouple stack from bank count, and benchmark the full M11 tolerance campaign on new boards. Complete fabrication and footprint qualification before release.
- [ ] Measure task success, unnecessary clarification turns, latency, and the quality of the recommended design relative to exhaustive controls. Keep solver controls and full frontiers available for explicit investigation.

## M13–M18. General switching power converters

Follow the [implementation plan](converter-synthesis.md). Keep the existing buck as a regression fixture. Issue the [whole research assignment](converter-research-request.md) before candidate selection. Return one portfolio of chips, application circuits, part data, evidence and gaps. After intake the deterministic engine owns synthesis through verification. Preserve compatibility with main's design directory and pipeline gates while developing in the submodule.

- [x] M13a. Generate the upfront manifest and validate a mixed portfolio offline. See [audit](converter-m13a-audit.json).
- [x] M13b. [Review catalog evidence and qualify a third buck controller](converter-synthesis.md#m13b-reviewed-catalog-and-compatibility) for fixed-domain research screening. Keep production qualification open.
- [x] M14. Run the original buck and four new rails through one [step-down synthesis path](converter-synthesis.md#m14-remove-the-fixed-design-point). See [measured coverage and outstanding limitations](converter-m14-audit.json).
- [x] M14b. Evolve reviewed converter layouts and [audit search against all sampled boards](converter-synthesis.md#m14b-evolutionary-placement-and-routing).
- [x] M15a. Evolve diode and synchronous boost and noninverting four-switch reference layouts. [Coverage and limitations](converter-synthesis.md#m15-prove-topology-independence).
- [x] M15b. [Package-aware synthesis and direct replay](converter-synthesis.md#m15b-controller-packages-and-electrothermal-feedback).
- [x] M15c. [Paired route tests, local edits and widening](converter-synthesis.md#m15c-routing-yield-copper-and-local-edits).
- [x] M15d. [Current-weighted placement, return routing and audited operating winners](converter-synthesis.md#m15d-current-density-and-buck-boost-thermals).
- [x] M15e. [Recover failed routes and explore spreading around intact wiring](converter-synthesis.md#m15e-routing-recovery-and-heat-spreading).
- [x] M15f. [Diagnose and correct nonpositive diffusion modes](converter-synthesis.md#m15f-magnetic-energy-and-failed-diffusion-modes).
- [x] M15g. [AC mesh study and independent frontier verification](converter-synthesis.md#m15g-ac-driven-refinement).
- [ ] M15g follow-up. Extend the independent integration checks to folded shells and unequal layers. Compare local integration error estimators and cache corrected pairs across edits. Retest fresh starts at equal wall time. Improve ripple direction for nearby edits, quantify uncertainty across independent meshes and bound cache residency. Compare independent current-density maps, thermal boundary conditions and refined meshes across borderline layouts. Extend to other converter packages, rotatable parts, connector constraints and multi-rail returns.
- [ ] M15 follow-up. Resolve nonpositive field modes on complex pours and improve four-switch routing yield. Validate controller timing, compensation and startup against supplier models or hardware. Qualify supporting parts, footprints and thermal contacts. Couple frequency-dependent drops back into the switching waveform. Extend modes and topologies.
- [x] M16a. [Joint package search and independent replay](converter-synthesis.md#m16a-joint-package-search).
- [ ] M16b. Extend joint terminal placement to buck families, Kelvin sensing and variable loads.
- [ ] M17. Independently qualify the supported domains and check host handoff.
- [ ] M18. Expand into isolated, resonant and other separately qualified classes.

## Adoption and experiment protocol

M0 → M1 → M2 → M3 establishes the direct reference. M4 and M4.5 qualify reduction and design-loop speed. M4.6 maps electrical losses to thermal sources before M5 adds component and thermal models. M6 establishes the finite control. M6.5a checks boundary conditions and ranking sensitivity. M6.5b tests adaptive refinement and decision uncertainty before M7 expands geometry. M8 closes the physical evidence gap. Admit the qualified domain only behind an opt-in switch with the previous engine available for comparison.

- Freeze control commits, board hashes, seeds, numerical budgets, hardware, thread counts and time limits before running comparisons. Follow [experiment tiers](../../topics/verification/experiment-tiers.md) and record runs through haslamres. Include synthesis, failed attempts, export and verification in the clock.
- Compare feasible designs per hour, peak memory, missed feasible members versus enumeration, hypervolume with a fixed reference point, and ranking reversals. Audit a random sample of screened-out designs. Distinguish solver failure from physical failure and job timeout.
- Publish a supported-domain manifest with unresolved risks. Expand to other converters only after passing the buck controls and measured holdouts. Preserve the existing production path when no qualified model applies and identify the method used in every report.

## Method references

- [FastImp](https://www.rle.mit.edu/cpg/documents/pub209.pdf) and [FastHenry](https://www.rle.mit.edu/cpg/publications/pub53.pdf) motivate competing interaction backends.
- [PRIMA](https://ieee-ceda.org/media/prima-passive-reduced-order-interconnect-macromodeling-algorithm) describes passive reduction of RLC multiports.
- [PEEC–BIM measurements](https://www.pes-publications.ee.ethz.ch/uploads/tx_ethpublications/03_3-D_Electromagnetic_Modeling_01.pdf) and [PowerSynth](https://ieeexplore.ieee.org/abstract/document/8466047) provide precedents for measurement-backed qualification.
- [Earlier field accuracy](field-solver-accuracy.md) and [window memory](cell-window-memory.md) provide project controls.

## M19a — opt-in host integration

The main design pipeline now recognizes a single battery buck request before
schematic build. See the [host workflow](../../agents/power-converters.md#add-a-converter-to-a-host-design).
The search uses a fixed host stack and preserves the standalone M18h and M18i
paths. The recipe carries profile, assumptions, evidence, parts, reference numbers
and local geometry. A new request gets separate work files. Its recipe checksum
must match before use. The host supplies part cards, constraints and named rails.
The binder removes test jacks and prunes dangling branches, checks pads, net roles
and stack, and hands the module to the existing stage menu. Host routing owns the
external feeds. The research estimate remains provisional.

### Reproduce the integration check

Use a new scratch design directory containing only the example power19.json
renamed to power.json. Run the power stage as above, then run
`python tools/research/converter/verify19.py DESIGN_DIR` with haslam/src on
PYTHONPATH and KiCad Python available. The check uses synthetic PartDefs,
strips the fixture, changes rail names, tests the stage menu and hold, and
reapplies internal copper translated and rotated. KiCad checks internal DRC and
connectivity. Altered components, lands, nets and stack must fail. This fixture
has no external loads or host feeds.

### Remaining integration work

- Exercise the full Linux schematic, size search, Freerouting and physics flow
  on independent host designs with real, reviewed part cards and footprints.
  Report per-seed retention, legalization fallback and final feed losses.
- Re-evaluate finalists with actual host return paths, interference and temperatures.
  Compare against ordinary host placement under matched compute budgets.
- Add menus of BOM-compatible variants, concurrent rails, more supported
  topologies and stackups. Validate via and plane retention on those families
  before extending the qualified envelope. Keep fabrication review separate.

## M19b — complete resistive hosts

Run `python tools/research/converter/benchmark19b.py NEW_DIRECTORY` from the Linux
layout environment (haslamsynth on PATH, HASLAM_KICAD_PYTHON a native executable).
Use `render19b.py DIRECTORY gallery.png` for the paired results or
`export19b.py RUN DIRECTORY/edge EXISTING_OUTPUT_DIRECTORY` for a portable edge
project with a separate schematic parity check. Each design name must have a
fresh pipeline workspace or an identical cached power request.

The benchmark invokes the main power stage, schematic build, sch_to_board,
stage binding, layout.sh, finishing, width, DRC and physics directly. It fixes
the 29 × 20 mm outline and host terminal poses. There is no size search, sourcing
gate, independent production review or fabrication signoff. Fixture cards use
the selected research lands and generated pin labels. The schematic loads are
36 ohms or two 72 ohm resistors. Both hosts use the TPS628437DRLR recipe.
Ordinary placement can use the stock commutation and decoupling heuristics.
Only the module arm gets the pre-routed stage. The shared BOM search is excluded.

Two seeds per host and arm, each allocated 100 counted-work seconds in two
50-second phases with four parallel workers, pinned Freerouting 2f6c369 and
KiCad 10.0.9. All eight delivered boards passed width, connectivity, DRC and
schematic parity. Both builds passed ERC and netlist round trip with 22 warnings
each. The completed run used the default adaptive restart policy. It spent
1875.1 restart CPU seconds on ordinary placement (33 attempts) and 1982.6 on
module placement (32 attempts). Elapsed layout times summed to 1436 and 1737 s
respectively, including evaluation but excluding subsequent rescoring. Runs
shared a machine. Equal requested work does not imply identical actual CPU.
Some intermediate DRC probes timed out. Use the reopened boards for verdicts.

| Host | Seed | Method | Feed µW | Loop nH | Loop mΩ | Vias | Requested track area retained |
|---|---:|---|---:|---:|---:|---:|---:|
| Single | 47 | Ordinary | 19.53 | 2.622 | 7.379 | 0 | — |
| Single | 47 | Module | 30.12 | 1.262 | 3.876 | 5 | 100% |
| Single | 53 | Ordinary | 30.06 | 1.085 | 3.810 | 2 | — |
| Single | 53 | Module | 31.73 | 1.227 | 3.947 | 5 | 100% |
| Split | 47 | Ordinary | 26.10 | 2.281 | 6.915 | 2 | — |
| Split | 47 | Module | 40.34 | 1.352 | 4.376 | 6 | 94.3% |
| Split | 53 | Ordinary | 69.23 | 1.191 | 4.181 | 5 | — |
| Split | 53 | Module | 64.60 | 1.406 | 4.053 | 7 | 95.7% |

The original brief identified the switching cell by pin while intent used its
controller. Resolve the actual cell at binding to avoid failed legalization.
These comparisons repeated physics after correcting intent on both delivered
boards of every pair. The initial routing search used controller-only intent.
Use the final full-board cell windows (0.125 mm, 1.5 MHz, M18 profile current
interval), not the extra screening quote. The screening quote reverses one close
resistance ranking. Treat close values as unresolved. The initial full-board
DC evaluator did not recognize the loads. Compute port losses separately using
the routed sheet mesh, actual fills, balanced shared return, fixed 30 mA at the
input and 50 mA total at the output, between header, capacitor pads and loads.
The two adaptive pitches (0.16 and 0.08 mm) differed by under 0.09% in total
feed loss. This does not establish physical error bounds. Retention measures
same-net, same-layer track area at the final pose, excluding fills and pads.
These metrics are separate objectives and do not establish converter efficiency.

Next, mix ordinary placement and stage candidates in one restart budget. Rank
using actual host port losses and switching loops together. Reconsider the stage
position and orientation when the feeds dominate. Add explicit load recognition
to native DC analysis, record fallback per restart and validate with more hosts,
real component cards, verified courtyards, interference and thermal measurements.

## M19c — host and module negotiation (initial implementation)

Let the host propose an allocation and the module return alternatives that
change the allocation. Keep the exchange deterministic and machine-readable.
The LLM states requirements, use cases and preferences once. Escalate only
when a human requirement must change or a missing fact changes feasibility.

### 1. Define the interface and ownership

- The host owns the outline, stackup, fixed parts, other circuits, global routes
  and commitments already made to other modules. Mark every constraint with
  its source. Distinguish immutable requirements from tentative allocations.
- Offer one or more placement regions in board coordinates. A rectangle is a
  convenient first offer. Represent actual available space by polygon and
  layer, including height restrictions, via access, obstacles and neighbouring
  heat sources. Include a map of routing demand outside the proposed boundary.
- For each electrical port supply the destination pads, preferred access
  intervals, approach direction, layers, current waveforms and return partner.
  A port can have several exits. Include load splits, operating scenarios,
  victim nets, sensing requirements and source impedance when known. Preserve
  uncertainty when facts are unavailable.
- Offer existing or possible plane regions by net and layer, with cutouts,
  continuity, connection points and permitted modifications. Distinguish a
  local pour, a shared plane and a stackup change. Only the host can authorize
  the last one. Include thermal boundary conditions and time-dependent loads.

### 2. Let the module counteroffer

Generate a best feasible response within the offer when one exists. Also
generate materially different alternatives by relaxing individual preferences
and combinations of them. Report infeasibility separately from search budget
exhaustion. Never relax a hard constraint implicitly.

Each response carries proposed placements and copper, access polygons,
an essential core, optional spreading copper, and exact resource requests.
Include the requested change, the limiting mechanism, the estimated change
in physical metrics, uncertainty, evidence level and which assumptions must
hold. Compare results to the same operating point and geometry revision.
For example, a module may exchange a wider output access interval for a
smaller component envelope, or request a ground corridor under the input
loop instead of moving a connector. Keep alternative forms of relief.

### 3. Negotiate thermal and electrical resources jointly

Allow the thermal footprint to extend outside the component envelope.
Return heat-source locations and losses by operating state, temperature
estimates and a response curve for extra copper, vias or plane access.
Specify usable contact width and location. A remote pour behind a narrow
neck may conduct little heat. Also evaluate moving the module toward existing
copper, changing its orientation, using another layer and reducing source loss.
Where supported, exchange a reduced thermal conductance model at boundary
contacts so the host can account for shared heat spreading and adjacent loads.

The host checks continuous return paths, stitching access, shared impedance,
plane slots, switch-node capacitance and coupling to sensitive nets. Evaluate
the same physical copper only once in the combined solve. Shared plane access
is conditional on the realized routing. Never assume an ideal reference plane
or an isothermal thermal boundary based on a region label. If a specified
temperature limit cannot be met, communicate the smallest verified changes
that restore feasibility. Otherwise keep temperature as a trade-off.

### 4. Close the loop under one budget

Start with ordinary placement as a competing candidate. Extend
`stage.integrate.front`, the stage menu and the existing feed and port rounds
in `joint.stages`. Return the host's actual approach routes, cutouts, thermal
boundary and displaced routing cost to the module for local reoptimization.
Reuse unchanged geometry and field solutions. Invalidate dependent results
when return paths, neighbouring heat, loads or stackup change.

Maintain a joint Pareto archive including board losses, peak temperatures,
coupling, loop impedance, area, routing feasibility and cost. Retain uncertain
near-front candidates for direct checks. Compare proposals by rerouting
affected host nets and placing displaced parts before committing. Track
resource reservations across modules, detect repeated offers by geometry
and boundary hashes, and retain the best verified feasible archive through
rejections and budget expiry. Reject stale responses. Reopen affected
allocations when final routing changes their assumptions.

### 5. Acceptance experiment

Compare ordinary placement, rigid M19b, port-only negotiation and full
negotiation at matched work budgets with setup and search costs recorded.
Start with the two M19b hosts. Vary connector sides, split loads, slotted
returns, available pours and competing thermal neighbours. Add a higher-loss
converter with an imposed thermal bottleneck and two modules sharing a plane.
The 90 mW output fixtures alone cannot validate cooling decisions.

Check predicted versus realized changes, including harmful counteroffers,
and report routing yield, timing, memory, convergence and Pareto retention
against direct host solves. Verify that denied optional copper disappears,
accepted resources survive final routing, and no alternate silently changes
a requirement. Measure feed and loop losses under consistent waveforms before
combining them. Expose one recommended design and the most consequential
trade-offs to the LLM, with the full archive available on request.

### M19c implementation and first acceptance run

The five sections above describe the target. The initial two-layer implementation
is opt-in. The host supplies a board and an offer to `haslam.stage.negotiate.Exchange`.
The offer carries soft or hard boxes, terminal currents, access segments, optional
offset limits, reserved polygons, permitted planes and cooling conditions.
Each cell provides compatible local layouts. Search caches legal poses, composes
simultaneous bids, rejects core collisions, unions shared resources and charges
for overlapping heat flux. A limited search can miss feasible combinations.
The screen compares loss, temperature, routing displacement, box expansion,
access error and copper area. It cannot certify an achievable temperature.

`commit` writes ordinary module menus with agreed poses and a separate grant
description. The benchmark applies grants before main placement. Stage integration
rechecks legal poses. After routing, check the cell identities, held placements,
track retention, same-net filled area, KiCad connectivity, DRC and schematic
parity. Measure each physical net once. Feed per-net loss and measured contact
temperatures back into a revised request. Reject stale revisions and mismatched
counteroffers. Reopen the best verified archive on a failed experiment.
The report retains ordinary placement and publishes both the two-axis front and
a broader set allowing for the last mesh change. The recommendation minimizes
maximum normalized regret on the point front. Mesh changes are sensitivity
estimates, not error bounds.

Run `bash tools/research/converter/benchmark19c.sh OUTPUT` in a fresh Linux
layout workspace with M19b prerequisites, the main Python package, converter
physics dependencies, KiCad Python and pinned Freerouting configured. Use an
absolute script path outside the checkout. Set `M19C_RESULTS=OUTPUT` to run
`check19c.py` after the campaign. The runner recreates the small M19b fixtures
and uses six stored M14b copper variants with a common bench BOM for the TPS62933.
The fixture adapter supplies the electrical operating point and external loads.
No production sourcing or footprint qualification is implied.

Each cell below is DC copper mW / peak board °C on identical 0.25 mm adaptive
electrical and 0.5 mm conforming thermal targets. The last two columns are
separate counteroffers based on the first full result.

| Host | Ordinary | Rigid | Ports | Full | Repriced | Both planes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 90 mW single load | .0208 / 35.75 | .0457 / 35.80 | .0237 / 35.65 | .0207 / 35.55 | .0278 / 35.85 | .022 / 35.79 |
| 90 mW split | .0493 / 34.26 | .0335 / 34.05 | .0199 / 34.01 | .0381 / 34.01 | .0376 / 33.97 | .021 / 34.21 |
| 15 W | 208.1 / 128.8 | 619.4 / 173.1 | 116.7 / 151.1 | 70.6 / 131.9 | 71.1 / 131.6 | open |
| 2 × 15 W | 257.6 / 142.1 | 377.2 / 166.0 | 321.0 / 153.2 | 107.5 / 137.3 | 705.2 / 142.0 | displaced |

At 0.16 / 0.32 mm the ordinary and full pairs were 208.30 / 129.50
and 70.83 / 132.35 on the single converter, 258.19 / 143.25 and
108.01 / 139.47 on the dual. Dual peak moved 2.13 °C on refinement.
The repriced single board measured 71.34 mW / 132.44 °C. Its apparent
0.3 °C advantage disappeared, leaving the first full result dominant over
that revision. The single board retains a cooler ordinary alternative. The dual repricing
attempt lost 436 mW on OUT1 alone. The broad two-plane bids displaced both
dual stages and left one open on the single. Never promote a screen win solely
on granted area. Prioritize route bottlenecks and actual plane contacts.
The paired low-power results differ by less than mesh sensitivity in some cases.

All 24 final routes used seed 191, 90 nominal work units and zero additional joint
iterations, with the legacy module optimizer disabled. Stage integration runs
through the stage menu. 23 passed KiCad error, connectivity and parity checks,
22 also honored the agreements. Seven point-front exports passed again.
Observed joint wall times were 31–146 seconds under concurrent execution.
Discrete passes overran or stopped short of the target. Setup, negotiation,
verification and the two additional attempts cost extra. This is a paired
pilot, not an equal-total-CPU speed or statistical frontier claim.

The report uses v1 for full negotiation, v4 for conforming feedback and v3
for both planes. Four earlier v2 routes with grid feedback remain diagnostic
only. Replaying the four v1 boards reproduced both direct samples to
0.00001 °C and 1e-10 W. In a separate timed replay under concurrent work,
offer search including startup took 0.51 / 0.64 / 1.74 / 7.43 seconds in
table order, with 46–55 MiB peak RSS. Two-mesh direct checks including
startup took 2.35 / 2.46 / 4.95 / 10.20 seconds with 162–477 MiB peak RSS.
These are Python process measurements, excluding the host layout process.
The runner records elapsed, user, system seconds and peak RSS in KiB by step.

**Remaining work**

- Replace fixed heat (1.36 W controller and 0.34 W inductor per high-power
  cell, 25 °C ambient, 12 W/m²K on both faces) with calibrated load-dependent
  losses and package contacts. Use temperature-dependent resistivity and
  validate against hardware. The high peaks warrant redesign. These are
  board estimates, not junction ratings. The grid cross-check was sensitive
  to copper rasterization, so use the conforming solve for ranking.
- Extend direct verification beyond DC and temperature to switching waveforms,
  AC loop impedance, shared return noise, coupling, thermal limits and EMI.
  Verify connected grant necks and stitching, beyond intersecting fill area.
- Add new inner routing on demand, host cutout and connector sweeps, local
  reroutes, independent starts and a shared scheduler with measured setup,
  memory, cache reuse and cumulative budget accounting. Test agreement
  survival across larger populations and compare against exhaustive fronts.

## M19d — MCU and switched-load hosts

Run `bash tools/research/converter/benchmark19d.sh NEW_OUTPUT_DIRECTORY` from
a clean Linux layout workspace with the M19c toolchain. Set M19D_RESULTS to
that output path to run `check19d.py`. The implementation is opt-in. The
application-specific terminal assignments and operating states live in the
research adapter. The host exchange and budget tracking live in the main
package. No reference design was hand placed.

### Experiment

Each two-layer board has 52 footprints and 28 nets. The single 24 V input
supplies two TPS62933 stages with independent 5 V outputs. J2 takes a 1.5 A
solenoid on the MCU rail. J3 and J4 each take 1 A on the other rail. U9 is
an ATtiny85 bench card with 10 mA assumed draw, bypass, reset and ISP.
Each low-side output has an NMOS, gate resistor, pull-down and flyback diode.
J5 shares MOSI with the third gate command. Disconnect loads for programming.
This is a synthesis test, with no firmware, no validated startup or switching
safe-operating-area analysis, and no qualified BOM. Generic cards preserve
land geometry but do not establish part suitability. ERC and netlist checks
passed. The synthesis build reported 71 warnings on each host.

1. RouteExchange prices obstructed feed chords against fixed pads, exclusions
   and other cells. Repricing uses actual routed net losses and a projected
   squared-current terminal centroid. A displaced proposal can be excluded.
2. For each initial module, continuous width search bounds supply and return
   strokes by nearby copper, pads, via annuli and the cell envelope. It leaves
   switch and signal traces alone. Further rounds can reserve exposed trace
   and via area against unrelated footprints. This is local copper evolution,
   with finite component arrangements, fixed stroke endpoints and quarter turns.
3. Cooling bids include parallel barrel and substrate paths and sheet spreading
   resistance. The final solve deposits copper and via losses into a shared
   conforming board mesh. Component heat is a controlled load-dependent
   assumption. Film coefficient 12 W/(m² K) per face, ambient 25 °C.
4. The common evaluator solves balanced all-on DC, synchronous 1.35 MHz CCM
   waveforms, harmonic skin and coupled barrel currents, MCU ground transfer
   relative to the supply connector and a separate initial solenoid release.
   Main score uses 0.5 mm and three harmonics, independent replay 0.28 mm and
   seven. The direct MCU ground observation is a conducted-noise indicator.
   Follow-up hot-loop windows give inductance and AC resistance. A separate
   two-surface Maxwell solve at 0.25 and 0.16 mm checks five aggressors against
   eight sensitive nets. The combined diagnostic front is available in the
   report. Window truncation and grid sensitivity limit absolute interpretation.
5. Portfolio accounts for failed attempts, rejects missing agreements and
   retains earlier paid solutions. The scheduler tries ordinary placement,
   then a module, measured relocation or recovery, then protected routing
   if affordable. The benchmark replays completed trials at common cutoffs,
   charging ordinary placement to both methods. The M19c control uses the
   original search with the same load adapter. It tries feedback and both
   planes, or ports and rigid fallback after rejection. M19d tries widths,
   repricing and reservations. Do not remove the rigid fallback.

### Pilot results

Seed 191, three board sizes and connector arrangements. One ordinary and
three proposals per method per host, 21 routes total. Each layout received
90 nominal work units. Comparison uses 720 cumulative Haslam work units
per policy per host including layout charges and search and scoring CPU
seconds. Exclude over-budget outcomes. A second replay uses process CPU
(user plus system) at 360, 540, 720 and 900 seconds. Concurrent runs share
an external routing service, so process CPU is not whole-machine usage.
Setup, external acceptance DRC and blind refinement are outside the budgets.
The development sweep ran all trials before replay. The live runner can
skip an estimated unaffordable final trial. Runtimes depend on contention.

| Host | M19c minimum copper mW | M19d minimum copper mW | M19c coolest °C | M19d coolest °C |
| --- | ---: | ---: | ---: | ---: |
| Right, 88 × 56 | 200.86 | 132.17 | 87.84 | 86.20 |
| Top, 80 × 64 | 136.03 | 140.10 | 79.07 | 77.48 |
| Split, 94 × 50 | 147.95 | 180.38 | 92.30 | 80.25 |

The same minima survive the 900 CPU second cutoff. At 720 CPU seconds
the right M19d minimum is 172.67 and the split M19c minimum is 235.87.
The split M19d recovery reduced initial flyback copper dissipation to
7.45 mW compared with 15.08 mW for the M19c all-on loss winner.
Two nominally better placements lost held cells during host routing.
The exposed-copper reservation recovered both right-hand cells but failed
to recover both split-side cells. Twenty of 21 final boards were KiCad
error, open and parity clean. Fourteen survived all gates, including
six of nine proposals for each policy. Refinement preserved 28/28 paired
copper rankings, 26/28 thermal, 27/28 ground transfer and 28/28 flyback.
The four-axis coarse front retained all eight refined front members plus
one additional design across the three hosts. These are small, correlated
samples. They do not establish global optima.

### Remaining work

- Include a rigid fallback in adaptive portfolios. Preserve enough resources
  for it when host return routing is congested. Handle copper displacements
  before expensive placement restarts. Add independent seeds and new hosts.
- Replace nominal capacitor splits, prescribed phases, CCM and fixed device
  heat laws with controller and component waveforms including asynchronous
  converters, transients, saturation, gate loss and flyback decay. Couple
  temperature back into resistance. Validate the semiconductor and thermal
  models, including junction temperatures and connector ratings.
- Resolve cross-net field uncertainty and add mutual magnetic pickup along
  horizontal paths. E-field capacitance and ground bounce do not certify
  radiated emissions, susceptibility or control-loop stability. Keep switching
  windows separate from the sheet losses to avoid double counting.
- Add ISP output interlocking, hardware qualification, firmware tests and
  independent physical measurements before considering a build.

## M19e — joint placement of switched loads and power cells

**Scope.** The stage library now discovers low-side channels by net incidence
and standard component reference classes. A two-terminal load connector,
catch diode, three-terminal switch, series gate resistor and pull-down must
form a unique match. Unrelated, ambiguous and fixed parts are left alone.
This does not recognize every driver topology or verify pin ratings.
The bench retains M19d's independent rails, solenoid, auxiliary outputs,
programming precautions and operating assumptions.

- `stage.clusters` considers rigid and adaptive candidates in a shared
  nondominated set. It perturbs converter location, orientation, internal
  copper variant and cooling grants. For each candidate it reassigns the
  associated loads in both assembly orders, using pad coordinates, courtyard
  clearance and a return via the switch. Only the accepted constellation
  becomes a set of locks. The main placer handles remaining components.
- `stage.spread` ranks power stretches spanning module boundaries by current
  squared times squares of copper. One-sided obstructions clip the added
  polygons. Existing signal and switching strokes are preserved. A second
  via needs same-net copper on both sides and free land and hole clearance.
  The parent remains eligible after a rejected or damaging fill.
- `stage.portfolio` and `dispatch19e.py` track work, including failures.
  Buy a copper pass on a verified candidate or recover with a rigid bid.
  The separate larger-budget recovery study charges its reusable fallback
  once to each method needing it. Never award a verified result from another
  arm for free. Budget cutoffs apply to completed work, not hard process kills.
- `regress19e.py` compares fixed host/seed pairs against prior runs. Missing
  fixtures, lost assignments and increased access costs are visible. Use
  `--boards prior.json current.json` to check for loss of four-axis routed
  frontier points under the common 300-unit cap. A regression flags a case
  for review. A trade-off between axes is not an electrical requirement.

### Reproduction and coverage

Use `bash tools/research/converter/benchmark19e.sh NEW_DIRECTORY` with the
prepared M19d designs and Linux layout environment. Run `check19e.py` from
the same workspace. Seeds 307 and 541 select the two candidate menus per
cell in the screen and perturb the joint search. All arms receive identical
host geometry per pair. The 204 held-out rectangular hosts comprise 192
outline sizes, randomized connector sides and offsets and varying currents.
Four earlier pilot hosts were excluded. The screen uses short searches
with two module variants per cell. C and D receive the same downstream
cluster fit as E after their placement choice. The score is estimated
terminal access loss at nominal width. It excludes actual routed detours,
plane impedance, switching and thermal physics. One paired proposal per
policy, with a four-process-CPU-second ceiling, includes the E fallback.
Shared setup and one-time geometry library construction are excluded.

| Screen | Complete assignments / 408 | Median CPU seconds |
| --- | ---: | ---: |
| M19c | 349 | 0.89 |
| M19d | 351 | 1.22 |
| M19e | 396 | 1.27 |

The initial M19e search completed 394 assignments. An additional charged
retry on its 14 failures recovered both cases lost relative to the earlier
methods. At two CPU seconds the counts were 348, 340 and 384. Median paired
access-loss change was zero against both baselines. This is evidence for
better placement coverage and additional per-proposal cost. Do not infer
routed yield from the screen.

The end-to-end experiment is separate. It uses six new connector layouts,
three host outlines at each of the two seeds, 52 components and 28 nets per
board. It compares M19c and M19d first full proposals with M19e joint search
and a conditional copper pass. Each receives one nominal 90-unit main route.
The 300-unit comparison charges actual Haslam layout work plus search and
verification CPU, including the E copper pass. Also replay cutoffs at 180,
240 and 360 and process CPU budgets separately. Wall times depend on
contention for a shared routing service. The pilot, the common post-hoc
refinement, export DRC and the supplemental rigid retry are outside the
primary comparison. This is not a rerun of every M19d portfolio arm.
Independent refinement uses 0.28 mm and seven harmonics versus the search
at 0.5 mm and three. Use `routed.json` for per-net evidence, field sensitivity
and rejected proposals. Only compare boards meeting the same host request.

### M19e routed outcomes

Minimum verified DC plus harmonic copper dissipation in mW under the common
300-unit cap. A dash denotes a lost module placement. The six hosts use a
different connector draw per seed, unlike the paired placement sweep.

| Seed and connector side | M19c | M19d | M19e | Winning peak °C |
| --- | ---: | ---: | ---: | ---: |
| 307 right | 135.72 | 311.05 | 112.83 | 81.52 |
| 307 top | 212.70 | 205.91 | 82.05 | 82.26 |
| 307 split | — | — | 86.27 | 83.28 |
| 541 right | — | 273.70 | — | 86.26 |
| 541 top | 224.07 | — | — | 82.72 |
| 541 split | 208.70 | 200.02 | 76.66 | 81.22 |

All three arms retained agreements on four of six hosts. Six displaced
primary routes passed connectivity checks. Agreement verification caught
them. The 540-unit recovery replay reached five hosts for C and E and six for D. Its top
541 rigid alternative used 218.64 mW but peaked at 96.95 °C. The primary
M19c board was 14 °C cooler. Measured maximum per-process search RSS was
387 / 390 / 426 MiB for C / D / E. The 360 CPU-second replay retained the
same primary winners. Smaller time caps changed coverage. Equal caps do
not imply identical elapsed time or total CPU spent.

The four valid E parents went from 220.66, 112.17, 142.92 and 162.42 mW
to 112.83, 82.05, 86.27 and 76.66 mW after 50 local pours and 65 parallel
vias in total. Measure each change independently before attributing gains
to either mechanism. The 19 within-host pairs preserved their order on
each of the four search axes after mesh and harmonic refinement. All 14
refined frontier points were present before refinement. This is numerical
consistency on a small sample, not independent hardware validation.
Capacitance estimates at two resolutions are separate diagnostics.

**Follow-up**

- Route more independent hosts and repeat router seeds on identical physical
  boards. The placement coverage gain did not transfer to routing yield.
  Diagnose which stage/host boundary and movable part cause displacement.
- Treat the potential for shared return noise as part of copper growth.
  Top 307 had 141.8 µV modeled MCU ground disturbance compared with
  16.3 µV for M19c. Preserve the quieter solution. Add direct checks for
  pulse edges and evaluate gate and feedback pickup with real impedances.
- Explore other switch types, bridge legs, connectors with shared returns,
  buried routing and side changes. Replace the bench current mapping with
  explicit terminal operating facts. Keep intentional RF geometry fixed.
- Retain the hardware, firmware, electrothermal and EMI caveats from M19d.

### M19f — Incremental host placement and routing with field feedback

**Scope.** Reopen an existing KiCad 10 rectangular, two-layer controller
board for a connector-spacing change. Keep each 24 V to 5 V power cell
rigid and translate whole banks of components. The host may release old
absolute poses for this operation. New port locks and relative module
poses take precedence. This tests a warm update of the M19d/e fixture
with MCU, solenoid and two auxiliary channels. It does not measure the
success rate of routing an empty board or discovering arbitrary circuits.

**Implemented**

1. Generate corridors outside module, courtyard, via and track endpoint
   exclusions. Group them by identical connector displacement. Route each
   affected stroke before committing a placement. Straight runs extend
   and diagonal runs keep both approach angles with a bridge in between.
   Discard conflicting bridge intervals. Use KiCad to judge the whole result.
2. Let channel groups overlap. A MOSFET participates in drive, gate and
   return groups. A connector also participates in the release and supply
   groups. Minimize estimated added copper loss subject to no increase in
   the reference current-weighted local loop area proxy when feasible.
3. Integrate parent sheet losses over stroke interiors. Transport the
   resulting W/mm and equivalent current to the new paths for ranking,
   including one-sided growth and same-net parallel barrel opportunities.
   Overlapping estimates cannot be summed for scoring. Remove unproductive
   growth before emission and permit full additive rollback on failure.
4. Clip both layers around feedback, divider, gate and reset conductors.
   Keep useful portions on either side. The first pilot discarded entire
   additions near sensitive traces and improved only one of four pairs.
   Local clipping and simplified boundaries improved six of six in a
   second pilot. Protection is geometric. It cannot certify EMI or
   predict receiver voltages.
5. Read KiCad's saved fills for the primary solve. Cache up to twelve
   geometry-dependent sheet assemblies across excitations. Conductances,
   barrel coupling and source vectors still follow frequency and load.
   Always refill and check the entire modified board. Field transfer only
   guides proposals.

**Reproduction.** From the engine directory use the Linux M19d/e environment
and retained routed projects under adjacent `m19d` and `m19e` directories.
Run `bash tools/research/converter/benchmark19f.sh ../m19f` with a fresh
output directory. Run `python tools/research/converter/profile19f.py ../m19f`
for the paired cache ablation. Keep the preceding campaigns for replay.
The corridor editor assumes the fixture's KiCad pretty-printing, straight
tracks and rectangular edge lines. Do not apply to arbitrary locked boards.

**Protocol.** From 30 distinct routed geometries, 29 had usable saved
fills and connector-changing corridors. Exclude the unfilled parent.
Cycle through those 29 layouts for 234 new spacing requests, varying
axis and connector bank where available. Indices 10–243 give unique
extensions between 2 and 24 mm. Assign seeds 617, 947 and 1223 in rotation
and rerun the first twelve requests at the other two seeds. Both methods
start at the same seeded corridor. E uses the M19e growth policy after the
common host edit. F may choose a different corridor for identical ports.
The comparison isolates incremental placement and finishing. Both use
the accelerated shared backend. It is not a replay of the entire M19e
placement search.

Allow one proposal and one bare-route rollback on failure per method.
Replay at 30 CPU seconds per arm per request, including Python and KiCad
children. Charge the full parent field calculation to F each time even
though it can be shared. Common parent preparation and independent
post-selection checks sit outside this cap. Timings vary with contention.
Retain failures in yield. Require no KiCad DRC errors, opens or schematic
parity differences. Also check all footprint poses, both rigid groups,
outline and connector agreement. Warnings remain separate.

**Measured comparison** (KiCad 10 under WSL, 10 concurrent primary workers)

| Metric | M19e | M19f |
| --- | ---: | ---: |
| First-pass clean connectivity, parity and no DRC errors before time cap | 223/234 | 231/234 |
| Within 15 / 20 / 30 / 60 CPU seconds including rollback | 140 / 203 / 226 / 231 | 193 / 223 / 223 / 231 |
| Median charged CPU seconds | 14.28 | 13.03 |
| Median primary refill and DRC CPU seconds | 9.45 | 6.69 |
| Worker or child high-water mark, MiB | 460.2 | 460.5 |
| Median DC copper loss, matched 30-second subset | 97.32 mW | 72.49 mW |

These memory numbers are process high-water marks shared across successive
jobs on a worker, not aggregate memory or an isolated per-method difference.
The primary batch took 11m53s wall time. M19f proposed a median 12 regions
versus 15 for M19e. Median placement and growth time changed little. On
six cold paired three-harmonic runs the mesh cache cut median field CPU
from 19.71 to 8.90 seconds with identical loss, flyback, ground and peak
values. Both arms used it.

All 223 matched hosts favored F on DC loss. Median paired reduction was
26.35%, with 25.8%, 26.6% and 25.9% across seeds. These hosts share 28
parent geometries. F changed the cut in 142 pairs. Mean savings on the
three drain nets summed to 18.68 mW, with 10.89 mW across the two output
rails. Ground loss increased 0.44 mW. Of 12 repeated hosts, 11 yielded
matched results at all three seeds. F reduced DC loss at every such draw.
All eight F timeouts came from the same north-ordinary parent. Three
hosts failed both arms even after removing additions. Diagnose ground
plane disconnection across these cuts before broadening the editor.

**Refinement.** Reopen in pcbnew and refill independently. Compare the
0.65 mm adaptive DC screen with finer DC, then 0.5 mm / three harmonics
with 0.32 mm / seven harmonics. Include every seventeenth matched index,
top two per family per method and interim finalists. Across 24 pairs
the DC discrepancy was 1.10% median and 2.09% maximum. Total copper,
temperature, MCU ground RMS and initial flyback direction agreed on
24, 24, 23 and 24 pairs. All 42 refined within-pair nondominated points
were retained. F won 24, 18, 9 and 23 times respectively. Worst mesh and
spectrum changes reached 2.07 mW, 4.06 °C, 21.88 µV and 0.235 mW.
This is a consistency check with shared physics. Small differences can
fall inside numerical uncertainty.

| Lowest refined copper by connector family | E mW | F mW | F peak °C | F ground µV RMS |
| --- | ---: | ---: | ---: | ---: |
| Right 168 | 99.07 | 61.60 | 83.62 | 78.25 |
| Top 119 | 75.75 | 68.49 | 83.12 | 137.44 |
| Split 228 | 101.87 | 55.90 | 90.03 | 32.37 |

All three exported projects passed another refill and schematic parity
check. All have silkscreen warnings. Retain quieter alternatives in the
archive. Prioritize direct return-current checks during growth, recovery
of disconnected pours, explicit pose negotiation and independent fresh
routes on other circuits. Retain the fixture and hardware caveats of M19e.

### M19g — Cold host routing and coupled distribution

**Implementation**

- Build both layers from empty copper. A grid search uses pad polygons,
  track and via clearance masks, early fine-pitch escapes, eight directions,
  bend and via costs, randomized tree order and failed-edge promotion.
  KiCad checks the complete result. This research router targets the
  two-layer rectangular fixture with front SMD and through-hole parts,
  0.2 mm trace/space, 0.6/0.3 mm vias and a 0.125 mm routing lattice.
  It does not implement arbitrary rule decks, differential pairs, vias in
  pads, arcs or general layer changes.
- Compare growth using the actual fresh DC loss map. G includes input
  distribution and estimates the cost of displacing return current within
  each proposed stroke expansion. It ranks additional plane connections
  from both the ground current and the MCU observation port.
- Excite the ground sheet from converter ripple at 1.35 MHz, and solve
  the reciprocal problem from the MCU ground to supply return. Use the
  geometric mean of local forward and reciprocal dissipation as a
  sensitivity estimate. Recompute ground disturbance on the finished
  copper. A sensitivity magnitude does not predict the sign of a change.
- Weight growth and stitching near component dissipation using the sheet
  spreading length from foil thickness, conductivity and film coefficient.
  This proposal heuristic is followed by a conforming thermal solve on
  the verification subset. It is not a thermal solve for every candidate.
- When the maze fails, try a ground-plane route with explicit fine-pitch
  escapes before buses. Refill and intersect isolated ground contacts with
  free annular area on the opposite plane. Stitch, refill and check again.
  Retain a separate log of unsuccessful routes. No credit for an open.
- Prevent repeated KiCad identifiers when adding copper to previously
  generated planes. Early trial boards used the same ID sequence twice.
  Normalize identifiers on export and repeat KiCad checks on the portable
  projects. DC and AC extraction use geometry and net membership.

**Reproduction and fairness**

Run `bash tools/research/converter/benchmark19g.sh ../m19g` in the M19f
Linux environment with Numba and the earlier placement archive available.
M19f had no cold router. This benchmark compares its growth policy on a
common fresh route against G on that exact route. It separately measures
G's extra plane recovery when there is no shared route. It is not a
historical timing of an unmodified M19f cold pipeline.

The primary workload uses 320 host requests, indexed 30–349, with seeds
317, 811 and 1549 in rotation. Start with the component poses of 29
controller placements. Discard all tracks, vias and zones before selecting
new horizontal and/or vertical connector spacing, register converter pins
to the lattice, then build every connection anew. This is one circuit
with varied host geometry. Independently exercise four other designs from
their original unplaced input with only the fixed ports/loads held.

Use a 60 CPU-second replay cap per method including children, charge the
fresh route and common extraction to both, and count recovery costs on top
of the unsuccessful attempt. Recoveries are routing-yield measurements
only. Loss comparisons use completed paired growth results. CPU timings
include contention. Primary routes, finishes and audits ran in overlapping
batches. The script can also execute the batches in sequence. Recheck all
accepted outlines, component poses, pin nets and KiCad reports against
the blank inputs. The field audit reopens selected boards through pcbnew,
refills independently, checks terminal work against integrated loss and
reverses drive and observation ports. Compare 0.65 mm DC and fundamental
screens with 0.5 mm / three and 0.32 mm / seven harmonic verification.

**Results**

| Comparison | F | G |
| --- | ---: | ---: |
| Routed within 20 / 30 / 45 / 60 CPU seconds | 216 / 217 / 217 / 217 | 243 / 250 / 279 / 294 |
| Median matched CPU seconds | 24.06 | 25.49 |
| Median proposal / refill and DRC / final field CPU seconds | 0.82 / 6.50 / 4.32 | 1.28 / 6.81 / 4.76 |
| Maximum process high-water mark | 434 MiB | 434 MiB |
| Matched median DC copper mW | 129.90 | 95.69 |
| Matched median 1.35 MHz ground µV | 25.77 | 20.41 |

The 320 distinct requests cover 318 outline sizes. Of 217 shared routes,
six had a failed growth pass on at least one side. Keep the original routed
board in the archive. G repaired 77 of 89 maze failures. Fourteen additional
shared routes failed courtyard checks. Recovery is the source of the
yield gain. Repaired boards do not enter the matched comparison or the
winner shortlist. Memory reflects process maxima across consecutive jobs.

Among 211 paired results from 20 parent placements G reduced DC loss in
211 and switching fundamental disturbance in 144. Median paired changes
were −21.52% and −10.14%, respectively, with +6.13% CPU. DC improvement
by seed was 21.42%, 21.27% and 21.55% (72, 70 and 69 pairs). Seeds cover
different requests. This experiment does not isolate seed variance at a
fixed placement. Do not infer physical confidence intervals from repeated
use of the same placement family.

Check every nineteenth eligible index and family DC finalists for both
arms. Including interim finalist 138, 17 pairs were refined. Median DC
discrepancy was 0.37% and maximum 0.86%. Terminal work agreed to relative
error below 4e−16. Ground port reciprocity agreed within 3.4 pV. These
are mathematical consistency tests, not a second physical model.
Three-to-seven-harmonic refinement preserved order on 17/17 pairs for
total loss, ground RMS and flyback, and 16/17 for temperature. It retained
23/24 refined nondominated alternatives in the coarse within-pair archives.
Differences reached 3.60 mW, 3.47 °C and 32.74 µV. Avoid irreversible
pruning on close predictions. G won 17 loss, 16 thermal, 13 ground RMS
and 15 flyback comparisons.

| Best refined loss by connector family | F mW | G mW | G peak °C | G MCU ground µV RMS |
| --- | ---: | ---: | ---: | ---: |
| Right 204 | 136.52 | 89.55 | 79.42 | 76.97 |
| Top 60 | 136.57 | 93.15 | 75.36 | 14.49 |
| Split 312 | 92.16 | 72.20 | 75.93 | 51.38 |

The export checks passed with silkscreen warnings. On the right-side
winner F had lower disturbance (60.47 µV). Keep both choices. The other
four fresh-placement smoke tests progressed from 1/12 to 9/12 after
registering local pin offsets, widening packing gaps and adding plane
retry. Edge and split each passed 3/3, watt 2/3 and dual 1/3.

**Next work.** Feed bootstrap and VIN escape failures back into placement.
Correct courtyard conflicts after registration. Accelerate repeated ground
factorizations and distinguish transfer phase from sensitivity magnitude.
Validate near-ties before dropping alternatives. Test more independent
netlists, reroute repeated seeds on identical hosts, and correlate the
ground and temperature models with hardware.

### M19h — Field-driven group placement and routing

**Goal.** Use the copper and return currents of a completed board to decide
where to put parts next. Maintain a portfolio of directly checked boards.
Do not ask an LLM to identify components to move or to repair routes.

**Loop.** Start from empty copper as in M19g. Keep all external ports fixed.
The controller benchmark reopens the old placement locks on two converter
cells, three switch/diode/gate banks and the MCU group. Each translates as
one rigid block. The reusable stage accepts explicit groups. It leaves
unlisted footprints fixed. This pass does not rotate groups or exchange
members between them.

1. Solve the fresh sheet geometry and the 1.35 MHz return and reciprocal
   fields. Project dissipation onto strokes and then onto possible paths
   between driven pads. Calibrate a graph for each net to its measured
   dissipation. Include return-field sensitivity in the return-net weight.
2. For a candidate geometry, solve the graph again. For an edge with
   resistance per length s and current I, the derivative of minimized
   power with length is s I² by stationarity. This accounts for parallel
   paths changing their current split. It is a proposal model. The path
   graph is an approximation and the return weights do not model phase.
3. Try the gradient and axis projections with backtracking and a trust
   radius. Legalize every accepted displacement on the 0.125 mm lattice,
   including pairwise clearance, component envelopes and pad-to-edge
   distance. Absolute group coordinates carry over between iterations.
   Monitor thermal source overlap as a diagnostic.
4. Rebuild the actual routes, retry with plane escapes where needed, grow
   copper, refill, check parity and DRC, and solve the new fields. If
   extraction finds an open, reject that growth and keep the checked
   precursor. Keep measured alternatives for a loss/ground-noise archive.
   Continue from the lowest measured DC loss with a smaller trust region.
   Routing is regenerated after each outer update. No field solve is
   claimed for the individual steps of the inner line search.
5. Reopen selected results through pcbnew, check every rigid displacement
   and pin net, and compare finer three- and seven-harmonic solves,
   temperature, flyback, port reciprocity and terminal energy. Check
   connectivity and schematic parity again on the exported projects.

**Experiment.** Run `bash tools/research/converter/benchmark19h.sh ../m19h`
from the engine root with the M19g dependencies and placement library.
Reserve indices 401–408 for tuning. Score 409–640, with seeds 2027, 3559
and 4903 in rotation. Each host starts with zero tracks, vias and zones.
These are fresh instances of the same circuit on variations of earlier
placements. Seed cohorts have different geometry. The two arms get exactly
the same hosts and share the starting route, charged in full to both.

Use a common 90 CPU-second replay cap including child processes, with
30/45/60/120 sensitivity. G has two further cold routing seeds. H has two
placement/routing/measurement updates. After a failed initial route with no
field both use the same recovery seeds. Keep earlier valid choices when a
later attempt fails or runs out of budget. Selection by DC loss is for the
comparison. `candidates.csv` retains selectable RMS noise alternatives.
Verifier and export costs are separate. Parallelism and contention affect
timings. Equal caps do not guarantee equal CPU consumption.

**Iteration notes.** Deferring lattice rounding until the end lost a pilot
with 41 useful continuous steps. The primary run snaps and checks each
move. The first outer update then encountered 37 pad-to-edge violations.
The second used explicit pad bounds. The benchmark flag reproduces that
sequence. Normal operation checks pad bounds on every update. A zero
increment must preserve a prior displacement. Replay any affected trials
before scoring. The first shared field run rejected one open extraction
and retained the pre-growth route. Later profiling on 37 boards reduced
median inner-search CPU from 0.366 to 0.201 s with identical positions
by caching forbidden relative offsets and solving two-pad paths directly.
Campaign timings include the earlier slower search.

**Results.** In development the first second-pass editor could send an
unchanged group back to its starting pose. Checkpoint validation flagged
86 potential cases for replay. Recompute from the first accepted field
with all absolute group poses written, replacing the flawed attempt.
The replay benchmark starts with that correction. The CPU ledger measures
the corrected search, excluding debugging runs.

| CPU seconds per arm | G / H hosts | H DC wins / ties / losses | Median paired H change |
| ---: | ---: | ---: | ---: |
| 30 | 166 / 166 | 35 / 131 / 0 | 0% |
| 45 | 196 / 196 | 75 / 105 / 16 | 0% |
| 60 | 211 / 211 | 121 / 59 / 31 | −2.70% |
| 90 | 216 / 216 | 134 / 40 / 42 | −4.26% |
| 120 | 216 / 216 | 131 / 31 / 54 | −3.63% |

At 90 seconds the matched set spans 27 parent placements. Median DC
loss was 108.55 mW for G and 99.98 mW for H. Reduction by seed cohort was
1.08%, 9.22% and 4.10%. Median charged CPU across all requests was
72.73 and 58.15 s respectively. Median paired ground disturbance at
1.35 MHz rose 11.26% among the loss-selected designs. Only 44 pairs
improved both quantities. The first step routed 151/212 proposals, with
111 reducing loss. The second routed 169/212, with 87 improving the
incumbent and 22 stationary. No pad-to-edge failures remained in that
pass. Retain the fixed-placement arm, especially for noise-sensitive
hosts. These costs include failed trials and the initial layout.

**Independent checks.** Inspect 876 unique eligible candidates for geometry,
rigid group motion and actual KiCad results. Refill 16 paired finalists
and index-sampled cases independently via pcbnew, including three pairs
where the same board was selected. Of the 13 different pairs, the
refined comparison favored H on total copper loss in 12, temperature
in three and ground RMS in six. Median peak rose 1.29 °C. The coarse
DC screen differed from finer DC by 0.32% median and 0.82% maximum
across all pairs. Three-to-seven harmonic refinement preserved loss,
temperature, RMS and flyback order on 16, 14, 15 and 16 of 16 pairs.
All 26 distinct within-pair nondominated alternatives survived, a weak
test of pruning because neither arm dominated the other in these pairs.
Maximum differences were 7.13 mW, 3.63 °C and 81 µV. Terminal balance
error was below 5e−16 relative and reciprocity residual below 0.34 pV.
These checks share physics and do not establish absolute accuracy.

| Lowest refined loss by connector layout | G / H mW | G / H peak °C | G / H ground µV RMS |
| --- | ---: | ---: | ---: |
| Right 465, same board | 89.37 / 89.37 | 86.96 / 86.96 | 132.40 / 132.40 |
| Top 611 | 91.97 / 82.52 | 75.09 / 76.54 | 39.74 / 24.35 |
| Split 544 | 71.19 / 71.36 | 75.65 / 75.56 | 51.69 / 43.43 |

All three exported boards retained silkscreen warnings. The split loss
difference is smaller than observed refinement shifts. Keep both variants.
Next, steer group motion using measured signed return sensitivity and
thermal gradients, include restarts and moves in one cost-aware portfolio,
and test independent netlists. Avoid treating the lowest-loss design as
a universal winner. Validate hardware before production.

### M19i — solar charge controller research host

Simulation only. Do not build or connect to cells. The synthesized 112 × 82 mm
four-layer fixture has 64 parts. The 13–23 V operating range straddles the
4S LiFePO4 charge target, so use a four-switch buck-boost stage. Assume
10 Ah, external pack BMS, 0–50 °C charge permission, raw switched pack
output up to 5 A, and 36 V as a provisional cold open-circuit check case.
The last value is a requirement to verify with the real panel, not a
demonstrated withstand rating. Use 14.2 V and 4.76 A as provisional
charger limits pending the actual pack specifications.

The [BQ25756](https://www.ti.com/lit/ds/symlink/bq25756.pdf) needs the
ESP32 to enable native MPPT over I2C. Use the hardware TS input plus
software supervision. The [INA228](https://www.ti.com/lit/ds/symlink/ina228.pdf)
looks across the pack shunt downstream of the system/load split, so
discharge counts negatively. See the [DevKitC header map](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html).
supervisor19i is a testable policy contract, not firmware. It takes
operating-point telemetry and requires user-supplied cutoff hysteresis.
No control transient, tracking efficiency or pack protection has been
qualified. Synthesis produced zero ERC errors/warnings, a matching netlist
and 85 synthesis warnings. Bench footprints and generic devices are provisional.

The common substrate adds three routing layers around a dedicated ground
layer, staggered fine-pitch escape, filled and capped ground vias in pads,
0.16 mm width/space, 0.46/0.23 mm vias and collision-limited width growth.
G restarts routes. H reroutes after loss-based Relax descent. I uses
distributed I²R and assumed device heat to differentiate a screened sheet
spreading model, signed commutation-to-FB mutual with an image plane,
rotating multiobjective descent directions, CPU-reward scheduling between
moves and restarts, whole-net route reuse and exact-key branch caching.
This ports the G/H policies to the same new fixture, router and evaluator.
It does not compare unchanged historical binaries, and omits the older
two-layer return-pour model.

Reproduce from the converter research environment on Linux with KiCad 10,
HaslamSynth, the converter and buck tools and haslam/src on PYTHONPATH.
Set I to a new absolute results directory and C to tools/research/converter.
Copy fixture19i.py to designs/sun/design.py, execute that file, run
`haslamsynth build designs/sun/design.py`, then run sch_to_board.py with
the KiCad Python interpreter on designs/sun/out and designs/sun/board.json.
Run core19i.py with integer arguments 26100 through 26315, then
`python "$C/trial19i.py" ranked 26100 216 4 10`. M19I_REPLAY=1 retains
the original subset projection for diagnosing the overlap defect. Run
audit19i.py with worker count, 0.6 then check and all accepted IDs,
gate19i.py, refine19i.py with the sample IDs below, then report19i.py
package with an output directory. Keep the same generated design across
arms. CPU timing, UUID ordering and concurrent load affect replay.

216 fresh connector and MCU placements, one schematic, three seed streams
3167/5981/7321 offset by host ID. 200 shared cold routes passed KiCad.
Each arm could admit only completed candidates within four process CPU
seconds after that start. Late trials discarded, validation separate.
Mean actual CPU including unfinished work was 5.57/5.98/5.49 s for G/H/I.
Peak shared worker RSS 235 MiB. G/H/I admitted 95/27/266 extra candidates.
I completed 66 in-budget placement proposals. Two of its original 200
selections failed courtyard checks. Both baselines passed 200. Rechecking
a single proposed displacement against the unchanged neighbours fixed
both repros (26123, 26127). Retain the common incumbent on validation failure.

Equal-weight path loss uses four prescribed DC excitations at 14.2 V,
2.86 A panel input at 23 and 13 V, dark 5 A load, and 23 V with load.
94% only sets branch currents. This excludes ground loss, gate-drive and
switching losses, RF and device efficiency. No mission profile is implied.
Separate adaptive polygonal sheet re-extraction of all 600 selections gave
mean 2.021/2.023/2.053 W. I beat/tied/lost to G on 35/128/37 hosts
and H on 33/146/21. Include failed selections in these raw measurements.
The centerline model had 27.1% median absolute relative error and agreed
on 155/181 distinct loss comparisons. Replacing loss alone retained
468/476 nondominated arm entries including duplicates. The separate gate
rechecked challengers against the shared start, giving 2.020/2.023/2.057 W
on 200 valid results each. Do not promote I over G.

Further refine all arms on 26100, 26104, 26108, 26118, 26122, 26126,
26130, 26134, 26138, 26145, 26149, 26153 and finalists 26206, 26208,
26146. Halving sheet pitch from 0.6 to 0.3 mm changed loss by at most
0.82%. Coupling quadrature refinement differed by up to 2.33%. A separate
uniform-spreader finite-difference check with the same heat inputs changed
peak rise by up to 0.36 K on grid halving. Only 39/43 nondominated arm
entries survived the screen against these refined metrics. This is a
within-host selection test, not proof of Pareto preservation across the
unexamined search space. Thermal and magnetic proxies remain uncalibrated.

TODO — retain the direct sheet gate, improve the contact model and charge
the optimizer for verification. Move decoupling banks with the bridge,
constrain high di/dt loops, route true Kelvin sense pairs, and enforce
antenna and USB access exclusions. Qualify the shunts, FETs, inductor,
input protection, disconnect/fault behavior, creepage, parts, fuses,
footprints and assembly rules. Verify the pack-specific temperature curve,
BMS trips, simultaneous discharge and charging, open-circuit startup,
CC/CV termination, ESP32 watchdog and coulomb-counter calibration before
hardware. Repeat across distinct netlists and deeper search budgets.

### M19j — plan high-current paths before signal routing

M19i allowed a minimum-width spanning tree to run through sensing pads.
Symmetric growth then stopped at the nearer obstacle on either side. See
[the earlier bridge failure](../routing/power-net-necking-2611.md),
[power copper](../routing/haslam-power-copper.md) and width_human's
distinction between local access and long narrow wiring. We borrowed the
idea of charging for scarce routing space from
[PathFinder](https://janders.eecg.utoronto.ca/1387_2015/readings/pathfinder.pdf)
and local clearance around paths from
[elastic bands in robotics](https://cs.stanford.edu/groups/manips/publications/pdfs/Quinlan_1993_ICRA.pdf).
This implementation does not implement either paper in full.

- powerpack contracts repeated pins, computes affinities from source and
  sink currents, adds switching-device and shunt-capacitor attractions,
  relaxes the graph with fixed headers and legalizes the complete island.
  Parts use conventional Q/C designators for the additional attraction.
- Trunks builds a separate tree of excited terminals. Accumulate signed
  current in each downstream subtree in every corner, route large branches
  first, and price space for future copper proportional to peak current.
  Barrel transitions pay on all layers. The price is soft. A signal can
  still cross a corridor to finish a board. Protect scarce package escape
  space from the trunks before routing. A bounded priced search abandons
  expensive failed negotiations. Capped via-in-pad is assumed.
- shoulder.allocate and shoulders share free space and then grow DC traces
  toward the clear side. A shifted capsule must contain the previous
  swept disk, including both ends, with serialization allowance. Rebuild
  obstacles between competing nets. This leaves caller-designated switch
  and impedance-controlled lines out of asymmetric growth. Sharp changes
  remain legal. No fixed minimum power width or ripple objective is imposed.
- trial19j alternates whole-island repacking, fixed placement restarts
  and coordinated block descent. It selects the loss extreme. select19j
  rechecks finalists and competitors within the observed refinement shift.
  This verification is outside the time cap for all methods.
- Trunks attaches sense leaves directly to their shunt in the logical
  tree. The follow-up haslam.stage.trunks.route_power keeps private net
  identities through fanout, maze routing and growth, rejoining on the
  contacted land. Check actual sense voltages after refill. A logical
  connection alone still allows physical shortcuts. The dedicated In1
  return was retained. Export calculates the four DC return losses too.

Experiments on earlier hosts compared trunk ordering, in-pad escape and
two occupancy prices. Forcing power first starved QFN exits. Reserving
the package boundary and relaxing signal prices there restored routes.
The next iteration clustered components, bounded failed searches and
allowed one-sided growth. H spent about 16.5 CPU seconds per host on
failed attempts compared with 7.2 for J. J's recorded routing, field
and growth stages averaged 7.03, 1.03 and 2.29 CPU seconds. Stage times
overlap the failed-attempt statistic. Older policies were run with the
same fixture, screen, width allocator and four-layer infrastructure.

#### Reproduction and results

Use the M19i environment and the same generated solar schematic, with
a fresh I directory. In tools/research/converter run the following.
Only run the complete benchmark on a capable multicore machine.

```bash
python core19i.py $(seq 37020 37247)
python trial19i.py ranked 37020 228 16 11
python trial19j.py ranked 37020 228 16 6
python audit19j.py 4 37020 37248
python metrics19j.py 2 necks $(seq 37020 37247)
python metrics19j.py 2 fine $(seq 37020 13 37228)
python select19j.py 6
python report19j.py "$I/exports"
python kelvin19j.py $(seq 37020 13 37228)
```

For the recorded run, also refine the two leading screens per arm and
axis, followed by evolving shortlists during the sheet audit. The exact
52-host sample is in the results JSON (fine field). Timing and UUID order
can affect replay. Stagger arms and verification if reproducing contention.
Use report19j.release(row, destination, isolated=True) to reroute with
private sense paths and validate after removing unused escape barrels.
Do not combine these additional solves with the timed results.

228 fresh connector and MCU configurations of one netlist across three
seed streams. Ten common starts did not qualify. The remaining 218
were tested with all four policies for 16 CPU seconds each after common
initialization, 4× M19i. Exclude late proposals. Actual consumption
including late work was 18.32/18.54/18.07/18.54 CPU seconds. G/H/I shared
workers with up to 269 MiB RSS and J workers reached 278 MiB. All 872
selected boards passed KiCad error, connectivity and schematic parity
checks. This includes retained incumbents. J kept the starting route
on 31 hosts and applied asymmetric growth on 183.

| Metric | G | H | I | J |
| --- | ---: | ---: | ---: | ---: |
| Additional admitted evaluations | 483 | 104 | 1024 | 342 |
| Mean narrow loaded length, mm | 31.55 | 32.24 | 33.09 | 7.97 |
| Current-squared weighted harmonic width, mm | .713 | .696 | .691 | 1.567 |
| Mean independently solved path loss, W | 1.996 | 2.038 | 1.975 | .792 |
| Mean hottest 2 × 2 mm window, mW | 137 | 144 | 136 | 55 |
| Mean estimated spreader rise, K | 62.1 | 63.2 | 61.6 | 51.4 |
| Median FB mutual proxy, nH | .0120 | .0110 | .0110 | .0357 |

Diagnostic only, narrow loaded length counts runs at most 0.25 mm wide
carrying at least 1 A RMS over four equally weighted DC cases. Currents
come from the graph on original junctions with enlarged widths. The
separate polygonal solver includes translated copper and barrel loss,
not the ground, semiconductors, AC commutation or conversion loss.
Temperature uses a uniform effective sheet and assumed device heat.
Mutual is a differential coupling estimate, not a radiated EMI result.

Against I, J won 207 loss comparisons, tied three and lost eight. All
three streams improved (61.0%, 58.7%, 60.2%). The screen correctly
directed 193/215 non-tied comparisons but its median absolute relative
error against final copper was 43.3% (pre-shoulder vs post-shoulder).
Use direct extraction for decisions. Halving requested adaptive sheet
pitch on 208 selections changed path loss by 0.45% median and 1.09%
maximum. The solver bounds actual grid density. On 44 enlarged J boards
in this subset one-sided growth reduced summed loss 8.61% versus their
centered forms. The screen preserved 107/122 refined nondominated arm
entries in loss, spreader rise and FB coupling. Using the coarse sheet
and thermal results preserved 116/122. This is a test of the four selected
points per host, not a guarantee about rejected placements.

#### Private sensing experiment and next work

13/14 eligible fixed placements routed on the first isolated-sensing
trial (six maze orders). The matched median worst-corner ideal-pad
offsets of 9.8/14.0/18.7 mV for input, output and pack monitor became
numerically negligible. Mean solved forward loss on these 13 changed
from .849 to .753 W. This additional experiment changes the whole route.
It cannot establish hardware measurement accuracy. Use the separate
exports for evaluating this design trade-off. Host 37059 had .404 W
before isolation and .443 W after, plus .036 W in the return plane.

TODO — keep the low-coupling alternatives. Optimize actual switch loops,
driver return paths, differential pairing and decoupler placement jointly
with trunk reservation. Measure shunt terminal spreading and tolerance
on real four-terminal parts. Improve screen accuracy and incremental
verification before pruning. Remove unnecessary scallops while preserving
clearance. Add antenna exclusions and mechanical constraints. All M19i
safety, schematic, parts, process and hardware qualifications still apply.

### M19k — rotate and place around switching loops

Correction to M19j above. Its magnetic integral returned nH and the original
pH label understated magnitudes by 1,000. Relative rankings are unchanged.
M19k compares both policies afresh with the same vector sheet extractor.

* Score legal part rotations jointly with translations using transformed
  terminals, branch current and commutation area. Search quarter turns and
  allow multiples of 22.5 degrees on eligible two-terminal parts. Preserve
  locked anchors. The research serializer expects zero-angle source parts.
* Couple high-side and low-side placements with their capacitor banks before
  routing. The center triangle is a placement heuristic. Check routed current
  distributions separately.
* Grow contiguous DC polygons around connected trunks, close small gaps,
  simplify the outlines, subtract private sensing corridors and refill in
  KiCad. Keep separate switch nodes and the original conducting paths.
* Route protected feedback early and penalize proximity to occupied switch
  paths on the same and neighboring layers. Keep private shunt leads until
  reconnecting to their physical nets.
* Interleave loop-aware packs, independent placements and another route at
  a different congestion price on the preferred placement every third try.
  Reuse scores for unchanged geometry. Rebuild routes after a change of
  private terminal identity. Frozen-net incremental maze reuse is still open.
* Rank forward loss plus sampled AC loss, thermal rise and magnetic pickup
  by worst ordinal rank on the candidate frontier. Use capacitor impedance
  and unequal current sharing. Recheck the banks with all 17 harmonics
  of the nominal 250 kHz waveform using rail, bridge and return sheet bases.

Five development passes used hosts 37020, 37039, 37059, 37118 and 37214.
Rotation gave four connected results. Strong clustering with oblique poses
gave two. More space at dense packages and switch penalties recovered three.
Adding pours reduced their forward losses from .535/.539/.518 to
.459/.436/.432 W. Early feedback, cross-layer penalties and repeated search
gave five passing layouts at 12 CPU seconds. These are combined changes
with different search effort, so they do not isolate the effect of rotation.

#### Frozen evaluation

228 fresh connector and ESP32 placements on one 64-part solar host,
IDs 48120–48347. 17 shared starts failed eligibility. Both arms used
the same seed offsets 3167, 5981 and 7321 by ID modulo three and a
16 process-CPU-second cutoff after the common start. Late attempts
cannot win. CPU includes finishing the last attempt. The sample covers
host placements on this circuit, not independently designed schematics.

| Independent checks | M19j | M19k |
| --- | ---: | ---: |
| Passed KiCad DRC errors, opens and schematic parity | 209/211 | 208/211 |
| Valid new selections excluding fallback | 202 | 205 |
| Alternatives completed in budget | 511 | 511 |
| Mean CPU s / maximum worker RSS MiB | 17.70 / 233 | 17.81 / 271 |
| Mean placement / routing CPU s | 2.40 / 7.08 | 3.41 / 10.71 |
| Mean failed attempt CPU s | 6.40 | 4.11 |
| Median forward loss, W | .552 | .446 |
| Median peak 2 × 2 mm dissipation, mW | 33.84 | 24.59 |
| Median modeled rise, K | 49.88 | 48.65 |
| Median SW to FB mutual norm, pH | 25.25 | 11.04 |
| Median absolute relative loss error of screen | 42.7% | 61.7% |

The table summarizes each arm's valid selections. Among 206 jointly valid
pairs, K won 180 on forward loss, 131 on modeled rise and 131 on mutual.
Mean reductions were 22.38%, 2.48% and 71.56%. Loss reductions by stream
were 24.42%, 20.82% and 22.04%. Predicted directions agreed 149, 165 and
177 times respectively. Screen fronts retained 306/328 direct points
across pairs. This compares two selected boards per host. Discarded
candidates have no such guarantee. The screen misses polygon spreading
and approximates the return. Keep direct checks for selection.

All 211 K pad transforms were checked. K rotated 32.3 parts on average
among valid selections. Median ideal pad errors fell from 4.9/10.8/15.7 mV
to below 1 µV. This metric excludes package and shunt terminal spreading.
Forward loss averages four prescribed states. Ground, AC loop estimates and
device heat have different definitions and should not be added to infer
efficiency. The uniform spreader model predicts relative temperature rise.

The independent sheet model uses actual refilled KiCad layers, terminal
work and signed current moments above an image plane. Use CPU and mesh
results from results19k and independently recomputed dominance from
compare19k. The refinement sample included periodic hosts, extremes
and close contenders as the audit progressed. Of 78 jointly valid
refined pairs, median forward loss changed 0.20% and maximum 0.71%
between 0.6 and 0.3 mm adaptive pitches. Median mutual change was
0.067 pH and maximum 5.53 pH. Near cancellation relative shifts reached
74%. Direct coarse fronts retained 117/117 fine points, screen 110/117.
Including ground loss, projected AC loss and the larger of the two
bridge pickups as additional axes left only 117/138 retained by the
original three-axis direct front. Compute these axes before pruning.

Median worst-bridge modeled pickup fell from 266 to 132 µV, improving
51/78 times (9/15 on the periodic subset). The switch-only mutual gave
the correct pickup direction 60/78 times. The projection uses nominal
capacitors, slab loss correction and fixed current basis functions.
It excludes electric pickup, driver loops, full-wave effects, IC transfer
and actual EMI. Recheck against an independent field tool and hardware.

Lowest refined forward loss was 48277 at 344.7 mW. SW1 alone dissipated
74.8 mW. The lowest modeled rise was 48323 at 42.19 K. The lowest
local dissipation was 48279 at 23.27 mW, essentially tied with 48277.
48244 had the smallest switch mutual. 48167 had the lowest worst-bridge
pickup on the swept subset, 0.35 µV after refining the released board.
Winner exports remove dangling barrels, refill and repeat checks.

After timing, prioritize plane pins and test alternative escape lengths
before rejecting a blocked ground via. Independent fixed-pose reroutes
cleared four clearance failures. One J open on 48293 remained rejected.
The table counts the original failures. Regenerate a new placement on
rejection. Retain antenna and mechanical exclusions, actual switch
return optimization, validated component models and all M19i safety
and qualification work as TODOs. Research examples only.

To replay from the engine root use a fresh I directory, KiCad CLI and the
research environment. Generate common starts with core19i.py for IDs
48120 through 48347. Run trial19j.py ranked 48120 228 16 8 and
trial19k.py run 8. Run audit19k.py 6 jk 0.6 with all IDs, inspect19k.py
poses, results19k.py 6 and report19k.py with an output directory.
Replays after the escape correction or different CPU timings may
select different proposals. An audit on the complete batch can have
a smaller refinement sample than the rolling evaluation above.

### M19l — incremental negotiation and spread-aware screening

The MPPT experiment uses the M19k zero-angle source, locked anchors,
layers, terminal excitations and material assumptions. The reusable
geometry algorithms live in haslam.stage. The solar fixture supplies
the circuit roles, expected operating states, gate net names and an
illustrative 18 × 6 mm antenna opening at the header end of U4.
Check the actual antenna location and mechanical geometry before use.

1. Use solved graph currents and local I²R per area to identify hot
   stretches. Draw driven terminals together and move nearby blocking
   courtyards out of the way. Keep each parent as an alternative.
2. Vary polygon expansion continuously with local heat density.
   Close small gaps, respect private sensing corridors, let each side
   clip independently against foreign copper and refill in KiCad.
3. Probe three cross sections per segment on both sides. Bound the
   unobstructed reach with foreign tracks, pads, barrels and cutouts.
   Use harmonic mean width in a new network solve. A 0.74 scalar on
   forward loss is the median direct/graph ratio from five development
   boards. Recalibrate on a new process. It is an empirical correction.
4. Rank nominal bridge and bank loss, switch mutual, 17-harmonic rail
   plus switch pickup and unit-current gate sensitivity. Group votes
   by electrical loss, modeled rise and interference. The gate estimate
   has an image return, without a dynamic driver or measured gate current.
   Reserve a cutout across routing, pours and the return plane. The image
   approximation remains imperfect near that opening.
5. Cache private connection paths by net, terminals, layer access and
   pitch within one host. Renegotiate hot and feedback connections,
   check every cached cell and via against the live reservation grid
   and route changed or obstructed connections afresh. Alternate
   independent packs and local moves. Rerun width and field calculations.

#### Development and profiling

Hosts 48120, 48123, 48135, 48152 and 48178 were development only.
The first pass rejected all five after widening into the antenna area.
Applying the exclusion during width allocation and offset growth gave
five passing boards. The third pass added spreading and reused 123/126
connections for feedback changes. The fourth introduced calibrated
loss and harmonic and gate evaluation. The fifth moved hot groups.
Some moves regressed, so the sixth limited changes to two parts per
step and accelerated geometric queries. It retained 70–112 connections
when parts moved. These are development observations, not ablations.

The frozen comparison used 234 new hosts (53400 through 53633).
Eight shared starts were ineligible. Both policies received 12 process
CPU seconds per eligible host after common initialization. Offsets
3167, 5981 and 7321 cycle by host ID. Each host uses one stream, with
the same key sequence in both arms. Ten search workers per arm ran
under variable system load, sharing the machine with verification.
Late candidates could not win. Actual worker time includes finishing
those attempts. Wall time and work completed in budget can vary.
The experiment measures two complete policies. Only L enforced the
added antenna requirement during generation. All hosts use one circuit.

After freezing, a refilled zone extended 0.05144 mm into the requested
opening. Reclip after polygon simplification with 0.02 mm margin.
The independent check examines final pads, tracks, barrels and fills.
Exclude blocked selections from the winner set. Report original outcomes
including fallbacks. A further path compression change compiles the walk
over collinear steps. In a single cProfile replay of 48135, the local
update changed from 5.113 to 3.769 s with 88 paths reused. System load
varied. Neither post-comparison change receives credit in the table.

| Frozen outcome | M19k | M19l |
| --- | ---: | ---: |
| KiCad error-free, connected and parity clean | 226 | 226 |
| Completed alternatives | 380 | 346 |
| Hosts with new selections | 204 | 186 |
| Fallback hosts with a late candidate | 19 | 34 |
| Mean actual CPU s / peak worker RSS MiB | 14.33 / 270 | 15.29 / 259 |
| Median fresh routing CPU s | 2.97 | 3.81 |
| Median relative forward-loss screen error | 60.74% | 5.98% |
| Median forward loss, mW | 461 | 396 |
| Mean forward loss including cold starts, mW | 611 | 679 |
| Median rise, K | 49.14 | 49.26 |
| Median switch-to-feedback mutual, pH | 16.42 | 9.97 |
| Mean switch-to-feedback mutual, pH | 58.51 | 67.61 |

M19l won 176/226 loss, 138/226 rise and 103/226 switch mutual
comparisons. Eight pairs tied on loss, 44 on switch mutual. Across
the three streams mean loss increased by 0.68%, 6.96% and 27.94%.
The extra fallbacks make this unsuitable as the unconditional default.
Among the 172 pairs where both policies produced new designs, 162
improved loss. Mean forward loss fell from 464 to 393 mW. Mean
switch mutual increased 10.8% despite a lower median. Local routing
reused 71.0% of paths on 221 completed local routing attempts, took
2.48 median CPU seconds and supplied 64 winners. Placement, routing,
spread and field CPU were 2.49, 9.56, 1.53 and 0.29 s per host for L.
These bins omit some failed work.

Independent refilled-copper finite elements versus predicted direction
agreed on 208/218 forward losses, 204/218 rises and 145/182 mutual
values excluding ties. These are cross-policy directions. The large
systematic difference between screens makes them particularly weak
evidence for ranking mutations within a policy. Independent paired
dominance checks retained 329/344 direct three-axis points overall and
248/261 among new designs. No claim extends to discarded candidates.
Replaying the opening correction on 53402 cleared the refilled SYS
intrusion and passed DRC with the same screen loss.

Reproduce in the M19k environment with a fresh I directory. Generate
cores with core19i.py and IDs 53400–53633. Use trial19k.campaign with
(seed, False, 12) and trial19l.py run. Use audit19k.py with worker count,
kl, 0.6 and the same IDs. Then run results19l.py verify with worker count,
results19l.py export with an output directory and compare19l.py on the
export. The current code includes the two post-freeze fixes.

The added antenna clearance held on 183/226 L selections. The other
43 included 40 cold starts and three new designs. The original K
contract included no such opening and none cleared it. Recheck the
actual antenna and stack. After excluding L failures 169 pairs had
two new layouts. Mean forward loss was 464 versus 394 mW.

Refined 33 pairs including 18 preselected periodic hosts. Median
absolute 0.6 to 0.3 mm adaptive mesh changes were 0.83 mW and
0.013 pH. Maximum relative changes were 0.51% and 12.63%. The
direct screen retained 49/49 refined points and the cheap one 48/49.
With broadband pickup replacing mutual, direct retention was 44/54.
Adding AC loss, ground loss and pickup to the original three axes
gave 49/65. Median worst-bridge projected pickup increased from
120 to 146 µV on all 33, and 156 to 182 µV on the periodic sample.
Switch mutual predicted its direction just 13/33 times. No claim
of measured EMI or hardware accuracy is warranted.

The released 53502 example gave 280.2 mW, led by SW1 at 49.6,
BATS at 48.1 and SYS at 41.0 mW. Lowest rise was 53532 at 43.46 K.
The refined worst-bridge pickup was 2.59 µV for 53567 and 976 µV
for 53556 despite its tiny switch-only mutual. Ground and AC losses
remain separate diagnostics. The archive holds unpruned timed results
and the recomputed, pruned winner exports. All M19k caveats apply.

TODO — reserve an inexpensive, constraint-clean incumbent before
refinement. Recheck both policies under identical antenna requirements
and repeat seeds within hosts. Prioritize direct broadband promotion
before pruning and validate gate and ground returns with a field solver.
Remove the empirical spreading correction when adequate field estimates
fit the search budget. Exclude cold starts from deliverable outputs.

### M19m — optimize copper boundaries and close the magnetic loops

The M19l plant caps explicitly drawn traces at 3.1 mm. DC zones could
grow another 0.42–3.22 mm on each side before clipping. M19l excluded
switch nodes from this growth. The M19m experiment keeps the reliable
3.1 mm conducting spine and parameterizes free copper around it, including
the switch nodes. The added copper has no fixed maximum width.

* For each segment, estimate the marginal loss from local sheet current.
  Set initial width from the stationary point of a resistance plus area
  objective. Penalize switch area more strongly and iterate the boundary
  radii on the same-net adjacency graph. Smooth and close small gaps,
  remove private sensing and antenna regions, and clip against surrounding
  copper at refill. The active boundary is a union of variable-radius
  paths, not an unrestricted shape optimizer. The projected switch area
  used for the charging estimate can double-count overlaps.
* Calculate signed power paths through each of three rail capacitors,
  their supply conductors, high and low devices, switch copper, vertical
  transitions and a finite-volume ground plane with an antenna aperture.
  Project the three interacting branches into a reciprocal R and L matrix.
  Use 17 harmonics of 250 kHz, 4 mΩ ESR, 0.8 nH ESL, nominal 10/22 µF
  capacitance, unequal current sharing and the assumed input and load
  from M19l. Compare each mode to a differential FB/FBG test loop closed
  through R7 and controller lands. Score the maximum of the two RMS
  pickups plus separate unit-current gate sensitivities with return via
  switch copper or PGND. Include both ordinary and feedback-clustered
  placements in the proposal sequence.
* Cache each unclipped per-net layer boundary and each terminal excitation
  in host-local SQLite stores. Keys include the numeric geometry, explicit
  width arrays, contacts and drive as applicable. Apply neighbor-dependent
  clipping after retrieval. Port keys for the simplified return sheet include
  its outline and terminal positions. Fresh optimization does not require
  an existing database. The stored format contains numeric buffers and WKB.
* Independently integrate terminal work and loss on the actual refilled
  copper. The closed finite-element mode reconstructs the currents from
  each ideal contact center to the mesh vertices and through barrel sections.
  Check the sum of the signed moments against the injected-terminal
  displacements. Independently project these sheet currents for shortlisted
  boards. Both approaches share the same component assumptions and use a
  0.2 mm regularized magnetic kernel. The new closed-loop pickup cannot
  be compared numerically with the old image-plane value.

Device interiors use straight terminal closures. The horizontal return
screen represents a uniform perforated plane with point contacts.
The more detailed check includes actual land and via geometry. The
calculations omit electric-field pickup, nonlinear switching transients,
bootstrap and driver supply current waveforms, real capacitor curves,
frequency-dependent lateral redistribution and controller transfer.
Do not interpret the estimates as predicted measured ripple, EMI or
charge performance. The forward path metric still averages four scenarios
and excludes ground, magnetics, switch devices and converter control.

#### Development and experimental controls

Use 48120, 48123, 48135, 48152 and 48178 for development only. The first
DC boundary pass gave 294–538 mW. Adding switch pours and smoothing
reduced loss on all five to 286–479 mW. Closing the loops exposed pickup
that switch-only estimates had missed. Aggressively clustering the driver
and both gates blocked routing in pass four. A softer feedback cluster
with a coarser inductance projection routed three of five in pass five.
Retain a mixture with the earlier packing family. These sequential
experiments do not measure isolated causal effects.

Generate 222 fresh solar host placements with core19i.py and IDs
58200–58421. 212 shared starts qualified. Use bench19m.py l and
bench19m.py m with worker counts, then audit19m.py per arm, results19m.py
verify with a worker count and report19m.py with an output directory.
Run from the engine root with a new I experiment directory, KiCad CLI
and the established research environment. Use different experiment
directories for policy changes. The three seed offsets 1871, 5113,
8689 cycle by ID modulo three. Each arm sees the same stream per host.
Search runs to completion of the current attempt and continues past
24 CPU seconds if it still lacks a first proposal, with a diagnostic
guard of 60 attempts. Score the completed prefixes at 8, 16 and 24 CPU
seconds after shared initialization. An empty prefix counts as missing.
There is no substitute cold layout or deadline-aware proposal allocation.
Independent extraction and project export are outside the search budget.

#### Additional checks

All 212 eligible hosts eventually had a newly generated candidate in
both arms. Including the final attempt, L completed 1,141 proposals
and M completed 870. There were 25 rejected M proposals with a graph
current-balance failure. In a replay the fast rail model omitted plated
component terminals carrying current between layers. Include the plated
contacts independently of the driven pins and invalidate the old port
keys. Four previously rejected first attempts then solved. The frozen
timing, selections and failure counts retain the old outcomes.

On a profiled replay of 48135, 88 of 126 connections, six of 21 polygon
requests and 12 of 24 electrical ports were reused after a move. A fresh
process-local store handle reused all 21 polygons and 24 ports on replay
and agreed on the objective vector to relative tolerance 1e-10. The
route and spatial queries dominated the profile. This is a local cache
test, not a claim that a different placement reuses all fields.

Separately test the first six eligible M selections at 24 seconds
with parallel19m.py 6 and check_overlays. Join existing via groups through
unused back or inner-layer area, preserving clearance at narrow sensing
connections. Evaluate both DC-only and DC-plus-switch proposals. All
twelve passed refill DRC and the illustrative antenna check. Mean forward
loss was 379 mW before, 355 mW with DC-only and 348 mW including switches.
Projected AC losses were 74, 62 and 57 mW respectively. Worst-bridge
pickup improved on three and worsened on three with switch extensions.
Do not replace the parents unconditionally. These post-search proposals
are outside the comparison and winner selection.

#### Paired results and coverage

| CPU seconds | L / M available | Paired | Mean L / M forward loss (mW) |
| --- | --- | --- | --- |
| 8 | 154 / 117 | 94 | 406.2 / 361.5 |
| 16 | 204 / 200 | 195 | 403.3 / 355.4 |
| 24 | 210 / 211 | 209 | 397.7 / 352.0 |

All 774 distinct selections passed independent refill, DRC, connectivity,
parity and antenna-region checks. At 24 seconds M won 182 pairs on
forward loss. The three seed streams saved 11.78%, 13.03% and 9.45%.
Mean SW1 and SW2 losses fell from 73.2 and 59.3 to 53.6 and 42.5 mW.
SYS and BATS changed much less, 75.4 and 64.4 to 71.4 and 62.9 mW.
Net-host cases above 50 mW fell from 579 to 473. Mean rise increased
from 48.85 to 49.01 K and the single-switch mutual proxy rose 5.7%.
The same 94 hosts available throughout averaged 361.5, 357.4 and
358.0 mW in M. This does not establish saturation. L/M completed 946/678
alternatives by 24 seconds. Including overshoot, mean CPU was 26.80/27.28
seconds and peak worker memory about 266/267 MiB. In M routing averaged
14.71 CPU seconds, placement 3.99, pours 3.03 and fields 2.66.
Polygon and port hit rates were 19.75% and 22.51%.

On the 209 pairs, the screen predicted loss direction on 191 and retained
327 of 361 independently nondominated points for loss, rise and mutual
inductance. On 66 finer pairs including extremes, median absolute loss
change was 0.625 mW and maximum 3.92 mW. Coarse direct extraction retained
115/115 three-axis points, the screen 103/115. In the 55 stratified pairs,
median closed-loop feedback pickup fell from 1907 to 1353 µV (35 wins).
Across 66 pairs, median M pickup prediction error was 19.3%. Expanding
to six axes retained 123/123 in the screen, a weak test because almost
everything survived. All frontier counts compare two selected boards
per host. None establish recall across discarded proposals.

#### Parallel copper and capability regression

The M16o.10 loaded refinement path already used copper16w.twin. The
ordinary router also has route/copper_opt._arrays. The M19f/g stage
had stage/spread.proposals and the M19g/h path had ground stitching.
The M19i solar family branched away from those passes. Importing
repair19g.stitches in core19i did not invoke it. M19j onward could
reserve an in-pad escape per driven terminal but did not systematically
search extra barrels there. These are separate implementations with
different assumptions about available copper, via construction, plane
cuts and sensing. Tests of their individual functions missed the change
in caller. The matched M19l/m search above excludes the extra arrays.

report19m.py now always tries parallel copper and one and two additional
filled/capped terminal barrels on the forward-loss leader after search.
coverage.json records attempts, eligible alternatives and exports.
If both overlays fail, try arrays on the original. Keep all parent
exports and use only fresh successful trials. Six other cases check
transferability. A preliminary 35-barrel edit caused 1.52 mV of unintended
sense offset. Guard narrow same-net branches on all layers and recheck
ideal-pad potential after refill and pruning. Replace the narrow-width
heuristic with explicit sense-branch identity in a general implementation.

The released loss leader 58258 changed from 260.32 to 244.34 mW with
parallel copper, then 147.86 mW with 32 proposed additional barrels.
14 dangling barrels were removed across the board in the last export.
Worst net BATS fell to 28.0 mW. Pickup changed from 2507 to 2520 µV.
Six separate single-extra-barrel trials averaged 378.5 to 293.6 mW.
These are additional evaluations outside the matched CPU budgets.

TODO before treating this family as a replacement for the earlier paths

- Carry a capability inventory from each parent into the next benchmark.
  Exercise eligible and blocked fixtures through the real entry point.
  Record attempted, blocked, rejected and retained operators by stage.
- Offer arrays, return stitching and parallel layers during route evolution.
  Account for plane perforation, actual process options and Kelvin taps.
  Keep parent alternatives and remeasure the full frontier under equal budgets.
- Restore load profiles, component and thermal uncertainty, field convergence
  and the broader layout portfolio where applicable. Report explicit gaps
  when a fixture supplies only nominal parameters.

See the [M1–M19m capability inventory](capability-history.md) for
historical revisions, current callers, priorities and handoff checks.

### M19n — Shared operators and capability regression controls

Read the [historical inventory](capability-history.md) and
[measured execution evidence](m19n-evidence.json) together. The inventory
records capabilities in older engines. The evidence covers the exercised
paths below. Passing one path confers no qualification on another.

#### Architecture

* `haslam.optimization` owns registration, execution receipts, independent
  starts, parent retention, interval dominance and lineage. A new registered
  operator runs automatically when its inputs exist. A separately declared
  requirement catches a missing registration. An unavailable input has a
  reason. Failures leave an incomplete receipt. A tie retains both layouts.
* `haslam.stage.study.Study` takes pin-current arrays, dwell weights, senses,
  returns, switching nets, protected nets, keepouts and process permissions.
  Optional inputs include RMS harmonic quadratures, prescribed temperature
  deltas and mesh pitches. The finest nominal field drives geometry.
  Objective intervals enclose all supplied samples. They are not confidence
  bounds on manufacturing yield. The application owns the model for switch
  transitions, extra losses, thermal boundary conditions and susceptibility.
* `stage.operating` normalizes each excitation, includes reversed currents,
  checks charge and terminal power, and exposes loss by net, triangle and
  barrel span. The DC temperature option scales uniform resistivity. AC uses
  the sheet model at reference temperature. A spatial temperature iteration
  or a through-thickness transient needs its own physics provider.
* `stage.opportunities` emits additive edits. Every operator sees the same
  parent. Later generations see new landing sites, planes and obstructions.
  Keep parent boards immutable. Apply each child separately. An adapter must
  refill, check rules and connectivity, then reopen the child before returning
  geometry. The common evaluator checks via coordinates, drill, diameter and
  per-net zone layer counts, objective schema and sense offsets. Zone counts
  alone do not prove useful conduction. The field solve uses actual fills.
* `stage.additive` owns the KiCad 10 additive writer and fill reader previously
  in elastic19f. Keep the old import path for callers. The stage supports
  straight-track geometry. Arcs trigger explicit unavailability until a
  validated segmentation adapter is supplied.
* The general route pass uses the same registry for widening, ground access
  and stitching. Its per-net search reports attempted arrays, priced proposals,
  evaluated arrays and selections. Check the existing kept and reverted
  results after the gate. The production route pass retains its own fabrication,
  locked-item and plane-charge policies. Do not infer permission to add
  arbitrary switch-node zones or capped vias.
* The two-layer converter handoff accepts explicit controller, member reference
  map, fixture exclusions, ports, roles and cell kind. Preserve member-net zones
  on each layer, holes and zone-connected vias. Check counts at binding and
  reject unsupported layers or unowned zones. Fixture leaf trimming is still
  a separate operation. A recipe is no substitute for host refill and DRC.
* Placement supports successive multi-part motion, scale changes, alternative
  oblique centerlines before width allocation, pin rotations and route reuse.
  Grid routing still starts in eight directions. The free-angle pass joins
  eligible bends with line-of-sight chords. Keep the unmodified seed too.

#### Calling the general engine

Use reviewed electrical data. The application supplies terminal excitations,
model plugins and the fabrication gate. It need not choose individual edits.

```python
from haslam.stage.study import Study

study = Study(drive=currents_by_net_and_pin, weights=dwell_fractions,
              returns=return_nets, switches=switch_nets, protected=quiet_nets,
              sense=sense_pin_to_reference, via=approved_via_geometry,
              capped=allows_filled_capped_vias, voids=keepouts)
trace = {}
archive = study.run(seeds, realize, generations=rounds, trace=trace,
                    physical=measure_extra_axes, require_axes=required_metrics)
```

Each seed maps an ID to a board and refilled copper. The callback
`realize(parent_id, operator, spec)` returns the verified child and fills or
a rejection reason. Keep each child under its parent ID and operator name.
The physical callback takes board, fills, solved field, pitch and temperature
delta and returns additional minimization axes. A missing required axis fails
the run. Supply `require_evaluated` on positive controls to detect a registered
operator that never produces an evaluated child. Never require that it win.
The shared code imports no example boards or benchmark results.

#### Verification

The permanent tests are in haslam/tests/test_optimization_contract.py,
test_route_copper_opt.py and test_module.py. They include a renamed bus,
reversed weighted loading, a hot-copper corner, AC, allowed and blocked vias,
an omitted operator, a missing axis, a dropped export, a non-ground zone
with a cutout, independent starts and an obstructed free-angle shortcut.
The edge and split host replays each transferred 49 internal tracks. Removing
one track from each recipe was detected. Both source recipes had zero vias,
so use the dedicated via and zone controls as well.

For replay with the historical M19h/M19m working directories available,
set N to a fresh sibling directory. Use the same KiCad 10 and Python
environment as M19m. Run from tools/research/converter.

```sh
python portfolio19n.py 58258 617-4903
python portfolio19n.py --advance
python verify19n.py
python campaign19n.py 58254 2
```

The last command produces independent geometry alternatives. An additional
integer specifies how many generations of copper optimization to run on
all valid seeds. The recorded fresh copper replay expanded one of the
12 legal layouts from three placement starts. The third start failed a
fine-pitch ground escape. Sibling placement variants share their initial
pack. The two successful hosts moved two or three components per step,
reused 76–99 paths and removed 10–14 bends on oblique variants.
The fresh replay produced a 257.2 mW proposal from a 357.7 mW parent.

All nine operators produced actual measured alternatives in the second
generation across two historical boards. Bare pairs appeared only after
widening on the dual-converter board. All four local fronts matched an
independent pairwise dominance calculation (19 members among 24 entries,
including four parents). Reopen, refill and refine each loss winner and
parent. The verifier shares the physical sheet kernel but uses a different
measurement path and finer discretization. It verifies transfer, numerical
consistency and ranking, without independent physical calibration.

| Parent | Winning additional operation | Parent → child mW | Pickup µV |
|---|---|---:|---:|
| Solar, terminal bank | Switch-inclusive parallel pours | 158.98 → 118.28 | 2489 → 2470 |
| Solar, switch-inclusive pours | Terminal bank | 197.85 → 125.00 | 2487 → 2470 |
| Dual, one-sided widening | Return stitching | 107.54 → 104.44 | 26.71 → 19.31 |
| Dual, return stitching | One-sided widening | 422.95 → 104.90 | 14.57 → 16.40 |

Solar reports four-state forward loss and projected magnetic pickup. Dual
reports its own DC net set including return and switching-frequency ground
transfer. Do not pool their absolute values. These are capability controls,
not population-wide speed, yield or global frontier estimates.

#### Remaining migration work

Keep closed-loop transient and passive-reduction qualification, AC depth and
thermal adaptation, real component uncertainty, electric coupling, process
sampling, co-synthesis and multi-module negotiation in their existing paths
until adapters pass matching controls. The generic physical callback and
required-axis gate allow such providers. Merely registering a callback does
not validate that provider. Earlier experimental algorithms and the public
M18h/i synthesis adapter remain distinct. A new entry point that bypasses the
registry, an inaccurate model or an untested geometry can still regress.
Use the positive controls and negative controls whenever extending the paths.

### M19n.2 — Shared physics and model-use controls

The shared package now owns the conforming surface mesh and contacts, panel
and prism integrals, through-depth diffusion, energy checks, passive reduction,
circulation, transient and capacitor-bank kernels, thermal sources, adaptive
thermal FEM, Maxwell extraction, electrothermal iteration and process record.
Legacy research imports delegate to those implementations. A split etched pad
keeps all of its islands on one terminal without filling the insulating gaps.

Board-specific adapters retain the net roles, component data, excitation,
sampling policy and file readers. In tools/research/converter, use
`Physics((packaged(model, processes=builds),), ('packaged_switcher',))`
as the study's physics field. Independently pass
`require_models=('packaged_switcher',)` and required axes to Study.run.
Choose banked_buck or battery_buck for their respective circuit contracts.
The solar and dual host portfolio records solar_loop and dual_ground receipts
with its existing sheet and distribution solves. These host receipts do not
claim a complete switching simulation of the host.

Every evaluated parent and child gets fresh evidence including operator status
and objective bounds. Converter adapters check saved geometry and fills, and
record source digests. Keep dependent process, load and component samples in
one provider. The product across providers encloses independent scenarios.
Each axis has one owner. A 1 A diagnostic sheet loss remains separate from
total converter loss. A missing required model, missing evidence, duplicate axis,
nonfinite objective or unsolved envelope fails evaluation. A sheet-only study
remains possible when the caller requests no additional models.

#### Replay and controls

Install haslam[fast] and the research dependencies. From tools/research/converter
include ../buck on PYTHONPATH and set NGSPICE to the executable. Run
`python -m unittest test_physics19n2` and `python verify19n2.py OUTPUT_DIRECTORY`.
The latter writes full JSON receipts. Also run the haslam tests
test_physics_pipeline and test_optimization_contract, including the evolved bus
whose via count changes both its evidence and its Pareto objectives.

[Measured results](m19n2-evidence.json) cover these saved geometry controls.

| Family | Verification |
|---|---|
| Banked buck | 11, 13 and 15 V, 19 ngspice metrics per line within 0.048%, hot direct impedance relative error below 0.00034%, seven-contact thermal circuit within 3e-12 K |
| Diode boost, synchronous boost and four-switch buck-boost | 80 operating rows across two builds and two component stresses. One independent transient per mode, build and stress gives 20 ngspice checks. Maximum absolute errors 1.74 µV output, 0.33 µV ripple, 12 µA peak and 12 µW conduction. 288 complex AC entries within 6.82e-10 absolute transfer error |
| Same three boards | 40-mode projection vs unprojected final mesh on selected rows within 21 nW loss and 3.5 µK peak temperature |
| Two TPS628437 layouts | Direct four-port extraction and five prior M18i measurements per board. C0042 remains ahead of C0000 at 5/25/50 mA with 80/15/5% dwell |
| M19n solar 58258 and dual 617-4903 | Parent replays reproduced all eight and three saved objectives respectively. Both recorded completed provider execution |

The packaged controls use one electrical and one thermal refinement. The
nominal synchronous boost worst loss changed from 546.62 to 537.77 mW on the
first electrical refinement. Same-mesh agreement cannot establish mesh
convergence. The stressed diode case reached 167.77 °C in simulation. Keep it
as a stress test. Circuit references share extracted parameters and material
assumptions. Hardware correlation remains open.

#### Remaining work

Move the topology-specific assemblers and role maps into supported package
adapters as additional families qualify. Require the relevant model set in
each production entry point. Expand process sampling beyond the replayed
builds, qualify controller dynamics beyond the existing transient and
small-signal models, and retain separate tests for co-synthesis, multi-module
negotiation and physical correlation. These replays cover selected fixtures
and cannot certify unregistered paths or arbitrary user circuits.

### M19n.3 — Automatic model selection and production coverage

The selector reads the circuit brief, stated operating facts, terminal topology,
DC loads and available victims before the host solves. It derives obligations per
source. The routed evaluator rechecks finite corner arrays, harmonic resistances,
hot-loop results and electric coupling, then records missing measurements in
the evaluation. The wideband evaluator uses the same circuit discovery and
checks reduced-model convergence, harmonic integrations and heat/DC execution.
Diagnostics (partial, loss-only or disabled bands) remain useful for debugging
and do not qualify a production run.

| Input | Required evidence |
|---|---|
| Powered connector pair | DC copper loss and track heating |
| Loaded active circuit | DC copper loss and junction temperatures |
| Commutation cell | Hot-loop field, switching loss, harmonic conduction and overshoot per source |
| Inductor or exposed switch node | Ripple copper loss or switch-node charging respectively |
| Sensitive receivers | Pickup per excited source |
| Converter operating deck | One compatible banked, packaged or discharge-profile solver |
| Reviewed battery search | Four-port extraction on the exported layout and replay of six electrical objectives before handoff |

The battery converter recipe is checked during synthesis and binding.
Standalone Study calls with declared switches need a circuit provider unless
explicitly scoped to sheet_only. In the converter adapter use
`physics=select(deck)` for a battery request plus design, a packaged component
card and operating cases, or bank_lines_V on the supported banked circuit.
The independent replay keeps its expected model names separate from selection.

The intent scorer rechecks reported evidence. The layout wrapper and synth
pipeline require full evaluation receipts. Saved evaluations predating the
schema are recomputed, and status reuse requires the matching evaluation
digest. Old power and physics gates expire. Placement proxies, route-only runs
and standalone analysis with explicitly restricted scope remain available.
A host score attests its routed-board models. A standalone switching simulation
does not certify a converter re-embedded in an arbitrary host.

#### Verification

[Run evidence](m19n3-evidence.json) records live call counters and model outputs.
Run `python -m unittest test_physics19n3` with the M19n.2 dependencies and
rerun verify19n2.py for the independent circuit and field comparisons.

* The preset buck, diode boost and synchronous boost each executed seven
  ripple-loss calculations. The four-switch converter executed fourteen,
  covering both legs. All four called hot-loop, electrostatic and thermal
  solvers. Removing required results invalidates a replay, including removal
  of just one leg. The wideband buck fit used 70 modes.
* The timing branch on a regulator switch node had hidden the synchronous
  boost. Only a local named timing connection is discounted. The four-switch
  board used a local VCC bypass as input. Its unnamed power pins now prefer
  the unique connector-fed candidate and both bridge buses participate in DC.
* The blank-component banked fixture is a negative host control. Without its
  circuit description it reports unresolved_switch instead of accepting DC alone.
  With its banked deck the transient and SPICE replay passes.
* A 1 A two-connector board checks copper loss and drop against geometry and
  Ohm's law, and its track heating against the existing independent reference.
  A fresh four-layout M18i search (seed 19193, TPS628437DRLR, micro profile)
  produced four choices and a checked export.

These are software regression controls. An unrecognized structure without
operating facts or identifiable terminals can still be missed. Named timing
branches and direct connector attachment are topology evidence with limited
scope. Review inferred sources and material and operating assumptions before
using the scores. Coverage does not establish hardware accuracy.

The comparison CLI requires matching model and corner plans. The synthesis
pipeline checks this across complete seeds too, so losing a source on one
layout cannot remove an objective from all contenders. The standard routed
and wideband controls above use the saved fixture fills. A bare connector
pair has no semiconductor junction and requires track heating instead.

### M19n.4 — Real-board recognition and model execution

The control set is twelve routed projects in the wide benchmark manifest.
Their immutable IDs, schematic digests, expected IC roles and switch pins live
in `tools/research/converter/boards19n4.json`. Only test code knows the
projects. The [replay evidence](m19n4-evidence.json) includes the number of
cell sources before this change (ebfb1110), the resulting nodes, solver
calls, parameter ledger entries and remaining operating questions.

| Library circuits | Independent expectation | Routed evaluation |
| --- | --- | --- |
| Temperature monitor and split-supply buffer | Sensor, comparator in the analog amplifier family, quad amplifier | Supply loads, DC copper and heat |
| Ultrasonic sensor and LED display | Two boost switch pins connected to inductors | Two loops with electric coupling and ripple |
| LED dimmer and power module | Two buck switch pins connected to inductors | Two loops with electric coupling and ripple |
| Solar charger with internal magnetics | Input bypass port only | One external loop |
| Cocktail controller, stepper and valve | Four, four and two distinct bridge outputs | Ten excitations with per-leg conduction |
| Linear charger and USB controller | Charger, battery gauge, linear regulator and MCU | DC copper and heat without converter loops |

Use the converter research environment with Haslam installed. From
`tools/research/converter` run the following commands, substituting a local
cache directory. Only the first needs the network.

```sh
python verify19n4.py CACHE --fetch
python verify19n4.py CACHE --recognize
python verify19n4.py CACHE
```

The harness checks both file hashes. An independent symbol reader maps the
schematic's named pins to numbered PCB pads, checks U/Q/L values, compares
the IC classifications and checks for a winding on exposed converter nodes.
This checks terminal identity using the routed nets. It does not reconstruct
the schematic wiring. The full replay uses saved fills, 0.42 mm board and
0.21 mm cell pitch, two subdivisions and seven operating rows. Wrappers
count real solver calls. Removing each loop, copper loss or junction
temperature in turn must invalidate coverage. The baseline had six active
cell sources. The revised set has fourteen exposed outputs and one module
port. Twelve DC and thermal runs, eight loop batches, seven switched
capacitance batches and 28 converter ripple evaluations are expected.

Production rules follow connectivity. Each integrated bridge output receives
its own excitation with inherited facts and optional leg overrides. A paired
path resistance contributes half per output under the equal-device assumption.
Load power delivered through the driver is separate from the driver's heat.
Catalog fields `I_pin_<NAME>_A` identify supplies by terminal. A duplicated
pad counts once and tied supplies add. Whole-device current remains available
when only an aggregate rating is known. Explicit operating facts take priority.

The library gains 26 sourced entries. Catalog coverage includes limits and
static characteristics. A limit does not supply a gate waveform, dynamic
logic load or current through a floating sensor. Two value-only inductors
still use geometry priors. The sealed module exposes no internal field or
device-stress validation. Bridge phases are excited independently, with
load and timing priors where unspecified. The hysteretic boost uses a
frequency scenario. Its startup clock cannot establish its running spectrum.
Hardware accuracy, firmware states, full analog transfer functions and
correlated motor currents remain open. These checks verify model selection
and execution within the routed evaluator's supported scope.

### M19n.5 — Switching placement and routing in the host pipeline

A successful circuit classification or a physics run on a human layout does
not prove that the switching optimizer contributed a layout. The delivery
test now starts at the unplaced schematic and ends at the reopened host.

1. `pipeline.py` accepts a design-level `modules.json` (see the main README).
   Legacy `power.json` remains available. Optional battery synthesis uses the
   existing M18 component search and checked reference recipe to establish
   parts and pin assignments. The reference pose and copper are excluded
   from the candidates. Existing schematic dispatch needs no battery search.
2. `stage.dispatch` recognizes cells using the circuit brief, validates
   declared roles against actual pins, and allows explicit banking on
   shared rails. It records unsupported topologies, missing contacts,
   unsuccessful starts, fallback and required-module failures.
3. `stage.switching` adapts the M19m graph placement, part orientation,
   trunk reservation, negotiated maze routing, arbitrary-angle
   straightening, one-sided width growth, sheet extraction and free copper
   boundaries. It builds the graph from terminals. A normalized 1 A probe
   is a geometric comparison and cannot predict the actual converter loss.
   Returns are explicitly routed. Via-in-pad permission is never inferred.
   For compound thermal lands, the maze targets a continuous contact once.
   Extraction retains distinct layer faces and the individual plated holes.
4. The host considers module variants, positions and feeds. Rigid fitting
   now uses continuous least squares. Placement checks the outer edges of
   fixed tracks and vias in addition to the component courtyards. Exact
   legalization rejects missing fixed routes. Refilling may clip pours.
5. On the routed board the shared M19n study expands the parent for one
   generation. It records operator applicability and rejections, refills
   each proposed edit, checks KiCad rules and connectivity, runs the routed
   evaluator with automatic coverage checks and solves the set of terminal
   probes at 0.30 and 0.20 mm. The study uses an external routed evaluator
   alongside the sheet model. It replaces the parent only for dominance
   across the intervals for total and worst-net probe losses and the
   robust and worst host harm. Competing alternatives remain in the trace.
   Holes are compared on the same 1 nm grid used by the writer.
6. `eval/modules.json` ties the selected restart to a content-checked
   module, records retained members and copper counts and binds the
   post-finish result to the board digest. A default-flow result cannot
   claim specialist use. Missing verification or loss of a selected module
   invalidates a run. For an independent test run
   `python tools/research/converter/verify19n5.py RUN_DIRECTORY` with the
   KiCad environment active. It searches all offers for physical matches,
   transforms land locations directly, samples 17 points per track,
   checks plated barrels and positive refill overlap, and reruns KiCad DRC.

The layout adapter currently requires two copper layers and movable front
components. Explicit roles constrain recognized topologies. They cannot
override contradictory connectivity. The original solar gate-drive and
differential pickup loops are specific to their terminal graph. They are
not assumed to apply to an arbitrary regulator. Preserve the M19n.4
routed evaluator and keep the preflight, sizing and production gates.
The diagnostic mesh envelope does not certify thermal performance,
stability, EMI compliance or a global optimum.

#### Verification and follow-up

* The six-footprint battery host passed provisional main-pipeline layout
  with U301 and three passives. The independent checker matched exactly
  one of eight fresh offers, with six passive lands, 36 tracks, two vias
  and five copper regions. There were zero KiCad errors, opens or schematic
  parity violations. The study evaluated one-sided growth and retained
  the parent on this seed. Earlier geometry-only runs cannot satisfy the
  new study gate.
* In the twelve pinned M19n.4 circuits the exposed buck and boost cells
  generated local routes. The sealed regulator lacks exposed switching
  terminals. Three bridge boards have a different topology. The remaining
  four controls produced no switching proposals. This is a discovery and
  local generation test. It does not count as twelve complete host layouts.
* A library-board placement exposed a ground spine extending beyond the
  copper boundary. The connected board had only 84 of 85 required tracks.
  The regression test now requires rejection at pose selection. Another
  test covers a repeated pin with a plated thermal contact. DC tests check
  grounded load resistance, explicit-current precedence and open rails.
* The rerouted 18-footprint buck6 host passed the normal layout script
  with automatic discovery. One of five offers matched the delivered
  geometry, comprising ten held parts, 18 passive and diode lands, 85
  tracks, eight vias and eight refilled regions. Six operator edits
  reached scoring. Return stitching won and all four added GND vias
  survived finishing (23 to 27 total board vias). The normalized DC
  probe fell from 2.789–2.795 to 2.530–2.536 mW. This comparison uses
  the same routed parent and the same excitation. KiCad reported zero
  errors and zero open connections. The imported host test checks layout
  and connectivity, without qualifying the original schematic or BOM.
* TODO Extend host dispatch to other stackups, split and mirrored banks,
  half bridges and buck-boost cells. Derive multi-state excitation and
  loop probes from the operating facts and mutually coupled host paths.
  Compare search quality and costs across more fully routed library boards
  before drawing conclusions about relative optimizer quality.

### M19n.6 — Re-layout with fixed interfaces and independent board comparison

1. **Keep physical occupancy.** A missing courtyard falls back to the available
   body, including on through-hole parts. A last-resort pad hull is labelled
   uncertain in the assembly audit. A likely side-entry connector reserves
   the rectangular approach from its face to the nearest board edge during
   stage search. The final audit checks both faces, reverse courtyards,
   access, free-part containment and locked positions. An unknown height,
   cable bend radius, mating orientation or cutout still requires mechanical
   review. A 2-D overlap is a warning about the envelopes.
2. **Preserve host intent.** For a populated reference use
   `python -m haslam.stage.mechanics human.kicad_pcb in.kicad_pcb`.
   It preserves existing locks, I/O, mechanical parts, controls, padless
   graphics and keepouts. It resets free positions and orientations and
   removes tracks, vias and copper zones. An unplaced schematic does not
   inherit artificial fixed connector coordinates.
3. **Search against the host.** Use planned pin currents, supplied and
   return terminals, and crossing demand between fixed signal pins to
   propose translations in four rotations for each specialist variant.
   The screen uses relative squared current and length, with equal sharing
   where unknown. It proposes a location per orientation. The host checks
   real geometry, applies the feed tree loss model and can fall back to the
   ordinary pose search when proposals cannot fit. Score actual whole-board
   DC and AC copper in routed refinement alongside worst and robust harm.
4. **Preserve choices.** Include compact and wide spacing, shoulder growth,
   trace length and via count alongside electrical objectives. A legal
   underpass is tried before a failed footprint rule area is transported
   and rasterized for another routing attempt. Track, current-sized and
   full feed pours compete for anchored specialist stages. Explicit feed
   settings take precedence. A qualified command-line stage setting must
   never re-enter the specialist when asking for the ordinary control.
5. **Rerun both sides.** From an activated KiCad environment run
   `python tools/research/converter/compare19n6.py OUT BOARD... --seeds 73 101 --trials 12`.
   For the matched return experiment use separate output roots, seed 167,
   24 trials and 260 seconds, once with `--plane` and once without.
   The plane option builds a fresh bottom return from a single ground and
   the outline. Host routing starts from scratch. The benchmark checks pin
   multiplicities, stack, outline, anchors and independent footprint
   transforms. It samples specialist tracks and checks barrels and refills
   separately from the production audit. It reruns KiCad and the routed
   evaluator on both layouts at board/cell pitches of 0.42/0.21 and
   0.32/0.16 mm. It separates default-flow deliveries from specialist use.
   The separate routed refinement step can explore further edits on clean
   hosts. A new board must be checked again after an edit.

The eligible set in the pinned twelve-board corpus has four members.
The other boards lack a supported exposed switching cell or need a different
topology. The campaign uses the joint host CLI with M19m offers, independently
of the ordinary critical-module pass. Compare physics at the same scenario,
including class priors where operating facts are unavailable. The source
boards had no project rules alongside them. KiCad errors under the available
defaults are retained even when present on both sides. Reruns across
iterations use different settings and are diagnostic, not an equal-time
speed comparison. The additional 0.24/0.12 mm check on the shown candidates
is a mesh sensitivity test, not a proof of convergence or hardware accuracy.

#### Library observations

26 host attempts across development iterations, excluding the separate
post-route edits. Every delivered board retained its interface poses and
passed the 2-D screen. The independent copper witness matched 22 deliveries.
15 specialist runs had no opens and no KiCad errors. Four more deliveries
used ordinary routing, two of them clean. Three early specialist runs left
one display connection open. The header boost had 14 inherited errors on
both the human and the displayed board. Do not count this as a clean layout.

The following are representative specialist results, selected for connectivity
then low nominal DC copper loss on the intermediate mesh. The display and
XT30 choices use seed 167 without and with the fresh plane respectively.
The terminal-block choice is seed 101 after a switch pour survived the
routed study. The header diagnostic uses seed 23. Each entry is human to
generated at the additional 0.24/0.12 mm check.

| Host | Nominal DC copper mW | AC copper mW | Loop nH | Via count |
|---|---:|---:|---:|---:|
| XT30 buck | 4.021 → 3.336 | 0.992 → 1.171 | 2.071 → 1.044 | 12 → 21 |
| Terminal-block buck | 9.348 → 14.417 | 0.0034 → 0.0066 | 1.645 → 5.627 | 6 → 7 |
| Display boost | 0.870 → 1.107 | 0.190 → 0.200 | 2.814 → 2.710 | 33 → 51 |
| Header boost, diagnostic | 0.393 → 0.123 | 0.226 → 0.153 | 0.661 → 1.061 | 40 → 10 |

The human XT30 and display drawings each flag two intersections with
conservative connector bounds. The display reference also has 38 clearance
errors at the default rules. No claim is made that either original assembly
physically collides. The display loop inductance ordering reverses between
the intermediate and fine meshes. Do not use that difference to rank
layouts. Copper loss is only a portion of converter loss.

TODO Revisit loop and pin escape geometry on asynchronous bucks. Carry
signal corridor competition and feedback pickup into routed selection.
Verify actual mating directions and height profiles from package data.
Compare alternate planes on the same frozen routed geometry, including
stitching and return continuity. A fresh re-route with a plane changes
multiple variables. Keep control fallbacks separate in all yield reports.

### M19n.7 — Routed host population and commutation-aware placement

* Build a cycle from the switch-state difference. Follow the rail and
  return lands of the input bank on a buck and the output bank on a boost.
  Include the rectifier lands for separate switching devices. The winding
  remains in the power-path probe but its continuous current is excluded
  from the changing branch. Use perimeter and unsigned area during pose
  descent. Retain the earlier packing family alongside these trials.
* Before holding a cell, estimate track demand from an order-independent
  spanning tree between fixed signal pins. Screen blocked length and an
  adjacent track corridor, with a higher cost for shared bottlenecks.
  Bound trace growth after reconnection against neighboring copper.
* Feed the switch area, pin-loop metric and sensitive-net proximity into
  variant selection. These are screening proxies. Recompute loop R and L,
  peak pickup where observable, overshoot, supply disturbance, DC and AC
  copper on the finished routing. Do not turn these into universal limits.
* Compare explicit routed returns with a bottom reference, a late reference
  after signal escape, local return regions and stitching. Skip already
  occupied equal-priority copper. Never remove the parent to try a pour.
* Keep complete routed candidates, their offers, host decisions, checks,
  lineage and scores on disk. Mutate the selected module and seed while
  retaining the parent plane policy. Reject open or displaced layouts and
  lost specialist copper. Prefer fewer DRC errors, then use nondominance.
  The single representative minimizes the worst normalized regret over
  common measured axes. Preserve the rest of the front. An archive with
  only DRC-failing members is diagnostic.

From the KiCad-enabled environment, use a new work directory for each
source. The population command is an opt-in driver of the joint pipeline.
It uses the switching dispatcher and does not require an LLM to assign
component positions. Increase count to continue from completed members.

```sh
python -m haslam.stage.population human.kicad_pcb work --count 4 --trials 36 --seed 211 --seconds 200 --refine
python tools/research/converter/compare19n7.py work human.kicad_pcb previous.kicad_pcb check
```

The first two members differ in initial plane policy. Additional members
target underexplored objectives. The current plane experiment assumes
a two-layer board and a single unambiguous return. The complete population
run is separate from the ordinary single-pass pipeline, which uses the
same pin cycles, corridor screen and specialist menu. An iteration cap
or time limit can affect a route. A crossover of module choices is not
a proof of a global optimum.

#### Four-board development campaign

The reference set is the four supported exposed-winding boards from the
M19n.6 library comparison. The same human boards and frozen M19n.6
representatives were refilled and rescored. Development ran 24 proposals
for the first pair and 36 for the mutation runs, with seeds 211–213,
200–205 second host budgets and separate fallback time. The revisions
were interleaved with tests, so this is not an equal-compute speed trial.
The independent checks used fresh KiCad DRC, separate land and copper
reconstruction, 2-D assembly envelopes and a repeat field extraction at
0.24/0.12 mm after selection at 0.32/0.16 mm. The original projects lack
rule sidecars. The same operating probes include class priors.

| Board | DC copper mW, human / n.6 / n.7 | Loop nH, human / n.6 / n.7 |
|---|---:|---:|
| XT30 | 4.021 / 3.336 / 3.908 | 2.071 / 1.044 / 1.140 |
| Terminal block | 9.348 / 14.417 / 6.287 | 1.645 / 5.627 / 6.831 |
| Display | 0.870 / 1.107 / 1.123 | 2.814 / 2.710 / 0.792 |
| Header, diagnostic | 0.393 / 0.123 / 0.110 | 0.661 / 1.061 / 0.531 |

The header comparison retains 14 inherited KiCad errors. The display
benefited from the loop-directed mutation. The terminal-block board
benefited from adding return copper after routing, but the loop remains
poor. The previous XT30 example is still preferable on DC loss and fine
loop inductance. Its inductance ordering changes with mesh pitch.
TODO Carry verified earlier incumbents across campaigns. Improve routed
loop prediction for rectifier escapes, check mesh-dependent reversals
before promotion, and correlate field estimates and 3-D mating geometry
against independent physical evidence.

### M19n.8 — Retaining routed options across host campaigns

Run `python -m haslam.stage.population SOURCE ROOT --count 4 --refine`
in the KiCad environment. The population driver discovers completed sibling
campaigns by exact source digest. Use repeatable `--incumbent DIR` for other
archives. Keep the member boards and offers with their receipts. Previous
members must match the current footprint/pin inventory, outline, stack and
keepouts, retain the specialist geometry, pass the locked-interface and
2-D envelope checks and undergo fresh refill, DRC and field scoring.
Only clean members qualify. Human routes are comparison data only.

* Routed feedback walks connected pads, track copper and barrels on the
  commutation cycle. Relative path burden weights pin-level moves and
  rotations. It is a heuristic, sensitive to segmentation. Plane-only
  paths without a track witness get no invented attribution.
* Host poses price signal via congestion alongside existing corridors.
  Guided trials record actual cell selection. Joint ranking adds non-cell-net
  track length and vias to the measured electrical axes. With refinement,
  try unobstructed constant-width chain shortcuts across one or more
  segments, including pairs of layer changes. Preserve the original board.
  Signal proxies do not establish timing, impedance or skew compliance.
* Grow local reference regions opposite the power paths. Try a second,
  wider distribution with same-side rail spreading. Refill before placing
  ground stitches at accessible pad/plane overlaps. Region extent follows
  stack depth and trace width. Via count follows available captures.
* Field grids use 0.32/0.16 and 0.24/0.12 mm. Where a dominance decision
  can reverse, evaluate both sides at 0.18/0.09 mm. Use the latest value
  plus/minus the last absolute change. These empirical intervals do not
  bound systematic model error. Keep unresolved alternatives. The
  representative is a convenience, never a replacement for the archive.
* `tools/research/converter/compare19n8.py ROOT HUMAN OUTPUT` replays
  assembly, geometry, KiCad and field checks and independently reconstructs
  point and interval fronts using pairwise arrays. No independent EM solver,
  3-D connector model or bench measurement was used in this campaign.

The four supported library hosts were tested with the n.6 and n.7 examples
and the human routes frozen. Two new host trials per board used the ordinary
and feedback-directed menus respectively. Five of eight retained the specialist.
The other three delivered ordinary fallback routes and received no specialist
credit. Seven plane variants and one signal variant retained their modules.
A discarded development batch used library-frame pad coordinates and is
excluded. The comparison used component-level campaign calls to allow old
artifacts predating the new archive format. It is not an equal-time benchmark.

| Host | New low-DC example | DC mW | Loop nH | KiCad errors | Opens |
|---|---|---:|---:|---:|---:|
| XT30 | local return on n.6 | 3.336 | 1.043 | 0 | 0 |
| Terminal block | distributed copper on n.7 | 6.269 | 6.831 | 0 | 0 |
| Display | distributed copper on n.7 | 1.097 | 0.792 | 0 | 0 |
| Header, diagnostic only | distributed copper on n.7 | 0.100 | 0.531 | 14 | 0 |

Same 0.24/0.12 mm comparison grid and inferred excitations as above. The
three clean families kept all six previous examples. All sixteen eligible
members survived on the combined axes. Six pairs remained unresolved.
This is weak selection pressure. Inspect the electrical-only front too.
The human terminal-block route dominates several generated designs on
electrical axes and still has the best loop. The XT30 guided trial reduced
vias to 15 and loop to 0.995 nH but increased DC loss to 4.503 mW.
The display signal trial shortened 772.0 to 761.5 mm, with 49 vias unchanged.
Pickup fell from 1.872 to 1.648 mV and from 1.768 to 1.588 mV on refinement.

TODO Improve multi-terminal plane-current attribution, coordinate shared
bus escapes and via pairs, preserve user-declared timing and impedance
constraints during signal mutations, and compare error envelopes against
independent field and physical evidence. Resolve the header interface
violations with the original rule set or a revised mechanical contract.

### M19n.9 — Shared copper, multi-drop escapes and specialist recovery

The host solver already evaluated DC and AC copper, commutation loops,
noise, switch-node capacitance and heat. Placement had little access to
this evidence. The opt-in population driver now also ranks available
track heating, junction temperature, rail drop, switch-node loss and
cable common-mode voltage. Promotion stores per-mesh coverage receipts.
The assumed loss and temperature models remain conditional on the ledger.
A switching-frequency sheet solve does not replace a part-specific transient,
startup, saturation, control-loop or broadband electrothermal simulation.
Those dedicated converter capabilities are not automatically qualified
for arbitrary imported boards.

1. On refilled parents solve one balanced terminal transfer per commutation
   branch. Retain the real terminal work matrix per net, including shared
   returns, barrel dissipation and the excitation frequency. Use the self
   term and the equal-phase shared term in pin-level placement. For candidate
   screening, compare equal-share transfer loss on the routed module before
   host refill. Track burden remains a separate heuristic. Frequency comes
   from the operating ledger or a recorded zero-Hz DC fallback.
2. Group signal lanes by pairs of fixed interfaces, including multi-drop
   nets. Reserve demand between lanes. Under `--refine` use joint binary
   path selection on existing chains and clearance-compatible shortcut
   chords. Retain the independent shortcut operator. Chords can bypass
   redundant vias. This is not a global optimum over free routing geometry.
3. Expand guided menus on confirmed interface misses. For failed guided
   routes keep the first receipt, try a distinct interface with a doubled
   menu and allow repair iterations. An ordinary fallback never receives
   specialist credit. Skip another routing trial for identical inherited
   DRC witnesses after verifying the held geometry and connectivity.
   The skip and early expansion were added after observing these cases.
4. Recheck covered physics on the finished host and retain ambiguous
   alternatives. Use `tools/research/converter/verify19n9.py MEMBER`
   on a parent with feedback.json to compare the transfer matrix to a
   held-out simultaneous drive. The independent host replay remains
   `compare19n8.py ROOT HUMAN OUTPUT`.

Four library families, 37 delivered boards including 25 frozen examples
(human, n.6, n.7, retained n.8), two ordinary fallbacks and ten specialist
children. The reference reruns reproduced the archived 0.24/0.12 mm
point measurements. All had zero opens. The 12 new boards passed the
2-D envelope checks. Seven specialist children were clean, three header
children had the 14 inherited violations. The original human XT30 and
display have envelope flags and the display has 38 default-rule violations.
No original project rule sidecars were available. Tests invoked the
campaign operations on frozen artifacts, not equal-time campaigns.

| New low-DC example | DC mW | loop nH | pickup mV | vias |
|---|---:|---:|---:|---:|
| XT30 | 3.3350 | 1.0425 | 220.24 | 23 |
| Terminal block | 6.2625 | 6.8302 | 0.400 | 18 |
| Display | 1.0316 | 1.0496 | 67.419 | 41 |
| Header, diagnostic | 0.0993 | 0.5312 | unavailable | 31 |

The display bus solver considered 391 arcs and 471 clearance conflicts
across 21 nets. The bus plus rail variant provided 1.086 mW, 0.793 nH and
1.640 mV pickup, but still used 50 vias. Its 761.3 mm track length barely
improved on n.8's 761.5 mm signal variant. XT30's new 9-via route reduced
pickup to 38.21 mV at 7.33 mW. The terminal-block human loop still wins.
Ten transfer checks agreed within 7e-11 relative error at matched mesh.
Changing sheet pitch from 0.32 to 0.24 mm changed those losses up to 1.06%.
This verifies superposition, not independent physical accuracy.

An independent pairwise comparison reproduced the 23-member clean archive
including all 16 previous members. Sixteen pairs remained ambiguous. With
so many axes every eligible point survives. Use narrower user-selected
projections when comparing choices. In particular, refining XT30 from
0.24/0.12 to 0.18/0.09 mm reversed the low-loss and low-pickup loop ranking.

TODO Extend the bus graph beyond existing vertices to shared via placement
and explicit skew/impedance constraints. Compare group-level matching on
additional hosts. Model actual current division and phase from measured
component data. Correlate the host solver with independent transient,
thermal and 3-D mechanical evidence before treating a layout as qualified.

### M19n.10 — Current-guided host evolution

Use the existing `python -m haslam.stage.population SOURCE ROOT --refine`
entry point in the KiCad environment. For a board with a qualified model,
supply `--power-model DECK.json` or a sibling `SOURCE.power.json` (replace
the .kicad_pcb extension). Put tools/research/converter and tools/research/buck
on PYTHONPATH in addition to the installed engine. Decks follow
physics19n2.select, including bank_lines_V for the qualified banked buck,
a package card and magnet for a supported boost or four-switch assembly,
or the battery buck request/design. These providers require their original
electrical port bindings and geometry, including saved fills matching the
fresh refill. Never transfer a fixture deck to a board by topology alone.
A requested model must run, return its required observations, and match
the board. Its worst operating corners are separate converter.* objectives.
Retain the proof in coupled.json. A missing deck is reported explicitly.

* Solve the real current moments on closed sheet elements and through
  barrels. Combine forward and return currents, connecting pin centroids
  inside packages. Reject unclosed transfers. Use the signed area derivative
  and quadratic correction for finite simultaneous pin rotations and shifts,
  plus measured branch resistance per unit span. This predicts a change
  assuming fixed current-path offsets, not the derivative of a fresh
  full-wave solve. Re-extract after routing. Under refinement, also offer
  two-sided return copper around the full cycle, including package spans.
* Search new barrel sites projected onto the escape span and on either
  side. Price both legs and the barrel as one binary arc with same-layer
  clearance conflicts on both faces. Preserve locks, protected nets,
  widths and drill geometry. The discrete alternatives do not exhaust the
  continuous domain. Refill and DRC remain authoritative.
* Select a parent and search objective by expected positive improvement
  on normalized axes, nearest-neighbor spacing, prior grid uncertainty,
  attempted mutations and success history. This is a search heuristic,
  not calibrated probabilistic confidence. Keep the full archive. Offer up
  to three variants to the host and audit the actual selection. Archive
  unused offers separately to avoid miscounting specialist retention.
* Profile on ten XT30 trials, three interleaved invocations per version.
  Sharing the closed mesh between the sheet screen and port transfers
  reduced mesh builds from 34 to 26, with six offers in each run. Median
  elapsed seconds were 5.123 on n.9 and 5.202 on n.10. No demonstrated
  end-to-end speed improvement.

The four imported hosts lacked full converter decks. They used matched
host physics including thermal, AC, switch-node and pickup observations.
Separately the new adapter ran all four qualified reference decks (banked
buck, diode boost, synchronous boost, four-switch). The banked buck passed
the independent ngspice, direct impedance and thermal replay in verify19n2
at 11, 13 and 15 V. This does not qualify the imported hosts.

#### Library comparison

Fifty boards included four human references, all 31 retained n.6 through
n.9 examples (including diagnostics), and 15 new boards. No delivered
opens. All new layouts passed the 2-D envelope and fixed-interface checks.
Four ordinary fallbacks were excluded. Of the eleven remaining new boards,
nine were clean and two retained the header's fourteen inherited errors.
The final three multi-offer trials all retained specialist copper and
passed KiCad. This small run compared designs, not matched optimization
budgets. Independently reconstructed point and interval frontiers retained
all 23 prior clean examples and all nine new clean boards, with 23 pairs
unresolved. Inspect the lower-dimensional electrical projections too.

| Host | New low DC mW | Loop nH | Comment |
|---|---:|---:|---|
| XT30 | 3.3348 | 1.0425 | Essentially tied with n.9. A separate new 0.873 nH design has high pickup. |
| Terminal block | 6.2625 | 6.8302 | Human 1.645 nH loop remains better. |
| Display | 0.7725 | 1.9186 | 45 vias, 6.47 mV pickup. n.9 retains a 0.793 nH, 1.64 mV option. |
| Header | 0.0993 | 0.5312 | Diagnostic only. |

The display free-site run moved four barrels out of 148 alternatives,
shortening the n.9 low-loss layout from 785 to 772 mm with 41 vias.
The display DC winner came from a separate placement. Its refined loss
was 0.757 mW. On XT30 the flux layout's pickup was 9.65, 0.10, 0.76
and 6.40 mV at 0.32, 0.24, 0.18 and 0.14 mm respectively. The old
low-pickup design measured 28.70 mV at 0.14 mm. Direction is promising,
absolute pickup is unresolved. Do not use the smallest estimate for signoff.

TODO Resolve near-cancellation pickup sensitivity. Extend reviewed port
bindings to arbitrary reference designators and qualified library BOMs.
Validate promotion using physical measurements and full connector mating
geometry. Revisit search pressure with correlated objectives.

### M19n.11 — Sensitive returns and numerical reliability

The host population now keeps the complete archive and gives additional
search opportunities to extremes and minimax compromises in electrical,
emissions and thermal/routing projections. Use `--refine` to exercise
two additional return operators for recognized sensitive nets. Balance
minimizes signed Neumann coupling and shield minimizes unsigned exposure
over alternative reference paths and depths. Both are magnetic proposal
models for two-layer boards with a common return. They propose refillable
ground corridors and stitching. Background pours can yield to these
corridors. Check all accepted copper with KiCad and the routed field solve.
This does not establish electric field shielding or receiver immunity.

Promotion compares 0.32 and 0.24 mm grids, then 0.18 mm for ambiguous
comparisons, possible pickup nulls and leading candidates. Check the
pickup and core compromise leaders, nulls and competing noncontracting
cases at 0.14 mm. Cell pitch is half board pitch. Use the union of
successive pickup envelopes even after an apparent contraction. Upper
endpoints drive the recommendations. These are empirical sensitivity
intervals. A contracting sequence alone proves no accuracy tolerance.
Reuse refill geometry per finalist during certification.

Optional sibling `<board>.components.json` maps cell IDs to controller
`ref`, exact `value`, library `footprint` and a `facts` object. Supply
any subset of f_sw_Hz, t_i_s, C_sw_F, R_on_ohm and R_sync_ohm, each
with positive lo, typ, hi, unit (Hz, s, F or ohm), source and conditions.
The model checks binding and ledger consumption, including conflicts
with intent. Member evidence records missing prior-based inputs. This is
partial characterization. Full coupled decks still use .power.json.

#### Replay and limitations

Four human boards and 42 archived layouts replayed at 0.24 mm with zero
reported metric drift. Seven additional return experiments passed the
2D, specialist and connectivity checks. The independent vector audit
in compare19n8 kept 32/32 prior eligible layouts and all seven additions.
All 53 boards had zero opens. The header family retains 14 errors and
has no qualifying candidate. Comparisons used historical coarse grids
and existing finer samples where available. This is targeted refinement
of archived placements, not a fresh equal-budget evolutionary race.

Profiling the six initial experiments gave 0.055–0.236 s for proposals
and 138–197 s elapsed including subprocess replays under concurrent load.
The first tensor quadrature missed signed coupling by up to 0.032 nH at
order 12. Analytic integration on one filament and a split, clustered
rule on the other reduced the maximum to 3.8e-15 nH across 392 checks
including repeats. Reproduce with compare19n11.py against the campaign
directory. The independent reference integrates in the opposite order.
The revised screen changed one corridor and we reran that XT30 layout.

The display return improved loss and pickup on all three matched grids
against its M19n.10 parent. XT30 DC copper fell from 5.778 to 4.184 mW
at 0.24 mm, but the new pickup spans 0.98–8.93 mV and remains unresolved.
Do not claim absolute receiver voltage, stability or system efficiency
from these comparisons. Controller edge time, switch capacitance and
operating current remain priors on these hosts.

TODO: localize board-grid sensitivity by signed source/observer transfer
and phase-shifted meshes, verify the routed fields with independent
extraction or measurements, characterize the actual loads and devices,
and test projected parent selection in a fresh matched-budget campaign.

### M19n.12 — Signed transfer and sensitivity to discretization

Population promotion exposes `sensitive.balanced` and `sensitive.quiet`
alongside the historical representative. The quiet direction minimizes the
stressed fundamental, which differs from peak edge pickup. Keep the full
original frontier. Re-rank after every selected layout has been checked
at three native resolutions and four raster origins. A newly selected
winner requires the same checks. Balance uses minimax symmetric fractional
regret relative to each projected minimum so dominated outliers cannot
rescale the axes. See stage/robust_return.py.

* With signed evaluation, solve the reciprocal observer at each band.
  Decompose complex transfer into shared conductive work, magnetic work
  and the change in lumped component work from ideal copper. Report the
  residual separately. Inspect both quadratures before taking magnitudes.
* Drive the polygon sheet FEM with ideal-copper source and adjoint pad
  currents. Include contact closures, plated vertical connections and
  copper skin loss. Integrate regularized magnetic work between grouped
  current elements. Grouping uses the geometry frame. Sheet refinement
  has mesh limits, so nominal pitch is a request. The magnetic smoothing
  radius is 0.45 times requested pitch. Horizontal magnetic back-reaction
  on the FEM current distribution is omitted.
* Use the Maxwell switch-node column with the adjoint circuit to predict
  electric coupling per volt of imposed swing. This part still uses a
  raster. Combine magnetic and conductive phasors, then add the magnitude
  of the electric contribution with unknown voltage/current phase. This
  first-order fundamental screen and the full edge model are separate.
* Refine with the robust corridor operator. Stress return-centroid drift of
  a quarter gap and ±10% dielectric depth in the geometric proposal.
  Extraction screens nominal and opposing corners of ±10% copper thickness,
  ±10% capacitor value and the frequency interval expanded to at least
  ±5%. These are exploratory scenarios, not process guarantees. Call
  susceptibility.extract with stress="factorial" for all eight combinations
  plus nominal. No assertion of a worst case between samples.
* Profiling identified sheet and via solves as primary costs. Reuse one
  factor only for identical sparse matrices within a quadrature batch.
  Recheck terminal work and barrel residuals. Batch the real and imaginary
  magnetic products and keep the triangle cache bounded.

#### Comparison and unresolved issues

Targeted refinement of 53 archived boards and three new corridor variants.
The header board still has 14 inherited DRC errors and no eligible winner.
Zero open connections across 56 boards. The historical interval frontier
kept 39/39 eligible designs and admitted all three new variants. The extra
four-axis projection retained 27. Earlier geometry, DRC and grid receipts
were reused where available. New returns received fresh checks. The
independent vector comparison reads raw observations and recomputes
dominance. Run compare19n12.py on the extracted campaign directory for
phase and sensitive-direction audits. The reciprocity helper checks swapped
sheet ports, direct displacement-current injection and a Gaussian-transform
representation of the regularized magnetic kernel.

At 0.24 mm a half-cell shift changed the new XT30 design from 8.92 to
2.90 mV. Do not rank these designs on a single apparent cancellation null.
On the 24 layouts common to all native levels, median absolute relative
difference in fundamental transfer magnitude against the 0.24 mm coupled
raster was 37%, 24%, 38% at 0.56, 0.40, 0.30 mm. Neither formulation is
ground truth. The checks on fixed current patterns establish arithmetic
consistency, not absolute field accuracy. The next accuracy work is to
separate changing electric coupling from magnetic smoothing, solve
horizontal inductive redistribution on polygon currents, and validate
complete board transfers against independent measurements.

### M19n.13 — Coupled polygon finalist decisions

The population promotion path keeps the existing stress, edge and grid-phase
screens and the entire interval archive. The balanced, screen-quiet, lowest
copper loss and representative layouts enter a further comparison if a common
pickup observation exists. This is a shortlist, not a global optimum. The
old quiet proposal is visible as screen_quiet. A non-null sensitive.quiet
now requires beating every other shortlisted candidate on fundamental pickup.
See sensitive.coupled for individual pairs, unresolved alternatives, partial
runs and explicit failure reasons. No deletion or automatic change to the
multiobjective representative follows from this test.

1. Solve divergence-conforming currents on copper polygons and plated walls.
   Include resistive, magnetic, proximity and two-terminal circuit feedback
   in the same constrained problem. Factor the local problem and apply
   projected GMRES. Check original equations, KCL, power, magnetic energy and
   reciprocity. Pad currents follow contact overlap, not a package field model.
2. Compute switch Maxwell columns by a surface charge solve on both outer
   copper faces. Use the slab/air image series and check column signs. The
   electrostatic contribution is first-order through the circuit adjoint.
3. Use thickness-integrated near magnetic interactions and analytic self
   terms. Cubic projection and padded FFT accelerate distant interactions.
   Profiling two fine extractions put 73 of 156 seconds in convolution.
   Fuse electric translations, use bipartite connectivity for wide contacts
   and reuse the magnetic residual for the energy check.
4. Run tools/research/converter/compare19n13.py with NGSPICE set to an
   executable for the external filament circuit. Call spice_pair(exe,n)
   for n in (1,8,32). With 32 parallel filaments per strip at 500 kHz,
   errors at 0.4/0.2/0.1 mm fell from 0.707 to 0.373 to 0.098% for input Z
   and 0.315 to 0.146 to 0.020% for loaded transfer. The SPICE deck uses
   separate rectangular cross-section integrals. A single filament missed
   redistribution. Analytic strip L and disk C errors reached 0.089% and
   0.202%. Dense null-space checks on paired tracks, plane, oblique slot and
   via at three meshes differed by at most 0.069% in loop Z and 0.062% in
   current norm. These share near integration. A spectral slab check
   separately tests the dielectric image series.
5. For each matched source and victim take observed extrema enlarged by
   the largest adjacent change. Check 0.44 mm against 1.00/0.72/0.52 mm
   before including it. Require separated worst-port envelopes plus
   agreement in direction with the independent stress screen. These are
   empirical margins. They do not prove a continuum error bound.

Run replay(baseline, folder) with pathlib paths to the M19n.12 board archive
and a fresh output directory, then audit(folder, baseline) to rescore.
Nine existing layouts across three families, including the humans, gave
seven separated pairs out of nine. The two close generated pairs stayed
unresolved. All nine fourth levels and three additional 0.38 mm checks on
the screen-quiet proposals were inside the empirical envelopes. Last regular
mesh changes were 1.10% median and 3.10% maximum. Changing the far spacing
from 0.26 to 0.19 times the 0.52 mm mesh changed pickup at most 0.0018%.
Median four-level extraction time was 177 seconds/layout with concurrent
WSL jobs. This belongs in finalist verification.

Scope and TODOs

- The two-sided low-frequency model assumes electrically small structures,
  thickness within one skin depth, ideal dielectric slab, no barrel charge,
  distributed pad injection and approximate symmetric through-thickness loss.
  Do not use for RF, transient immunity, EMI compliance or absolute limits.
- On these nine boards the older 0.24 mm raster fundamental transfer magnitude
  differed by median 49% relative to polygon Z. That excludes electric pickup.
  Compare matched contacts and component models with measured multiport data
  before trusting absolute levels. Also refine via outlines, finite dielectric
  edges and package contacts independently of triangle span.
- Extend to multilayer media, coupled displacement feedback, full stress
  corners and local error indicators. Re-evaluate shortlist coverage before
  using any of these results for pruning during evolution.

### M19n.14 — Field-guided evolution and local extraction

Population evolution now alternates the existing acquisition policy with a
field comparison of routed parents. It measures the switching source and
receiver on the actual refilled board. The screen blends physical contact
activity with existing path weights for the specialist's placement and route
proposals. It carries these weights into recovery. Under --refine, a new
operator also scales the return and supply pour growth along each route by
local field activity. This does not impose minimum widths or ban transitions.
All proposals still pass the host checks.

The initial 1.2 mm experiment marked the largest integrated contributions.
It sometimes subdivided already tiny contact triangles. The revised 1 mm
screen marks by squared face diameter times normalized source and adjoint
sheet dissipation, overlap and charge. Bulk marking uses 55% of indicator
mass, a work parameter, not an electrical requirement. Rebuild the pad
contacts and global electrical system after conforming subdivision. The
difference between the two estimates penalizes an apparently good parent.
Keep the acquisition parent when estimates overlap. Neither screen can
delete a layout. A surviving field nominee also goes through the original
stress, phase and four-level cold polygon checks before a quiet recommendation.

NearCache holds one predecessor. Match exact ordered prism vertices and
thickness. Reuse physical integrals across lattice shifts, corrected pairs
only in identical frames. Refresh connections, circuit, dielectric response,
ports and distant interactions. Sparse contact and field receipts are scoped
to a search and output digest. A failed solve records an unavailable status.
Do not use an old field response for a different circuit.

#### Experiment and limits

Three pairs of archived finalists, 12 menu trials, seed 1471, 180 requested
host seconds, one placement attempt per family and a separate field pour
mutation from existing parents. No retry in this experiment. Two fresh
placements fell back to ordinary boards and were excluded. All three new
pour variants and the new XT30 placement passed independent pad, trace,
fill, envelope, refill DRC and connectivity checks. Replaying the updated
1 mm placement menu selected the same XT30 parent and reproduced the
delivered specialist module. The full host was routed during the pilot.

Run compare19n14.py with the trial root (generation and field child member
directories), M19n.12 family archive, M19n.13 family archive and empty output
folder. Use render19n14.py with the M19n.12 family archive and output folder.
The audit checks the previous 42 interval designs plus four additions with
fresh 0.32/0.24 mm objectives for the new boards. All previous points were
retained both on the full axes and in the 19-point loss/loop/peak projection.
Only the XT30 placement added to that projection. The XT30 fundamental fell
from 543 to 370 microvolts versus the old low-pickup layout. The raster peak
estimate rose from 38 to 62 mV. Keep both. The extra pours had no resolved
fundamental benefit.

On ten layouts the local screen differed from the 0.44 mm reference by
median 1.46%, maximum 9.96%. All ten fourth meshes fell inside the prior
empirical envelopes. Five separated comparisons and no direction errors,
all five from XT30. This is a small validation set. Reuse across local
subdivision was 91% of near pairs. Cold and incremental checks of the four
new layouts agreed to within 4e-8 relative across transfer, electric term,
pickup and normalized capacitance columns. The XT30 parent/return mutation
round trip took 32.9 versus 39.9 CPU seconds for the two extractions, after
warmup. The profiled seven adaptive solves spent 95.5 of 205.5 seconds in
convolution. Cache reuse cannot eliminate the global solve.

TODO — improve retention through placement and escape negotiation, target
actual copper changes on saturated planes, test more families and seeds,
and verify switching-edge sensitivity separately from fundamental coupling.
The preceding model and hardware limitations still apply.

### M19n.15 — Specialist continuity and switching-edge verification

* Offer the verified parent at its actual pose alongside fresh specialist options. Check board digest, geometry and host feasibility again. Account for displaced routing in guided pose selection. Reject ordinary fallback as evidence of specialist success.
* Alternate fundamental pickup, edge pickup and fractional regret in local search. Audit finalists at four raster origins. Require separated uncertainty intervals for decisive comparisons and retain the archive.
* Detect same-net, same-layer coverage with holes before adding zones. Preserve via opportunities. Reject ineffective refills when no stitches changed. Five of 28 replayed polygons were redundant. Refill changes varied from 0.0055 to 8.25 mm².
* Replace padded vertical FFTs with exact occupied-height interactions. First use real spectra of even kernels, then batch transforms and exploit symmetric layer pairs. Keep Green(reduced=False) as a control. Kernel spectral storage fell to one quarter on these cases.
* Reuse frozen M19n.14 menus for paired placement and routing on terminal-block buck, XT30 buck and display boost, seeds 1733 and 1879. Run campaign19n15.py against the matching source for each arm, check19n15.py for independent geometry/refill and 0.32/0.24 mm solves, compare19n15.py for exhaustive dominance, operators19n15.py for matched kernels, verify19n15.py on finalist .fills files for refinement, and render19n15.py for comparisons. This isolates host integration. It does not measure a complete multi-generation search.

| Metric | M19n.14 | M19n.15 |
| --- | ---: | ---: |
| Specialist retained | 3/6 | 5/6 |
| Retained and clean | 2/6 | 4/6 |
| Summed wall seconds | 830 | 1075 |
| Median wall seconds | 111 | 202 |

Each requested 90 seconds plus finalization and fallback. Cold compilation and concurrent jobs affect elapsed time. The boost had no matched winner. One new result had 32 opens and the other fell back. The extra single-offer retry (retry19n15.py) is excluded from every matched statistic.

On four archived geometries, summed median operator CPU fell from 0.556 to 0.295 s and paired 1 mm solve CPU from 72.32 to 55.74 s. Relative action differences below 2.24e-16 and maximum paired transfer difference 9.67e-8. Across 16 archived mesh comparisons the first reduced implementation differed by at most 0.0138% in worst pickup. All four clean new boards passed the 0.44 mm holdout after 1/0.72/0.52 mm refinement. These tests assess numerical consistency of the two-layer model. They do not establish hardware accuracy. XT30 seed 1733 raw edge ranges improved from 60.57–67.01 to 54.33–59.72 mV, with overlapping padded bounds.

Exhaustive replay retained 46/46 archived layouts on interval objectives (all 52 survived, weak discrimination). On nominal copper loss, loop inductance and peak pickup, 20/20 prior points survived and four joined, two from each arm. Preserve older designs for quieter operation. Next measure complete evolution with warm caches, more hosts and adaptive recovery after loss of specialist geometry.

### M19n.16 — Host negotiation, recovery and paired evolutionary acceptance

When a routed offspring loses the specialist or fails connectivity, re-offer the verified parent as one complete set of actual poses, including unchanged cells, with one host repair pass. Keep inherited DRC witnesses separate. Preserve alternate-interface recovery if the reserve fails and search continues. Reserve direct corridors around the largest observed bend per host net and feed open endpoint pairs back to later proposals. These are soft placement costs. Continue to re-legalize every pose.

Store adaptive field screens by board digest, model source, project rules, intent and evidence with a checked payload. Never reuse screening receipts for promotion. The first profile identified repeated JSON encoding on restore. Compact atomic writes reduced summed restore CPU on three parent boards from 0.841 to 0.180 seconds. Fresh extraction was 217 and 322 CPU seconds respectively under different concurrent loads. Estimates agreed exactly. This saving applies to repeated geometry only.

For overlapping peak pickup intervals, repeat the signed four-origin sweep at 0.18 mm and retain the union of envelopes. Block strict joint noise ordering when spread grows or a sample escapes the earlier bounds. In the XT30 seed 2017 comparison the 0.24 mm estimates were 53.88 and 56.05 mV. Finer samples escaped both original envelopes. Report unresolved. The post-run instability veto was regression-tested separately. It does not change the generation receipts.

#### Acceptance experiment

Use campaign19n16.py with each version on its own import path. Start both arms from the same routed parent per host (M19n.14 generation parent for buck5, buck6 and boost5, n7 in the M19n.8 workspace for boost4). Use seeds 2017 and 2111, 12 specialist trials per menu, two fresh 75 s routing slots per run including retries. The first mutation can seed the second. Use separate work directories, copy the matching original human and anchored input boards to work/sources/<family>/, then run check19n16.py per family with work/checked as output. compare19n16.py takes work, run receipts, M19n.12, M19n.14 and M19n.15 archives. Run verify19n16.py on exported .fills for cold mesh and full convolution controls or with edge for matched grid-origin sweeps. render19n16.py uses the M19n.12 archive and checked outputs.

| All four boards, two seeds | M19n.15 | M19n.16 |
| --- | ---: | ---: |
| Mechanical feasibility, 2D | 16/16 | 16/16 |
| Independently retained specialist | 15/16 | 15/16 |
| Retained, connected and DRC clean | 7/16 | 7/16 |
| Successful board/seed runs | 4/8 | 4/8 |
| At matched router CPU or counted work | 3/8 | 3/8 |
| At matched elapsed cutoff | 4/8 | 4/8 |
| Charged routing seconds | 1755 | 1768 |
| Summed routing CPU seconds | 5045 | 5439 |
| Summed search CPU seconds | 7137 | 7650 |
| Summed wall seconds | 7754 | 8153 |

Replayed the completed slot prefixes at the smaller per-pair measured budget on each axis. Wall time includes finalization and concurrent compilation. CPU includes child processes. Equal requested budgets did not produce equal actual costs. Neither fresh boost qualified. Boost4 had 14 DRC errors in every result including 11 edge clearances. The display boost reserve had 33 opens on both seeds. The XT30 reserve recovered a one-open design on seed 2111.

Across 14 clean layouts, 0.32 to 0.24 mm median absolute relative changes were 2.57% copper loss, 3.82% loop L and 10.91% peak pickup. Among 42 non-tied within-family comparisons the meshes agreed on 36, 25 and 33 directions respectively. Avoid pruning on these raw estimates. Replaying the 52 archived layouts and all 14 deliveries independently retained 52/52 prior interval members and all 65 exact full-axis survivors. The full interval front retained all 66 and is weakly discriminating. On nominal loss, loop L and peak pickup, 22/24 archived points survived and four joined. The old-arm terminal-block winner strictly improved all three axes over both displaced points. The 3.62 mW XT30 delivery exposed 564–579 mV of modeled feedback pickup. Retain the low-loss extreme without recommending it as a balanced solution.

TODO: test host rerouting with explicit corridor capacity at the actual failed escapes before freezing a reserve, preserve multiple successful host routing neighborhoods, isolate compilation from routing budgets, and improve mesh-origin stability of close rankings. Broaden the library sample beyond these two buck and two boost hosts. No hardware correlation or production signoff is implied.

Cold validation on five deliveries compared accelerated and full vertical convolution at 1 mm. Maximum relative transfer difference was 4.48e-9 or less. Four passed the independent 0.44 mm holdout after 1, 0.72 and 0.52 mm solves. The M19n.15 seed 2111 terminal-block design missed its predicted upper limit of 138.71 µV at 138.90 µV. An additional 0.38 mm solve gave 138.23 µV. Keep the failed holdout visible. These are numerical checks of the same physical model, not measured errors.

### M19n.17 — Host channel capacity and reuse of verified routing

**Design basis.** The [Haslam estimator retrospective](../placement/haslam-routability-estimators.md), [channel trials](../placement/placement-routability-2611.md), [routing dead ends](../routing/haslam-routing-dead-ends.md) and [restart experiments](../routing/haslam-restart-portfolio.md) caution against hard corridors, unconditional density penalties and longer runs of one routing order. [Network-flow PCB escape routing](https://ajba.um.edu.my/index.php/MJCS/article/view/7006) motivates counting discrete lanes. [PathFinder](https://www.sciencedirect.com/science/article/pii/B9780123705228500248) informs the use of observed conflicts as future costs. [OpenROAD placement](https://openroad.readthedocs.io/en/latest/main/openroad/gpl/README.html) and [incremental routing](https://github.com/The-OpenROAD-Project/OpenROAD/blob/master/src/grt/README.md?plain=1) motivate adjusting placement in response to demand and limiting rerouting to changed connections. [NASA grid-convergence guidance](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html) motivates keeping the refinement history. The intervals used here are empirical. No asymptotic order or rigorous confidence level is assumed.

1. Probe horizontal and vertical cuts through host demands before legalization. Count whole tracks in each remaining front-side gap and charge the incremental deficit from a proposed envelope. This bounding-box heuristic can miss irregular outlines, rear routes and multilayer detours. Exact legality and delivered KiCad copper remain authoritative.
2. Feed signal detours, escape and bus demand into pose scoring and vary the specialist packing envelope with pressure. Recompute track widths, routes and field scores on each variant. Preserve unconstrained variants and allow both families in the legalization menu.
3. Reuse complete fixed-to-fixed signal nets from a verified parent. Exclude moving endpoints, changed terminals, existing metal, power cells, zones and unsupported via spans. Carry the tracks and via barrels through host routing with input locks and independently compare delivered geometry. The display boost exercised 21 nets with 160 tracks and 28 vias. No human routing was supplied to the search.
4. Retain all observed mesh excursions on loop inductance, loss and peak pickup. Refine contenders and flag failed holdouts. A failure prevents the candidate eliminating or being eliminated by another in conservative promotion. The final holdout guard was tested separately from generation.
5. Mix guided and unmodified proposals under one host selection, with retained parent and alternate recovery strategies. Use two fresh routing slots per search, charging recovery to the same allowance.

**Iterations.** Profiling isolated repeated polygon intersections. Skip a translation only when a disk inside both regions proves more overlap than the existing legality tolerance. The original check still runs for all other candidates. Replay of four boards in both scoring modes returned identical poses and costs. An interrupted boost evolution exposed a via land touching two same-net ground terminals. Combine ideal contact nodes, accumulate current and preserve barrel drops and the injected-current moments. A unit control against a single equivalent electrode verifies conservation. Restart the entire affected board/seed from the frozen parent. Discard the interrupted job from all totals.

**Reproduction.** Use campaign19n16.py with arm m17, the M19n.16 source directories, 2017 and 2111 and the same KiCad-enabled environment. Run check19n17.py per board with the M19n.16 source references. collect19n17.py links the three immutable run trees into a fresh analysis directory and accepts an explicit completed replacement directory for an interrupted job. compare19n17.py consumes that tree, its receipts, the M19n.12, .14 and .15 archives and M19n.16 results.json. Use profile19n17.py to profile proposal scoring, verify19n16.py for four meshes, full-convolution and grid-offset controls, verify19n17.py for extra .18 and .14 mm solves, and render19n17.py for the nominal three-axis compromise per arm.

**Acceptance.** Four library hosts, seeds 2017 and 2111. Two 75 s requested routing slots including any retry. Reused recorded M19n.15 and M19n.16 runs from the same input boards and parents. The new arm ran fresh. Replayed only completed slots up to the smallest per-board/seed cumulative allowance across all three arms for each matched measure. This makes the cutoffs different from the earlier two-arm comparison. Setup, contention, compilation and fallback differ across runs. These are not simultaneous hardware-normalized timings.

| Metric | M19n.15 | M19n.16 | M19n.17 |
| --- | ---: | ---: | ---: |
| 2D mechanical checks | 16/16 | 16/16 | 16/16 |
| Physical specialist retention | 15/16 | 15/16 | 12/16 |
| Clean retained layouts | 7/16 | 7/16 | 8/16 |
| Successful board/seed pairs | 4/8 | 4/8 | 5/8 |
| At matched counted router work | 3/8 | 3/8 | 5/8 |
| At matched routing CPU | 3/8 | 1/8 | 5/8 |
| At matched elapsed cutoff | 3/8 | 2/8 | 5/8 |
| Counted routing seconds | 1755 | 1768 | 1770 |
| Routing CPU seconds | 5045 | 5439 | 4000 |
| Whole search CPU seconds | 7137 | 7650 | 5795 |
| Summed elapsed seconds | 7754 | 8153 | 6060 |

The first display boost run on seed 2017 closed all connections. Its next generation and both attempts on seed 2111 each left one open. All four independently retained every imported signal item. The other boost host retained the specialist once in four tries and had 14 errors each time. One XT30 result was ordinary fallback. Keep the older approaches available. The two-seed sample cannot establish a general speedup or yield gain.

A cold re-evaluation of one older result per control reproduced every measured objective at 0.32 and 0.24 mm. Across all 22 clean layouts, the two meshes agreed on 92/101 copper loss, 80/100 loop inductance and 91/101 pickup directions among non-tied within-family pairs. Median absolute changes relative to the finer grid were 2.96%, 3.86% and 6.54% respectively. All 66 archived interval members survived. Full-axis interval dominance retained all 74 candidates, including all 73 exact survivors. The more discriminating nominal loss/loop/peak projection retained 25/26 prior points. Five new points joined. The new boost strictly dominated the displaced archived multi point on all three. The grid spread on boost pickup warrants caution.

The combined contact and stage test run passed 425 tests with two skips. Separate proposal profiles summed to 3.416 and 1.694 CPU seconds before and after disk rejection. Future work should measure more independent placements, regain specialist retention on edge-constrained hosts, use actual clearance-aware multilayer cut capacities, and identify the single remaining congestion conflict without freezing every inherited route. Preserve quieter earlier layouts. These checks do not establish hardware accuracy.

On five new layouts the maximum relative 1 mm reduced-versus-full convolution discrepancy was 1.81e-8. All five fundamental pickup holdouts at 0.44 mm passed. Separate 0.14 mm host checks after 0.32/0.24/0.18 mm passed 5/5 loss, 5/5 inductance and 4/5 peak pickup envelopes. Only 2/15 series contracted at every step. Do not infer asymptotic convergence or reliable near-tie rankings from envelope coverage.

### M19n.18 — Targeted routing freedom and verified plane bridges

**Mechanism.** A failed connection becomes a pair of host endpoints. Intersect direct and dogleg escapes with the replayable copper by layer, then release the smallest nonempty set of conflicting anchored nets among those probes. The unit of release is a complete automatically inherited net. User locks and specialist copper stay outside this set. This is a local heuristic. A zone witness can be a poor endpoint, and a minimum over probes is not a global minimum cut.

Before invoking ordinary fallback on an otherwise error-free staged layout, try a through stitch at overlapping copper or a short two-via strap across split filled islands. Sample the inside offset of exterior and hole boundaries, check the landing rules, filter tracks against foreign copper and accept only fewer opens with zero KiCad errors after refill. Retain the default-flow comparison and run an independent final check. The initial overlap-only experiment closed 0/3 archived display opens. Sampling the exact island boundary also failed clearance. Moving inside and testing pairs closed 3/3. Replaying selective unlock separately identified one of 21 inherited display nets in each case. Profiled bridge replay took 24.4 s, including 18.3 s for two KiCad checks. Prechecking already tied islands still took two checks on this witness. The 19.7 s repeat does not establish a speedup.

Use per-layer obstacle estimates, class pitch, landing costs and the original legalizer. Charge corridor overlap against each affected part during continuous moves and rotation. Recompute congestion from every routed parent. Offer additional variants after ordinary fallback, and let a retained parent with errors propose geometry again under fresh checks. It cannot import locked routing or qualify as a winner with those errors. All six dispatch inputs had no pre-existing zones. The whole-layer ground reservation added in follow-up is covered by a four-layer regression only. Via and cut estimates are proposals, not a multilayer connectivity proof.

**Numerics.** Challenge oscillating or noncontracting contested axes with a half-cell shifted 0.14 mm solve during promotion. Widen bounds and veto unsupported evictions. Persist full fundamental field levels individually using source, model, rules, intent, evidence and ordered fill digests. Recompute damaged or missing levels. The campaign uses the search path and separate cold verification. The certification cache and shifted promotion gate were tested separately and receive no credit in search timings.

**Protocol.** Run hosts19n18.py against the M19n.14 parent tree to prepare wide (reversed terminals) and shift (3 mm header displacement). Their identity references contain the new anchor coordinates, with no historical human score. Both cold starts used ordinary fallback. Use campaign19n16.py with m17 and m18, seeds 2017 and 2111, two requested 75 s routing slots including retries. Reuse the four prior M19n.17 archived pairs and run both new briefs under both versions. One premature launch before a parent was ready produced no slot and was restarted from that parent. Run check19n17.py with --m18 for the new arm, verify19n18.py on eligible fills, then compare19n18.py with work, M19n.17 merged tree, receipts, M19n.12, .14 and .15 archives and render19n18.py with the sources and export directories.

Requested seconds are a planning input, not a hard runtime cap. For each board and seed, use the smaller accumulated router CPU of the two searches, counting only complete slots available by that bound. Repeat with charged routing work and with elapsed search time. Router CPU excludes offer generation and separate audit. CPU time, contention, caching and the order of completions matter. A 2-slot prefix comparison is coarse and two seeds do not establish statistical significance.

| Measure | M19n.17 | M19n.18 |
|---|---:|---:|
| Successful searches at matched router CPU | 5/12 | 6/12 |
| Successful searches at matched charged work | 5/12 | 6/12 |
| Successful searches at matched elapsed time | 5/12 | 5/12 |
| Completed slots at matched router CPU | 22 | 10 |
| Eligible layouts at matched router CPU | 8 | 7 |
| Full two-slot successes | 5/12 | 8/12 |
| Specialist geometry witnessed | 16/24 | 18/24 |
| Feasible 2D envelopes | 23/24 | 24/24 |
| Eligible after independent checks | 8/24 | 13/24 |
| Total router CPU seconds | 6248 | 8663 |
| Total search CPU seconds | 8261 | 11962 |
| Summed elapsed search seconds | 8884 | 13337 |

The broad menu is costly. Retain the M19n.17 alternatives. The M19n.18 shifted-header success, display closure and recovered terminal layouts merit keeping. The XT30 matched comparison favors M19n.17. The reversed terminals produced ordinary fallback in both versions. The other boost has inherited errors and supplies no eligible finalist. These are normalized layout probes. No new compliance, component qualification or hardware claims.

**Independent checks.** The KiCad refill and geometry witnesses count only physical specialist retention, full connectivity, clean DRC, 2D feasibility and complete electrical coverage as eligible. Three of four display boosts closed with a two-via strap. All 188 inherited signal items were present in each successful display layout. Without the two-slot cutoff, the terminal-block buck reached 8.054 mW in slot two. At the matched router CPU cutoff its M19n.18 representative measured 8.529 mW versus 8.346 mW on M19n.17. Both boards have substantial remaining uncertainty in noise. The shifted-header compromise was 3.404 mW, 0.813 nH and 42.15 mV at 0.24 mm. Do not compare probe magnitudes across hosts.

The archive test retained 74/74 prior interval survivors and all 86 exact full-axis survivors in 87 retained records. This weak filtering is deliberate. On the nominal three-axis projection, five of 30 former frontier members were displaced and six joined. On the 13 new clean layouts alone, the seven-point 0.24 mm projection shared six points with the seven-point 0.14 mm projection. Discarding all coarse losers would have lost a terminal-block option. verify19n18.py --summary recomputes convergence.json.

All 13 new eligible layouts passed the independent 0.44 mm fundamental pickup holdout after 1.0, 0.72 and 0.52 mm levels. Maximum relative reduced versus full vertical convolution difference was 1.113e-7 on the 1 mm control. All four levels replayed exactly per layout, median 2.9 ms for the populated cache. This does not accelerate a cold solve. For host grids 0.32, 0.24, 0.18 and 0.14 mm, 13/13 loss, 12/13 inductance and 10/13 peak pickup holdouts landed inside their empirical envelopes. Strict contraction occurred in 8, 0 and 3 series respectively. Median absolute 0.24 to 0.14 change relative to the finest value was 1.06%, 3.02% and 9.32%. Within-board ordering across those two grids agreed on 15/15 loss and peak pairs. Inductance agreed on ten pairs, reversed on three and tied on two. Cross-version display peak ordering reversed on the intermediate 0.18 mm grid. The fine-grid XT30 control confirmed the prior winner on all three axes.

**Limitations and next work.** Fix offer legalization for changed terminal positions, preserve and reuse the inexpensive prior search option, model nonrectangular return cuts and challenge near-ties before discarding options. Investigate the persistent peer-pour open on XT30 and inherited errors on the second boost separately. No production release or universal convergence claim. The broad stage, joint and contact run had 504 passes, two skips and two failures from a synthetic no-file fixture and a flattened test checkout. After supplying the actual fixture paths and matching checkout structure, the targeted rerun passed 27 tests including both failures. Follow-up changes include atomic bridge publication, bypassing already tied island pairs, safe resume if every inherited net was released, reuse of cut data over rotations and intact reference reservation. The timing campaign predates these follow-ups.

### M19n.19 — Shared placement population and incremental copper search

**Architecture.** Evolution now uses a content-addressed pool of host-guided and ordinary proposals. The pool rejects mismatched input fingerprints, terminal bindings and changed offers. A menu with no interface turns gets a larger geometric search before a full route. Both previous menu strategies can participate, with one search and one physical incumbent. The previous results remain available through population import. Stable footprints, existing PCB tracks and user locks survive local trials. A full route still competes on the next turn.

For an eligible two-layer host, measure unsupported rail length against the refilled ground on the opposite face. Explore return coverage, current-loop envelopes, independent-sided rail growth, paired via captures and stitching. Protect sensitive traces and switch nodes during rail growth. Rank candidates with the existing electrical evaluation. Reject additional opens, new errors, lost module copper and ineffective patches. Fall back to whole-board placement on ineligible or unsuccessful local edits. Coplanar bridge proposals use the shortest line between distinct filled regions, followed by the original cross-layer alternatives and KiCad recheck. These are proposals. A direct line can still encounter a pad, rule area or clearance, and a failed attempt confers no connectivity credit.

**Iterations.** The initial plane-only strategy could spend an iteration on small refill changes. Replace the first proposal with growth and real parallel contacts. On seed 2017 the three control parents yielded 6, 4 and 1 new vias on display, terminal and XT30. Independent 0.24 mm copper loss changed from 0.958 to 0.716 mW, 6.261 to 5.901 mW and 7.330 to 6.851 mW respectively between these two local strategies. A second seed combines growth and reference coverage. The earlier parent remains selectable regardless of the trial outcome.

On the original three-variant infeasible menu, cProfile measured 100,620 feed evaluations. Bound translation by the rotated extent before building feed trees. Reuse the pose list across feed modes and cache up to 4096 feed trees per immutable StagePose. The profiled replay dropped from 52.9 to 23.6 seconds with the same empty legal set. Expanded menus closed the previously unsuccessful reversed-terminal host. The first implementation of the convergence gate could eliminate a candidate on apparently well-separated coarse values. Confirm both endpoints of every proposed elimination and record the witnesses. Reversals and overlapping bounds remain explicit. A failed holdout cannot displace another candidate.

**Reproduction and limits.** Use campaign19n19.py with the same input trees as M19n.18, arm m19, seeds 2017 and 2111, two route slots per search and 75 requested seconds per slot. Use check19n17.py --m19 on the delivered files. Run verify19n18.py on eligible fills and summarize with arm m19. compare19n19.py takes the new campaign, prior M19n.18 merged tree, new receipts and the M19n.12, .14 and .15 archives. Use render19n18.render with all three arm names. The new campaign includes fresh runs of the three clean-parent cases after the growth iteration. The other three hosts use the initial shared search, since their seeds lacked clean specialist parents. Those runs predate the pose acceleration. Earlier arms use the archived paired runs. No hand-edited layout or inherited unmodified board counts as an offspring.

The matched comparison truncates completed results at the smallest router CPU total for each host and seed across all three versions. Elapsed time and charged routing work are separate checks. Local slot CPU includes its preflight and DRC. The global router reports its own budget ledger, excluding offer generation and post-route scoring. Full-run CPU includes those costs. Concurrent jobs, cache warmup, different fallback paths and granularity of the two slots affect these comparisons. A local child is an incremental improvement opportunity on a previously routed design. Fresh specialist placement from scratch is a separate capability. The two connector changes are variants of library boards.

| Outcome | M19n.17 | M19n.18 | M19n.19 |
| --- | ---: | ---: | ---: |
| Successful searches at matched router CPU out of 12 | 5 | 5 | 9 |
| At matched charged work | 4 | 5 | 8 |
| At matched elapsed time | 5 | 5 | 8 |
| Eligible layouts / completed slots at matched router CPU | 8/19 | 6/9 | 11/14 |
| Successful searches after both slots | 5 | 8 | 10 |
| Mechanically clear in 2D out of 24 | 23 | 24 | 24 |
| Retained specialist layouts | 16 | 18 | 22 |
| Eligible layouts after both slots | 8 | 13 | 18 |
| Total search CPU seconds | 8261 | 11962 | 10569 |
| Total elapsed seconds summed across searches | 8884 | 13337 | 12437 |
| Search CPU seconds per eligible delivery | 1033 | 920 | 587 |

Each eligible delivery passes independent board reload, specialist retention, 2D envelope and electrical coverage checks, with no KiCad errors or opens. Counts include repeat outcomes across seeds. Six of six local edits and 12 of 18 global attempts were eligible. At matched CPU, incremental edits succeeded in six searches and global routes in four with one shared success. This supports using the hybrid on these hosts. It does not establish superior placement from scratch or lower absolute latency than M19n.17. One boost host remained blocked by existing violations. Two M19n.19 slots had an open and were excluded. A clean ordinary fallback also received no credit. The reversed-terminal variant succeeded on both seeds at full budget, once at matched CPU. The two-seed sample is too small to establish a population-wide success rate.

The combined historical interval archive retained 87/87 earlier entries and covered 104/104 nominal full-axis nondominated entries with 105 survivors. This is deliberately weak pruning. On the three nominal axes at 0.24 mm, seven alternatives entered and one was dominated, from 31 to 37. Replay compare19n19.py --challenge on the checked directory with a verify19n17.py probe per eligible board to test the production promotion rule on aligned grids against a separate exhaustive comparison. This three-axis replay omits optional grid shifts and secondary axes.

All 39 eligible boards have 0.32, 0.24, 0.18 and 0.14 mm host evaluations. At 0.14 mm, 20 were nondominated in the three-axis comparison, including four absent from the 0.24 mm front. Promotion kept 35/39, covering 20/20. At matched CPU it kept 22/25, covering 17/17. For the 18 new layouts the median absolute change from 0.24 to 0.14 mm relative to the finest value was 1.43% in copper loss, 4.02% in loop inductance and 12.64% in peak pickup. Holdouts passed 18, 14 and 16 times respectively. Only 4, 2 and 6 sequences contracted. Of 24 within-host comparisons the order flipped 2, 6 and 6 times, with two inductance ties. Avoid relying on fine distinctions.

A separate polygon ladder at spans 1, 0.72, 0.52 and 0.44 passed 17/18 holdouts. The shifted-header seed 2017 p0 escaped. Across the 18 coarsest polygon solves the maximum reduced versus full vertical relative discrepancy in risk, transfer impedance or electric response was 2.35e-7 or less. Four-level replay reproduced the physical fields exactly, median 4.62 ms. Setup and duration differ across duplicate cold solves. These are numerical consistency checks within shared physics, with no independent experimental calibration.

**Matched examples at 0.14 mm.** Render annotations and campaign.csv use 0.24 mm. Values below use the corresponding probe files.

| Host and selection | Copper mW | Loop nH | Peak pickup mV |
| --- | ---: | ---: | ---: |
| Display .19 low loss | 0.711 | 0.807 | 1.81 |
| Display .18 quiet | 0.915 | 0.808 | 0.369 |
| Terminal buck .19 | 5.311 | 6.697 | 0.675 |
| Terminal buck .17 | 8.262 | 2.910 | 6.482 |
| XT30 .19 | 6.602 | 0.973 | 28.52 |
| XT30 .17 | 4.885 | 0.738 | 148.1 |
| Shifted headers .18 | 3.478 | 0.740 | 37.85 |
| Shifted headers .19 | 3.001 | 1.623 | 733.4 |
| Reversed terminals .19 | 20.57 | 4.592 | 19.38 |

Prefer the earlier shifted-header option for pickup. Its challenger missed the pickup holdout. The reversed-terminal solution still has long rails and missed its inductance holdout. A clean DRC does not qualify a board for production. After benchmarking, separate the coplanar attempt count from the pre-existing cross-layer allowance so fragmented fills cannot exhaust the via budget. A forced-failure regression covers this safeguard. The performance numbers precede that guard.

**Remaining work.** Validate new layouts from cold starts separately from warm improvements on more independent hosts. Instrument per-member end-to-end CPU including preparation and scoring. Generalize local edits to multiple references, arcs and internal planes. Address inherited rule failures at import. Resolve mesh-sensitive pickup with independent measurements, and test tighter interval pruning against the saved fine meshes before increasing selection pressure.

### M19n.20 — Cold starts, joint copper search and mesh checks

**Changes in the shared production path**

1. Before the first cold route, pool the original proposals and expanded offers for constrained interfaces. Deduplicate by content. Rank supply and return access using pad locations and projected obstructions while keeping the original host poses available. Locked geometry remains fixed.
2. Let power rails and return copper compete on the same board. Explore rail-first, compact loop and shield-first proposals alongside earlier growth, stitch and full-plane moves. Account for both flanks of a conductor, arcs, switching nodes and sensitive nets. Later local steps can scale growth from the parent's polygon field. Preserve terminal groups when trimming fills, allowing real plated bypasses. KiCad refills and checks decide acceptance.
3. Select references per return domain and routed layer from actual layer separations and occupied area. Use the outer pair and through barrels for the specialist's initial module routing canvas. Rebind to the original stack for host routing and extraction. Polygon geometry includes inner foils and the actual barrel spans. Buried sheet charges use their true heights in an air / slab / air Green function. A series-equivalent permittivity approximates heterogeneous laminate. Magnetic far interactions still interpolate vertically. This is not a stratified full-wave solve.
4. Reuse a local preflight only while board, rule sidecars and the report match their digests. Measure cumulative process and child CPU through each scored delivery. Keep independent acceptance uncached. Record immutable interface errors separately without reducing the benchmark denominator.
5. Challenge mesh-sensitive pickup using half-cell shifts in x, y and both axes. A missed phase holdout blocks elimination in either direction. Preserve the observed spread and possible nulls. Treat the intervals as empirical diagnostics. They have no guaranteed coverage away from the sampled meshes.

**Iterations and profiling.** Protecting entire refillable zones starved the rails. An early display test at 0.42 mm gave 1.015 mW against 0.756 mW. Changing the order alone left the underlying obstruction in place. Distinguishing foreign or locked regions from refillable same-domain copper brought this pilot to 0.569 mW. The first full trial then exposed a +24 V feed severed on the back of the terminal buck. Its first two refills left an open. The new guard compares connected terminal groups through traces, lands, fills and plated transitions. It reserves endangered copper before refill. We repeated all nine searches that attempted local copper, regardless of outcome. Other searches could not encounter this change. Reuse supplementary measurements only for byte-identical boards.

Alternating two repeats per version on the same parents and seed 2309, local proposal plus scoring cost 75.58 → 60.01 CPU s on display, 68.24 → 50.34 on XT30 and 87.43 → 101.56 on the terminal buck. That last route passed on its first refill. Before the guard its two earlier repeats averaged 155.07 CPU s under different machine load. Use the paired campaign for overall speed.

**Matched experiment.** Compare against M19n.19 at ca20012e. Four library hosts and six related boundary variants give ten configurations, not ten independent circuit families. Seeds 2309, 2417 and 2531 use identical frozen inputs and, where present, identical starting records. Four hosts start cold and six have prior records, including unsuccessful parents. Each run funds two scored attempts including retries. The router receives a 75 s request per invocation. For each pair take the smaller total CPU budget and count only fully scored deliveries by that time. Include in-search proposal generation, routing and scoring. Exclude creation of frozen inputs, independent audits and subsequent certification. A run that finishes early cannot spend the other arm's remaining budget. Report matched elapsed prefixes separately because workers contend for the machine.

| Whole-host result | M19n.19 | M19n.20 |
| --- | ---: | ---: |
| Matched CPU, cold | 2/12 | 6/12 |
| Matched CPU, warm | 14/18 | 13/18 |
| Matched CPU, all | 16/30 | 19/30 |
| Matched elapsed, all | 16/30 | 18/30 |
| Delivered by 300 / 600 / 900 / 1200 CPU s | 10 / 13 / 14 / 16 | 10 / 16 / 18 / 19 |
| Complete searches with an eligible result | 18/30 | 19/30 |
| Eligible slots | 28/60 | 32/60 |
| Slots with opens | 14 | 11 |
| 2D mechanical pass | 54/60 | 54/60 |
| Specialist copper retained | 44/60 | 47/60 |
| Total CPU s | 27,058 | 29,738 |
| Median search CPU s | 805 | 1,024 |

Matched pairs give 14 joint successes, nine joint failures, five gains and two losses. The three offset input wins and one net east header gain account for the cold improvement. Shifted headers slipped from 2/3 to 1/3. The offset display failed in both. Total CPU rose 9.9%. Neither arm uniformly wins. The time and yield figures describe small correlated groups with repeated geometries. A matched-prefix replay is sensitive to the last delivery time.

**Feasibility.** Require a new KiCad DRC, no opens, 2D anchor and body checks, specialist land, track, via and filled-copper witnesses and complete field coverage. Retain failures in the counts. The immutable boost4 fixture alone has 14 errors. The west shift of 2 mm has two locked courtyard violations. Diagnosing that boundary after the experiment, 1.5 mm cleared the fixed DRC but failed the independent body check. At 1 mm the supplemental two-seed cold comparison was 0/2 versus 2/2 at matched CPU and 2/2 each at completion. Keep these diagnostics outside the headline scores. The overhanging connectors still need enclosure and mating checks.

**Numerics.** Independently re-evaluate every eligible delivery from copper through 0.32, 0.24, 0.18 and 0.14 mm. Reuse finer levels for identical files, fills and coarse results. Hold out the last pitch against the earlier range extended by the largest prior step. These are normalized layout probes. Peak pickup and the polygon fundamental are different quantities. Neither gives measured device efficiency or EMC compliance.

| Axis | .19 holdout | .20 holdout | .19 / .20 median absolute final step relative to final | .19 / .20 agreeing directions |
| --- | ---: | ---: | ---: | ---: |
| Copper loss | 26/28 | 30/32 | 0.96% / 1.30% | 40/52, 46/56 |
| Loop inductance | 21/28 | 27/32 | 2.19% / 1.81% | 33/47, 45/51 |
| Peak pickup | 27/28 | 32/32 | 4.97% / 5.92% | 40/52, 43/56 |

Directions compare non-tied within-arm, within-host candidate pairs at 0.24 and 0.14 mm. An independent sorted sweep from per-member receipts reproduced both yields and the brute-force three-axis frontier. The conservative gate retained 45/49 matched entries including 35/35 fine entries (23 distinct fine frontier vectors). On all deliveries it kept 56/60 including 42/42 (29 distinct frontier vectors). A 0.24 mm point ranking alone would drop 10 matched or 14 full fine entries. This checks three axes and a finite sample. Phase checks can widen the uncertainty further. The two versions' terminal buck pickup varied from 0.190–0.704 and 0.194–0.696 mV across grid origins. Both escaped their intervals. Suppress a pickup win here.

Twelve polygon checks compare reduced and full convolution. Maximum relative disagreement was 4.36e-8. Eleven passed the separate 1.00, 0.72, 0.52, 0.44 mm mesh holdout for fundamental coupling. The M19n.19 east header missed. An independent Hankel integral with dielectric boundary matching tests buried charges, plus the two-face limit, reciprocity and replay of corrected near interactions. Four-layer XT30 before and after local growth agreed with full convolution within 3.40e-7. Both polygon holdouts passed. The two solutions gave 0.57982 and 0.58002 mV at the final span. Treat these as indistinguishable. This separate four-layer case tests the multilayer extension. The four-layer terminal attempt lost specialist retention and is excluded from the paired two-layer study.

**Additional checks beyond the matched budget.** The clean warm parents exercised shield-first and the previous local move in the campaign. Separate trials on these three parents with seeds 2305 and 2313 exercised rail-first and loop-first. All six delivered a clean score. Do not pool these with the benchmark. At 0.14 mm, field scaling on the same seed-2309 proposals reduced display loss by a further 4.0%, XT30 by 1.9% and terminal by less than 0.1%. The largest gain came after a cold start. On the offset input host, the additional local step grew the feed and return areas without adding vias. Loss went from 20.649 to 9.345 mW and peak pickup from 19.878 to 9.752 mV. Two separate resumes through the unmodified population scheduler chose the same parent and produced the identical board file as the isolated operator. The extra step cost 56.8 and 38.6 CPU s. This tests automatic use. It does not establish a general speedup.

**Finer post-selection check.** Challenge ten matched entries at 0.10 mm without feeding the results back into the comparison. Keep the distinct extremes. For example, the M19n.19 display layout with the least pickup is different from its least-loss entry.

| Selected 0.10 mm comparison | Copper mW | Loop nH | Peak mV |
| --- | ---: | ---: | ---: |
| Display .19 low loss | 0.698 | 0.761 | 1.454 |
| Display .19 quiet | 0.772 | 0.762 | 0.616 |
| Display .20 low loss | 0.529 | 0.761 | 1.480 |
| XT30 .19 balanced | 6.492 | 0.902 | 24.215 |
| XT30 .20 balanced | 5.956 | 0.930 | 15.654 |
| Terminal .19 | 5.461 | 6.611 | 0.681 |
| Terminal .20 | 5.538 | 6.620 | 0.722 |

The XT30 layout reduced loss by 8.3% and pickup by 35.4% while increasing loop L by 3.1% relative to the balanced incumbent. The older 6.154 mW XT30 alternative has 0.860 nH and 313.752 mV. The two low-loss display entries missed the tight prior loss envelopes at 0.10 mm. Their ordering persisted. The terminal ranking reversed for pickup and loop inductance. Keep the older terminal layout and quiet display option available.

The finer subset has nine nondominated entries. All survived promotion. Across the ten comparable candidate pairs within these host groups, all ten loss directions persisted. Two loop rankings and one pickup ranking reversed. A conservative gate still matters even when the new layout seems to win on the nominal mesh.

| Extra field trial, 0.10 mm | Control → field loss, mW | Control → field peak, mV |
| --- | ---: | ---: |
| Offset inputs, extra generation | 20.272 → 9.118 | 18.234 → 9.217 |
| Display, paired mutation | 0.529 → 0.508 | 1.480 → 1.470 |
| XT30, paired mutation | 5.956 → 5.854 | 15.654 → 15.831 |
| Terminal, paired mutation | 5.538 → 5.537 | 0.722 → 0.714 |

Do not count these extra trials in the two-slot score. The offset input trial continues from a successful cold pose, combining growth and field guidance. The three paired mutations use the same parent and seed with and without field weights. The remaining tiny differences on the terminal buck are smaller than observed mesh effects.

**Reproduction.** Use the scripts in `tools/research/converter` with the Haslam Python environment and KiCad bridge. Preserve the source boards, starting records, offer directories and sidecars across arms. Run `campaign19n20.py WORK ARM BOARD SEED` under each implementation with the same campaign wrapper. Use `audit19n20.py ARM-BOARD-SEED` in WORK. For a fresh campaign run `compare19n20.py WORK 2309 2417 2531`. The published two-stage rerun additionally uses `study19n20.py WORK STUDY` with the guard replays under WORK/guarded. Use `replay19n20.py STUDY/checked STUDY/receipts` to check the counts and independently sweep the frontier. Use `probe19n20.py verify`, `phase` or `holdout` on saved fills for the additional measurements. `hot19n20.py SEARCH OUTPUT` isolates the field trial and `hot19n20.py --resume SEARCH OUTPUT` tests actual scheduling on an existing two-slot cold run. The isolated stage regression set passed 102 tests.

**Next.** Benchmark longer trajectories against the same earlier operators, especially on additional independent board families. Preserve clean cold routes for at least one joint copper pass in the longer searches. Measure how often it pays off before changing default budgets. Resolve the offset display failures and diagnose immutable violations before spending route time. Check independent material stack models, enclosure fit, phase-sensitive pickup and physical measurements before using small differences for production decisions.

#### Longer trajectories and actual router use

Extend the exact two-slot checkpoints on the eight configurations without the two known immutable DRC failures. Keep the unresolved offset display in this set. Charge the original process and child CPU plus the new work. Recompute the smaller completed-run budget for each board and seed. Check identical first and second receipts, scores and inputs. The 24 pairs overlap the original study. Do not count them as additional independent hosts.

| Three scored attempts | M19n.19 | M19n.20 |
| --- | ---: | ---: |
| Matched CPU, cold | 4/9 | 6/9 |
| Matched CPU, warm | 14/15 | 13/15 |
| Matched CPU, all | 18/24 | 19/24 |
| Matched elapsed | 17/24 | 19/24 |
| Eligible slots by matched CPU | 40 | 33 |
| Successful by 300 / 600 / 900 / 1200 CPU s | 10 / 13 / 16 / 19 | 10 / 16 / 18 / 19 |
| Successful at completion | 21/24 | 19/24 |
| Eligible slots at completion | 48/72 | 51/72 |
| Aggregate CPU s at completion | 23,916 | 28,440 |
| Median CPU s at completion | 854 | 1,099 |

The second delivery's routing phase accounts for 3,043 of the extra 4,525 CPU seconds. First delivery routing fell from 7,779 to 7,401 CPU seconds. Third delivery routing rose from 2,902 to 3,770. Of the 20 and 19 eligible third attempts respectively, only 14 and seven arrived within the shared budgets. The newer branch often has a good cold start but the earlier one still earns valuable late results. Retain both sets of operators. Neither the single additional matched success nor the aggregate throughput supports a general speedup claim.

The independent sweep found 33 nondominated entries representing 25 distinct within-host vectors on the matched 0.14 mm comparisons. All 33 survived, with 69/73 eligible entries retained. Ranking only by coarse point estimates would lose four. At completion the corresponding counts were 44/44, 95/99 and eleven. Most alternatives remain unresolved. The older operators alone contributed the reversed-terminal frontier and the newer ones alone contributed the offset-input frontier. Across all 51 eligible .20 deliveries, median absolute changes from 0.18 to 0.14 mm were 1.30% for loss, 1.72% for loop L and 4.64% for peak pickup. The 0.14 mm holdouts landed inside prior envelopes in 46, 42 and 51 cases. From 0.24 to 0.14 mm, 152/165, 137/155 and 144/165 non-tied pairwise directions agreed respectively. These same-host pairs are correlated.

**Execution audit.** Inspect router logs and the held specialist before fallback. In the primary study there were 18 local edits and 102 host routing attempts. None of the 102 returned a global router session on the short request. Feasible deliveries relied on held copper, repair and completion passes. An ordinary fallback can finish with a clean host yet lose the converter. Never infer specialist success from that status. Twelve partial reports over the two stages traced to non-serializable bridge endpoints. Store native coordinates and preserve the initial held router in the fallback report. Independently replaying the last bridge on those twelve boards reproduced their geometry. Keep the original timings and outcomes.

**Resume trial.** Giving both implementations 480 s requests on two offset-display seeds still gave no eligible two-slot run. The host router received too little of the remaining time. On a longer resume after unresolved opens and only no-session global attempts, allow the existing joint placement floor of 20 seconds and reserve 90% of the remaining budget for routing. Apply no additional time automatically. Explicit shares take precedence. Record actual router status and budget choices. From identical .20 three-failure checkpoints, two default 600 s fourth attempts lost the specialist and left two and three opens. Both automatically reallocated attempts completed a real global route and retained the module with zero opens or DRC errors. Cumulative CPU fell from 2,998 to 2,325 and from 3,587 to 2,771 seconds respectively. Applying the same reservation experimentally to .19 produced one eligible layout out of two. This is a diagnostic with an increased request, separate from the matched campaigns. The timing policy and reporting fixes followed the primary runs.

**Reproduction of the extension.** Run `campaign19n20.py DEEP ARM BOARD SEED 3 PREVIOUS` using the exact source of the selected two-slot checkpoint, including the guard replays where applicable. Carry forward audited prefixes and independently check the additional deliveries. Use `extension19n20.py DEEP STUDY 2309 2417 2531` and `replay19n20.py DEEP/checked DEEP/receipts`. Use a new directory with count 4, previous DEEP and `--seconds 600` for the longer resume. The optional `--backport` switch is for testing the allocation on the old implementation. The stage and joint regression suites passed 181 tests together.

#### Finalist checks with frozen nominations

Keep the original nominations at 0.14 mm. Challenge the same contenders at 0.10 mm and compute a separate frontier within that subset. Include each of the 25 distinct matched frontier vectors and every rejection with its recorded witness. In addition to the nominated winners, check alternatives at the extremes. Compute comparisons only within each host. Blank values in `matched.csv` indicate an unmeasured case. A duplicate coarse vector alone is insufficient evidence to impute its finer response.

| Longer matched nomination, 0.10 mm | Copper mW | Loop nH | Peak mV |
| --- | ---: | ---: | ---: |
| Offset inputs .19 | 20.275 | 4.453 | 18.236 |
| Offset inputs .20 low loss | 8.851 | 4.292 | 9.221 |
| Offset inputs .20 low pickup | 9.268 | 4.292 | 9.172 |
| Reversed terminals .19 | 9.005 | 4.223 | 8.004 |
| Reversed terminals .20 | 20.037 | 4.391 | 16.477 |
| Shifted headers .19 | 8.620 | 0.810 | 222.167 |
| Shifted headers .20 | 7.375 | 0.809 | 240.942 |
| East headers .19 | 3.879 | 1.035 | 210.769 |
| East headers .20 | 3.865 | 1.042 | 208.164 |

The larger offset-input pours improve all three modeled objectives. The reversed-terminal case goes decisively the other way. A change in terminal positions alone can reverse which search is preferable. On XT30 the sampled .19 low-loss extreme at 3.130 mW also predicts 186.385 mV pickup. The .20 alternative at 5.956 mW and 15.654 mV is a different trade-off. Additional four-layer XT30 refinement lowered loss from 2.903 to 2.488 mW at 0.10 mm while pickup moved from 66.388 to 66.426 mV. This supplemental check is outside the two-arm timings.

**Near cancellation.** The display retries at seed 2531 appeared separated at 0.14 mm, with 0.0437 and 0.0358 mV nominal pickup. Translations spanned 0.0437–0.1751 and 0.0158–0.2782 mV, respectively. Rankings reverse with the sampling origin. The finer results were 0.1310 and 0.0938 mV. A separate polygon fundamental calculation gave overlapping 8.04–12.54 and 11.05–14.22 µV ranges. Do not interpret the nominal order as a resolved noise advantage. The matched frontier audit replays promotion using the four unshifted pitches. Additional phase and polygon diagnostics are independent of that count.

**Offset display.** At 0.10 mm, continuing the two successful .20 resumes with field edits reduced 1.422 to 1.254 mW and 1.511 to 1.238 mW. The second edit left peak pickup near 141 mV. The earlier .19 layout with the experimental routing reservation gave 0.323 mW and 79.606 mV when it succeeded. Keep a broad range of placement parents, including ones that need longer host routing. Local copper improvements alone did not close the gap.

**Independent replay results.** The finer challenge covers 44/73 matched entries, including all six offset-input and eleven east-header deliveries. All 24 nondominated entries in the checked subset survived promotion. Each of the four actual rejections remained strictly dominated by its recorded competitor at 0.10 mm. Replaying the wider set at 0.14 mm separately guards against errors hidden by finalist selection.

| Axis | 0.10 mm held out inside envelope | Median change relative to 0.10 mm | 0.14 → 0.10 mm direction preserved | Strictly consistent on all five meshes |
| --- | ---: | ---: | ---: | ---: |
| Copper loss | 41/44 | 1.72% | 130/136 | 121/136 |
| Loop inductance | 44/44 | 2.72% | 114/119 | 88/136 |
| Peak pickup | 44/44 | 5.83% | 131/136 | 112/136 |

Exclude 17 tied loop directions from the two-level sign comparison. The strict five-level count requires every sign to agree without a tie. These checks quantify numerical sensitivity, not physical model error. The largest pickup change relative to the finer result was 66.65% near cancellation. Across the 16 longer pairs with two eligible arms inside budget, each arm reached first success sooner eight times. Median paired .20/.19 CPU to first success was 0.986. This conditional comparison excludes failures.

**Next steps.** Preserve both placement families in a shared search. After a real global route, reevaluate return access and rail continuity before spending additional iterations on a particular pose. Compare that policy on independent hosts at fixed CPU, using successful global sessions and physical witnesses as separate counters. Expand the challenge set for nearly cancelling paths, measure loss and pickup on hardware, and resolve inherited mechanical failures at import. The reusable controls are in the production path. The research wrappers select fixtures and report diagnostics.

**Standalone export audit.** Independently unpack the exported board files into a fresh directory without project sidecars. Run KiCad with zone refill, all track errors and all severities. All 73 longer matched deliveries and five additional display variants showed zero opens and zero DRC errors under the standalone defaults. Every matched file had silkscreen and library footprint warnings. Of 40 earlier and 33 newer matched files, nine and nine had copper slivers, nine and eight had isolated copper, and one and zero had a dangling track. The dangling track was on m19-buck6-2531-p1. Counts refer to files exhibiting a warning, including repeated geometries. The offset-input finalists had none of those three copper warnings. Do not release these files for manufacture without checking the warnings, board-specific rules, library consistency and mechanical fit.

Use `refill19n20.py results.zip fresh.json --workers 4` to replay the 73 checks from exported copper. Append `--also follow/m19-display-2417-p3 follow/m20-display-2417-p3 follow/m20-display-2417-hot restart/m20-display-2309-p3 follow/m20-display-2309-hot` for the five additional checks. The script records file digests and warning categories before failing on any errors or opens.

The Linux KiCad CLI emitted a missing API schema diagnostic on startup. It returned success and complete JSON DRC results. An independent rerun under different temporary filenames matched every digest and warning count. No API schema validation is claimed.

### M19n.21 through M19n.27, production integration in progress

The [implementation and verification log](autonomous-progress.md) tracks
the remaining obligations. Use [the solar panel](production-panel.md) to
distinguish a verified held module from a complete host. See
[parent visitation](visitation22.md), [spatial guidance](spatial-ablation.md)
and [routed motion](routed-motion.md) for paired trials of what the
optimizer actually does. The [host interface](host-interfaces.md) covers
extracted DC delivery and supplied electrical and thermal boundaries.
The [steady thermal interface](host-thermal.md) also supports extraction
from routed hosts with declared contact and material properties.
See [battery corner checks](battery-corners.md) for charge integration,
component tolerances, pulse timing and unsupported operating conditions.
Retain the incumbent until the complete board passes its declared limits
and the relevant physical improvements survive refinement.

### M20. End-to-end design and selection on the main pathway

The [normal design runner](../../../tools/research/llm-design/synth/scripts/pipeline.py)
accepts ordinary designs and designs with converter requests. Follow the
[runner examples](../../agents/power-converters.md#switching-placement-on-the-main-path)
for input files and commands. The default `run` stops after routed physics.
Warning resolution, independent review and fabrication remain separate gates.

1. Synthesize the requested BOM, bind it to the schematic, and recognize
   switching cells from real host footprints. Keep the input board separate
   from finished alternatives.
2. During sizing and placement, generate specialist poses and port options.
   Compare routed attempts using the final mechanical checks as well as
   KiCad. Preserve locked host and specialist copper through repair.
3. Verify the delivered geometry, component binding and specialist evidence.
   An ordinary fallback cannot claim specialist retention. Evaluate eligible
   descendants and their parents under the same host obligations.
4. Report the selected board by default. The `layouts` command checks
   archived evidence and returns passing alternatives with local frontier
   membership, observed mesh ranges and assumptions. The LLM can choose
   an ID with `physics --select-layout`. Recheck the files and rerun physics
   for that ID before accepting it. Apply pickup limits only when supplied.

**Acceptance evidence.** For the corrected battery example, six passing
records represented **three distinct board files after normalization**.
All three seeds reached the same placement and routing. Two descendants
also matched each other. The three groups differed in pours or traces.
The comparison includes zone fills and ignores UUID fields and top-level
item order. The ordinary USB example produced three distinct boards.

| Battery layout IDs | Host cost (mW_eq) | Unresolved mesh sensitivity |
| --- | ---: | --- |
| s1, s2, s3 | 0.0383 | No |
| s1-p0, s2-p0 | 0.0315 | Yes |
| s3-p0 | 0.0381 | Yes |

The host cost is a weighted score. These results do not establish a
converged efficiency improvement. The runner retains every ID and its
evidence, and reports matching records in `layouts` under
`board_content.groups`. Recheck with `layouts --audit`. KiCad zone refill,
connectivity, netlist, parts and mechanical checks passed on all nine
records. Each battery layout retained the selected converter. Both
examples exercised explicit alternative selection and revalidation.

**Correction to the initial battery runs.** The host evaluator could not
read the passive part numbers and substituted 10 µH and two 100 nF
capacitors. It also used 12 V to estimate the input capacitor's DC bias.
Those runs establish connectivity and selection behavior only. Discard
their host electrical scores. The corrected host reads exact library
identities and uses the input operating profile unless already declared.
On the same routed board, the host now reads 1 µH and the 75 mΩ maximum
winding resistance. The 4.7 µF and 22 µF parts give about 3.36 µF and
15.56 µF at 3.15 V and 1.8 V respectively from their catalog bias curves.
These are nominal operating estimates. The host retains a class estimate
for capacitor ESR. The specialist's broadband model has separate evidence.

**Remaining work.** Diversify repeated placements before spending further
search effort on the same geometry. Preserve alternatives and their
independent verification when search histories coincide. Refine unstable
axes before claiming dominance. Continue hardware correlation separately.

On the 97 × 67 mm solar replay, the experimental
`bridge.stage_feeders` setting reserves unlocked routes from external
terminals to held copper. The longer joint run connected the previously
open VBAT branch and retained both modules, but left a controller timing
resistor open and three thermal relief errors. Extending the trial to
locked signal breakouts connected the timing resistor in a routing-only
replay, where another control net remained open. Keep this option off
by default while investigating competing access to the same corridors.
Use the held checkpoint separately from the delivered board when the
ordinary routing comparison wins. Neither a checkpoint nor a reduction
in the number of opens qualifies an incomplete board for selection.

#### Assembled host routing and independent acceptance

For a complete hold, check escape access separately for every module so
inter-module nets remain visible. A proposed host translation must preserve
the held parts and existing planar access. For signals that depend on a
layer change at a locked breakout, try joining the branches before the host
router occupies their landing area. If KiCad still finds opens, retry from
the original copper with those branches first. Keep the retry only when
open counts improve without increasing on any net, adding an error or
cutting into the held pours. These signal reservations are independent of
the optional power feeders. Inspect `stage.rounds[].stage_branches` for the
actual order and recovered connections.

Thermal relief can now run while routing a partially connected host.
It must reduce errors without increasing opens on any net. The final
connectivity gate still requires zero opens.

At revision `8d05f285`, the 97 × 67 mm solar host (seed 1000, 1386 work
units, two held modules) closed all six reserved connections on replay.
The delivered board matched the checkpoint, both modules and the parts
netlist. An independent KiCad refill found zero opens, zero errors and
185 warnings. **The electrical gate still failed.** At the specified 3 A
branch load the two switch paths dissipated 32.17 and 22.14 mW. Both
exceeded the current density limit and the first exceeded the temperature
rise limit. Keep this board in the diagnostic set.

The next placement trials should compare local widening with the original
paths. Split a constrained span according to its width and let the pieces
grow independently with copper containment and clearance checks. Retain
the original alternatives because a lower loss can accompany a higher
peak current density. Recheck the assembled, refilled board before drawing
conclusions from the tracks-only screen.
