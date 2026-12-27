<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Tombstone land balance: reflow heating of a chip part's two lands, and the balancing neck

Scope: the reflow heat balance of the two lands of 0201-1206 two-terminal SMD parts (lumped quasi-steady-ramp
model, tracks as fins, pours as sheets), the tolerance from the tombstoning torque, where the 3x copper-width
heuristic is wrong, and the neck that balances a routed track at its land (`haslam.route.pad_balance`) with its
bench result. Not here: the torque table and the plane/heavy-part lumped model ->
[hv-and-manufacturing-physics § solder-joint physics](../../topics/physics/hv-and-manufacturing-physics.md#solder-joint-physics);
power copper's land necks and selective necks -> [power-net-track-width W10](power-net-track-width.md); the width
verdict -> `haslam.physics.width_check` ([power-net-track-width W11](power-net-track-width.md#w11-physics-verdict-for-the-width-gate)).
Keys: plan_remedy, widen the light land, same-net patch, patch_candidates, patch_path, ENTRY_OFFSET_MM, MARGIN 0.75, model variants, low_k_variant,
thick_variant, HASLAM_REFLOW_RAMP, HASLAM_REFLOW_PASTY_K, reflow_ramp_k_s, declared_process, tombstone land balance, land balance, reflow balance, land_unbalanced, pad_balance, balance neck, tombstone
physics judge, judge_physics, judge_by, plan_neck, wetting time difference, quasi-steady ramp, land lag, tau_b, fin
decay length 5.5 mm, track fin conductance 2.49 mW/K per mm, MLCC body conductance, pasty range, allowed dT,
torque ratio L^2, 3x heuristic, rwrz+neck_selective+balance, tombstone_physics

**Status:** built, measured on the power-width bench and once on the corpus, where the two judges disagreed
([dead-ends-2612-power-width § 6](../dead-ends-2612-power-width.md)); option-gated (finish part `balance`, harness post step
`balance`), default off. **First published:** 2026-12-03, branch `width/pad-balance` (from `width/selective-neck`
d6e95d1d).

## B1. Mechanism: wetting-time difference against the part's weight

1. A chip part stands up when the fillet of the end that melts first pulls its termination up before the other end's
   solder wets: tilt when that end's surface-tension moment exceeds the weight moment plus the hold of the unmelted
   end [S: EFD SSL014, Murata FAQ]. One of the main causes is a temperature, hence reflow-time, difference between
   the two lands: "if Pad 1 is connected to a wide trace, ground plane, or other heat sinking element ... Pad 2 will
   often be hotter than Pad 1 and reflow before Pad 1" [S: EFD SSL014].
2. Torque ratio `R = γ·W·H / (m·g·L/2) = 2γ / (ρ·g·L²)` (γ ≈ 0.5 N/m molten SAC with flux, ρ the body's density):
   1206 1.7, 0805 4.4, 0603 6.9, 0402 17.6, 0201 48.8 for MLCC (ρ 5.8 g/cm³); thick-film resistors (ρ ≈ 4.0) x1.45
   [C, `tombstone.torque_ratio`; table also in hv-and-manufacturing-physics]. R is independent of W and H: it falls
   as 1/L².
3. A fillet acts within 0.1-0.6 ms (capillary time); what keeps a part down is that the second end's wetting force
   rises while the first end's still does. Non-eutectic alloys tombstone less because their force develops over the
   melting range [S: EFD SSL014: SAC305 217-219 °C]; slower ramps through liquidus tombstone less (EFD: ~1 K/s is
   "adequate insurance", difficult products down to 0.33 K/s).
4. Tolerance used here [J: judgement, not measured]: the land temperature difference at the moment the first land
   reaches liquidus, `ΔT = r·|τ_A − τ_B|` (r ramp K/s), must stay under
   `ΔT_allow = ΔT_pasty · R(0805 MLCC) / R(part) = 2 K · (ρ/5.8)·(L/2 mm)²`: the 0805 MLCC gets the whole 2 K pasty
   range, smaller or lighter parts less in proportion to their torque ratio. r is the board's declared ramp, 3 K/s
   when undeclared (B4.1).

| Part | L mm | R (MLCC) | ΔT_allow MLCC K | ΔT_allow resistor K |
|---|---|---|---|---|
| 0201 | 0.6 | 48.8 | 0.18 | 0.12 |
| 0402 | 1.0 | 17.6 | 0.50 | 0.34 |
| 0603 | 1.6 | 6.9 | 1.28 | 0.88 |
| 0805 | 2.0 | 4.4 | 2.00 | 1.38 |
| 1206 | 3.2 | 1.7 | 5.12 | 3.53 |

## B2. Thermal model: lands as lumped nodes, copper as fins over a board at its own lag

Quasi-steady ramp: in the ramp to peak every node heats at the ramp rate r, so each lags the gas by `τ·r`. Node
balance `C·r = G_h·ℓ + Σ G_j·(ℓ − ℓ_j)` (ℓ the lag in K) is linear: `τ = ℓ/r` (s) depends on geometry only, and
`ΔT ∝ r`. Code: `haslam/src/haslam/route/tombstone.py` (physics half), plain math (runs under KiCad's Python).

1. Board: `τ_b = (ρc_FR4·t_b + ρc_Cu·2t_Cu) / (2h)` = 21.9 s for 1.6 mm FR-4, 2 x 1 oz, h = 80 W/m²K (forced
   convection 50-150; tm_solder_reflow.py uses 80). Copper adds 4 % of the board's heat per area per 1 oz layer (7.4 % for the two layers `tau_b` uses), so copper on plain
   board sits at the board's lag: a pour or a track does not slow the board, it ties the land to it.
2. Land node (`land_node`): `C = ½·ρc_body·L·W·H + ρc_Cu·A·t_Cu + ρc_paste·A·t_stencil` (paste 2.0 MJ/m³K, stencil
   0.10 mm at 0201/0402, 0.12 otherwise); `G_h = h·(½·S_part + ½·A)`; to the board column under it
   `G_v = k_FR4·A/(t_b/2)`; to the other land through the body `G_body = k_body·W·H/L` (MLCC k 8 W/mK: BaTiO3 2.5-4
   with Ni electrodes along the part; alumina resistor 25).

   | 0x MLCC | C mJ/K | G_h mW/K | G_v mW/K | G_body mW/K | C/G_h s | solid-pour sheet mW/K |
   |---|---|---|---|---|---|---|
   | 0201 | 0.11 | 0.04 | 0.03 | 1.2 | 2.8 | 23.9 |
   | 0402 | 0.49 | 0.11 | 0.13 | 2.0 | 4.3 | 29.4 |
   | 0603 | 1.84 | 0.29 | 0.32 | 3.2 | 6.4 | 34.8 |
   | 0805 | 3.75 | 0.48 | 0.59 | 4.3 | 7.8 | 39.6 |
   | 1206 | 8.41 | 0.87 | 0.76 | 4.0 | 9.6 | 42.1 |

   A part alone would run ahead of the board (C/G_h 3-10 s against τ_b 22 s): copper that ties a land to the board
   holds it back, so the land on more copper melts later. Both lands are dominated by their copper and the body:
   G_h + G_v is 0.07-1.6 mW/K, a 0.2 mm track already 0.5 mW/K.
3. Track (`Env.track_g`): a 1-D fin over the board with per-area coupling `g = k_FR4/(t_b/2) + h` (455 W/m²K).
   Decay length `λ = √(k_Cu·t_Cu/g)` = **5.5 mm** for 1 oz on 1.6 mm (7.7 mm at 2 oz), independent of width;
   a semi-infinite track gives `G = w·√(k_Cu·t_Cu·g)` = **2.49 mW/K per mm of width**. A chain of pieces (w_i, L_i)
   folds from the far end: `G_in = G_c·(G + G_c·tanh m)/(G_c + G·tanh m)`, `G_c = w·√(k t g)`, `m = L/λ`. Only copper
   within about λ of the land counts; what lies beyond 3λ (16 mm) does not.
4. Pour (`Env.sheet_g`): 2-D fin from a land of equivalent radius r0, `G = 2π·k_Cu·t_Cu / ln(1.123·λ/r0)` (the
   small-r0 form of `2π k t (r0/λ) K1/K0`): 24-42 mW/K. A relief (`spokes_g`): spokes (total width, 0.5 mm long) in
   series with the sheet: 2 spokes of 0.5 mm give 9-10 mW/K, still 3-20x the land's own couplings, so a relief
   balances a small land hardly better than a solid joint (consistent with derivation-audit D7).
5. Solve the 2x2 system (`lags`) for τ_A, τ_B; `balance()` returns ΔT = r·(τ_A − τ_B) and the allowance;
   `judge_physics()` the message; `judge_by("ratio"|"physics")` selects the judge (`ratio` = the old `judge()`).

### ΔT at liquidus, r = 2 K/s (MLCC; first land's copper | second land's; x1.5 at the 3 K/s default)

| Part | 0.25 \| 0.25 | pad-wide \| 0.2 | 1.0 \| 0.2 | 2.0 \| 0.2 | 4.0 \| 0.2 | solid pour \| 0.2 | relief \| 0.2 | solid \| relief | 0.2 \| nothing | allowed |
|---|---|---|---|---|---|---|---|---|---|---|
| 0201 | 0 | 0.18 | 0.58 | 0.70 | 0.77 | 0.82 | 0.80 | 0.03 | 0.92 | 0.18 |
| 0402 | 0 | 0.58 | 0.89 | 1.14 | 1.29 | 1.40 | 1.35 | 0.09 | 0.93 | 0.50 |
| 0603 | 0 | 0.99 | 1.06 | 1.46 | 1.73 | 1.98 | 1.87 | 0.19 | 0.73 | 1.28 |
| 0805 | 0 | 1.18 | 0.99 | 1.46 | 1.82 | 2.19 | 2.03 | 0.29 | 0.53 | 2.00 |
| 1206 | 0 | 1.83 | 1.26 | 1.96 | 2.55 | 3.22 | 2.92 | 0.45 | 0.58 | 5.12 |

Resistors (alumina, k 25) show about 0.4-0.6x these ΔT and tolerate 0.69x: in the bench's 0603 cases they pass where
an MLCC with the same tracks fails.

Sensitivity (0603 MLCC, 1.5 \| 0.2 mm, 2 K/s; base 1.31 K): h 50 / 150 → 1.38 / 1.16; k_body 3 / 20 → 2.56 / 0.60;
board 0.8 / 2.4 mm → 0.40 / 2.26; 2 oz → 1.44. The body conductivity (MLCC electrode count) and the board's
thickness move ΔT by 2x either way; both are inputs (`BODY`, `Env(board_mm=)`), the board's from its stackup.

## B3. Where the 3x copper-width heuristic is wrong

`judge()` warns when one land's tracks are at least as wide as the pad and more than 3x the other's copper.

1. Width ratio is the wrong variable: what sets ΔT is the difference of copper conductances against the land's own
   couplings (body, board column), and it saturates: 0603 MLCC 1.0 vs 0.2 mm (ratio 5, flagged) is 1.06 K, inside
   1.28; 4.0 vs 0.2 is 1.73 K. On the bench 35 of the control's 51 ratio warnings pass the physics judge: every 0603
   resistor (1.5-2.05 mm against 0.2-0.5 mm: 0.5-0.8 K of 0.88) and the MLCCs whose wide track ends or branches
   within a few mm (C5, C312: the copper beyond the fin's reach does not count).
2. Sub-pad-width tracks are never looked at: 0.5 vs 0.15 mm into an 0402 MLCC is 0.7 K against 0.5 allowed; the
   heuristic's "as wide as the pad" gate hides it.
3. No size dependence: the tolerance falls as L² (0201 tolerates 1/11 of 0805), the heuristic uses one rule.
4. A thermal relief is no remedy for a small land (relief \| 0.2 is within 5 % of solid \| 0.2), and a land with no
   copper against one with a 0.2 mm track is as unbalanced as many flagged pairs (0402: 0.93 K).
5. A short neck measured at the pad passes the heuristic whatever lies beyond it; physically a neck acts over about
   λ: power copper's 0.3 x 0.5 mm neck into a 2 mm track cuts ΔT only 1.46 → 1.21 K (0603) and 1.14 → 0.98 K
   (0402, still failing).

## B4. Remedies: neck the heavy land, widen the light land, or both (`tombstone.plan_remedy`, `haslam.route.pad_balance`)

1. Ramp: the board's declared reflow (`pad_balance.declared_process`): operating facts
   `requirements.assembly.reflow_ramp_k_s` / `pasty_k`, else the project text variables `HASLAM_REFLOW_RAMP` /
   `HASLAM_REFLOW_PASTY_K`, which haslamsynth writes from the board spec (`reflow_ramp_k_s`, `reflow_pasty_k`) or the
   fab profile's optional `assembly` section (`haslamsynth.fab.process_variables`). Undeclared: **3 K/s**, J-STD-020's
   maximum ramp-up (the designer does not control the oven, so the conservative end), and SAC305's 2 K. The judge, the
   remedy and `tombstone_check.py --model physics` all use it.
2. Candidates for a part the judge fails (late = heavy land, early = light land):
   - neck: the heavy land's lone segment-led track narrowed over its first L mm (0.25 mm steps to 3 mm and to the end
     of its run), widths in 0.1 mm steps down to max(board min track, NECK_FLOOR: 0201 0.15, 0402 0.20, 0603/0805
     0.25, 1206 0.30 mm). Not when the heavy land is solid in a pour or has 2+ tracks (the net passes through it: a
     neck would carry the net's current). Gated by the physics width verdict for a neck between two heat sinks:
     rise `T_∞·(1 − 1/cosh(m/2))`, `T_∞ = I²ρ/(A·G')`, G' fitted so an infinitely long piece at its IPC-2221 ampacity
     rises the limit (10 K), `m = L/√(kA/G')`, and `I/A ≤ 280 A/mm²`. Current: injections when given; else 0 A for a
     part with a ground-named pad or a pad on a Default-width net, the heavy track's IPC ampacity otherwise.
   - widen: the light land's segment-led track with the longest run widened over its first L mm (0.5-3 mm), widths
     in 0.1 mm steps to 3 mm, but no wider than the land for the first ENTRY_OFFSET_MM = 0.3 mm (pad_entry's rule: a
     track wider than its land enlarges the land: wicking, `land_enlarged_by_track`). Copper only added, so no
     width-verdict risk; every new piece is checked exactly for clearance (`critical_space.Space.track_violations`).
     Works whatever the heavy side is (a pour, a pass-through net, a current-carrying track).
   - patch: same-net copper beside the light land (`pad_balance.patch_candidates`), out of its toe, 45° either way
     of it, or either side, not where one of its tracks leaves: an entry from the land's centre no wider than the
     land (min(w, land short side)) out to ENTRY_OFFSET_MM + w/2 past the edge, then a w-wide piece (w 0.5-3 mm, length
     0.5-4 mm) whose round end starts 0.3 mm past the edge, so nothing wider than the land touches it. Modelled as a
     fin chain ending in a dead end (`tombstone.patch_path`), in parallel with the land's tracks; both pieces checked
     for clearance. For a light land whose track is short or absent, and an alternative placement when widening
     along the track is blocked.
   - combo: a neck with a widening or a patch.
3. Choice: the least copper changed (mm² removed plus added) whose worst |ΔT| over the model variants is at most
   MARGIN x ΔT_allow, MARGIN = **0.75** (`--margin`), at the declared ramp. Variant (`tombstone.variants`): the body's
   conductivity at its low end (MLCC 3, resistor 15 W/mK: B2's sensitivity, the largest model uncertainty; option
   `low_k_variant`, on). The board's thickness is taken as declared: the stackup when the file has one, else the board
   setup's `(general (thickness))`, else KiCad's default 1.6 mm; a 1.5x thicker variant is opt-in (`thick_variant`).
   Why: a remedy sized to the allowance at nominal inputs flips back to a warning when the body conducts less or the
   inputs are off; 0.75 leaves room for a 1.33x error in ΔT on top of the low-conductivity case. 0.6 with a 2.4 mm
   board variant (the first setting) left 21 of 24 bench parts as hazards: more conservative than asked.
4. No candidate fits → hazard `land_unbalanced` (haslam.hazards, assembly) with the best reachable ΔT.
5. Edit: each changed segment is replaced by its pieces at the new widths (ends kept exactly, uuids derived); a KiCad
   DRC gate drops every remedy if anything is worse (never on the bench).
6. A land's track chain ends at the first branch, via, other pad, arc or dead end, and the copper beyond stands in as a
   terminal semi-infinite fin (via diameter, pad short side, the branches' widths summed, 0 at a dead end), which no
   remedy changes; so a remedy is planned and re-measured on the same model.

Unit cases (0603 MLCC, 1.5 vs 0.2 mm tracks, 0 A, 3 K/s, target 0.75 x 1.28 = 0.96 K with the low-k body): all
remedies open → combo neck 0.3 x 1.0 + widen 1.4 x 1.5 mm (2.85 mm²); widen only 2.4 x 2.0 mm (3.95 mm²); patch only
2.5 x 1.5 mm out of the toe (3.75 mm²); neck + patch 0.4 x 0.75 + 2.5 x 0.5 mm (2.08 mm²); neck only: no fit (best
1.68 K: the low-k variant needs the lands near-symmetric, which narrowing alone cannot reach).

Use: `python -m haslam.route.pad_balance IN OUT [--injections I.json] [--ramp K/s] [--margin 0.75]`,
`... check BOARD`; finish part `balance` (gate off, journal entries); harness post step `balance`
(`haslam_arms.py --post rewiden,zones,balance`); `tombstone_check.py --model physics` (each track a semi-infinite fin:
no chains under KiCad's Python; ramp from `--ramp`, else HASLAM_REFLOW_RAMP, else 3).

## B5. Bench: rwrz+neck_selective vs +balance (power_width_bench, seeds 1-3, --time 120)

Replayed, not re-routed: `balance_replay.py` copies each finished `rwrz+neck_selective` run (routed and post-passed
with the selective-neck code at d6e95d1d) and runs the `balance` post step (pad_balance with its DRC gate, then the
harness gate; currents by the fallback rule) on its final board; both are rescored by `run_arm.py --rescore`. The
routing is deterministic per board and seed and balance is the last step, so this is the arm's result if the routing
reproduces (the queue on this host could not run the 24 re-routes). The bench boards declare no ramp (3 K/s) and no
stackup (1.6 mm from the board setup). Defaults: margin 0.75 with the low-k body variant, patches on.

| arm (12 runs) | ratio warnings | physics @1 / @2 / @3 K/s | physics, tracks as plain fins (tombstone_check) | remedies neck / widen / patch / combo (neck+widen, neck+patch) | copper removed / added mm² | hazards | land entry mm per board | bench neck mm per board | width_check failing nets | DRC errors, unrouted |
|---|---|---|---|---|---|---|---|---|---|---|
| rwrz+neck_selective | 51 | 0 / 7 / 24 | 42 | - | - | - | 38.7 | 8.26 | 12 | 0, 0 |
| +balance | 47 | 0 / 1 / **8** | 30 | 2 / 0 / 2 / 12 (3, 9) | 21.1 / 23.1 | 8 | 37.3 | 8.60 | 12 | 0, 0 |

1. Remedied 16 of 24: C5 (bootstrap cap, 2 mm SW vs 0.2 mm BOOT) six times (neck 0.3 mm over 0.5-0.75 mm on SW at 0 A
   plus BOOT widened to 0.7-1.0 mm or a 0.75 x 2 mm side patch); C7 and C8 on buck_tssop s3 and C8 on dense_cross s2
   (neck plus a toe patch); R1 on buck_tssop s1, s2 (VOUT track necked to 0.3 mm over 2.75 mm, 0 A: a divider); the 0402 R1 on
   ldo_sot23 (neck 0.2 x 1.25 mm plus a 0.5 x 0.5 mm toe patch); C305 on obd_u301 s2, s3 (a land with no track:
   a 1.0 x 0.5 mm side patch alone). Patches are in 11 of the 16.
2. Hazards (8): C8 on buck_tssop s1, s2 and dense_cross s3, R301 (obd_u301 s1), C309 and C312 (obd_u301 s3), R2
   (dense_cross s3), C7 (dense_cross s2: 3 tracks, 3 mm of GND into the late land). Every remedy the model accepts
   there collides with other copper (FB and CZ tracks around C8; the obd_u301 feedback cluster) or needs more than the
   3 mm reach.
3. Nothing got worse: DRC 0, unrouted 0, width_check 12 failing nets (obd_u301's own) in both. Bench neck mm +0.34 per
   board (the 2.75 mm neck on buck_tssop R1's VOUT track lies beyond the 1 mm pad reach; it carries 0 A).
4. Settings, seed-1 boards (6 parts failing at 3 K/s), remedied / hazards:

   | margin, variants | remedied | hazards |
   |---|---|---|
   | 0.75, low-k body (default) | 4 | 2 |
   | 0.75, low-k, no patches | 4 | 2 |
   | 0.75, low-k + 2.4 mm board | 3 | 3 |
   | 0.6, low-k | 3 | 3 |
   | 0.6, low-k + 2.4 mm board (first setting) | 3 | 3 |

   On seed 1 the patches do not change the count (the two hazards are blocked on every side); over the 12 runs they
   are in 11 of the 16 remedies, 2 of them alone (a land with no track).
5. Margins of the control: at 1 K/s no part fails, at 2 K/s 7, at 3 K/s 24 (worst 1.9x of the allowance). The judge's
   verdict on this bench is "marginal at a typical ramp, a risk at the fastest allowed one".

## Open questions

- The tolerance (B1.4) is a judgement anchored on the pasty range at 0805; no published threshold in K per package
  was found. An assembly DOE (0402/0603 MLCC, 0.2 vs 1.5 mm, ramps 1-3 K/s) would calibrate it.
- The far end of a track is taken as plain board at τ_b; a track into copper tied to a heavy part (inductor,
  connector) within λ lags more and is under-counted (tm_solder_reflow.py: 8-14 K with a heavy part on the plane).
- MLCC along-length conductivity (2.5-30 W/mK by electrode count) changes ΔT 2x; a per-value estimate (capacitance
  → electrode count) would sharpen it.

## Sources

- [S] EFD Inc., "Tombstone Troubleshooting", SSL014 (2005): mechanism, pad 1 on wide trace example, SAC305 217-219,
  ramp ~1 K/s, 0.33 K/s for difficult products. https://www.smtnet.com/library/files/upload/EFD-Tombstone-Troubleshooting.pdf
- [S] Murata FAQ (ceramic capacitors, mounting 0008): imbalance of tension on the two electrodes, solder volume.
  https://www.murata.com/en-global/support/faqs/capacitor/ceramiccapacitor/mnt/0008
- [C] Torque ratio and lumped plane model: [hv-and-manufacturing-physics](../../topics/physics/hv-and-manufacturing-physics.md#solder-joint-physics),
  `tools/research/physics/tm_solder_reflow.py`; relief audit D7: [rule-genealogy R25](../../topics/physics/rule-genealogy-routing-style-dfm.md).
- [C] Fin and sheet formulas: standard extended-surface conduction (Incropera, fins of uniform cross-section; 2-D
  radial fin K0/K1); width verdict film: `film_g` of the width verdict.
- J-STD-020 (ramp-up ≤ 3 K/s): the undeclared-ramp default (the conservative end; EFD advises ~1 K/s).
