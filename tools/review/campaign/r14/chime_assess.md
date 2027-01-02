# Chime supplementary assessment

Run from the directory containing these scripts, with Python 3.10 or newer and the standard library. Point `DATA` at a local copy of the R14 CSV export root containing the three directories below.

```sh
python chime_assess.py "$DATA" > chime-check.json
CHIME_DATA="$DATA" python test_chime_assess.py -v
```

Without `CHIME_DATA`, the tests run synthetic controls and skip the three export checks. The assessment reads the exact exported bytes with LF line endings. It checks each SHA-256 before parsing and leaves every input unchanged. The eight CSVs are separate from these scripts.

| Directory | Required files | Evidence |
| --- | --- | --- |
| chime-fv | strict-fv.csv, strict-fv-three.csv | Independent cut-face DC envelopes over two and three spacings, including both grid phases and contact variants |
| chime-electric | strict-static.csv, strict-fields.csv | DC and magnetic response, signed transfer components and joined heat results at 0.272 and 0.2429375 mm |
| chime-electric | strict-charge.csv | Both Maxwell directions under two panel models on the same two field meshes |
| chime-thermal | strict-thermal.csv | Area-weighted and equal-supported-cell heat, power balance and center-only holds |
| chime-electric | strict-fields-sensitivity.csv, strict-fields-sensitivity-support.csv | One additional spacing for three drawings and the geometry-only search record |

Five distinct strict drawings represent seven submissions. Match by full job and pitch. A shared drawing counts once. Only seeds 12721 and 58309 have two different strict drawings. A direction describes the left drawing and needs disjoint sampled ranges. These ranges show sensitivity to the recorded assumptions. They do not bound continuum error.

## Reading the comparisons

* The two field grids and the independent cut-face grids retain separate ranges. Use the signed sum of x, y and via terms before taking pickup magnitude. Shared and inductive probes use 0.3 A and 30 MA/s separately. Their sum would require a waveform model.
* Both directions of the switch-to-feedback pair pass on all 20 electrostatic observations. Ten reverse columns have positive entries on other nets. Keep those full-column holds. For both seeds each shared panel convention resolves lower coupling on the left, while the pooled envelope overlaps. No switch voltage slew was supplied.
* All ten original center-only heat maps and the three extra cases show positive off-mask loss and remain held. Both clipped-substrate models preserve power. They vary heater and branch deposition together. Equal-supported weights each positive-support mesh cell equally.
* A pickup order change motivated a separate sensitivity. The fixed geometry-only sequence screened 45 central spacings. None passed all five drawings. The first accepted 12721 pair at 0.25746875 mm also supported one 58309 drawing. The exported trace retains 57 topology holds, 136 early skips and 29 screen-only admissions alongside the three selected drawings.
* For 12721 the extra grid reduces the pickup magnitude difference to +4.33 µV. The endpoint ordering still reverses. Both ground-sense and drive self-inductance ranges now overlap. Loss, maximum drop and absolute shared response remain higher on capacity2. Read `sensitivity_with_extra_mesh` separately for that seed. It is null for 58309 because its other drawing was unsupported. The extra pitch has no additional electrostatic or cut-face result.

The checker verifies the tabulated identities, algebra, reported residuals, balances and selection trace. It does not reconstruct private meshes or rerun the solvers. All results are post-freeze diagnostics. No original hold, score or qualification changes.
