# Power/RF/analog checkers: role detectors, loop-inductance estimator, creepage engine, thermal/PDN screening, criticality map

Scope: canonical home for power/RF/analog checker design: role detectors, constraint schema, loop-inductance estimator, safety-spacing engine, thermal/PDN screeners, deterministic checks, KiCad encoding, criticality map. Not here: the rules themselves -> [power/](power/hot-loops.md), [decoupling-pdn.md](decoupling-pdn.md), [isolation-creepage.md](isolation-creepage.md), [thermal.md](thermal.md); pack contract -> [datasheet-to-constraints.md](datasheet-to-constraints.md).
Keys: role detector, topology classifier, CIN_HF, RSENSE, loop-inductance estimator, L_est, shoelace area, safety-spacing engine, creepage, thermal screener, PDN screener, net classes PWR_HOT SW SENSITIVE RF50 HV, kicad_dru, intersectsArea, net tie, criticality map, Pease, marker report

## Checker design rules
Status at HEAD (2026-12-25):

| Piece | In code |
|---|---|
| Role detectors | `haslam.circuit.roles`, `haslam.circuit.structures`: buck, boost, inverting, half-bridge, integrated bridge (motor drivers, class-D outputs), 4-switch, a charger's PMID feed, decap, crystal, oscillator, FB divider, Kelvin shunt, connector chain, antenna. No template for offline flyback, charger/BMS priority order, LED driver, thermocouple, bridge sensor, TIA |
| Constraint schema (YAML below) | not built; haslam prices physics terms and takes relations (`haslam.intent`) |
| Loop-inductance estimator | built as a loop solve: `haslam.physics.fastloop`, `haslam.excite.hotloop`; overshoot criterion `haslam.physics.criteria` |
| Safety-spacing engine | not built. Warning `hv_clearance_below_ipc` (`haslam.board_hazards`); haslamsynth writes IPC-2221B clearance and declared-barrier `creepage` rules. No OVC/PD/CTI lookup, geodesic creepage or 3-D clearance |
| Thermal screener | `haslam.excite.heat` (copper heat solve), not the θ network |
| PDN screener | built: `haslam.excite.pdn` |
| Deterministic checks | built: relation status, courtyards/DRC recheck, plane voids and missing return vias under tracks with a known edge (`haslam.physics.return_path`), tombstone neck balance (`haslam.route.tombstone`, `pad_balance`), copper too narrow for its current (`haslam.physics.width_check`), crystal ground. Not built: coupling runs, via-fence gap, fiducials, test-point coverage, V-score distance, the Specials list |
| KiCad encoding | haslamsynth writes net classes per voltage domain and current step, clearance and creepage rules between them, and board keep-outs. Not written: classes per role (SW, SENSITIVE, RF50), net ties |
| Criticality map | the brief (`haslam brief`) lists structures with confidence and evidence; no human review step |

1. Highest-value automation: recognise circuit roles (CIN_HF, SW, L, COUT, FB divider, BOOT, RSENSE, crystal, RF match, ADC AGND/DGND) from netlist + pin names + datasheet text, then instantiate per-topology templates and typed constraints.
2. Division of labour: the LLM extracts, classifies and templates; deterministic code over the KiCad board model does every check; a human confirms safety classes and the criticality map.
3. First-class metrics: loop-inductance estimator (makes "as close as possible" numeric); safety-spacing engine (lookup + surface-geodesic creepage + 3-D clearance); thermal and PDN screeners cheap enough for the placement loop.
4. Constraints DRC cannot express emit KiCad-style marker reports the LLM reads to repair iteratively.
5. Build order: converter detector + hot-loop polygon + loop-inductance estimator first (cover the rules sources rank highest). Validate detectors on open-source KiCad boards with known regulators; calibrate thresholds on TI, ADI, Espressif eval-board layouts.
6. Low-authority numbers are soft objectives; keep provenance (URL, tag) on every emitted constraint.
7. Context-dependence flags against over-application: corner rules only on RF, ESD, diff-pair and ≥10 Gb/s nets (90° corners are a myth for single-ended nets below ~2 Gb/s); split ground only on datasheet mandate (single bridge); "smallest closest" = lowest mounting L; copper under inductors follows the datasheet; ferrite beads only on requirement, always with a resonance check.
8. Gap: no published system was found that extracts hot loops from netlists, and no open-source KiCad plugin with these backends (survey 2026-10); haslam's own are in the table above.

## Role detectors
RPA §20 [I].

| Circuit | Netlist pattern | Roles → constraints |
|---|---|---|
| Switching converter | IC with {SW, LX, PH, SW1/2, LX1..} + {VIN, PVIN, VCC} + {PGND, GND, EP}; or two FETs sharing a node with an inductor. Confirm with datasheet keywords (step-down, buck, boost, inverting, flyback) | Topology from L: SW→regulated output + FB divider = **buck**; input rail→SW with rectifier to output = **boost**; SW→GND with negative output = **inverting**; coupled windings + primary FET = **flyback/forward**; two SW nodes with one L = **4-switch**. Roles: CIN_HF = smallest package between input and PGND (ties: lowest value); CIN_BULK = the rest; COUT; FB_TOP/BOT; C_BOOT (BOOT/BST/CB↔SW); SNUB (series RC SW→GND); RSENSE (≤100 mΩ to CS±/SENSE); AGND/PGND by name → [power/hot-loops.md](power/hot-loops.md) |
| Offline flyback | Transformer, primary on the HV bulk net + drain on the other end; windings classified pri/sec/bias | Clamp; Y-cap (pins on primary and secondary classes); spark-gap footprints; post-filter L → FLY-01…06, ISO-01…07 ([power/flyback-offline.md](power/flyback-offline.md)) |
| H-bridge / 3-phase | N-FET pairs on an SH node to a connector; GHx/SHx/GLx/SLx/SPx/SNx/VDRAIN/VCP | Per-phase bypass, shunt, CSA caps, bulk → MOT-01…07 |
| Charger | PMID/VBUS/SW/BAT/REGN/BTST/ILIM/TS | Ordered `placement_priority` + CHG-02 |
| BMS | VC0…VCn, SRP/SRN, BAT, PACK, CHG/DSG | Cell RCs at the IC; Kelvin pack shunt; FET pours; voltage classes from cell index × V |
| LED driver | CSP/CSN | Sense pair + filter at the IC; SW keep-out under the IC |
| Thermocouple | TC connector or TC± nets + NTC/RTD/temperature IC | CJ co-location + symmetric routing |
| Bridge | Excitation/sense/signal nets of a 4/6-wire connector | Ratiometric REF + matched routing |
| TIA | Op-amp with R_F ≥ ~100 kΩ + photodiode on IN− | Regime classification (SEN-04) |
| Class-D | OUT±/SW/BST/PVDD/VBST/Vsense | AUD-01…03 |
| Crystal | OSC_IN/XTAL1/XIN + OSC_OUT pins + crystal + caps to GND | See [crystals-clocks.md](crystals-clocks.md) |
| LDO | IN/OUT/GND, no SW | [power/ldo.md](power/ldo.md) |

## Constraint schema example
RPA §20B.
```yaml
- {id: U3.hotloop, type: loop_area, members: [C12.pad1, U3.PVIN, U3.PGND, C12.pad2],
   same_layer: true, severity: S1, source: "SLYT614 step 1"}   # hard part: CIN on the IC layer (integrated converter)
- {id: U3.hotloop_score, type: loop_area, members: same, objective: min_L_est, max_mm2: 15,
   severity: S2, source: "SNVA803; EPC"}   # vias, area, next-layer plane scored via L_est; vertical loops allowed; max_mm2 unsourced
- {id: U3.l_adjacent, type: proximity, a: L2.pad_dot, b: U3.SW, max_gap_mm: 2.0,
   require_net_match: {L2.pad_dot: SW}, severity: S2}
- {id: U3.fb_kelvin, type: connect_at, net: VOUT_SENSE, at_pad: C20.pad1,
   forbid_shared_copper_with: [VOUT_POWER_PATH], severity: S1}
- {id: U3.fb_keepout, type: keepout, victim_netclass: SENSITIVE, aggressors: [net:SW, courtyard:L2],
   clearance_mm: 1.0, layers: all, severity: S2}   # 1 mm is an [I] heuristic (VR PWR-05): warning, not DRC
- {id: U3.L2_plane, type: solid_reference, region: "hull(U3.hotloop.members) + 1mm", layer: In1.Cu, net: GND, severity: S2}
- {id: U3.ep_vias, type: via_array, region: U3.EP, drill_mm: 0.3, pitch_mm: [1.0, 1.2], fill: plugged_or_tented, severity: S2}
```
Full rule-pack contract: [datasheet-to-constraints.md](datasheet-to-constraints.md).

## Loop-inductance estimator
[I]
- **Area:** shoelace area of ordered pad centroids, plus a routed-path-aware variant (through pads and tracks, area += via count × a board-thickness term).
- **Inductance:** L ≈ µ0·h·length/width over a plane, or rank ordering when uncalibrated.
- **Inputs:** pad gap, trace W/L, via count and length to the reference plane, plane depth (deeper = higher L, per Archambeault). Via L ≈ (h/5)(ln(4h/d)+1) nH (Rohm/Johnson; h, d in mm).
  - **Caveat:** that is 0.2h[ln(2h/r)+1], a loop with an implied return about 2e·h ≈ 5.4h away [I], not the via's partial inductance. haslam uses the Rosa partial 0.2(h·asinh(h/r) − √(h²+r²) + r) nH ([`fastloop.m_self`](../../../haslam/src/haslam/physics/fastloop.py); [Rosa 1908](https://nvlpubs.nist.gov/nistpubs/bulletin/04/nbsbulletinv4n1p149_A2b.pdf)) inside a loop solve that adds the plane mutuals. 1.6 mm via, 0.3 mm drill: 1.30 nH (Johnson) vs 0.69 nH (Rosa); 2–6× across 0.2–1.6 mm vias ([open-solvers § F1](../physics/open-solvers.md#f1-closed-forms-µs-vectorizable)). Use the Johnson value only as a rough loop figure.
- **Calibration anchors:** decap mounting (Axotron 0402, Archambeault plane depth) -> [decoupling-pdn](decoupling-pdn.md#mounting-inductance-data); loops (AN-139 for the plane-distance trend; SNVA803 and EPC give the order of magnitude, not a documented measurement of nH) -> [hot-loops](power/hot-loops.md#what-each-source-measured), [AN-139 table](power/hot-loops.md#measured-loop-inductance-vs-plane-distance).
- **Budgets to judge against:** SLAA896 per-pin pH totals (750–1150 pH; pin-to-pin 250–650 pH) ([power/class-d-audio.md](power/class-d-audio.md)); EPC overshoot/efficiency data.
- **Outputs:** nH; overshoot = L·di/dt against peak ≤ 0.85 × V_abs (block above V_abs; [hot-loops](power/hot-loops.md#hot-loop-principle)); efficiency impact.

## Safety-spacing engine
[I] ([isolation-creepage.md](isolation-creepage.md)):
- Lookup: (V_RMS, V_impulse from OVC, PD, MG/CTI, altitude, grade) → (creepage, clearance).
- Surface creepage: KiCad 10.0's native `creepage` constraint where it suffices ([drc-rule-language-reference.md](../kicad/drc-rule-language-reference.md)); otherwise a 2-D surface-geodesic check, routed around slots ≥ the PD minimum width only.
- 3-D straight-line clearance across slots and bodies.
- All-layer barrier keep-out check.
- The LLM classifies nets and grades; a human confirms.

## Thermal and PDN screeners
- Thermal ([thermal.md](thermal.md)): power per part → zone-graph flood-fill spreading → network (θ_JC/Ψ_JB + 261 °C/W ÷ N + lateral + convection) → superposition → T_J and sensitive-part ΔT.
- PDN ([decoupling-pdn.md](decoupling-pdn.md)): per rail, Z_t + lumped RLC with derated MLCCs and geometric mounting L → peaks ≤1.57× / 3× Z_t (S2 warnings), Q, rogue-wave warning, cavity modes vs clocks.

## Deterministic checks
pcbnew Python / IPC API [I].
- **Adjacency and proximity:** pad-edge distances; same-side test; via count on the shortest copper path (graph search over tracks and vias).
- **Reference-plane integrity:** rasterise zones on the adjacent layer under a region or along each critical track; flag voids, slots, foreign nets, split crossings (Ott), except voids the part's datasheet mandates (U.FL pad, RF matching network).
- **Coupling:** parallel-run length and minimum distance, victim vs aggressor, same layer and ±1 layer.
- **Keep-out compliance:** copper on all layers vs antenna/module/inductor/barrier polygons.
- **Via fence and stitching:** maximum GND-via gap along the RF centreline within an offset; pour maximum gap ≤ λ/20.
- **Thermal:** EP via count/pitch; P vs connected copper; hot↔sensitive distances; airflow cone; cut angle vs radial.
- **DFM:** courtyards (built in); tombstone asymmetry (copper within 1 mm of each pad); polarized-rotation histogram; fiducial count/position/asymmetry; test-point coverage; part-class distance to Edge.Cuts / V-score; HV clearance by net class.
- **PDN:** nearest cap and via distance per power pin; derated C vs Z_t; bead + cap attenuation at f_sw and its harmonics.
- **Specials:**
  - FB angular sector (PWR-17); loop non-containment (FLY-02); parallel SW copper on >1 layer (CHG-02; a WCSP series layer change passes); SW area cap (PWR-03);
  - narrowest cross-section on the current graph (HC-01); quiet/power-ground single join (FLY-05);
  - shared copper between high-current paths and monitor/audio references (BMS-03, AUD-05);
  - mirror symmetry (AMS-07); TC± symmetry (SEN-01); IN− copper (SEN-04/05); Kelvin tap inside the pad (PWR-14);
  - comparative distances (filter nearer the IC than the shunt).

## KiCad encoding
Verify syntax on the installed KiCad [I].
- **Net classes per role:** `PWR_HOT`, `SW`, `SENSITIVE` (FB/COMP/RT/SS/REF/crystal), `RF50`, `HV`, `ANALOG`, `DIGITAL`; widths and clearances generated from IPC and fab limits.
- **`.kicad_dru` rules** on `A.NetClass` / `B.NetClass`, `A.intersectsArea('…')` (`insideArea` is deprecated in 10.0) and layer, e.g. SENSITIVE↔SW ≥1 mm with `(severity warning)`, since that distance is a heuristic.
- **Rule areas** from module, antenna and barrier keep-outs (disallow tracks, vias and zones on all layers); courtyard and edge rules by part class (MLCC near V-score).
- **Net ties** to enforce Kelvin and single-point ties, proposed as schematic changes (symbol + `net_tie_pad_groups` footprint). A board-only footprint is an `extra_footprint` parity error.
- **Everything else** (loop area, Kelvin tap point, solid-reference coverage, via-fence pitch, tombstone symmetry, creepage beyond the native `creepage` constraint) is a custom Python check emitting KiCad-style markers.

## Criticality map
Pease [I]. Before placement, the LLM emits a reviewable list, each item with severity and provenance:
- hot loops;
- high-Z and summing nodes;
- matched pairs (symmetry constraints);
- thermal aggressors and victims;
- noisy buses and their sensitive neighbours;
- isolation barriers.

A human corrects it before any geometry is generated, and the deterministic checks consume it.

## Open questions
- **Default thresholds** (pad gaps, loop-area caps, keep-out distances) are uncalibrated heuristics.
- **KiCad custom-rule syntax**, including the native `creepage` constraint, is documented for 10.0 in [drc-rule-language-reference.md](../kicad/drc-rule-language-reference.md). How `creepage` treats slots and the PD minimum slot width is still to be tested.

## Sources
- [rules_power_rf_analog_dfm.md § 8, § 9, § 17, § 18, § 19, § 20](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_power_rf_analog_dfm.md); [verification_rules.md § 3](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_rules.md); [interface_rule_packs.md § 8, § 11](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/interface_rule_packs.md)

See also: [datasheet-to-constraints.md](datasheet-to-constraints.md), [power/hot-loops.md](power/hot-loops.md), [isolation-creepage.md](isolation-creepage.md), [thermal.md](thermal.md), [decoupling-pdn.md](decoupling-pdn.md)
