<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Tombstone land balance: reflow heating of a chip part's two lands, and the balancing neck

Scope: the reflow heat balance of the two lands of 0201-1206 two-terminal SMD parts (lumped quasi-steady-ramp
model, tracks as fins, pours as sheets), the tolerance from the tombstoning torque, where the 3x copper-width
heuristic is wrong, and the neck that balances a routed track at its land (`haslam.route.pad_balance`) with its
bench result. Not here: the torque table and the plane/heavy-part lumped model ->
[hv-and-manufacturing-physics § solder-joint physics](../../topics/physics/hv-and-manufacturing-physics.md#solder-joint-physics);
power copper's land necks and selective necks -> [power-net-track-width W10](power-net-track-width.md); the width
verdict -> `tools/research/llm-design/synth/scripts/width_check.py` (branch `width/physics-verdict`).
Keys: tombstone land balance, land balance, reflow balance, land_unbalanced, pad_balance, balance neck, tombstone
physics judge, judge_physics, judge_by, plan_neck, wetting time difference, quasi-steady ramp, land lag, tau_b, fin
decay length 5.5 mm, track fin conductance 2.49 mW/K per mm, MLCC body conductance, pasty range, allowed dT,
torque ratio L^2, 3x heuristic, rwrz+neck_selective+balance, tombstone_physics

**Status:** built, measured on the power-width bench only; option-gated (finish part `balance`, harness post step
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
   range, smaller or lighter parts less in proportion to their torque ratio.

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
   convection 50-150; tm_solder_reflow.py uses 80). Copper adds 4 % of the board's heat per area, so copper on plain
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

### ΔT at liquidus, r = 2 K/s (MLCC; first land's copper | second land's)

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

## B4. The balancing neck (`tombstone.plan_neck`, `haslam.route.pad_balance`)

1. For a part the physics judge fails: the late (heavy) land, if it has exactly one track (a tap: the part's own
   current through it) whose first piece is a segment, gets its first L mm at width w. Shortest L first (0.25 mm
   steps, ≤ 3 mm and ≤ the track's run to the next branch/via/pad), at that L the widest w (0.05 mm steps) down to
   max(board min track width, NECK_FLOOR: 0201 0.15, 0402 0.20, 0603/0805 0.25, 1206 0.30 mm) that brings
   |ΔT| ≤ 0.9·ΔT_allow.
2. Electrical gate = the physics width verdict for a neck between two heat sinks: hottest rise
   `T_∞·(1 − 1/cosh(m/2))`, `T_∞ = I²ρ/(A·G')`, `G'` the film that makes an infinitely long piece at its IPC-2221
   ampacity rise the limit (10 K), `m = L/√(kA/G')`; and `I/A ≤ 280 A/mm²` (fusing in 1 s). A balancing neck that
   fails it → hazard. Current: injections when given; else 0 A for a part with a ground-named pad or a pad on a net
   no wider than the Default class (decap, pull-up, divider), and the heavy track's IPC ampacity otherwise (a series
   part).
3. Not necked, reported as hazard `land_unbalanced` (haslam.hazards, assembly): the late land solid in a pour (power
   copper's), more than one track on it (the net passes through: a neck would carry the net's current), no neck
   within the limits balances it, or the balancing neck fails the verdict.
4. Edit: whole segments within L get width w; the segment where the neck ends is split (narrow piece pad side, uuid
   derived). Copper only shrinks, ends are kept exactly: no clearance or connectivity can get worse; a KiCad DRC gate
   drops all necks if anything is worse (none was on the bench).
5. Typical necks (2 mm track vs 0.2 mm, MLCC, 0 A): 0603 0.35 x 0.75 mm; 0402 0.20 x 2.25 mm; 0201 0.15 x 2.75 mm;
   0805 and 1206 need none. At 3 A the 0402/0201 necks fail the verdict (430 A/mm² at 0.2 mm) → hazard.

Use: `python -m haslam.route.pad_balance IN OUT [--injections I.json] [--ramp 2]`, `... check BOARD`; finish part
`balance` (gate off, journal entries); harness post step `balance` (`haslam_arms.py --post rewiden,zones,balance`);
`tombstone_check.py --model physics` (each track a semi-infinite fin: no chains under KiCad's Python).

## B5. Bench: rwrz+neck_selective vs +balance (power_width_bench, seeds 1-3, --time 120)

Replayed, not re-routed: `balance_replay.py` copies each finished `rwrz+neck_selective` run (routed and post-passed
with the selective-neck code at d6e95d1d) and runs the `balance` post step (pad_balance with its DRC gate, then the
harness gate; currents by the fallback rule, no injections) on its final board; both are rescored by
`run_arm.py --rescore`. The routing is deterministic per board and seed and balance is the last step, so this is the
arm's result if the routing reproduces (the queue on this host could not run the 24 re-routes).

| arm (12 runs) | ratio warnings (tombstone_check) | physics warnings (pad_balance, tracks followed) | physics, tracks as semi-infinite fins (tombstone_check --model physics) | necks / mm | hazards | land entry mm per board | bench neck mm per board | width_check failing nets | DRC errors, unrouted |
|---|---|---|---|---|---|---|---|---|---|
| rwrz+neck_selective | 51 | 16 | 22 | - | - | 38.7 | 8.26 | 12 | 0, 0 |
| +balance | 38 | **3** | 9 | 13 / 5.0 | 3 | 37.3 | 8.26 | 12 | 0, 0 |

Per board (ratio / physics warnings, control → balance): buck_tssop 18/6 → 12/0, ldo_sot23 3/3 → 0/0, dense_cross 17/6 →
13/2, obd_u301 13/1 → 13/1.

1. The physics judge flags 16 of the 51 ratio warnings: 0603 MLCC decaps on a 1.5 mm GND track (C7, C8 on
   buck_tssop and dense_cross, C309 on obd_u301 s3) and the ldo_sot23 0402 resistor R1 on its 1 mm VIN track.
2. Necks: 13, all at 0 A (a decap or pull-up land), 0.25 x 0.25 mm on most 0603 (ΔT 1.28 → 1.15 K), 0.45 x 0.5 on one,
   0.25 x 0.75 mm on the 0402 (0.40 → 0.31 K); all within 1 mm of the land, so the bench neck mm is unchanged, land
   entry falls 1.4 mm per board. Kept by both DRC gates on every run; completion and width_check unchanged.
3. Left as hazards (`land_unbalanced`): two lands the net passes through (2 tracks: dense_cross s2 C7, obd_u301 s3
   C309) and one whose track branches 0.21 mm from the land (dense_cross s1 C8).
4. The ratio heuristic still counts 38 (the 0603 resistors, and the necked parts it measures the same).
5. **Margins are thin.** Every control failure is within 1.25x of its allowance (C7: 1.28 K against 1.28). The count
   depends on the ramp: on the seed-1 boards the control fails 0 parts at 1 K/s, 5 at 2 K/s, 16 at 3 K/s, and the
   necks sized at 2 K/s fix 2 of the 16 at 3 K/s. The judge's verdict on this bench is "marginal at a typical ramp";
   the tolerance anchor (B1.4) and the ramp decide whether it fires.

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
  radial fin K0/K1); width verdict film: `width_check.py` `film_g` (branch `width/physics-verdict`).
- J-STD-020 (ramp-up ≤ 3 K/s) for the ramp range; the default 2 K/s is between it and EFD's 1 K/s.
