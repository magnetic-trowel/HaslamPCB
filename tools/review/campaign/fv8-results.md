# R8 independent DC check

**Version scope.** This archive and `fv8.net_model` use the full via land
as an ideal electrode, as did review through 0.5.6. The 0.5.7 pilot
conducts through the ring to the drill wall. The [via checks](annulus8-results.md)
compare both models separately on identical files and currents.

The Cartesian solver confirmed **16 reductions in copper loss and voltage drop**. One return comparison remained unresolved at both resolutions and with both solvers. Four of 18 submitted edits failed draft validation and received no numerical credit.

## What was compared

We selected the largest non-ground loss on each of six starts using the 0.25 mm finite-element result before comparing the arms. The extra return was analog1-211 GND. Each drive specifies the same pads and currents on both layouts. A row represents one prescribed current distribution on one net. The numbers do not estimate converter efficiency, AC pickup, temperature, or whole-board Pareto preservation.

All entries are **µW of copper loss**, averaged over the two finest-grid origins. The minimum in each row is bold only when resolved. A dash indicates failed draft validation.

| Start | Net | Original | Ordinary | Experiments | Distribution |
|---|---|---:|---:|---:|---:|
| analog1-211 | VCC | 2.02495 | **0.20241** | 0.65116 | 0.73809 |
| usb1-347 | +5V | 17.45378 | **1.70577** | — | 7.14141 |
| buck5-347 | +3.3V | 5,876.46 | — | **1,236.07** | 3,386.46 |
| down1-211 | Net-(Output_5vDC1-Pin_1) | 22,517.65 | 2,880.00 | 7,022.53 | **2,048.62** |
| up3-569 | Net-(D1-Pad2) | 1,500.70 | — | 203.63 | **73.22** |
| buck6-211 | /FC_5V | 19,597.94 | **1,806.94** | — | 10,298.89 |
| analog1-211 | GND | 0.21000 | 0.16115 | **0.14514** | 0.21000 |

On analog1 GND the distribution edit moved the finest Cartesian mean by −0.00173% and the finest checker estimate by +0.00472%. The ranges overlap in both methods. The direction is unresolved. On up3, distribution reduced the selected DC probe loss by 95.1% while broadside switch-node area grew from 8.073 to 12.645 mm². Its adjacent-layer parallel-plate estimate increased from 0.213 to 0.334 pF. That geometric estimate excludes fringing and does not predict emissions.

## Discretization and independent checks

The finite-volume solver clips orthogonal face apertures, splits disconnected copper within cut cells, contracts ideal contacts and solves Kirchhoff’s equations on a resistor network. The independent checker triangulates the copper. Both assume ideal pads and plated pad contacts, 20 °C copper, the declared or default stackup, and 20 µm via plating. The finite-volume adapter shares the file reader and geometric utilities. Its numerical assembly and solve are independent of the finite-element sheet solver.

The checker used nominal pitches of 500 and 250 µm and distinct observed meshes. The Cartesian pitches were 50, 25 and 12.5 µm on five primary nets, 50, 37.5 and 25 µm on every down1 arm to fit its broad pours, and 52.5, 37.5 and 28 µm on the return. Two grid origins were used at each pitch. We compared the checker’s two samples and the Cartesian envelope of the finest two levels separately. A directional result requires disjoint ranges within each method. These spreads are numerical diagnostics without statistical confidence guarantees.

Across the 24 layout-and-net observations the median absolute difference of the 250 µm checker relative to the finest Cartesian mean was 0.955%. The maximum was 4.415% on the original up3 switch net. Refining that finite-element solve to 15.625 µm moved 1.43444 mW to 1.49727 mW, close to 1.50070 mW Cartesian. Several larger sheets hit a mesh cap, so finer requested pitch alone cannot demonstrate convergence.

- Across the 17 paired changes, the median absolute discrepancy was 0.115 percentage points and the maximum was 0.881.
- The largest Cartesian mean shift between the last two levels was 0.2543%. The largest difference between the two finest-grid origins was 0.0845%.
- Peak normalized current-balance residual was 3.71 × 10⁻⁹. Peak relative mismatch between port work and resistive dissipation was 3.51 × 10⁻⁹.
- Independent test cases cover analytic straight and oblique conductors, parallel paths, unequal branches, a via, a slotted pour, a 5 µm gap crossing 40 µm cells, and transfer reciprocity.

## Return paths and contact sensitivity

In the high-impedance sense experiment the analog1 U1.3 minus R4.2 ground offset under the 10 mA return rose from +0.06659 µV to +0.09712 µV with ordinary and +0.09408 µV with experiments. Distribution retained +0.06659 µV. Both ordinary and experiments reduced the loss of the rail and its return while increasing this tiny reference offset. Buck5 R2.2 minus U1.6 under the 620 mA return fell from +8.147 µV to +4.693 µV with experiments and remained +8.147 µV with distribution. The mismatch after reversing drive and sense, normalized by the geometric mean of their self-resistances, stayed below 1.2 × 10⁻¹¹. This diagnostic measures only shared DC resistance.

The external motor3-local start and nine edits used the same two 0.5 A output probes on /A01B and /A02B. At 60 and 30 µm and two origins, distributing each drive equally over both device pads moved the start from 7.95416 to 8.07058 mW and distribution from 7.90253 to 8.01895 mW. Distribution, follow, redistribute and reverse were indistinguishable within the sampled ranges. The estimated gain of 51.63 µW was stable under the alternate contact model. The 116.42 µW shift in absolute loss exceeds the gain. Real package current sharing remains unknown.

## Follow-up on the two public proposals

We repeated the comparison for the two edits offered to an editor on the
same six drafts and seven drives. This creates 21 single-rail geometries
and 14 paired changes, including the analog return. The checker and
finite-volume method both resolved 13 reductions in loss and drop. Both
left the balanced up3-569 change unresolved. The median absolute discrepancy
in loss was 1.92%, with a maximum of 5.06%. The median discrepancy in
percentage change from the same parent was 0.218 percentage points, with
a maximum of 2.061 points. The largest shifts from grid refinement and
origin were 0.243% and 0.299% respectively, rounded up. The maximum relative
current and power residuals were below 4.8 and 3.8 parts per billion.

The saved-board reviewer has a different contact adapter from the cold
checker. We compared each of its single-net estimates directly to the
same finite-volume references. At each setting we count distinct meshes.
Percentages below use the finest available result for each of the same
21 cases, including a previous mesh when further refinement is capped.
Times are median seconds for a new net solve on a busy machine.

| Requested pitch in mm | New meshes | Median absolute difference | Largest | Seconds |
|---:|---:|---:|---:|---:|
| 0.5 | 21 | 3.33% | 10.27% | 0.084 |
| 0.25 | 21 | 1.84% | 4.95% | 0.137 |
| 0.125 | 21 | 0.94% | 2.89% | 0.198 |
| 0.0625 | 16 | 0.69% | 2.89% | 0.270 |
| 0.03125 | 6 | 0.31% | 2.89% | 0.283 |
| 0.015625 | 4 | 0.31% | 2.89% | 0.273 |

Start with the paired 0.5 and 0.25 mm screen for these boards. If the
choice depends on a small difference, repeat all contenders together at
0.25 and 0.125 mm. A repeated grid supplies no new information. Keep
both choices if the comparison remains unresolved. These measurements
cover selected rails on six familiar designs. They give no general error
bound for a new board.

## Replay

Use the full Haslam Python environment with NumPy, SciPy and Shapely. The replay reads completed native checks and keeps raw diagnostics under a private output directory. Supply the existing R8 campaign root containing `starts`, `data`, `live` and `checks`. The optional local campaign supplies the motor3 sensitivity. Fallback roots for separately completed cold checks are accepted via `--checks` and `--motor-checks`.

```sh
cd tools/review/campaign
OPENBLAS_NUM_THREADS=1 python -m unittest test_fv8
OPENBLAS_NUM_THREADS=1 python fv8_audit.py "$CAMPAIGN" "$PRIVATE_OUTPUT" --motor "$CAMPAIGN/local"
OPENBLAS_NUM_THREADS=1 python fv8_audit.py "$CAMPAIGN" "$CARDS" --cards
cd "$CAMPAIGN"
OPENBLAS_NUM_THREADS=1 python "$C/refinement8.py" "$CARDS/audit.json" "$CARDS/refinement.json"
```

The summary and paired rows appear in `audit.json`. Use a fresh output directory for an uncached replay. Keep the trusted input campaigns and cached results read-only outside the optimization process.
