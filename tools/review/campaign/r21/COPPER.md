<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R21 copper edits on saved routes

**The combined edit reduced simulated copper loss on every eligible route in the supplemental tests. The new local supply option lowered loss on six of nine.** The two circuits with eligible routes both lacked a common primary field comparison for their full menus. Every prospective selection was held or unavailable. These results describe the saved alternatives after grading.

## Which comparisons survived?

The three branches were a literal Astra revision, the same model given a physical review, and the R20 deterministic revision. Each eligible revision received combined, balanced, guarded and local options on four separate copies. The previous release comparison keeps the deterministic parent and its original three edits. Its local option appears only in the equal-budget experiment.

Combined widens traces and adds other copper such as pours or vias. Balanced redistributes widening according to where the original route dissipates power. Guarded limits changes near sensitive nets. Local adds a supply connection on an inner layer.

| Circuit | Start 41843 | Start 79357 | Independent supplemental evidence |
|---|---|---|---|
| Camera | None | None | All six revisions displaced mounting holes |
| Edge | None | None | Disconnected pads, placement error or no measured fit |
| Socket | All three branches | All three branches | Refined finite-volume checks on the full menu and field checks on two smaller groups |
| Video | R20 | Astra and R20 | Common automated-only field grids plus refined finite-volume checks |

Nine of 24 revisions qualified. All 36 resulting edits passed the saved and refilled checks. This gives 45 saved automated assignments across four of eight starts. The tables retain the other 75 automated slots with their reasons. The two starts on a circuit share a human reference. Socket and Video passed the human gate with the original fill. Camera failed mechanical feasibility and Edge failed the original native check. The copper stage handled excluded Camera revisions only as metadata.

The R20 editor reproduced the operations and final copper of all 27 available legacy controls. Thirteen unrefilled files differed only in 169 fresh, unreferenced object identifiers. KiCad 10.0.9 warned about a missing API schema on its version check. Both the saved and refilled DRC reports were checked independently.

## Local supply and return

Each local edit added an internal supply pour with two through vias. Eight used In2.Cu and one used In1.Cu. New planar supply metal ranged from 5.74 to 45.86 mm². The least contact area across the two ends was 0.0941 mm². The largest displaced share of any modeled ground layer was 1.83%. Preserving connections did not guarantee low return resistance.

| Circuit and branch | Local change in DC loss | Combined change in DC loss |
|---|---:|---:|
| Socket 41843 · Astra | −8.4 to −2.0% | −89.2 to −88.4% |
| Socket 41843 · aided Astra | −21.7 to −17.3% | −88.2 to −87.6% |
| Socket 41843 · R20 | −17.1 to −8.1% | −91.3 to −90.5% |
| Socket 79357 · Astra | −3.5 to +1.2% · overlap | −89.9 to −89.1% |
| Socket 79357 · aided Astra | −1.5 to +1.9% · overlap | −88.7 to −88.0% |
| Socket 79357 · R20 | −6.5 to +0.4% · mixed | −87.6 to −86.6% |
| Video 41843 · R20 | −40.8 to −29.9% | −85.2 to −82.9% |
| Video 79357 · Astra | −35.6 to −23.9% | −88.2 to −87.0% |
| Video 79357 · R20 | −39.2 to −33.8% | −89.5 to −88.3% |

Video uses the matched automated field calculation at 0.1875 and 0.1125 mm and all four finite-volume contact checks. Socket uses the four finite-volume checks alone at 0.28 and 0.228 mm. Each percentage compares the edited board with its own parent, over all required intervals within each method. A negative change saves power. These deterministic ranges express model and mesh variation.

The operating loads impose 85 mA on Video and 90 mA on Socket. On Socket 79357, the R20 local edit lowered +5V loss by 10.7–21.6% but raised ground loss by 5.3–35.1% across the contact tests. The net change spanned −6.5 to +0.4%. The ground penalty consumed 20–38% of the supply savings on matched samples. On all three Video routes, local supply reduced peak drop while the sense voltage, mutual inductance, receiver capacitance and area-contact temperature intervals overlapped. Combined increased clamped receiver capacitance on all three.

Balanced lowered loss on all nine routes. Guarded had no clear loss direction under the strongest common evidence for each circuit. On Video 79357 the guarded Astra edit lowered sense voltage even though the loss checks were mixed.

## Same copper opportunities, separate decisions

Only Socket supplied both Astra revisions and R20 at both starts. With equal access to the four edits, the aided branch had higher finite-volume loss than the unaided branch in nine of ten same-role comparisons. It was lower only for balanced at 79357. Combined led within each branch. At 41843 R20 combined beat both Astra branches. At 79357 unaided Astra combined beat the other two. The new local option changed neither result. These are repeated comparisons on one circuit.

The aided menu had higher minimum loss than the unaided menu on both starts. Against the previous release with its three controls, the aided menu had higher minimum loss on 41843 and lower on 79357. Neither result resolves the primary comparison. On Video 79357, the unaided combined edit also beat the R20 menu on the common automated grids.

Two independently graded Socket subsets could share field grids with the human reference. In each case power is in µW and the intervals shown use the field calculation. Loss directions also require the land and finished-wall finite-volume checks and both coordinate overlays.

| Start and revision | Human, as saved | Starting revision | Combined |
|---|---:|---:|---:|
| 41843 · aided Astra | 286.21–288.14 | 119.63–121.98 | 14.25–14.30 |
| 41843 · R20 | Same file and grids | 96.73–107.32 | 8.77–9.13 |
| 79357 · unaided Astra | 287.58–288.14 | 85.24–87.15 | 8.72–8.89 |

At 41843, R20 combined dissipated 35.9–39.2% less power than aided Astra combined. Its magnetic coupling was higher at 220–222 versus 125–143 pH. The +5V to /RX panel estimate was also higher at 1.875–1.881 versus 0.999–1.012 fF. At 79357, combined reduced loss by 89.1–90.0% against its unaided parent but increased receiver coupling from 0.453–0.454 to 0.644 fF. The coverage model agreed on the direction. In both subsets, the alternative area-contact temperature ranges overlapped between each edit and its parent.

## What the portable tool selected

The 40 sealed menus cover all eight starts and five policies, including branches that could not run. Twenty-three lacked candidates. All 17 nonempty menus held on charge. The ten nonempty Socket menus also flagged the copper and fill-precision checks. The DC inspection leads are recorded separately in `diagnostics.csv` and earn no selection credit. The recorded portable steps took 11,243 seconds summed across repeated and concurrent runs. Median edit generation took 85 seconds and replay took 15 seconds.

## Evidence

Open `index.html` in the exported copper folder for the drawings and overlays. `copper-dc.png` retains the held primary results alongside both supplements. `copper-socket-roles.png` aligns the three revisions. `copper-probes.png` shows non-loss effects. `copper-targeted.csv` retains each method, scope and comparison. `copper-rails.csv` and `copper-returns.csv` separate the supply, ground and other contributions.

See [the copper protocol](copper21.md) for eligibility, exact controls and replay commands. None of these estimates validate manufactured performance, routing clearance beyond the checked rules, or safety.
