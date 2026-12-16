<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# M8a passive coupon protocol, revision 1

Draft for fixture and fabricator review. Keep the blind measurements with an independent operator. No fabrication release or measured performance is implied.

## Before predictions

1. Use the six saved KiCad boards and boards.json. Retain the exact board hashes and protocol. Each board is 40 × 40 mm with two 24 mm branches of nominal width 0.50 mm. Nominal copper/core/copper is 18/382/18 µm. Transition and plane coupons use two 0.4 mm drills with 0.8 mm lands. Confirm finished hole, plating, finish, mask, actual stack, material, tolerances, handling and probe access with the fabricator. A new export requires a new commitment.
2. Allocate three separate specimens per geometry. Randomize acquisition order and retain specimen labels across DC and AC. Record panel position, lot, cross-section evidence, finished dimensions, temperature and instrument calibration certificates in each specimen archive. Use the same stack and process across roles. Reserve straight and solid for calibration. Withhold rotated (37°), spaced (5 mm), transition (bottom trace) and slot (angled edge notch in copper) from fitting.
3. Define the positive loop as J1 → J2 on A, then J4 → J3 on B. The ordinary gap between centerlines is 3 mm. Rotate or translate probe heads with the lands. Document contacts and reference planes on a fixture drawing. The mesh import check assumes a centered 0.30 mm diameter contact on each 1.8 mm land. Determine actual drive and sense contact areas before prediction. Include contact spreading in the fixture model or its uncertainty. Stop if the fixture residual cannot be bounded.
4. Freeze fixture ID, equipment, excitation, settling, bandwidth, limits on ambient variation, temperature correction, standard measurements, de-embedding and uncertainty budget in the model manifest before blind acquisition. Include solver revision, mesh settings, materials and the calibration record hashes. The manifest is externally reviewed. The tool binds its bytes and does not verify its scientific contents.

## Capture and comparison

- DC uses separate force and sense contacts on each land. Measure each branch in the stated direction at equal positive and negative current magnitude, checking self-heating and offset drift. Sum signed branch voltages for each polarity. Supply those sums as plus_V and minus_V, and the positive current magnitude in A. The evaluator computes the sum of branch resistances by current reversal.
- For AC measure differential impedance at J1/J3 with J2/J4 shorted at the far reference plane. Calibrate and remove fixture and short contributions to the four land planes. Retain unprocessed complex sweeps, calibration standards, residual check and repeat connections. Report signed series reactance in ohms at exactly 1 and 10 MHz. Compare X/(2πf) with the same simulated port definition. Investigate any nonpositive inductance or failed de-embedding separately. Do not fit exclusions after unblinding.
- Supply absolute expanded uncertainty in Ω or H for each derived result, with coverage factor, confidence interpretation, repeats, covariance, drift and calibration contributions documented. Use one raw/<specimen>.zip per specimen with all three captures and their supporting records. Record its SHA-256 on every corresponding row. Use settings and uncertainty_budget as references into the archive. Record measured plating from the lot witness even for coupons without vias.
- Source and probe configuration must match across specimens at a given metric. Repeat the calibration procedure when the fixture changes. Do not pool results from incompatible runs.
- Complete calibration first. For each role fill the prediction CSV and bind each row to the SHA-256 of model.json. Record the printed commitment in a timestamped independent store before revealing measurements. Use a separate copy of the packet for each model revision. A local digest alone cannot establish blinding.
- Compare every specimen individually. Within means the prediction is within 5% of every positive value in the measurement interval. Outside means no value is compatible. Otherwise report inconclusive. Keep all misses and failed captures. Record the cause and use new independent geometries after refitting.

## Replay

From the packet directory with Python 3.11+ run `python bench8.py . calibration` or `python bench8.py . blind` to compute the commitment after filling the predictions. After acquisition add `--compare DIGEST` using the previously recorded external digest. Archive the report and all inputs. Empty templates must fail. These gates cover passive DC resistance and loop inductance only. They cannot qualify the converter.
