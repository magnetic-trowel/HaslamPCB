# Power copper on real routed boards, without KiCad

`bench.py` runs the power pass's planning step (`PowerCopper.vector_or_widen`) on routed boards in this repository. It uses the test fixtures' synthetic export info, with the board's own Default net-class clearance from its `.kicad_pro`, and the fills stored in the board file, so KiCad isn't needed. It then scores every power and ground net with the sheet solver (`haslam.physics.width.physics_net`), using the evaluator's DC plan as per-pad currents:
- loss in mW
- drop against 1% of the rail voltage
- heat and current-density failures

```sh
OPENBLAS_NUM_THREADS=1 python -I tools/research/routing/copper_bench/bench.py "$PWD" off,auto
OPENBLAS_NUM_THREADS=1 python -I tools/research/routing/copper_bench/bench.py "$PWD" x5 '{"x5": {"optimization": "auto", "max_width": 5}}'
```

It prints one line per board and variant, and writes the per-net rows to `rows-<board>-<variant>.json` in the current directory.

Limits:
- **No DRC.** The synthetic rules flag about 30–60 violations that are already on the input boards. No DRC gate runs, and nothing is refilled.
- **Pours count as solid copper.** Thermal-relief spokes aren't modelled.
- **Heat uses two models.** Heat on tracks uses the fin model, and heat on pours the sheet approximation, so a heat figure from a pour can't be compared with one from tracks.

Use it to rank variants quickly. A sprint decides.

## Results, 2026-12-11 (obd-solar routed-s1; bme280-array fab)

With the fixtures' 0.2 mm clearance; the board's own is 0.15 mm, see the second table.

| Variant | obd-solar rail loss | Failing nets | bme280 +1V8 |
|---|---:|---:|---:|
| main's normal pass, quiet nets planned without `per_net` | 248 mW | 3 | 0.15 mW |
| quiet nets planned with `per_net` (CHG_OUT, 0.6 A, is no longer skipped) | 203 mW | 2 | 0.15 mW |
| + optimizer `auto`, before the two fixes below (multi-pad rails were skipped) | 248 mW | 3 | 0.15 mW |
| + optimizer with DC-plan injections and the routed width kept | **180 mW** | 2 | 0.13 mW |
| + 5 mm width cap | 179 mW | 2 | 0.13 mW |
| + pours kept on nets the optimizer leaves unmet (e2608210) | 165 mW | 2 (VBAT also fails current density) | 0.13 mW |

The remaining VBAT and VBUS heat failures come from 0.127 mm tracks carrying about 1 A between close neighbours, for example a 24 mm stretch on VBAT. Neither widening nor a pour can fix that. It needs the router to give the rail width.

With the board's 0.15 mm clearance; all rows include the quiet-nets fix (`per_net`):

| Variant | obd-solar rail loss | Failing nets | Violations | bme280 +1V8 |
|---|---:|---:|---:|---:|
| optimizer off | 198.4 mW | 2 | 30 | 0.15 mW |
| optimizer `auto`, symmetric widening only (`sided: false`) | 175.3 mW | 2 | 30 | 0.13 mW |
| + one-sided strips (`_sided`) | **169.3 mW** | 2 | 29 | 0.12 mW |

One-sided widening lowers the loss on every net. VBAT's hottest stretch (9.3 mm at y 36.48) still can't grow. On one side /USB/BB_VCC already sits at clearance. On the other, the switch-node keep-out (2 mm from the L301 pads) applies.
