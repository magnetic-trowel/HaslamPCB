# M19n.23 spatial guidance on routed hosts

This is a two-pair ablation on known hosts. It checks that the joint host router can actually select a different pose and retain specialist copper. Two boards and one seed cannot estimate general yield or establish a better optimizer.

## Protocol

Use the MT3608 `up3` and XT30 `buck6` host inputs and their earlier dispatch menus, checked by SHA-256. Both arms get the exact same blank host, locks, original specialist layout variants, stock poses, capacity-aware port placement and anticipated obstacle costs. Strip earlier spatial additions from both menus. The spatial arm adds new legal translations from the two-face congestion map and lets the host pick on spatial cost alongside W and displaced area. The script checks that the control poses also exist in the spatial arm. This measures the combined proposal and pick policy. It cannot distinguish their separate effects.

Run the production `haslam.joint.cli run` with the specialist menu explicitly set and zero follow-up host repair iterations, as in the population router. The `--no-modules` flag turns off a separate generic module pass. Verify the selected switching macro on the output, including pad identity, transformed positions, retained traces, vias and zone outlines. A fallback without the selected specialist does not count as specialist delivery.

Each arm gets 120 counted work seconds and seed 2713. Use one worker and one Freerouting slot, sequentially, with control first on up3 and spatial first on buck6. Counted work differs from measured CPU and elapsed wall time. CPU is the Linux user plus system time for the launcher and completed children. The frozen code and shared JIT cache were reused. Menu construction, KiCad verification and field replay are outside the route budget. Independent verification uses fresh refills on isolated copies with the source rules.

On a KiCad-enabled Linux installation with HaslamPCB and its dependencies available, run

```sh
python tools/research/converter/spatial_ablation23.py runs \
  --case up3 "$UP3_BOARD" "$UP3_DISPATCH" \
  --case buck6 "$BUCK6_BOARD" "$BUCK6_DISPATCH" \
  --seconds 120 --seeds 2713
```

The manifest must name the original dispatch offer directory. Use a new directory for each campaign. The script leaves the arm-specific menus, joint router logs and reports, verified boards, DRC reports and `results.json`. The specialist readback uses the production geometry checker. The route output is an intermediate host board before the separate application, width, assembly or population-promotion gates.

## Routed observations

Both arms delivered 2/2 mechanically clear specialist layouts with zero KiCad errors and zero open connections. Both spatial runs actually chose a spatial-only pose. The MT3608 menu had eight variants and 22 control poses plus 22 new poses. The XT30 menu had 21 variants and 117 control poses plus 64 new poses. The host filtered the latter to 162 poses for spatial scoring. Menu preparation consumed 1.11 → 2.12 CPU seconds for MT3608 and 4.37 → 6.89 for XT30.

| Host | Arm | Offer and feed | Controller x, y (mm), angle | Trace mm | Board vias | Charged s | CPU s | Wall s |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| MT3608 | Control | 2 full | 102.2635, 69.0760, 180° | 101.43 | 3 | 96.93 | 161.79 | 157.07 |
| MT3608 | Spatial | 2 full | 106.3885, 69.0760, 180° | 89.40 | 4 | 101.55 | 69.53 | 83.88 |
| XT30 | Control | 21 track | 114.7992, 130.3635, 270° | 250.92 | 13 | 127.08 | 103.03 | 101.99 |
| XT30 | Spatial | 7 full | 112.2992, 131.2005, 180° | 235.22 | 12 | 220.47 | 165.92 | 161.31 |

Treat these as matched requested budgets only. First-in-pair CPU timings include possible JIT warm-up and the bench was shared. The joint router exceeded the requested work on XT30. Combined DRC and fill charges (`drc_zone`, `drc_run`, `zone_fill`, `fill_run`) increased from 78.48 to 148.84 s, while exact placement checks increased from 8.64 to 14.11 s. These data support neither a speedup nor an improvement in general yield.

## Electrical follow-up

Moving the same MT3608 stage 4.125 mm toward the output shortened copper length by 11.9%. The host physics score fell from 2.569 to 2.382. Independent signed terminal-current replay on the actual routed geometry found **21% higher cycle-averaged copper loss**. Nearly the entire penalty came from the common return.

| Resistive sheet replay | Control | Spatial |
| --- | ---: | ---: |
| Total at 0.25 mm pitch (mW) | 16.302 | 19.715 |
| Total at 0.16 mm pitch (mW) | 16.370 | 19.813 |
| Ground only at 0.16 mm (mW) | 13.270 | 16.691 |
| Input at 0.16 mm (mW) | 0.439 | 0.675 |
| Output at 0.16 mm (mW) | 0.765 | 0.551 |
| Switch node at 0.16 mm (mW) | 1.896 | 1.896 |

Reproduce each row with `boost_currents19n27.py runs/up3/ARM-2713/verify/board.kicad_pcb --load-a .535056932711949 --pitch-mm .16` and repeat at .25. The assumed load comes from the earlier up3 screen. This uses an independent 3 V to 5 V ideal continuous-conduction cycle, 22 µH at 1.2 MHz, and the common resistive sheet backend. It omits high-frequency redistribution, diode and switch drops, and thermal feedback. The second pitch checks sensitivity and cannot prove convergence. XT30 needs its own operating-point evidence before a comparable electrical conclusion.

Keep spatial guidance as an additional proposal source. Preserve the competing baseline until actual routed return and power losses have been evaluated with a consistent operating point. Geometry alone would have rewarded the higher-loss MT3608 candidate.
