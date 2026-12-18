<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter parts library: sourced research records for chips, inductors, capacitors, MOSFETs and diodes

Scope: the `tools/research/converter/parts/` records, their schema (`partlib.py`), what each class must supply, and the records collected so far. Not here: how the solvers use part data -> [converter-synthesis](converter-synthesis.md), [buck-engine](buck-engine.md); review findings that motivated several records -> [converter-synthesis-audit](converter-synthesis-audit.md).
Keys: parts library, partlib, part record, haslam.part/1, component data, datasheet facts, inductance vs current, saturation curve, core loss fit, Steinmetz, DC bias derating, MLCC ESR, impedance curve, ESL, Schottky VF curve, MOSFET gate charge, Coss, clock setting equation, RT equation, FSW resistor, current limit peak valley, SPICE model reference, research record, gaps

- Provenance: 2026-12-18, branch `claude/friendly-shannon-xzo5h5` on top of `physics/buck-first-principles` at `729a698b`, merged with `8332dc6e`. Research records only: no approval, no review binding, no change to `catalog13.json`, `library13.json` or `reviews13.json`. Promoting a record into the reviewed catalog is a separate reviewed change (README "To onboard a variant").
- Method: research agents read primary datasheets, characterization sheets, product pages and vendor SPICE models, one connection per host, with every download cached and hashed. Each number cites a source id and a locator. Curves record how they were obtained.

## Record layout

One JSON file per orderable part: `parts/<class>/<MPN>.json`, with `/` in the MPN written `_`. Classes: `controller`, `inductor`, `capacitor`, `mosfet`, `diode`.

| Field | Content |
|---|---|
| `schema`, `status` | `haslam.part/1`; always `research record` |
| `mpn`, `manufacturer`, `class`, `summary`, `family`, `variants` | identity; `variants` lists ordering codes the facts also cover |
| `sources[]` | `id`, `kind` (datasheet, model, web, characterization, application-note, errata, other), `url` (https), `revision` as printed, `retrieved` date, `sha256` of the fetched bytes |
| `params{name_unit}` | `{min, typ, max}` as published, `cond` (test conditions), `src`, `loc`; optional `type` (peak, valley, ...), `method`, `note`, `uncertainty` |
| `curves{name}` | `x`, `y` as `quantity_unit`, `points`, `cond`, `method`, `src`, `loc`; `uncertainty` is required when `method` is `digitized` |
| `equations{name}` | setting formula as text, `src`, `loc`, and a worked `check` |
| `loss_model` | inductor core-loss fit: `expr`, `coefficients`, `valid` range, `method`, `src`, `loc` |
| `package` | `name`, `body_mm` [L, W, H], `pins` {pin: function}, `lands_mm` rows [pin, x, y, w, h] about the package centre, `src`, `loc` |
| `models[]` | vendor SPICE, IBIS, S-parameter or thermal models: `kind`, `url`, `note`; vendor files are never committed |
| `gaps[]` | `{key, reason}` for every required fact that could not be sourced |
| `notes` | modelling caveats |

Units: the name of every quantity ends in a unit token from `partlib.UNITS` (`dcr_mohm`, `theta_ja_K_W`, `inductance_uH`, `esr_mohm`, `frequency_Hz`).

Curve methods:

| `method` | Meaning |
|---|---|
| `table`, `text` | numbers printed in the document |
| `vendor-data` | numbers from vendor downloadable or interactive data |
| `model` | computed from vendor model element values with our own code |
| `digitized` | read off a datasheet figure; `uncertainty` states the reading error |
| `computed`, `fit` | derived from sourced numbers; `loc` or `note` says how |

## Required facts per class

`partlib.REQUIRED`: a record passes only when each fact is present or listed in `gaps` with a reason.

| Class | Required facts |
|---|---|
| controller | `vin_V`, `clock_kHz`, `reference_V`, `current_limit_A`, `on_time_min_ns`, `quiescent_uA`, `tj_max_C`, `theta_ja_K_W`, `equations.clock_setting`, `equations.output_setting` |
| inductor | `inductance_uH`, `dcr_mohm`, `isat_A`, `irms_A`, `srf_MHz`, `temperature_max_C`, `inductance_vs_current`, `loss_model` |
| capacitor | `capacitance_uF`, `rated_V`, `temperature_max_C`, `esl_nH`, `capacitance_vs_dc_bias`, `esr_vs_frequency`, `impedance_vs_frequency`, `capacitance_vs_temperature` |
| mosfet | `vds_max_V`, `vgs_max_V`, `vgs_th_V`, `rds_on_mohm`, `qg_nC`, `qgs_nC`, `qgd_nC`, `qoss_nC`, `qrr_nC`, `rg_ohm`, `body_diode_vf_V`, `tj_max_C`, `theta_jc_K_W`, `rds_on_vs_temperature`, `capacitance_vs_vds` |
| diode | `vrrm_V`, `if_avg_A`, `ifsm_A`, `vf_V`, `ir_uA`, `cj_pF`, `tj_max_C`, `theta_K_W`, `vf_vs_if`, `ir_vs_vr`, `cj_vs_vr` |

Records add any further facts under their own names (for example `switch_low_side_mohm`, `current_limit_valley_A`, `isat_30pct_A`, `inductance_vs_current_125C`).

## Validation

From `tools/research/converter`:

```bash
python partlib.py
```

It prints each schema problem and each required fact that is neither given nor declared as a gap, then a coverage table, and exits 1 on any problem. `python -m unittest test_partlib` runs the schema tests and validates every committed record.

`partlib.interpolate(record, curve, x, logx=False, logy=False)` reads a curve without extrapolating.

## Records

`req` counts required facts given as values; the rest are listed in `gaps`. Values are typ (min/max where the source gives them) at the record's stated conditions.

### Controllers

| MPN | Kind | Package | Key facts | req | Sources |
|---|---|---|---|---|---|
| `TPS61088RHLR` | sync boost, integrated 10 A class | RHL0020A | ILIM 10.0/11.4/13.0 A peak (Q1, RILIM 49.9 kΩ); fsw 500 kHz at RFREQ 301 kΩ (no min/max); VREF 1.186/1.204/1.222 V; ton_min 90/160 ns; IQ 1/3 µA; θJA 36.4 °C/W | 10/10 | TPS61088-Q1 SLVSE52A, SLVMAU6 model (non-Q1) |
| `TPS55340PWPR` | async boost, 40 V switch | PWP0014K | `RFREQ(kΩ) = 57500·f(kHz)^−1.03`; ILIM 5.25/6.6/7.75 A peak; FB 1.204/1.229/1.254 V; gm 360 µS; ton_min 77 ns; Dmax 89 % min; θJA 43.2 °C/W | 10/10 | SLVSBD4E, SLVM589, SLVMD92 |
| `TPS62933DRLR` | sync buck, 3 A | DRL0008A | `f(kHz) = 17293·RT(kΩ)^−0.942`; RT open 450/500/550 kHz; VREF 0.784/0.8/0.816 V; ton_min 70 ns, toff_min 140 ns; ILIM 4.2/5/5.8 A; θJA 112.2 °C/W | 10/10 | SLUSEA4D, SLUM790, SLUM818 |
| `TPS62932DRLR` | sync buck, 2 A | DRL0008A | as TPS62933 except ILIM 2.8/3.4/4 A | 10/10 | SLUSEA4D, SLUM808 |
| `LM27402MH/NOPB` | sync buck controller, voltage mode | PWP0016A | `RFADJ(kΩ) = 100/(f/100 − 1) − 5`; VFB 0.594/0.6/0.606 V; fsw 400/500/600 kHz at 20 kΩ; ICS− 9.5/10/10.5 µA; CS offset ±5 mV; toff_min 125/165/205 ns; dead time 40 ns; drivers HG 1.7/1.2 Ω, LG 1.7/1.0 Ω; θJA 39.8 °C/W | 8/10 | SNVS615K, SNVM844 |
| `LTC3119EFE#PBF` | four-switch buck-boost, 5 A | FE28 | `fSW = 100 MHz/(8 + 1.2·RT/kΩ)`; FB 787/795/803 mV; current limit 7/8 A average (Note 3, not switching); peak limit about 11 A typ; switches 30 mΩ; no published minimum on-time | 9/10 | LTC3119 rev 3119fb |
| `LT3959EFE#PBF` | async boost, 40 V switch | FE38 | switch limit 6 A min; VIN 1.6–40 V; FBX 1.6 V; RT given as a table only, fit `RT(kΩ) = 12070·f(kHz)^−1.067` (±4.4 %) | 10/10 | LT3959 data sheet |
| `MP3437GRP` | sync boost, 16 V | QFN-10 2×2.5 | fixed 600 kHz COT; ILIM 8.5 min/9.5 A peak; switches 14 mΩ LS, 21 mΩ HS; FB 1.0 V | 10/10 | MP3437 data sheet |
| `MP28167GQ-A` | four-switch buck-boost, 3 A out | QFN-16 3×3 | clock set over I2C: 500 kHz setting 520 ±20 % kHz, or 750 kHz; buck-leg valley limit 6/8/10 A, boost-leg peak 10 A typ, output average limit 3.5 A default (I2C, 0–6.35 A); switches 25/21 mΩ; FB 1.0 V (I2C 0.08–1.637 V) | 10/10 | MP28167-A data sheet |

### Inductors

`L(6 A)` is read from the record's `inductance_vs_current` curve at 25 °C with `partlib.interpolate`.

| MPN | L | DCR typ/max | Isat (30 % drop) | Irms (40 K rise) | L(6 A) | Package |
|---|---|---|---|---|---|---|
| `XGL4030-222MEC` | 2.2 µH | 13.5/15 mΩ | 7.0 A | 8.7 A | 1.57 µH | 4.0×4.0×3.1 mm |
| `XGL4030-332MEC` | 3.3 µH | 19.9/21.9 mΩ | 5.3 A | 7.5 A | 2.10 µH | 4.0×4.0×3.1 mm |
| `XGL4030-472MEC` | 4.7 µH | 28.5/31.5 mΩ | 4.4 A | 6.6 A | 2.67 µH | 4.0×4.0×3.1 mm |
| `XGL4030-562MEC` | 5.6 µH | 31.5/34.7 mΩ | 4.2 A | 5.5 A | 2.93 µH | 4.0×4.0×3.1 mm |
| `XAL6060-103MEC` | 10 µH | 27.0/29.82 mΩ | 7.6 A | 7.0 A | 7.54 µH | 6.36×6.56×6.1 mm |
| `XAL7070-153MEC` | 15 µH | 25.67/29.52 mΩ | 7.0 A | 7.4 A | 11.12 µH | 7.2×7.5×7 mm |
| `744393465100` (WE-XHMI) | 10 µH | 18/19.4 mΩ | 9.9 A | 10 A max | 8.80 µH | 6.4×6.6×6.1 mm |
| `744393465150` (WE-XHMI) | 15 µH | 28.6/31.1 mΩ | 7.8 A | 8.5 A max | 12.17 µH | 6.4×6.6×6.1 mm |

The XAL records give 8/8 required facts; the XGL4030 and WE records give 7/8, with `loss_model` a gap. The XAL `loss_model` is a fit to the Coilcraft small-signal SPICE model (Doc 267), not a large-signal core-loss measurement.

### MOSFETs

Primary `rds_on_mohm` and gate charges are at VGS 4.5 V (the LM27402 drive); the 10 V values carry a `_10V_` name.

| MPN | Package | Rds(on) 4.5 V typ/max | Qg/Qgs/Qgd (4.5 V) | Qoss (15 V) | Qrr | Rg | RθJC |
|---|---|---|---|---|---|---|---|
| `CSD17577Q3AT` | SON 3.3×3.3 Q3A | 5.3/6.4 mΩ | 13/5.1/2.8 nC | 6 nC | 8.2 nC | 1.4/2.8 Ω | 3.0 °C/W max |
| `BSZ050N03LSGATMA1` | PG-TSDSON-8 | 6.2/7.8 mΩ | 13/6.3/2.9 nC | 20/27 nC | ≤ 15 nC | 0.7/1.4/2.5 Ω | 2.5 K/W max |
| `NTTFS4C06NTAG` | WDFN8 3.3×3.3 | 4.9/6.1 mΩ | 11.6/4.7/4.0 nC | 18.1 nC (computed from Coss) | 22 nC | 1.0 Ω | 4.1 °C/W max |
| `SiSA04DN-T1-GE3` | PowerPAK 1212-8 | 2.5/3.1 mΩ | 22.5/8.6/4 nC | 30.5 nC | 24/48 nC | 0.3/1.25/2.5 Ω | 1.9/2.4 °C/W |

Check: integrating each digitized Coss curve from 0 to 15 V gives Qoss 20.3 nC (BSZ050N03LS, table 20), 30.4 nC (SiSA04DN, table 30.5) and 18.0 nC (NTTFS4C06N, no table value).

### Diodes

| MPN | Package | VRRM / IF | VF max | IR max (25 °C) | IFSM | VF line fit 0.5–3 A, 25 °C | Land |
|---|---|---|---|---|---|---|---|
| `RBR3MM40BTR` | SOD-123FL | 40 V / 3 A | 0.58 V at 3 A | 100 µA at 40 V | 30 A | 0.3525 V + 0.0488 Ω (125 °C: 0.220 V + 0.078 Ω) | ±1.525 mm, 0.85×1.20 mm |
| `SBR3U40P1-7` | PowerDI123 | 40 V / 3 A | 0.47 V at 3 A | 400 µA | 75 A | in record | asymmetric: 1.05 mm anode pad, 2.40 mm cathode tab |
| `MBRA340T3G` | SMA | 40 V / 3 A | 0.45 V at 3 A | 0.3 mA | 100 A | in record | 2.0×2.0 mm at ±2.0 mm |
| `MBR0540T1G` | SOD-123 | 40 V / 0.5 A | 0.51 V at 0.5 A | 20 µA | 5.5 A | in record | 0.91×1.22 mm at ±1.635 mm |

`qrr_nC` is a gap in all four (not published). Pin 1 is the cathode in all four. `SBR3U40P1-7` is a Super Barrier Rectifier, not a metal-semiconductor Schottky; its SPICE `CJO` (500 pF) is a quarter of its Fig. 4 junction capacitance at 0 V (about 2.2 nF).

### Capacitors

`C(12 V)` is the small-signal (0.01 Vrms) capacitance at 12 V DC bias, 25 °C. ESR is at 500 kHz, 0 V bias, from vendor netlists (`method: model`) unless marked.

| MPN | Case, dielectric | C nominal / rated V | C(12 V) | ESR 500 kHz (0 V / 12 V) | ESL | 20 K ripple current | req |
|---|---|---|---|---|---|---|---|
| `CGA5L1X7R1H106K160AC` (TDK, buck input) | 1206 X7R | 10 µF ±10 % / 50 V | 6.8 µF (inherited read-off) | 1.51 mΩ (inherited read-off) | gap | gap | 5/8 |
| `C3216X5R1V226M160AC` (TDK, buck output) | 1206 X5R | 22 µF ±20 % / 35 V | read-offs stop at 10 V | 2.17 mΩ (inherited read-off) | gap | gap | 5/8 |
| `C3216X5R1E476M160AC` (TDK) | 1206 X5R | 47 µF ±20 % / 25 V | gap | gap | gap | gap | 3/8 |
| `GRM32ER71E226KE15` (Murata) | 1210 X7R | 22 µF ±10 % / 25 V | 9.08 µF | 2.07 / 2.10 mΩ | 0.48 nH | 4.78 A at 400 kHz | 8/8 |
| `GRM31CR61C476ME44` (Murata) | 1206 X5R | 47 µF ±20 % / 16 V | 9.68 µF | 2.17 / 2.21 mΩ | 0.52 nH | 4.99 A at 300 kHz | 8/8 |
| `CL32B226KLV6PNE` (Samsung, AEC-Q200) | 1210 X7R | 22 µF ±10 % / 35 V | 13.6 µF | 2.32 / 2.56 mΩ | 0.41 nH | 5.68 A at 500 kHz | 8/8 |
| `CL31A226KAHNNNE` (Samsung) | 1206 X5R | 22 µF ±10 % / 25 V | 4.87 µF | 3.14 / 4.10 mΩ | 0.49 nH | 3.69 A at 500 kHz | 8/8 |
| `CL32A476KOJNNNE` (Samsung) | 1210 X5R | 47 µF ±10 % / 16 V | 11.4 µF | 2.43 / 2.84 mΩ | 0.40 nH | 3.94 A at 500 kHz | 8/8 |

- Availability: every 47 µF part in 1206/1210 from Murata and Samsung is rated 16 V or less; Murata's 47 µF parts at ≥ 25 V are 2220. TDK lists one 25 V 47 µF 1206 (`C3216X5R1E476M160AC`, catalogue facts only). The highest rating at 22 µF in 1206/1210 is 35 V (`CL32B226KLV6PNE`, `C3216X5R1V226M160AC`); none is rated 50 V.
- Checks: the netlist ESR(f) and |Z|(f) match the vendor curves within 0.8 % (Murata, 0 V and 12 V) and 0.6 % (Samsung, 0 V). Recomputing the Murata `GRM32ER71E226KE15` 12 V netlist gives ESR 2.10 mΩ at 500 kHz.
- Curve units differ by vendor: Samsung DC-bias and temperature curves are `capacitance_change_pct`, Murata `capacitance_uF`, the TDK read-offs `capacitance_fraction`. Check the `y` unit before combining curves.
- Lands: Samsung records carry the Product Manual §5-4 reflow lands (3216: ±1.475 mm, 1.25×1.80 mm; 3225: ±1.565 mm, 1.38×2.80 mm). Murata and TDK records have none: Murata publishes only the S-parameter fixture, TDK no land pattern.
- The TDK curves are the `catalog13`/`caps5` read-offs, carried over as `digitized` and unverified: `product.tdk.com` refused every request. The 1.51 mΩ ESR of the 10 µF part is below every netlist value recorded here, including larger parts.

## Record facts that disagree with the code

Each line: what the record says, the code or catalog it contradicts, and the change it implies. Items 1–4 and 14 were written against `729a698b`; `2a0e1dfa` (codex) fixed them by binding `stage15` to the Coilcraft XGL6060-103/153 (`catalog13.json`) with DC-bias drop, tolerance, lands and DCR, and by mapping D1 pin 1 to the cathode. XGL6060 has no record here yet. Line numbers are at `8332dc6e`.

1. Fixed in `2a0e1dfa`. Peak inductor current near 6 A needs a 6×6 mm class part: of the XGL4030 values only 2.2 µH reaches Isat (30 %) ≥ 6 A; 3.3–5.6 µH reach 4.2–5.3 A. `XAL6060-103MEC`, `XAL7070-153MEC`, `744393465100` and `744393465150` do (audit [A2](converter-synthesis-audit.md)).
2. Fixed in `2a0e1dfa` (`switch15.operating` applies the typical bias drop and the 20 % tolerance). Inductance falls 12–26 % at 6 A in the 10 µH and 15 µH records (`L(6 A)` column).
3. Fixed in `2a0e1dfa` (lands now come from the magnet card). At `729a698b`, `stage15` drew XGL4030 lands at ±1.4 mm, 1.3×3.4 mm; Coilcraft Doc 1575-4 gives ±1.185 mm, 0.98×3.4 mm.
4. Fixed in `2a0e1dfa` (DCR from the magnet card). At `729a698b`, `stage15` paired 10 µH with 26 mΩ and 15 µH with 40 mΩ; the 6 A capable records give 18–29.8 mΩ at 10 µH and 25.7–31.1 mΩ at 15 µH.
5. The XGL4030 loss is unpublished. The sibling XGL4020 model indicates that `buck/real8c.py` `ac_excess` and core loss are low by several times; this is not checked for XGL4030.
6. `package15b.py:82` (LTC3119 RT) is the exact inverse of the data-sheet equation. The data sheet's 7/8 A limit (`catalog13` limit) is an average-current limit measured without switching; the switching peak limit is about 11 A typ, so a peak-current check against 7 A is conservative.
7. `MP28167GQ-A` sets its clock over I2C to 500 or 750 kHz, off the `stage15` 400/600 kHz grid, and limits valley and average current, not peak current. `MP3437GRP` runs only at 600 kHz.
8. `TPS61088`: the -Q1 data sheet sets ILIM = 550000/RILIM; the non-Q1 SPICE model uses 1.19e6/RILIM. `package15b` R7 = 100 kΩ gives 11.9 A (non-Q1 model) or about 5.5 A (-Q1). The non-Q1 data sheet SLVSCM8 and the `TPS61088` product page returned 404 on ti.com. -Q1 ton_min is 160 ns max where `catalog13` uses 180 ns.
9. `TPS61088` switch resistance: data-sheet table 18/19.5 mΩ, SPICE model and `catalog13` 13/11 mΩ, product overview 21.3/24.4 mΩ.
10. `TPS55340`: the PowerPAD is AGND (Table 5-1, §10.3); `package15b` names it PGND.
11. `TPS62932DRLR` in `catalog13` cites `tps62932.pdf`; the current data sheet for both parts is `tps62933.pdf` (SLUSEA4D).
12. `LM27402`: the catalog13 sense network (806 Ω, 220 nF: 177.3 µs) matches the XGL4030-562 L/DCR of 177.8 µs. With RSET = 12 kΩ the peak trip is `(ICS−·RSET ± VOFFSET)/DCR` = 3.1–4.2 A over ICS−, offset and DCR tolerance. CSBY (47–100 pF) is missing from `catalog13` `networks.discrete`.
13. `buck/real8c.py` FET constants (Coss 208 pF, Qoss 6 nC, plateau 2.5 V) fit `CSD17577Q3AT` only. The three alternatives have Qoss 18–30 nC, Coss 790–1040 pF at 15 V and plateaus 2.6–3.1 V. Rds tempco at 125 °C: 1.39 (BSZ050N03LS, 10 V curve), 1.49 (NTTFS4C06N), 1.35 (SiSA04DN, 4.5 V) against 1.43 in `real8c`.
14. Fixed in `2a0e1dfa`. Every diode record has pin 1 = cathode (audit [E2](converter-synthesis-audit.md)).
15. `stage15` `ASSUMPTIONS` diode model 0.36 V + 0.018 Ω understates the slope: the 3 A parts fit about 0.05 Ω at 25 °C over 0.5–3 A.
16. `stage15.py:112-113` offers output C 22 or 47 µF, and `switch15.py:58` integrates with that nominal value (`control15b.py:21` derates it to 0.8 only in stress rows). At a 12 V output the real small-signal capacitance of 1206/1210 parts is 4.87–13.6 µF at 22 µF nominal and 9.68–11.4 µF at 47 µF nominal: 1.6–4.9 times less.
17. The 47 µF parts that exist in 1206/1210 are rated 16 V, 1.33 times a 12 V output; only TDK lists a 25 V one, without curves.
18. `stage15` `ASSUMPTIONS` ESR 3 mΩ (input) and 4 mΩ (output) are above every netlist value at 400–600 kHz and 0 V (2.04–3.14 mΩ). At 12 V bias `CL31A226KAHNNNE` reaches 4.10 mΩ at 500 kHz.
19. `library13.json` gives the TDK 1206 lands as ±1.475 mm, 1.15×1.8 mm without a source; Samsung's 3216 table has the same centres with lands 0.10 mm longer.

## Sources not reached

| Host | Result | Effect |
|---|---|---|
| `www.analog.com` | HTTP/2 errors and connection resets | LTC3119 and LT3959 data sheets came from the `docs.ampnuts.ru` mirror; the PDFs carry ADI's revision marks and their sha256 is recorded. Re-check against analog.com. |
| `www.monolithicpower.com` | JavaScript challenge | MP3437 and MP28167-A data sheets came from `docs.rs-online.com` |
| `www.ti.com` | 404 for the TPS61088 non-Q1 data sheet and product page | TPS61088 facts are from the -Q1 data sheet plus the non-Q1 model |
| `assets.nexperia.com` | 403 | no Nexperia part |
| `www.rohm.com` SPICE | login required | RBR3MM40B has no model |
| Coilcraft HTML, REDEXPERT | bot challenge | Coilcraft PDFs and models were reachable; WE loss data was not |
| `product.tdk.com` | 403 for characteristic sheets, product pages and catalogues | TDK catalogue facts came from `datasheet.lcsc.com` copies (C series Mar 2023, CGA Aug 2019); no TDK curves |
| Mouser, Digi-Key, Arrow | bot check, 403, stream reset | not used |

## Open questions

- No solver reads these records yet. `stage15.synthesize` still takes its L, DCR, C and ESR choices from constants, and `buck/caps5.py` and `catalog13.json` keep their own copies of curves. Wiring `partlib` into `stage15` and `caps5` (L(I), C(V), ESR(f), diode VF line, land sizes) is the next step.
- TDK curves for the two in-use capacitors remain unverified read-offs; they need TDK's characteristic data or SEAT models.
- Qrr is unpublished for all four diodes. Vendor SPICE models were not obtained for `RBR3MM40BTR`, `MBRA340T3G`, `MBR0540T1G`, the three alternative MOSFETs and the two MPS controllers.
- The ADI data sheets came from a mirror; confirm the revisions against analog.com.
