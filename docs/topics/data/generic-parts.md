<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Generic parts: value ranges for parts without a part number

Scope: `haslam.parts.generic` (low, typical and high of a part of which only class, value, size or rating are known, from the full records), its measured accuracy, and where the board physics uses it. Not here: records and part lookup -> [parts-library](parts-library.md); class values used where the library refuses -> [component-priors](../../research/physics/component-priors.md).
Keys: haslam.parts.rowtable, parts/tables, class tables, generic part, generic parts, haslam.parts.generic_joint, joint draws, Population, between-maker variance, random effect, REML, within-series spread, generic_calibration, generic_swap, fallback part, haslam.parts.generic, haslam.excite.generics, haslam.circuit.capacitors, capacitor technology, polarized, non-polar, low impedance, general purpose, leave-one-out, held-out series, conformal quantile, SERIES_MIN, same_as, shared_as, independent source, RANGE_ONLY, aluminium electrolytic, polymer capacitor, ripple current, class 1 ceramic, assumed DCR, assumed ESR, assumed ESL, assumed saturation current, generic_report, Winkler score, Refusal, unmatched part

## Estimation method of generic parts

1. Source: a product series, or several that print one table. `same_as` and `shared_as` on a value or curve ([parts-library](parts-library.md)) join them, also across makers; a record without them stands for its own series. Each source is one vote.
2. Law: `log y = b0 + Σ b·log(fact) + maker`, least squares over the records of the class with a random part for the maker, whose variance the records give (restricted maximum likelihood, `generic._mixed`). `generic.LAWS` lists the facts per quantity. Inductors by L and side alone have physical exponents (`generic.FORMS`): DCR ∝ L/side², 40 K current ∝ L^-0.5·side^1.29.
3. Range: weighted quantiles of the residuals within makers, each spread by what a maker not seen adds: a t distribution with the variance between makers plus that of the law at the asked facts, and the degrees of freedom so few makers leave. Weight of a source: `exp(-d²/2)`, d² = `x'(X'WX)⁻¹x` from its nearest record to the query, in units of a bandwidth of 0.5 (`WIDTH`), widened until 19 whole votes count. Low and high are the 5 % and 95 % conformal quantiles, typical the median, each a mean over one whole vote so that a gap between two values is no step. No source enters or leaves at an edge, so 1 % steps in value, size and voltage move a typical value by at most 5 % beyond the law for inductors and ceramic ESR and bias loss (`test_parts_generic.py`; exceptions under weak spots).
4. Dielectric class, technology, channel polarity, an inductor's core, a MOSFET's semiconductor select the records; they enter no law. Two populations of one class are a fact of its law: low-impedance and general-purpose cans (`general`), switching diodes and rectifiers (`signal`, from the words of the text).
   A ceramic's dielectric comes from the text or the part number (`GRM155R7…` is X7R). Where neither tells it, the range covers class 1 and class 2 from 100 pF to 22 nF, and the typical value is that of class 1 below 1 nF, of class 2 from there: on 14,597 boards the capacitors that tell it are 97 % and more class 1 below 100 pF, 30 % at 1 nF, 11-32 % up to 22 nF and at most 2 % beyond [C].
5. Order: a value stated on the board; the record of a part number in the value, footprint or part-number fields; the generic; the class value of the simulator. A generic never replaces a recorded value. A number in `facts.parts.REF.mpn` is the part's only one (`haslam.parts.identity`), and three things are resolved from what the board says before it is written in. Identity, for records and name patterns: the stated number, in place of every part number in the board's value, footprint name, description and fields. Kind and subtype: those of the number's record (its class), else what the name patterns read in the number, else what the board's text and circuit said, which the brief's and the evaluation's assumptions tell, as they do where record and board disagree (the record holds). Value, ratings and body: the board's, read from the text as filed, before the number is written over it (`Footprint.board_says`); a quantity beside a displaced number stays (`4u7-TMK212AB7475KG-T`: 4.7 µF; `2M2-RC0603`, `WSL2512-0.005R`), a code inside the number or behind it goes (`SRP5030-3R3M`, `CDRH6D28-4R7`). The board's own number, or another reel of it, changes nothing. Where the library has no record of it, none of the board's part is used either, and the assumptions say so. What the record leaves out (the ESR, ESL or C(V) of a ceramic, the ESR of a can, DCR or Isat of an inductor, on-resistance, Coss, Cj or VF) is filled from comparable parts, with its range; the basis then says `its record states no ESR`, the ledger calls it a prior, and the advisor asks where it matters.
6. Bias loss is read at fixed voltages and joined into a curve that never falls; past the records it goes on with the law's exponent.

A `Refusal` is false and carries its reason. Limits:

| Refused when | Limit from |
|---|---|
| fewer than `SERIES_MIN` = 19 independent sources | the outermost of n values bounds a tail of 1/(n+1); 5 % needs n = 19 |
| fewer than 19 without the largest maker | the range then cannot be tested on a maker it has not seen; it held 48-70 % for beads [C] |
| value, size or bias outside the convex hull of the records' facts (log) | no extrapolation of the part itself |

A rating, a height or the capacitance of a polarized capacitor outside the hull counts as the nearest one the records hold beside the other facts, up to a factor 1.5 (`HOLD`): held-out parts there are 75-100 % inside (on-resistance of SiC by its current 59 %), beyond it as few as none (`generic_report.py reach`) [C]. Farther out it is refused.

### Electrolytic cans: two populations

- Low impedance: the sheet prints an ESR or impedance at 100 kHz. General purpose: it prints a ripple current only, so its ESR is derived. At equal heating `I²·R(100 kHz) = 1.26 mW·D^1.07·H^0.62` (D, H in mm), fitted to the series that print both.
- Checks: on low-impedance makers left out of the fit, derived over printed ESR is 1.06 in the median, 0.47-1.41 for 5-95 %. For general-purpose series it is 0.82 of what the dissipation factor gives in the median. A ripple current counts at 105 °C and at 100 kHz by the sheet's own frequency factor; series without one are left out.
- General-purpose series have 2-5 times the ESR of low-impedance ones of the same size and value.
- Which population: the record of the part number, else the records whose numbers open with the same letters where they agree, else the words `low ESR`, `low impedance`, `general purpose` in the text. Otherwise the range covers both and the typical value is their geometric middle, the median of an even mixture (assumed: the text does not say which). The basis names the population.

### Inductors and N-MOSFETs: populations

One law over RF coils and power inductors, or over silicon, SiC and GaN, gives a range no part has. Each is a population with its own law (`same`).

| Population | What decides | Records |
|---|---|---|
| inductor, magnetic core | the core or material the sheet names (ferrite, composite, powder, iron, alloy, metal); no record has a field for it, so it is read from summary and family | 4,205 name it |
| | no core named: a saturation current (nothing else saturates), or sold as power inductor or choke | 842 |
| | neither: the records whose numbers open with the same letters (LQH, LQM) | 22 |
| inductor, no magnetic core | the sheet says ceramic, air core, thin film or RF, and names no magnetic material | 1,338 |
| N-MOSFET, SiC or GaN | the sheet names the semiconductor | 139, 76 |
| N-MOSFET, silicon | named (599), or none named (421): makers name the other two | 1,020 |

- The text decides where it can: the part number, a series in the value or in the footprint's name, else a word that tells it by itself: `air core`; `ferrite`, `shielded`, `semi-shielded`; `SiC`, `GaN`, `silicon`. Then that population answers alone.
- Other words shift the odds of a core (`generic.coil_odds`): the share of the coil series without a magnetic core whose records say `RF`, `ceramic` or `power` in their `summary` or `family` field, over that of the magnetic ones; `unshielded` holds for every coil without a magnetic core and for a quarter of the magnetic series whose records say either. What a sheet says beyond these fields is not counted. In 0603, 100 nH `unshielded` is 92 % one without a magnetic core, against 76 %; 2.2 µH `multilayer ceramic` in 0805 18 %, against under 1 % [C].
- Otherwise value and size give the share of each population, from the numbered parts of 14,597 boards, a board one vote (`generic.COIL_SHARE`, `FET_BOARDS`): 357 boards with inductors, 72 with a coil without a magnetic core. In 0603 its share is 76 % at 0.1 µH, 41 % at 0.22 µH, 14 % at 0.47 µH, 4 % at 1 µH, under 1 % at 2.2 µH. A share below one board of the evidence is none. With the number struck out, the population of the record is among those taken for all of these boards; the shares were fitted to the same boards.
- `facts.parts.REF.technology` states it for a board: `magnetic core` or `no magnetic core`, `silicon`, `SiC` or `GaN`. It goes over the board's words, and the assumptions tell a contradiction; a record goes over both. One that parts of the kind do not have is an error. The advisor asks for it where a second population holds more than 5 % or nothing tells its share.
- N-MOSFETs up to 100 V: 1,092 of 1,093 boards silicon, so silicon is taken. Above 100 V only 8 boards have a numbered one (4 silicon, 3 GaN, 1 SiC): even odds, said to be no evidence.
- The range is that of the mixture, and `basis` names the populations, their shares, the evidence and what would settle it. Where one that gives no answer holds more than 5 % of the parts there is none, except above 100 V, where the text names it.
- A coil without a magnetic core has no saturation current. Of an open inductor the saturation current is that of the magnetic ones, and the text says so.

Coss of an N-MOSFET from 30 mm² alone, high/low, one law: 138; silicon alone 64, with GaN 91, with SiC 128. GaN alone spans 1,500, and no record of SiC is near that body.

Makers left out, one record drawn from each series. Before: one law over the class. After: a law for each population [C].

| Population | Quantity, from | Series | Before: refused, inside, width, error | After: refused, inside, width, error |
|---|---|---|---|---|
| magnetic core | DCR (L, side) | 470 | 0 %, 99 %, 37.3, 1.60 / 1.75 | 1 %, 90 %, 7.9, 1.46 / 1.62 |
| no magnetic core | DCR (L, side) | 68 | 0 %, 88 %, 153, 2.69 / 3.59 | 0 %, 94 %, 19.7, 1.44 / 1.73 |
| magnetic core | Isat (L, side) | 274 | 5 %, 87 %, 5.13, 1.54 / 1.59 | the same |
| silicon | on-resistance (V, I, area) | 925 | 1 %, 96 %, 7.17, 1.39 / 1.51 | 1 %, 94 %, 5.43, 1.36 / 1.48 |
| SiC | on-resistance (V, I, area) | 135 | 1 %, 94 %, 4.89, 1.41 / 1.46 | 10 %, 89 %, 2.38, 1.15 / 1.23 |
| GaN | on-resistance (V, I, area) | 76 | 18 %, 56 %, 5.72, 2.24 / 2.18 | 54 %, 97 %, 4.75, 1.40 / 1.45 |
| silicon | Coss (area) | 993 | 0 %, 95 %, 126, 2.42 / 2.75 | 1 %, 91 %, 52, 2.23 / 2.59 |
| SiC | Coss (area) | 135 | 0 %, 91 %, 88.9, 2.47 / 2.91 | 8 %, 82 %, 17, 1.74 / 2.07 |
| GaN | Coss (area) | 76 | 0 %, 97 %, 112, 4.37 / 4.23 | 39 %, 78 %, 13500, 7.08 / 7.07 |
| silicon | Coss (V, I, area) | 923 | 1 %, 94 %, 13, 1.62 / 1.87 | 1 %, 92 %, 11.1, 1.59 / 1.84 |
| SiC | Coss (V, I, area) | 135 | 1 %, 98 %, 7.88, 1.32 / 1.48 | 10 %, 91 %, 4.15, 1.38 / 1.46 |
| GaN | Coss (V, I, area) | 76 | 18 %, 98 %, 13.7, 1.81 / 1.78 | 54 %, 80 %, 14.1, 1.70 / 1.68 |

GaN loses in Coss from the package alone: 5 makers say too little about a sixth, and it is not used ([below](#which-typical-values-replace-the-class-value)). On boards (number struck out, that maker left out) the DCR of the 312 boards with a magnetic core lies inside 85 % of the time at width 10.5, before 100 % at 69; for the 72 with another coil 90 % at 9.3, before 100 % at 110.

### Which typical values replace the class value

A generic typical value replaces the simulator's class value only where its mean error is not larger with whole series held out AND with whole makers held out. Otherwise the generic gives its range and the class value stays the typical one (`excite.generics.RANGE_ONLY`). A range replaces a class range only by the better interval score in both. So a GaN transistor needs its rated voltage, and for Coss its current or on-resistance beside (`generic.NEEDS`); interval scores, generic against class range, series out and makers out [C]:

| GaN, from | On-resistance | Coss | Used |
|---|---|---|---|
| I | 5.42 / 6.38, 8.15 / 7.41 | 3.92 / 4.51, 9.44 / 4.47 | no |
| area | - | 7.69 / 4.53, 9.35 / 4.94 | no |
| V, area | 5.60 / 6.39, 6.61 / 7.21 | 5.42 / 4.54, 6.59 / 4.57 | on-resistance |
| V, I | 2.66 / 6.38, 2.75 / 6.97 | 2.61 / 4.53, 3.56 / 4.41 | both |
| V, on-resistance | - | 1.12 / 4.53, 1.26 / 4.35 | yes |

Without them the class range stands, its assumption says why, and the advisor asks for the part number. On makers not seen Coss from V and I holds 77 % of the real values, from V and on-resistance 85 %.

## Joint draws of the quantities of one part

`generic_joint.draws(kind, facts, quantities, same)` returns a `Population`: weighted vectors of values, each a real record moved to the asked facts by the laws, with one maker's part drawn for all its quantities. It refuses exactly where `estimate` does.

- Shared: parts of one text and footprint are one purchase, so one row holds for all of them (`key`). Parts of another value share at most the series (`sources`) and scatter by `within`, the covariance among the parts of a series.
- `unit`: median log(maximum/typical) where records print both, a maker's bound from piece to piece: DCR 0.18, on-resistance 0.24, Coss 0.28, VF 0.14, clamp voltage 0.16. For the other quantities it is unknown (nan).
- `components`: the populations a text leaves open, each with its share and the evidence for it. No evidence: `basis` is empty, shares are equal, and results are to be told for each population (`only`).
- Parts of one text are one unknown: at every corner the evaluator takes one whole record for all of them (`beliefs.Parts`). The vertices put unidentified parts at the design point of the 5 % tail, not all at their ends; stated tolerances and class ranges keep their ends. `possible_parts.holds` is the share of possible parts that keep a limit with everything else typical; 0 means none does.

### Whole records against fitted correlation and independence

Same margins, joined in different ways, on parts of makers left out. Score: mean CRPS of the sums and differences of two log values, in units of their spread; less is better. ±: standard error of the difference to whole records over redraws of the makers (`generic_calibration.py together`). Measured before inductors and MOSFETs were split into populations on a smaller library (2,311 inductors, today 6,407) [C].

| Pair (facts) | Rank correlation | Whole records | Fitted rank correlation | Independent |
|---|---|---|---|---|
| can, electrolytic: ESR, ripple (D, H, C, V) | -0.83 | 0.700 | +0.001 ± 0.002 | +0.066 ± 0.008 |
| can, polymer: ESR, ripple (D, H, C, V) | -0.69 | 0.801 | -0.001 ± 0.004 | +0.032 ± 0.006 |
| N-MOSFET: on-resistance, Coss (V, I, area) | -0.71 | 0.732 | -0.002 ± 0.004 | +0.036 ± 0.014 |
| P-MOSFET: the same | -0.48 | 0.737 | -0.001 ± 0.005 | +0.019 ± 0.009 |
| inductor: DCR, Isat (L, side) | -0.42 | 0.742 | +0.000 ± 0.002 | +0.020 ± 0.005 |
| inductor: DCR, Isat (L, side, height) | -0.13 | 0.798 | -0.009 ± 0.004 | -0.007 ± 0.005 |
| Schottky: Cj, VF (V, I, area) | -0.42 | 0.721 | +0.005 ± 0.002 | +0.010 ± 0.005 |
| class 2 ceramic: ESR, ESL (C, area) | -0.11 | 0.851 | -0.004 ± 0.003 | -0.002 ± 0.003 |
| class 1 ceramic: ESR, ESL (C, area) | +0.24 | 0.947 | -0.011 ± 0.004 | -0.008 ± 0.004 |

Whole records and a fitted correlation are equally good where the quantities hang together; independence is worse there. Whole records are used because they need no model. Where there is hardly a dependence they are no better, and for class 1 ceramics a little worse.

### Spread between makers, series and parts

Standard deviation of the log value beyond the law (`generic_calibration.py split`) [C]:

| Quantity (facts) | Between makers | Between series of a maker | Within a series |
|---|---|---|---|
| inductor DCR (L, side), magnetic core | 0.29 | 0.54 | 0.35 |
| inductor DCR (L, side, height), magnetic core | 0.31 | 0.50 | 0.27 |
| inductor DCR (L, side), no magnetic core | 0.28 | 0.68 | 0.53 |
| inductor Isat (L, side) | 0.27 | 0.44 | 0.14 |
| inductor Isat (L, side, height) | 0.25 | 0.39 | 0.15 |
| class 2 ESR (C, area) | 0.10 | 0.31 | 0.27 |
| class 2 ESL (C, area) | 0.29 | 0.21 | 0.12 |
| class 1 ESR (C, area) | 0.37 | 0.00 | 0.53 |
| polymer can ESR (D, H, C, V) | 0.11 | 0.28 | 0.27 |
| electrolytic can ESR (D, H, C, V) | 0.00 | 0.44 | 0.32 |
| Schottky Cj (V, I, area) | 0.16 | 0.54 | 0.26 |
| N-MOSFET on-resistance (V, I, area), silicon | 0.19 | not separable | not separable |

### Why ranges fell short on makers not seen

Measured on a smaller library (2,311 inductors, today 6,407), with inductors and MOSFETs each under one law. Makers differ as a whole: Coilcraft's DCR lies at 0.66 of what the others let expect, KEMET's ESL at 0.74, Kyocera AVX's at 1.50. One vote a source treats the 85 series of one maker as 85 independent facts. The part for the maker counts makers instead. 90 % ranges, makers left out, inside and interval score (width + miss/5 %, logs) [C]:

| Quantity (facts) | Without: inside, score | With: inside, score | Series left out, score: without, with |
|---|---|---|---|
| inductor DCR (L, side) | 81 %, 3.00 | 89 %, 2.59 | 2.41, 2.49 |
| inductor Isat (L, side) | 80 %, 2.51 | 90 %, 2.16 | 2.10, 2.17 |
| inductor 40 K current (L, side) | 70 %, 3.81 | 86 %, 2.26 | 2.02, 2.09 |
| class 2 ESL (C, area) | 79 %, 2.39 | 95 %, 1.84 | 1.34, 1.56 |
| class 2 ESR (C, area) | 92 %, 2.00 | 90 %, 1.96 | 1.91, 1.88 |
| class 1 ESR (C, area) | 85 %, 4.20 | 85 %, 3.97 | 3.00, 2.94 |
| polymer can ESR (D, C) | 87 %, 2.37 | 88 %, 2.12 | 2.00, 1.88 |
| N-MOSFET Coss (area) | 89 %, 5.04 | 92 %, 5.14 | 4.46, 4.63 |

- Class 1 ESR stays at 85 %: one of five makers (Yageo) has 0.45 of the others' ESR.
- PN capacitance from the package alone got worse by the maker's part (score 3.08 to 3.65) and better by telling switching diodes from rectifiers (2.51).

The typical value moves too. Three forms on the same held-out parts, 26 quantities, at most 3 records a source; score: (|error of the median|/2 + 0.05·interval score)/1.5, which rewards centre and width; mean change against the law without the maker's part, ± over redraws of the 71 makers [C]:

| Form | Series out | Makers out | Both |
|---|---|---|---|
| law with the maker's part (used) | +1.9 ± 1.3 % | -3.3 ± 1.4 % | -0.7 ± 1.2 % |
| its range, shifted to the earlier typical value | +1.0 ± 0.3 % | -1.1 ± 0.5 % | -0.0 ± 0.2 % |
| its range, the earlier typical value inside it | +0.8 ± 0.3 % | -2.0 ± 0.9 % | -0.6 ± 0.5 % |

- Over both ways the forms do not differ beyond the sampling error, nor does the maker's part gain on the law without it: its gain is in parts of makers not seen, foremost inductors and class 2 ESL. The one-law form stays: the others need two fits, and their typical value is not the median of the joint draws.
- Error of the typical value alone: +1.6 ± 1.8 % with series out, -1.7 ± 1.2 % with makers out.
- N-MOSFET on-resistance (error 1.44 to 1.53 with series out): one maker with 44 of 410 series lies at 0.4 of the others. It is a maker of GaN transistors: with silicon as its own population the error is 1.42 with series out and 1.47 with makers out. The tables of this section still hold both.
- Class 1 ESR (1.75 to 1.85 with makers out): five makers get nearly equal votes, so one at 0.45 of the others pulls the centre down for all.
- Few makers carry most quantities. Their effective number (by share of sources) is 3-5 for inductors, ceramics, PN and Schottky diodes and MOSFETs, 5-7 for protectors, 7-8 for polymer cans, 13-14 for electrolytic cans. Only the cans' coverage on makers not seen is well tested.

## Accuracy of generic parts by quantity

Measured on the library of 24,059 full records; with fewer records more is refused [C]. Inside: share of real values within low..high (nominal 90 %). Width: median high/low. Error: factor between typical and real value, median / mean over sources. Cans: D diameter, H height. Kind: switching diode or rectifier.

| Class | Quantity | From | Records | Sources | Makers | Series out: refused, inside, width, error | Makers out: refused, inside, width, error |
|---|---|---|---|---|---|---|---|
| inductor, magnetic core | `dcr_mohm` | L, side | 5069 | 472 | 31 | 0 %, 92 %, 7.89, 1.43 / 1.61 | 1 %, 90 %, 7.84, 1.45 / 1.63 |
|  | `dcr_mohm` | L, side, height, current | 2542 | 267 | 18 | 1 %, 96 %, 3.14, 1.19 / 1.27 | 7 %, 92 %, 3.08, 1.22 / 1.29 |
|  | `dcr_mohm` | L | 5069 | 472 | 31 | 0 %, 89 %, 80.4, 2.55 / 3.10 | 0 %, 88 %, 81.1, 2.60 / 3.17 |
|  | `isat_A` | L, side | 2566 | 274 | 18 | 1 %, 92 %, 5.17, 1.51 / 1.57 | 4 %, 88 %, 5.1, 1.55 / 1.59 |
|  | `isat_A` | L, side, height | 2566 | 274 | 18 | 1 %, 95 %, 4.48, 1.44 / 1.48 | 4 %, 92 %, 4.6, 1.49 / 1.52 |
|  | `irms_A` (not used) | L, side | 3697 | 368 | 24 | 0 %, 88 %, 4.63, 1.37 / 1.47 | 2 %, 86 %, 4.5, 1.38 / 1.48 |
|  | `irms_A` | L, side, height | 3697 | 368 | 24 | 0 %, 92 %, 4.57, 1.35 / 1.42 | 2 %, 90 %, 4.75, 1.37 / 1.45 |
| inductor, no magnetic core | `dcr_mohm` | L, side | 1338 | 68 | 11 | 2 %, 96 %, 16.6, 1.46 / 1.75 | 3 %, 92 %, 22.1, 1.49 / 1.77 |
|  | `dcr_mohm` | L | 1338 | 68 | 11 | 0 %, 90 %, 49.2, 1.96 / 2.43 | 1 %, 90 %, 42.8, 1.96 / 2.48 |
| class 2 ceramic | `esr_mohm` | C, area | 547 | 232 | 6 | 3 %, 91 %, 3.92, 1.23 / 1.32 | 4 %, 90 %, 4.03, 1.25 / 1.33 |
|  | `esl_nH` | C, area | 466 | 185 | 5 | 4 %, 98 %, 4.27, 1.27 / 1.31 | 5 %, 95 %, 5.18, 1.35 / 1.39 |
|  | `loss_ratio` | C, area, bias | 522 | 236 | 6 | 3 %, 96 %, 10.9, 1.43 / 1.54 | 5 %, 95 %, 11.3, 1.45 / 1.57 |
| class 1 ceramic | `esr_mohm` | C, area | 218 | 91 | 5 | 4 %, 95 %, 15.5, 1.63 / 1.69 | 10 %, 85 %, 19.9, 1.79 / 1.86 |
|  | `esl_nH` | C, area | 217 | 91 | 5 | 4 %, 97 %, 5.6, 1.29 / 1.34 | 10 %, 92 %, 5.41, 1.41 / 1.42 |
| electrolytic, low impedance | `esr_100kHz_mohm` | D, H, C, V | 1206 | 66 | 20 | 1 %, 95 %, 8.44, 1.35 / 1.46 | 1 %, 95 %, 8.72, 1.36 / 1.47 |
|  | `esr_100kHz_mohm` | D, C | 1206 | 66 | 20 | 0 %, 91 %, 8.62, 1.47 / 1.60 | 1 %, 91 %, 8.54, 1.47 / 1.60 |
|  | `esr_100kHz_mohm` | C, V | 1206 | 66 | 20 | 0 %, 90 %, 6.63, 1.47 / 1.58 | 0 %, 90 %, 6.59, 1.47 / 1.58 |
|  | `ripple_A` | D, H, C, V | 1075 | 55 | 20 | 1 %, 96 %, 3.32, 1.21 / 1.24 | 1 %, 97 %, 3.42, 1.20 / 1.25 |
|  | `ripple_A` | D, C | 1075 | 55 | 20 | 0 %, 90 %, 3.74, 1.34 / 1.38 | 1 %, 91 %, 3.73, 1.33 / 1.39 |
|  | `ripple_A` | C, V | 1075 | 55 | 20 | 0 %, 91 %, 2.9, 1.24 / 1.28 | 0 %, 91 %, 2.9, 1.24 / 1.28 |
| electrolytic, general purpose | `esr_100kHz_mohm` | D, H, C, V | 157 | 13 | 9 | 4 %, 94 %, 11, 1.65 / 1.71 | 5 %, 95 %, 11.2, 1.63 / 1.71 |
|  | `esr_100kHz_mohm` | D, C | 157 | 13 | 9 | 3 %, 95 %, 15.2, 1.59 / 1.68 | 4 %, 96 %, 15.1, 1.58 / 1.67 |
|  | `esr_100kHz_mohm` | C, V | 157 | 13 | 9 | 1 %, 93 %, 13.2, 1.73 / 1.76 | 3 %, 93 %, 12.8, 1.70 / 1.76 |
|  | `ripple_A` | D, H, C, V | 157 | 13 | 9 | 4 %, 95 %, 3.65, 1.32 / 1.33 | 5 %, 95 %, 3.63, 1.33 / 1.34 |
|  | `ripple_A` | D, C | 157 | 13 | 9 | 3 %, 95 %, 4.78, 1.23 / 1.32 | 4 %, 95 %, 4.82, 1.23 / 1.31 |
|  | `ripple_A` | C, V | 157 | 13 | 9 | 1 %, 93 %, 4.26, 1.34 / 1.40 | 3 %, 93 %, 4.19, 1.33 / 1.40 |
| aluminium polymer | `esr_100kHz_mohm` | D, H, C, V | 672 | 56 | 12 | 2 %, 95 %, 4.2, 1.27 / 1.35 | 2 %, 92 %, 4.19, 1.29 / 1.37 |
|  | `esr_100kHz_mohm` | D, C | 672 | 56 | 12 | 0 %, 89 %, 3.71, 1.27 / 1.39 | 1 %, 88 %, 3.93, 1.30 / 1.41 |
|  | `esr_100kHz_mohm` | C, V | 672 | 56 | 12 | 1 %, 90 %, 3.47, 1.27 / 1.36 | 1 %, 89 %, 3.54, 1.27 / 1.37 |
|  | `ripple_A` | D, H, C, V | 587 | 47 | 12 | 2 %, 95 %, 2.57, 1.17 / 1.22 | 3 %, 93 %, 2.6, 1.18 / 1.23 |
|  | `ripple_A` | D, C | 587 | 47 | 12 | 1 %, 91 %, 2.71, 1.21 / 1.25 | 1 %, 91 %, 2.84, 1.21 / 1.26 |
| PN diode | `cj_5V_pF` | V, I, area, kind | 197 | 74 | 9 | 8 %, 94 %, 5.31, 1.35 / 1.43 | 10 %, 89 %, 5.41, 1.39 / 1.47 |
|  | `cj_5V_pF` | area | 197 | 74 | 9 | 0 %, 96 %, 16.6, 1.45 / 1.66 | 3 %, 94 %, 23.4, 1.66 / 1.81 |
|  | `vf_V` | V, I, area, kind | 211 | 89 | 10 | 7 %, 96 %, 1.79, 1.12 / 1.13 | 9 %, 95 %, 1.82, 1.12 / 1.15 |
| Schottky diode | `cj_5V_pF` | V, I, area | 363 | 183 | 17 | 2 %, 95 %, 7.84, 1.37 / 1.51 | 8 %, 95 %, 8.03, 1.43 / 1.56 |
|  | `cj_5V_pF` | area | 363 | 183 | 17 | 1 %, 95 %, 138, 2.00 / 2.61 | 2 %, 95 %, 123, 2.13 / 2.71 |
|  | `vf_V` | V, I, area | 379 | 221 | 19 | 2 %, 97 %, 1.98, 1.11 / 1.16 | 7 %, 95 %, 2, 1.12 / 1.17 |
| N-MOSFET, silicon | `rds_on_mohm` | V, I, area | 925 | 925 | 31 | 1 %, 94 %, 5.42, 1.36 / 1.46 | 1 %, 94 %, 5.43, 1.36 / 1.48 |
|  | `rds_on_mohm` | V, area | 995 | 995 | 31 | 1 %, 93 %, 55.4, 2.20 / 2.45 | 1 %, 93 %, 54.8, 2.26 / 2.49 |
|  | `coss_pF` | area | 993 | 993 | 30 | 0 %, 92 %, 50.6, 2.19 / 2.57 | 1 %, 91 %, 52, 2.23 / 2.59 |
| N-MOSFET, SiC | `rds_on_mohm` | V, I, area | 134 | 134 | 7 | 3 %, 93 %, 2.43, 1.15 / 1.21 | 12 %, 88 %, 2.37, 1.16 / 1.23 |
|  | `rds_on_mohm` | V, area | 134 | 134 | 7 | 1 %, 90 %, 13.5, 1.83 / 1.99 | 10 %, 89 %, 15, 1.83 / 2.02 |
|  | `coss_pF` | area | 134 | 134 | 7 | 0 %, 89 %, 15.7, 1.64 / 1.97 | 8 %, 82 %, 17, 1.79 / 2.08 |
| N-MOSFET, GaN | `rds_on_mohm` | V, I, area | 76 | 76 | 5 | 5 %, 96 %, 3.55, 1.20 / 1.32 | 54 %, 97 %, 4.75, 1.40 / 1.45 |
|  | `rds_on_mohm` | V, area | 76 | 76 | 5 | 3 %, 100 %, 246, 3.00 / 3.05 | 45 %, 98 %, 264, 2.77 / 2.89 |
|  | `coss_pF` | area | 76 | 76 | 5 | 1 %, 100 %, 2.02e+03, 9.26 / 6.35 | 39 %, 78 %, 1.35e+04, 7.08 / 7.07 |
| P-MOSFET | `rds_on_mohm` | V, I, area | 323 | 323 | 25 | 2 %, 95 %, 4.9, 1.33 / 1.42 | 2 %, 93 %, 5.15, 1.32 / 1.43 |
|  | `rds_on_mohm` | V, area | 326 | 326 | 26 | 1 %, 93 %, 19.3, 1.71 / 2.03 | 1 %, 92 %, 19.7, 1.76 / 2.07 |
|  | `coss_pF` | area | 325 | 325 | 26 | 0 %, 90 %, 30.6, 1.77 / 2.06 | 1 %, 90 %, 23.6, 1.80 / 2.07 |
| protector, one-way | `vclamp_V` | VRWM | 904 | 230 | 32 | 0 %, 89 %, 2.75, 1.19 / 1.26 | 1 %, 89 %, 2.71, 1.19 / 1.26 |
| protector, two-way | `vclamp_V` | VRWM | 770 | 246 | 30 | 0 %, 91 %, 2.86, 1.20 / 1.27 | 1 %, 91 %, 2.73, 1.20 / 1.26 |

### Generic typical values against the class values

Error of the typical value, median / mean over sources, for the same parts [C]. Worse in: share of 1,000 redraws of the sources in which the generic's mean is the worse one. Used: the generic value is the typical one.

| Quantity | Size (area or can D², mm²; inductor side, mm) | Series out: generic | class value | worse in | Makers out: generic | class value | worse in | Used |
|---|---|---|---|---|---|---|---|---|
| `dcr_mohm` from L, side, magnetic core | all | 1.43 / 1.61 | 1.48 / 1.66 | 0 % | 1.45 / 1.63 | 1.48 / 1.66 | 2 % | yes |
|  | 0-2.2 | 1.98 / 2.17 | 2.01 / 2.32 | 0 % | 2.07 / 2.30 | 2.01 / 2.30 | 53 % |  |
|  | 2.2-3.2 | 1.36 / 1.67 | 1.35 / 1.68 | 46 % | 1.35 / 1.69 | 1.35 / 1.68 | 58 % |  |
|  | 3.2-5 | 1.48 / 1.59 | 1.50 / 1.64 | 2 % | 1.48 / 1.60 | 1.50 / 1.64 | 6 % |  |
|  | 5-8 | 1.41 / 1.56 | 1.47 / 1.61 | 0 % | 1.41 / 1.57 | 1.47 / 1.61 | 1 % |  |
|  | 8 and more | 1.39 / 1.50 | 1.42 / 1.55 | 1 % | 1.39 / 1.53 | 1.42 / 1.55 | 16 % |  |
| `dcr_mohm` from L, side, no magnetic core | all | 1.46 / 1.75 | 44.03 / 45.43 | 0 % | 1.49 / 1.77 | 44.02 / 45.31 | 0 % | yes |
|  | 0-2.2 | 1.45 / 1.70 | 42.93 / 44.70 | 0 % | 1.47 / 1.73 | 42.93 / 44.83 | 0 % |  |
|  | 2.2-3.2 | 2.10 / 2.81 | 67.49 / 47.66 | 0 % | 2.37 / 2.93 | 65.10 / 47.11 | 0 % |  |
| `irms_A` from L, side, magnetic core | all | 1.37 / 1.47 | 1.36 / 1.48 | 33 % | 1.38 / 1.48 | 1.36 / 1.48 | 76 % | no |
|  | 0-2.2 | 1.32 / 1.45 | 1.35 / 1.47 | 18 % | 1.30 / 1.45 | 1.33 / 1.47 | 14 % |  |
|  | 2.2-3.2 | 1.37 / 1.38 | 1.53 / 1.52 | 0 % | 1.38 / 1.39 | 1.53 / 1.52 | 0 % |  |
|  | 3.2-5 | 1.34 / 1.49 | 1.45 / 1.53 | 10 % | 1.36 / 1.52 | 1.45 / 1.53 | 32 % |  |
|  | 5-8 | 1.41 / 1.52 | 1.39 / 1.50 | 66 % | 1.41 / 1.54 | 1.39 / 1.50 | 89 % |  |
|  | 8 and more | 1.37 / 1.45 | 1.30 / 1.41 | 98 % | 1.37 / 1.45 | 1.29 / 1.40 | 99 % |  |
| PN `cj_5V_pF` | all | 1.45 / 1.66 | 8.12 / 11.85 | 0 % | 1.66 / 1.81 | 8.57 / 12.53 | 0 % | yes |
|  | 3-7 | 1.86 / 2.09 | 140.21 / 103.32 | 0 % | 2.45 / 2.42 | 140.21 / 103.32 | 0 % |  |
|  | 7-15 | 1.39 / 1.49 | 8.57 / 9.06 | 0 % | 1.44 / 1.53 | 8.57 / 9.06 | 0 % |  |
|  | 15 and more | 1.45 / 1.59 | 3.03 / 3.31 | 0 % | 1.77 / 1.79 | 3.05 / 3.50 | 0 % |  |
| Schottky `cj_5V_pF` | all | 2.00 / 2.61 | 2.46 / 3.49 | 0 % | 2.13 / 2.71 | 2.46 / 3.42 | 0 % | yes |
|  | 0-3 | 1.89 / 2.55 | 4.27 / 5.09 | 0 % | 1.89 / 2.58 | 4.27 / 5.09 | 0 % |  |
|  | 3-7 | 2.53 / 3.49 | 1.89 / 4.07 | 6 % | 2.67 / 3.58 | 1.89 / 4.07 | 7 % |  |
|  | 7-15 | 1.97 / 2.41 | 1.96 / 2.40 | 55 % | 2.33 / 2.53 | 1.96 / 2.40 | 86 % |  |
|  | 15 and more | 1.72 / 1.97 | 2.60 / 2.89 | 0 % | 1.82 / 2.03 | 2.32 / 2.64 | 1 % |  |
| N-MOSFET, silicon `coss_pF` | all | 2.19 / 2.57 | 3.15 / 3.71 | 0 % | 2.23 / 2.59 | 3.10 / 3.69 | 0 % | yes |
|  | 0-3 | 2.02 / 2.28 | 17.89 / 17.95 | 0 % | 2.07 / 2.32 | 17.89 / 17.95 | 0 % |  |
|  | 3-7 | 1.95 / 2.32 | 3.33 / 4.33 | 0 % | 1.92 / 2.33 | 3.33 / 4.33 | 0 % |  |
|  | 7-15 | 2.42 / 2.50 | 2.22 / 2.33 | 100 % | 2.43 / 2.54 | 2.22 / 2.33 | 100 % |  |
|  | 15 and more | 2.26 / 2.71 | 2.77 / 3.11 | 0 % | 2.28 / 2.73 | 2.74 / 3.08 | 0 % |  |
| N-MOSFET, SiC `coss_pF` | all | 1.64 / 1.97 | 2.19 / 2.58 | 0 % | 1.79 / 2.08 | 2.31 / 2.68 | 0 % | yes |
| N-MOSFET, GaN `coss_pF` | all | 9.26 / 6.35 | 3.04 / 3.09 | 100 % | 7.08 / 7.07 | 4.06 / 3.87 | 100 % | no (`generic.NEEDS`) |
|  | 7-15 | 13.03 / 11.94 | 4.85 / 4.35 | 100 % | 16.20 / 14.89 | 4.85 / 4.42 | 100 % |  |
|  | 15 and more | 2.70 / 2.79 | 3.04 / 3.14 | 9 % | 4.78 / 4.19 | 3.12 / 3.52 | 93 % |  |
| P-MOSFET `coss_pF` | all | 1.77 / 2.06 | 2.17 / 2.54 | 0 % | 1.80 / 2.07 | 2.17 / 2.51 | 0 % | yes |
|  | 0-3 | 2.16 / 2.04 | 6.19 / 4.88 | 0 % | 2.09 / 2.10 | 2.89 / 4.25 | 0 % |  |
|  | 3-7 | 1.62 / 2.01 | 2.09 / 2.49 | 0 % | 1.65 / 2.02 | 2.09 / 2.49 | 0 % |  |
|  | 7-15 | 2.35 / 2.25 | 2.74 / 2.70 | 0 % | 2.38 / 2.26 | 2.74 / 2.70 | 0 % |  |
|  | 15 and more | 1.77 / 2.08 | 2.05 / 2.35 | 0 % | 1.79 / 2.08 | 2.05 / 2.35 | 0 % |  |
| class 2 `esr_mohm` | all | 1.23 / 1.32 | 1.30 / 1.41 | 0 % | 1.25 / 1.33 | 1.30 / 1.40 | 0 % | yes |
|  | 0-0.3 | 1.19 / 1.39 | 1.33 / 1.52 | 12 % | 1.23 / 1.46 | 1.33 / 1.52 | 32 % |  |
|  | 0.3-0.8 | 1.24 / 1.34 | 1.51 / 1.50 | 0 % | 1.30 / 1.39 | 1.51 / 1.50 | 5 % |  |
|  | 0.8-2 | 1.23 / 1.40 | 1.31 / 1.48 | 0 % | 1.25 / 1.36 | 1.31 / 1.42 | 5 % |  |
|  | 2-4 | 1.18 / 1.22 | 1.38 / 1.36 | 0 % | 1.20 / 1.24 | 1.37 / 1.35 | 0 % |  |
|  | 4-6 | 1.21 / 1.29 | 1.27 / 1.38 | 0 % | 1.24 / 1.31 | 1.27 / 1.38 | 0 % |  |
|  | 6 and more | 1.29 / 1.33 | 1.26 / 1.34 | 30 % | 1.30 / 1.34 | 1.26 / 1.34 | 50 % |  |
| class 1 `esr_mohm` | all | 1.63 / 1.69 | 8.62 / 8.78 | 0 % | 1.79 / 1.86 | 9.06 / 8.95 | 0 % | yes |
|  | 0-0.3 | 1.79 / 1.94 | 3.95 / 5.54 | 0 % | 1.84 / 2.09 | 3.95 / 5.54 | 0 % |  |
|  | 0.3-0.8 | 1.73 / 1.75 | 8.62 / 9.36 | 0 % | 1.59 / 1.83 | 8.62 / 9.36 | 0 % |  |
|  | 0.8-2 | 1.55 / 1.65 | 10.32 / 9.54 | 0 % | 1.60 / 1.76 | 10.32 / 9.54 | 0 % |  |
|  | 2-4 | 1.51 / 1.56 | 10.42 / 9.35 | 0 % | 1.61 / 1.67 | 10.43 / 9.52 | 0 % |  |
|  | 4-6 | 1.71 / 1.55 | 7.56 / 8.31 | 0 % | 1.96 / 1.79 | 7.56 / 8.35 | 0 % |  |
|  | 6 and more | 1.77 / 1.91 | 7.14 / 8.76 | 0 % | 1.90 / 2.18 | 8.62 / 9.35 | 0 % |  |
| class 2 `esl_nH` | all | 1.27 / 1.31 | 1.24 / 1.36 | 1 % | 1.35 / 1.39 | 1.24 / 1.36 | 86 % | range only |
|  | 0-0.3 | 1.39 / 1.33 | 1.38 / 1.33 | 51 % | 1.52 / 1.44 | 1.38 / 1.33 | 90 % |  |
|  | 0.3-0.8 | 1.24 / 1.41 | 1.51 / 1.45 | 19 % | 1.29 / 1.51 | 1.51 / 1.45 | 79 % |  |
|  | 0.8-2 | 1.25 / 1.33 | 1.27 / 1.36 | 22 % | 1.34 / 1.42 | 1.27 / 1.36 | 90 % |  |
|  | 2-4 | 1.23 / 1.30 | 1.25 / 1.40 | 3 % | 1.37 / 1.38 | 1.28 / 1.41 | 31 % |  |
|  | 4-6 | 1.29 / 1.28 | 1.19 / 1.29 | 46 % | 1.38 / 1.33 | 1.19 / 1.29 | 83 % |  |
|  | 6 and more | 1.27 / 1.27 | 1.22 / 1.35 | 1 % | 1.32 / 1.34 | 1.22 / 1.35 | 37 % |  |
| class 1 `esl_nH` | all | 1.29 / 1.34 | 1.64 / 1.67 | 0 % | 1.41 / 1.42 | 1.64 / 1.68 | 0 % | yes |
|  | 0-0.3 | 1.23 / 1.44 | 1.24 / 1.42 | 54 % | 1.27 / 1.49 | 1.24 / 1.42 | 71 % |  |
|  | 0.3-0.8 | 1.29 / 1.37 | 1.64 / 1.66 | 0 % | 1.34 / 1.43 | 1.64 / 1.66 | 1 % |  |
|  | 0.8-2 | 1.32 / 1.31 | 1.27 / 1.47 | 4 % | 1.45 / 1.38 | 1.27 / 1.47 | 17 % |  |
|  | 2-4 | 1.21 / 1.34 | 1.79 / 1.84 | 0 % | 1.35 / 1.43 | 1.79 / 1.85 | 0 % |  |
|  | 4-6 | 1.28 / 1.33 | 1.62 / 1.66 | 1 % | 1.37 / 1.41 | 1.63 / 1.67 | 3 % |  |
|  | 6 and more | 1.38 / 1.36 | 2.00 / 1.80 | 0 % | 1.45 / 1.43 | 2.12 / 1.86 | 0 % |  |
| class 2 `loss_ratio` | all | 1.43 / 1.54 | 1.83 / 2.17 | 0 % | 1.45 / 1.57 | 1.84 / 2.19 | 0 % | yes |
|  | 0-0.3 | 1.26 / 1.41 | 1.56 / 1.66 | 0 % | 1.35 / 1.48 | 1.56 / 1.66 | 1 % |  |
|  | 0.3-0.8 | 1.44 / 1.52 | 1.68 / 1.92 | 0 % | 1.42 / 1.54 | 1.68 / 1.92 | 0 % |  |
|  | 0.8-2 | 1.35 / 1.49 | 1.77 / 2.05 | 0 % | 1.37 / 1.52 | 1.77 / 2.05 | 0 % |  |
|  | 2-4 | 1.36 / 1.51 | 1.84 / 2.19 | 0 % | 1.41 / 1.55 | 1.84 / 2.21 | 0 % |  |
|  | 4-6 | 1.43 / 1.54 | 2.22 / 2.43 | 0 % | 1.46 / 1.57 | 2.26 / 2.47 | 0 % |  |
|  | 6 and more | 1.57 / 1.71 | 2.27 / 2.55 | 0 % | 1.65 / 1.73 | 2.45 / 2.66 | 0 % |  |
| aluminium polymer ESR | all | 1.27 / 1.35 | 2.00 / 2.27 | 0 % | 1.29 / 1.37 | 2.00 / 2.26 | 0 % | yes |
|  | 0-26 | 1.17 / 1.25 | 2.00 / 2.09 | 0 % | 1.19 / 1.26 | 1.60 / 1.78 | 0 % |  |
|  | 26-41 | 1.25 / 1.40 | 2.22 / 2.45 | 0 % | 1.27 / 1.41 | 2.22 / 2.45 | 0 % |  |
|  | 41-70 | 1.29 / 1.34 | 2.00 / 2.21 | 0 % | 1.32 / 1.36 | 2.00 / 2.21 | 0 % |  |
|  | 70-110 | 1.25 / 1.31 | 2.00 / 2.13 | 0 % | 1.30 / 1.34 | 2.00 / 2.13 | 0 % |  |
| aluminium electrolytic ESR | all | 1.51 / 1.70 | 1.92 / 2.15 | 0 % | 1.52 / 1.70 | 1.92 / 2.15 | 0 % | yes |
|  | 0-26 | 1.49 / 1.71 | 1.93 / 2.18 | 15 % | 1.64 / 1.78 | 1.93 / 2.03 | 25 % |  |
|  | 26-41 | 1.38 / 1.68 | 1.89 / 2.12 | 0 % | 1.38 / 1.68 | 1.89 / 2.12 | 0 % |  |
|  | 41-70 | 1.67 / 1.83 | 1.76 / 1.95 | 8 % | 1.73 / 1.84 | 1.76 / 1.95 | 9 % |  |
|  | 70-110 | 1.51 / 1.62 | 2.16 / 2.36 | 0 % | 1.52 / 1.62 | 2.16 / 2.36 | 0 % |  |
|  | 110 and more | 1.46 / 1.57 | 2.35 / 2.37 | 0 % | 1.46 / 1.56 | 2.35 / 2.41 | 0 % |  |

- DCR from L and side: since the law has a part for the maker the generic value is the typical one, 1.61 against 1.66 with series out and 1.63 against 1.66 with makers out (worse in 0 % and 2 % of the redraws of the sources).
- DCR with the height or the rated current known as well: 1.53 or 1.40 mean against 1.66 or 1.61 with series out, 1.57 or 1.46 against 1.66 or 1.60 with makers out, so there too the generic value is the typical one.
- The 40 K current from L and side: mean error 1.47 with series out and 1.48 with makers out against 1.48 of what `loads.inductor_rating` computes (worse in 33 % and 76 % of the redraws), which stays. With the height it is 1.42 and 1.45 against 1.47 and 1.48, and is used.
- The ESL range of class 2 holds 95 % with makers out; no class range exists to compare it with.

Not answered for, by the limits above [C]: tantalum (16 of 23 sources are one maker's), tantalum polymer (11 of 26), aluminium hybrid (7 sources: most series print one shared table), film (15 polypropylene, 3 others), niobium oxide (3), Zener impedance (8 of 20 one maker's) and capacitance (7 of 23), the 40 K current of coils without a magnetic core (11) and their DCR by the rated current (10 of 24 one maker's), SiC Schottky diodes (13-16). Of no use: capacitance of protectors (width 1,300), rated current of a diode from its package (width 18), current gain and collector capacitance of a bipolar transistor from its package (width 9-23), on-resistance of a MOSFET from its package alone.

## Weak spots of generic ranges

- Makers of ceramics number 6 (class 2) and 5 (class 1); an ESR range of class 1 holds 85 % on a maker not seen.
- Coils without a magnetic core (RF chips, air coils) are answered since the library holds records of them (1,338). With the core unstated the range spans both kinds: 100 nH in 0603 0.79 Ω (0.018-2.2), 43 nH there 0.42 Ω (0.032-1.2), 220 nH in 0805 48 mΩ (0.014-1.5 Ω) [C]. A part number or a word that tells the core narrows it.
- Ferrite signal chips (wound or multilayer, high Q, no power rating) are 17 series, too few for a population: they lie at 4-8 times the DCR of a power inductor with a magnetic core, two of them (CW201212, CW252016) at 22-25 times, partly outside its range. 7 of 310 boards hold one.
- GaN records are 76 of 5 makers: with one maker left out half are refused, and from voltage and current Coss then holds 77 %. From less there is no estimate; state the part number.
- Ferrite beads: nothing in the board physics reads an estimate of one.
- Makers of cans print limits, not typical values, and many print the impedance at 100 kHz in place of the ESR: a new can at 20 °C is better than the limit of its own series. That does not make the estimate an upper value: a general-purpose can has more ESR than the typical value of an unknown series, and than the class value, which is that of low-impedance series. Cold and age raise it further.
- Small values are outside the records and keep the class value: cans below 2.2 µF at 4 mm, 4.7 µF at 6.3 mm, 10 µF at 8 mm.
- Without a body size the typical DCR (unless a current is stated), ESR and ESL of a ceramic stay the class values: the library's mix of sizes is not that of boards.
- A body side read from a courtyard is an upper bound; DCR then reads low.
- Data sheets mix typical and maximum values (`typ`, else `max`); 3,819 of 6,407 inductors give only a maximum DCR.
- A can whose footprint alone names it may be a polymer one: of the cans with a part number on 14,597 boards 64 of 262 are polymer or hybrid [C]. Value, size and voltage do not tell which: a share by them predicts the numbered cans of boards left out no better than the one share (log loss 0.501 against 0.486 by value and size, 113 boards; 0.543 against 0.525 with the voltage, 67). So the value is the median of the mixture and the range holds both, two decades. For a real polymer can the typical value stays 15-20 times too high: three cans in four are electrolytic. `polymer` or `electrolytic` in the value, `parts.REF.technology` or a part number settles it.
- An unknown series costs width: the ESR range of an electrolytic can is 20-33 times wide, against 7-15 where the population is known. With diameter and capacitance alone its typical value is then 1.97 off in the mean for a low-impedance can, where the class value is 1.94 off; for a general-purpose one 2.03 against 3.71 [C].
- Diode and MOSFET capacitance from the package alone spans one to two decades (Schottky 131x): state the part number, or at least the rated current. Of MOSFETs rated 0.5 A or less 47 % lie inside a range from the package alone and all 10 inside one that knows the current.
- MOSFETs with less than 30 pF get a typical Coss 3.4 times too high from the package alone (N silicon, makers left out). That is the choice of the small ones, not an error of the law: of its own draws those below 30 pF lie 3.5 times below the typical value, and it draws as many of them as there are (17 against 16 %). Over all parts of a body below 9 mm² typical over real is 1.07-1.28. With current and voltage stated the factor is 1.5 (P-channel 1.1).
- Protectors: low capacitance is no population of its own. One-way arrays below 1.5 pF clamp where the others do (real over typical 1.01-1.06) but spread 1.46 times against 1.30, to both sides. Stated, `cj_pF` enters the law: coverage of those 78 to 87 %. Below the range lie the ones that snap back (a holding voltage in the record; PUSB3F clamps at 2.9-4.6 V): 14 series, too few to answer. The board physics reads no estimate of a protector.
- Each MOSFET record counts as a series of its own, as `series` cannot tell its relatives: 210 of 1,567 have the on-resistance and the Coss of a sibling of the same maker (2N7000, 2N7002 and NDS7002A; one die in several packages). The numbers of independent sources in the tables for MOSFETs are too high by about that, and the ranges with whole series left out a little too good; those with makers left out are not touched [C].
- Weights count the series that were collected, not what boards hold. On boards the SOT-23 N-MOSFET with a part number has a median Coss of 13 pF (845 projects, mostly 2N7002 and BSS138), in the records 54 pF. It is not corrected: the generic stands for the switch of a converter, which is no such part.
- An electrolytic can's low-impedance and general-purpose populations have even shares, for want of evidence.

## Generic values in the board physics

`haslam.excite.generics` reads value, footprint and ratings of a board's text and returns SI values. `generics.can` reads the size of a can from its footprint. An IC that holds or drives a MOSFET is none. A stated current is not estimated over.

`haslam.parts.packages` reads the package names of libraries. It drops what does not change the body: the lead count of a TO outline or of SOT-223 (TO-252-2), a transistor's lead order (SOT23GDS), the maker, the soldering. It knows second names (DO-214AC is SMA, SOT-404 is D2PAK). It keeps a lead count that changes the body (SOT-23-5 is the body of SOT-23-6, not of SOT-23). A body size in the name goes before the median of the records, except for TO packages: one class's sheets draw those standing, another's lying. The pad size in `L_0805_2012Metric_Pad1.15x1.40mm_HandSolder` is no body size. An inductor's footprint named after a series the records know (SRN6045) has that series' body. An IPC-7351 name states it in 0.1 mm, two digits a side or three: `INDPM7366X300N` is 7.3 x 6.6 mm, `INDPM108102X400N` 10.8 x 10.2 mm; six digits that would make a body flatter than any inductor in the records are 0.01 mm (`INDP400400X250`: 4 x 4 mm). An underscore as decimal point (`9_2X6X5MM`) is not read as one.

Over the 14,597 boards of the census (one use = one footprint name on one board), without a body size from the name before and now:

| Class | uses | before | now | still not read |
|---|---|---|---|---|
| MOSFET | 2777 | 820 | 233 | names of one part (DMG1012T-7, CSD17311Q5) or none (`ICs`); SOT-23W, TO-225, SOT-143, PowerPAK 1212, ATPAK, SOTFL |
| diode | 8446 | 2882 | 1676 | no package (`ICs`, `D3`, `Diode_SMD`); A-405, SMF (DO-219AB), MELF, DO-27, TO-277A, SOT-416, SOD-523F, IPC names by lead span (SODFL, DIOM) |
| inductor | 4925 | 3550 | 2142 | no size (`Inductors`), series without a record or with bodies that differ (MD-4040, NR-40xx, FNR4020, CD43), radial and axial parts by diameter |

An inductor not read takes its courtyard as before; a diode or MOSFET without a stated rating gets no generic. Protectors have none from their package at all (their clamping voltage follows from the standoff voltage), so their names do not matter.
Where the board states another value than the record of its part number, the stated value stands without the record, and the assumptions open with `AMBIGUOUS`. A value field that holds only a part number takes L or C from its record. Two part numbers joined by `/` are alternatives: a range over both, also `AMBIGUOUS`.

### What kind of capacitor a text names

`haslam.circuit.capacitors.of(text, footprint)` is the one decision for the circuit roles, the structures, the simulators and the parts library. The strongest level that says anything decides:

| Level | Evidence |
|---|---|
| number | the record of the part number, else a maker's series by the form of the whole number (`GRM155R61...`, `A768MS108M...`, `EEHZA1H...`), else the one technology of all records whose numbers open with the same letters |
| word | dielectric code (X7R, C0G), `ceramic`, `tantalum`, `electrolytic`, `film`; `polymer`, `hybrid`, `poly` and `solid` qualify the body (`poly` on no polarized body: a film) |
| footprint | `CP_Elec`, `CAPAE`, `CP_EIA`, `C_Radial`, `C_Disc`, `C_Ceramic`, `C_Rect` with a film series, Eagle's `E2,5-6` |
| hint | case letter (`KEMET_D`), a polarity mark, a chip size, a diameter from 3 mm, a word in the library's name |

- `facts.parts.REF.technology` goes over all but the record of a part number.
- Words are matched whole, so `Murata_Electronics` or `Samsung_Electro_Mechanics` names no electrolytic and `TPS62821` no tantalum.
- Hints of one level that contradict each other: `AMBIGUOUS`; the footprint decides and the part keeps class values.
- Below 0.1 µF no electrolytic is made: such a value on an electrolytic's footprint is `AMBIGUOUS` and no electrolytic.
- Non-polar electrolytics (BP, NP, `bipolar`, a maker's bipolar series, KiCad's `C_Radial_D..mm_H..mm`) keep class values: no record is of one.
- A tantalum case is read from an EIA code, a case letter, or the letter behind the series in the part number (`TAJB`, `T491D`).

| Part | Quantities | Used by |
|---|---|---|
| ceramic chip capacitor | ESR, ESL; class 2: C(V)/C | `models.ceramic`: circuit, what-if edits, advice |
| aluminium electrolytic or polymer can | ESR; ripple current | `models.polar_model`: circuit; the ripple current in the assumption only |
| inductor | DCR; saturation current; with the height known the 40 K current | `models.inductor_dcr`: circuit and heat; the saturation current in the assumption only, the 40 K current to `loads.inductor_rating` |
| Schottky or PN rectifier | Cj | `beliefs.lookup`: switch-node capacitance |
| Schottky or PN rectifier whose kind, voltage and current are known | forward drop, of the same possible part as its Cj: the range at the rated current, moved to the carried one along the curves of the records of its kind (`board.moved_V`) | `heat.generic_drop`: conduction loss of a converter's rectifier and of a series diode. A record's own drop at the carried current goes before it; without kind or ratings the range over the records of the kinds left open stands (`board.kind_V`), and the ledger asks for the part number |
| MOSFET | on-resistance, Coss | `beliefs.lookup`: a cell reads them only where the part taken for its controller is itself the MOSFET; no ID or IF rating is estimated |

- Each is in the evaluation's `assumptions` (alike parts on one line) and the capacitors' in the PDN report, or a `prior` in the ledger. A missing saturation current reads `saturation current unknown`.
- Where the library refuses, the class value stands and the assumption says `its range unknown`, also for a quantity that a part's record leaves out.
- A part whose value itself is assumed (a part number of digits only in the value field, `attrs.value_unstated`) is estimated at that value. The ranges of an inductor's DCR and currents then also hold what they move by over the range of the assumed inductance (logarithms added as squares). It gets one question, for its value.
- Ledger parameters are swept over their range. Passive parts enter the circuit at the typical value; their range is reported, not swept.

### Which unidentified part matters

`haslam.intent status` prices 20 possible parts of each value and footprint through the intent and asks for a part number only where a limit or the total depends on it; the rest is one line. Answers: `facts.parts.REF.mpn`, or `.DCR_ohm` for an inductor; both take effect at the next evaluation. Method and limits: [physics-advisor](../../research/physics-advisor.md#unidentified-parts-which-one-matters).

## Tables of the rows

`python -m haslam.parts index` writes `haslam/src/haslam/parts/tables/<class>.json`: what `generic.rows` reads from the full records of a class, one line a row (`haslam.parts.rowtable`). Its first line holds three SHA-256 digests: of every record of the class, of the code that reads them (`generic.py`, `packages.py`, `rowtable.py`, `library.load`, `board.plain`), and of the table's other lines. All three are compared before a table is used. Where one differs, or there is no table, the records are read and a `RuntimeWarning` names the table, the reason and the command. A library in another folder (`root=`) has no tables. `test_parts_generic.py` fails while a committed table is not what the command writes.

First use of all seven classes: 9.6 s of CPU from the records, 1.1 s from the tables, 0.7 s of it for the digests. The tables hold 2.6 MB, 0.3 MB compressed (`lookup.json`: 0.23 MB and 0.04 MB); they are text, a line a row, as `lookup.json` is, so a changed record changes its lines and the first one only. [C]

After a merge that touches a record of these classes or that code, write the tables anew; do not merge them by hand.

## Commands for generic parts

| Command | Result |
|---|---|
| `python -m haslam.parts generic inductor inductance_uH=10 side_mm=4` | every quantity with range and basis, or the reason for none |
| `python tools/parts/generic_report.py [--parts DIR] qualify` | which classes a library now answers for, and why not the others |
| `python tools/parts/generic_report.py [--parts DIR] all` | the tables above: `laws`, `facts` (one dropped), `against`, `width` (bandwidth), `reach`, `cans` (the two populations), `others` |
| `python tools/parts/generic_calibration.py [--parts DIR] all` | calibration of the joint draws: `marginals`, `together`, `split`, `regions` (small and large, few and many votes), `pit` |

`tools/parts/generic_swap.py` tests the generics at the level of results: it hides the series or the maker of parts that real boards use, describes each as a board would without its number, and compares what the simulator computes from that description with what it computes from the record; an empty library is the control.

Tests: `pytest haslam/tests/test_parts_generic.py haslam/tests/test_parts_generic_joint.py`.
