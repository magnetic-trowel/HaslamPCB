<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter parts library: sourced research records for switching regulators, linear regulators, inductors, capacitors, MOSFETs, bipolar transistors, diodes, Zener diodes, ESD and surge protectors, and battery chargers

Scope: the `tools/research/converter/parts/` records, their schema (`partlib.py`), what each class must supply, and the records collected so far. Not here: how the solvers use part data -> [converter-synthesis](converter-synthesis.md), [buck-engine](buck-engine.md); review findings that motivated several records -> [converter-synthesis-audit](converter-synthesis-audit.md).
Keys: parts library, partlib, part record, haslam.part/1, component data, datasheet facts, inductance vs current, saturation curve, core loss fit, Steinmetz, DC bias derating, MLCC ESR, impedance curve, ESL, Schottky VF curve, MOSFET gate charge, Coss, clock setting equation, RT equation, FSW resistor, current limit peak valley, SPICE model reference, research record, gaps, linear regulator, LDO, dropout voltage, ground current, PSRR, ripple rejection, bipolar transistor, BJT, NPN, PNP, Darlington, hFE, VCE(sat), Gummel-Poon, ESD protection, TVS diode, surge protector, clamping voltage, TLP, topology, steering diode, Zener diode, temperature coefficient, dynamic impedance, linear charger, lithium cell, precharge, termination, thermal regulation

- Provenance: 2026-12-18/19, branch `claude/friendly-shannon-xzo5h5` on top of `physics/buck-first-principles` at `729a698b`, merged with `8332dc6e`. Two rounds: the parts the converter code names or needs, then parts stocked by JLCPCB that have a primary data sheet and, where one exists, a vendor model. Research records only: no approval, no review binding, no change to `catalog13.json`, `library13.json` or `reviews13.json`. Promoting a record into the reviewed catalog is a separate reviewed change (README "To onboard a variant").
- Third round, 2026-12-22, branch `parts/converter-library-2612`: 18 Murata MLCCs (48 V input, bootstrap, bypass and bulk values), 16 TI NexFETs from 20 to 100 V (three of them P-channel), and three TI bucks for 60 to 100 V inputs (`LM5164DDAR`, `LMR36015ARNXR`, `TPS54360BDDAR`).
- Fourth round, same branch: parts that the corpus boards name most, plus their families. `corpus_coverage.py` counts them; the share of (project, part name) pairs with a record went from 2 to 31 % for MOSFETs, 7 to 41 % for diodes, 59 to 86 % for capacitors, 1 to 4 % for inductors and 1 to 2 % for chips.
- Fifth round, 2026-12-23, same branch: the class `regulator` with 132 linear regulators of 31 families, chosen by corpus frequency. Chip coverage went from 2 to 9 % of (project, part name) pairs.
- Sixth round, 2026-12-23, same branch: the class `bjt` with 66 onsemi bipolar transistors, chosen by corpus frequency. Transistor coverage (MOSFET and bipolar together) went from 31 to 50 % of (project, part name) pairs.
- Seventh round, 2026-12-23, same branch: the class `protection` with 148 ESD and surge protectors: Vishay SMAJ and SMBJ TVS diodes, and arrays and single-line parts of ST, TI, onsemi, Nexperia and ProTek. Coverage under the designator D went from 41 to 43 % of (project, part name) pairs; under U it stayed at 9 %. Also `DMG3402L-7`, `DMG3418L-7` and `SSM3J334R,LF`, and the bipolar `SS8050`, `S8050` (JSCJ) and `DMMT5401-7-F`; transistor coverage is 53 %. `corpus_coverage.py` now also matches full order codes (`DMG3415U-7`), which it had missed.
- Eighth round, 2026-12-23, same branch: 24 TI NexFET MOSFETs with model checks, Murata power inductors (DFE and LQH/LQM series, curves from the maker's own characteristic data), and the regulator families TLV767, TLV702, XC6220, AP2204, AP2210, HT75xx-1, MCP1703A, AP7361C, AP2114, L78L05, TLV757P, TLV743P, TPS7A05, TPS709, TPS7A47, TPS7A02, TPS745, uA78M and LM7805/12/15, and the TI converters TPS63030/31, LMR54406/10, TPS564242/7, TPS560200, TPS61099/995, LMR33620, LMR36006, TPS61220/1/2, TPS6220x and TPS62840. `partlib.py` rejects a regulator curve whose load-current axis runs past five times the rated current (milliamperes written as amperes). `spicefet.py` now moves the `RD`/`RS` of PSpice BSIM3 cards into series resistors, because ngspice ignores them there and would report too low an on-resistance.
- Ninth round, 2026-12-23, same branch: the class `zener` with 130 records (onsemi MMSZ52xxB and MM3Z, Diodes Incorporated MMSZ52xxB-7-F) and the class `charger` with 35 linear lithium chargers (MCP73831/2, TP4056, TP4057, TP4054, BQ21040, BQ24040/45, BQ24073/74/75, BQ25185). Also 53 AOS MOSFETs of 20 to 150 V in SOT-23, SO-8, TSOP-6, TO-252 and DFN, 24 of them P-channel. For the DFN parts `package.lands_mm` is a gap: AOS publishes several land patterns per DFN size and does not say which one a part uses. Six of the sheets have bitmap figures, so those records have no curves. Then 11 Infineon HEXFETs (IRLZ44N, IRFZ44N, IRF3205, IRF4905, IRF5305, IRF9540N, IRLB8721 and others) and 14 onsemi parts (the FDN and NTR SOT-23 series, FDC638P, FQP27P06, FDV303N); FDN358P, FQP27P06 and NTR4171P also carry curves evaluated from the onsemi model files. And 127 linear regulator records: NCP1117, NCP718, NCP161/163/164, NCP114, LDL1117, LD39100, LP5951, MIC5225, SPX5205, RT9193, MCP1702, MCP1825S, AP2202, AP1117, LT1761, LT3042, TPS7A4700. Then parts from sheets of other makers kept by LCSC: MOSFETs SSM3J358R, SSM3J332R, DMP3098L, DMG2307L, PMV48XP, BSH103, Si4425DDY, Si7613DN; diodes BAT20J, BAT85, BAT165; the JSCJ transistor SS8550, the Schottky diodes PMEG4005EJ, PMEG2020EH, PMEG2020EJ, B0520LW and MBRS540, and the through-hole transistors MPSA42, MPSA43 and PN2222A.
- Tenth round: the three-terminal regulators the boards use most. AZ1117C and AZ1117E, ST's L78 (6 to 24 V), L78L, L78M and LD1117 in its other packages and C grade, and the first negative ones: L79, L79L and LM337. Then USB and CAN line protection (SP05 series, PRTR5V0U2F, PUSB3F96X, PESD1CAN, CDSOT23-SM712), the 200 W SMF series up to 100 V, and single parts the boards name (NDS331N, DMP3099L-7, PMEG6020AELRX, BC337, BC847BS, 2SC1815, 1N4448W, SS32 to SS3200, Si2302CDS, Si2305CDS, Si2319CDS, FDS9926A, IRF8721, IRF7458, FQP30N06L, BSS214NW, SQS401EN, PMGD280UN, SSM6N58NU, BC857BV, BC549, BC550, MBR540, 1N5711, LESD5D5.0CT1G, MCP1824, LM1117 and LM317 in further packages, LM2940, LM2937, REG1117, TPS7A49, TPS7A30, LM78M05, NCP3170, AP3441, AP3211, LM2596T, LM2576T, TPS631000, TPS5450, TPS566231, TPS53353, TPS744, TPS748, LM2675, TPS82130, LM5017, TPS6103x, PAM2401, LT1964, LT1761 adjustable, MCP73871, LTC4054, TPS799, S9012, S9013, BCM847BS, 2N2907A, TPS799, S9012, S9013, BCM847BS, 2N2907A). Also the charger BL4054B and the converters SY8089AAAC, XL4015E1, NCP3170, AP3441, AP3211 and MT2492. `protection.py` takes a part that clamps at different voltages each way (SM712) from `vclamp_negative_vs_ipp`.
- Method: research agents read primary datasheets, characterization sheets, product pages and vendor SPICE models, one connection per host, with every download cached and hashed. Each number cites a source id and a locator. Curves record how they were obtained.

## Record layout

One JSON file per orderable part: `parts/<class>/<MPN>.json`, with `/` in the MPN written `_`. Classes: `controller` (switching), `regulator` (linear), `inductor`, `capacitor`, `mosfet`, `bjt`, `diode`, `protection` (ESD and surge protectors), `zener`, `charger` (linear, one lithium cell).

| Field | Content |
|---|---|
| `schema`, `status` | `haslam.part/1`; always `research record` |
| `mpn`, `manufacturer`, `class`, `summary`, `family`, `variants` | identity; `variants` lists ordering codes the facts also cover |
| `polarity` | `N` on a linear regulator that works below ground (absent on the others; its values are magnitudes too, and `regulator.operating_point` then takes and returns negative voltages). MOSFETs and bipolar transistors, required: `N` or `P` (NPN or PNP). It alone carries the sign: every other number of such a record is a magnitude, also where a P-channel or PNP data sheet prints negatives; `partlib.check` refuses a negative one |
| `topology` | protectors only, required: `elements` rows [kind, pin, pin], `lines`, `reference` and, with steering diodes, `supply`. Kinds: `avalanche` [cathode, anode], `bidirectional` [pin, pin], `steering` [anode, cathode]. Pins with the same function name are one node |
| `sources[]` | `id`, `kind` (datasheet, model, web, characterization, application-note, errata, other), `url` (https), `revision` as printed, `retrieved` date, `sha256` of the fetched bytes |
| `params{name_unit}` | `{min, typ, max}` as published, `cond` (test conditions), `src`, `loc`; optional `type` (peak, valley, ...), `method`, `note`, `uncertainty` |
| `curves{name}` | `x`, `y` as `quantity_unit`, `points`, `cond`, `method`, `src`, `loc`; `uncertainty` is required when `method` is `digitized` |
| `equations{name}` | setting formula as text, `src`, `loc`, and a worked `check` |
| `loss_model` | inductor core-loss fit: `expr`, `coefficients`, `valid` range, `method`, `src`, `loc` |
| `package` | `name`, `body_mm` [L, W, H], `pins` {pin: function}, `lands_mm` rows [pin, x, y, w, h] about the package centre, top view, x right, y down (KiCad), `src`, `loc` |
| `models[]` | vendor SPICE, IBIS, S-parameter or thermal models: `kind`, `url`, `note`; vendor files are never committed |
| `gaps[]` | `{key, reason}` for every required fact that could not be sourced |
| `notes` | modelling caveats |

Land orientation check: top-view pin numbers run counterclockwise, so the signed area of the numbered land centres taken in pin order is negative in y-down coordinates. A positive area means the record was written y up (or mirrored). Pins of equal function (two anode leads) make the test meaningless.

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
| regulator | `vin_V`, `vout_V`, `iout_max_A`, `dropout_mV` (with `dropout_at_A`), `quiescent_uA`, `current_limit_A`, `line_regulation_mV_V`, `load_regulation_mV_A`, `psrr_dB` (with `psrr_at_Hz`), `cout_min_uF`, `cout_esr_mohm`, `tj_max_C`, `theta_ja_K_W`, `dropout_vs_current`, `ground_current_vs_current`, `psrr_vs_frequency`; `equations.output_setting` when the record has a `reference_V` or `set_current_uA` |
| inductor | `inductance_uH`, `dcr_mohm`, `isat_A`, `irms_A`, `srf_MHz`, `temperature_max_C`, `inductance_vs_current`, `loss_model` |
| capacitor | `capacitance_uF`, `rated_V`, `temperature_max_C`, `esl_nH`, `capacitance_vs_dc_bias`, `esr_vs_frequency`, `impedance_vs_frequency`, `capacitance_vs_temperature` |
| mosfet | `vds_max_V`, `vgs_max_V`, `vgs_th_V`, `rds_on_mohm`, `qg_nC`, `qgs_nC`, `qgd_nC`, `qoss_nC`, `qrr_nC`, `rg_ohm`, `body_diode_vf_V`, `tj_max_C`, `theta_jc_K_W`, `rds_on_vs_temperature`, `capacitance_vs_vds` |
| bjt | `vceo_max_V`, `vebo_max_V`, `ic_max_A`, `pd_W`, `hfe_ratio` (with `hfe_at_A`), `vce_sat_V` (with `vce_sat_at_A`, `vce_sat_beta_ratio`), `vbe_on_V`, `ft_MHz`, `cob_pF`, `cib_pF`, `storage_time_ns`, `fall_time_ns`, `tj_max_C`, `theta_ja_K_W`, `hfe_vs_ic`, `vce_sat_vs_ic`, `vbe_on_vs_ic`, `cob_vs_vcb` |
| diode | `vrrm_V`, `if_avg_A`, `ifsm_A`, `vf_V`, `ir_uA`, `cj_pF`, `tj_max_C`, `theta_K_W`, `vf_vs_if`, `ir_vs_vr`, `cj_vs_vr` |
| protection | `vrwm_V`, `vbr_V` (with `vbr_at_mA`), `ir_uA`, `vclamp_V` (with `vclamp_at_A`), `ipp_A`, `ppk_W`, `rdyn_ohm`, `cj_pF`, `esd_contact_kV`, `tj_max_C`, `vclamp_vs_ipp`, `cj_vs_vr` |
| zener | `vz_V`, `vz_at_mA`, `zz_ohm`, `zzk_ohm`, `zzk_at_mA`, `ir_uA`, `ir_at_V`, `tempco_mV_K`, `vf_V`, `vf_at_mA`, `cj_pF`, `pd_W`, `theta_ja_K_W`, `tj_max_C`, `zz_vs_iz`, `vz_vs_iz`, `cj_vs_vr` |
| charger | `vin_V`, `uvlo_rising_V`, `vreg_V`, `icharge_max_A`, `prog_gain_V`, `iprecharge_ratio`, `vprecharge_V`, `iterm_ratio`, `recharge_drop_V`, `rds_on_mohm`, `quiescent_uA`, `battery_leakage_uA`, `tj_reg_C`, `tj_max_C`, `theta_ja_K_W`, `icharge_vs_tj`, `equations.charge_current` |

Records add any further facts under their own names (for example `switch_low_side_mohm`, `current_limit_valley_A`, `isat_30pct_A`, `inductance_vs_current_125C`).

## Validation

From `tools/research/converter`:

```bash
python partlib.py
```

It prints each schema problem and each required fact that is neither given nor declared as a gap, then a coverage table, and exits 1 on any problem. `python partlib.py --index` prints the [index page](converter-parts-index.md). `python -m unittest test_partlib` runs the schema tests and validates every committed record.

`python figvec.py FILE.pdf PAGE` lists the curves of a datasheet page whose figures are vector drawings, with calibrated axes; it returns an error instead of traces when the axis labels do not fit the grid.

`python partgen_vishay_diode.py CACHE all` rebuilds the Vishay diode records from cached data sheets and model files; `python -m unittest test_diodes` checks the diode model evaluator (against ngspice when `NGSPICE` names it).

`python regulator.py MPN --vin 5 --iout 0.3 [--vout 3.3] [--ta 25]` gives the static operating point of a linear regulator record: output limits, dropout, ground current, dissipation, junction temperature and flags. `regulator.psrr_dB(record, f)` gives its ripple rejection. `python -m unittest test_regulator` checks both and evaluates every regulator record.

`python -m unittest test_bjt` checks the bipolar model evaluator `spicebjt.py` (against ngspice when `NGSPICE` names it) and the bipolar records.

`python protection.py MPN [--amps 5]` prints the clamping voltage at a pulse current and a SPICE subcircuit built from the record, with every assumption as a comment. `python -m unittest test_protection` checks all of them against the records when `NGSPICE` names ngspice.

`python zener.py MPN [--ma 2] [--tj 85]` prints the Zener voltage at a current and temperature and a SPICE subcircuit. The dynamic impedance follows zz = NBV·VT/I + RS, fitted to the typical curve where the record has one and to the table maxima otherwise. `python -m unittest test_zener` checks voltage, temperature coefficient and forward drop in ngspice.

`python charger.py MPN --rprog 2 --vbat 3.7 [--vin 5] [--ta 25] [--theta 60] [--esr 0.1]` gives the charge current, the phase (precharge, fast, constant voltage, terminated), what limits it (programmed, dropout, voltage, thermal), the loss and the junction temperature. `charger.charge(record, cell, mah, rprog, ...)` runs a whole charge against an open-circuit voltage curve. Input current limits and the system load of power-path chargers are not modelled. `python -m unittest test_charger` checks the programmed current against the table rows.

Generators (each reads cached downloads and refuses a part whose figures and tables cannot be read):

| Script | Records |
|---|---|
| `partgen_fet.py` | MOSFETs of several makers from data-sheet tables and vector figures |
| `partgen_onsemi_diode.py` | diodes of onsemi, Diodes Inc, Nexperia and other makers |
| `partgen_murata_inductor.py` | Murata inductors from SimSurfing data, netlist and reference sheet |
| `partgen_yuden.py` | Taiyo Yuden NR / NRS / NRH / NRV inductors from the catalogue table |
| `partgen_regulator.py` | linear regulators from data-sheet tables, vector figures and the LDO models of TI |
| `partgen_bjt.py` | bipolar transistors of onsemi, JSCJ and Diodes Incorporated from data-sheet tables, vector figures and the maker's models |
| `partgen_protection.py` | ESD and surge protectors of Vishay, ST, TI, onsemi, Nexperia and ProTek from data-sheet tables and vector figures |
| `partgen_zener.py` | Zener diodes of onsemi and Diodes Incorporated from data-sheet tables and vector figures |
| `partgen_charger.py` | linear lithium chargers from declared data-sheet rows, each number checked against its page |
| `partgen_switcher.py` | switching regulators of other makers than TI from declared data-sheet rows, each number checked against its page |
| `partgen_picture_inductor.py` | inductors whose graphs are colour pictures (cjiang FXL, Abracon AOTA) |

`figvec.figures(..., ribbons=True)` reads curves drawn as filled outlines, `dashes=True` joins dashed grids.

`python corpus_coverage.py CENSUS.jsonl --class inductor --missing --top 60` lists the parts boards name most that have no record; `--summary` prints the share covered.

`partlib.interpolate(record, curve, x, logx=False, logy=False)` reads a curve without extrapolating.

## Records

Every record, with its key ratings, JLCPCB tier, required-fact coverage and model count, is listed in [converter-parts-index](converter-parts-index.md), generated by `python partlib.py --index`. The notes below hold the caveats and cross-checks a table row cannot show; the numbers are in the named records.

### JLCPCB availability

- Records of the first two rounds carry a `stock` entry for JLCPCB (tier, LCSC code, count, retrieval date). Later records have none: JLCPCB's `robots.txt` disallows the `/api` paths the lookup used. Tiers change; the date is the retrieval date.
- Basic or Preferred (47 records, retrieved 2026-12-18/19; everything else is Extended):

| Class | Basic | Preferred |
|---|---|---|
| capacitor | 30 Samsung MLCCs (0402–1206, 0.1–100 µF), `1206B475K500NT` (Fenghua), `TAJA106K016RNJ`, `TAJB107K006RNJ` (AVX tantalum) | `CL31A226KPHNNNE` |
| controller | `TPS5430DDAR`, `XL1509-5.0E1` | `TPS54331DR`, `TPS61040DBVR`, `MC34063ADR2G`, `XL1509-ADJE1` |
| diode | `SS14`, `SS34`, `SS54`, `SS210`, `B5819W` | `SS36-E3/57T` |
| mosfet | `AO3400A` | none |

- JLC has no power inductor in Basic or Preferred: a Basic search returns only the SDFL chip inductors C1035 and C1046. The only Basic MOSFETs are SOT-23 parts (2N7002, AO3400A, AO3401A, SI2301CDS); no SOP-8 or DFN MOSFET is Basic or Preferred.
- JLC listing text mixes value types and is not a source: several Sunlord listings pair the rated Irms with the typical Isat, and C135262 prints "3.4A 3.4A 46mΩ" where the SMNR4020 data sheet gives 0.040 Ω and one undefined current.

### Controllers

- `current_limit_A.type` says what the limit bounds: peak switch current (most bucks and boosts), valley (`SY8205FCC`, `TMI3253S`, `AP62300TWU-7`, `TPS61022RWUR`, the `MP28167GQ-A` buck leg), or average (`LTC3119EFE#PBF`, `TPS63020DSJR`, `TPS63060DSCR`, `TPS63070RNMR`). Where an external resistor sets the limit (`LM27402MH/NOPB`, `MC34063ADR2G`), it is a gap and the setting equation is in `equations`.
- Most asynchronous parts and boosts publish no minimum on-time. `MCP16311T-E/MNY`, `MCP16331T-E/CH` and `MIC2876-AYMT-TR` derive it from a published minimum duty cycle (`method: computed`).
- `XL1509-*` and `MC34063ADR2G` switch with a bipolar Darlington: the records give VCE(sat), not Rds(on).
- Clones: `SX1308` and `LN2220PAR` have MT3608's electrical table and pinout. LN2220's efficiency curves reproduce MT3608's within 0.1 %, but it is rated Dmax 85 % and SW 28 V (no margin over its 28 V maximum output). The schema has no clone link; this is in `notes`.
- `TMI3253S`: the data sheet's Table 1 and application circuits are for the 0.8 V-reference TMI3253. On the S part they give 75 % of the labelled output, and the pinouts differ.
- Data-sheet errors that change a design number (details in each record's `notes`): `TPS63060DSCR` Eq. 1 (boost duty) is wrong; `TPS61230ARNSR` Table 4 swaps R1 and R2; `TPS61178RNWR`'s slope-compensation equation is under-scaled; `L7987TR`'s RILIM equation, table and Fig. 9 disagree; `LTC3115EDHD-1#TRPBF` gives Burst Mode current as 30 µA (p. 1) and 50 µA (table); `LT3757IMSE#PBF` publishes only an RT table (the record's fit is within −4.7/+2.9 %). `RT6253BHGJ6F` (VFB 765 mV) shares its data sheet with a SOT-563 version at 807 mV.
- Vendor models differ from the electrical tables: `TPS63802DLAR` current limit 4.5 A (model) against 5 A; the `LM5146RGYR` model is the -Q1 model (PGOOD 0.852/0.748 V against 0.864/0.736 V, drivers 1.42/0.85 Ω against 1.5/0.9 Ω); `TPS40210DGQR` model gate driver 5 Ω.

- `LM5164DDAR` is a constant-on-time part: it needs at least 20 mV of in-phase ripple at FB, so a simulation with ideal ceramic outputs and no ripple-injection network bursts as the real part would. Its BST capacitor is 2.2 nF (2.5 nF maximum).
- The TI PSpice models found for `LM5164DDAR` and `TPS54360BDDAR` are for the LM5164-Q1 and the TPS54360 (not B). Their constants were read and compared with the tables (`model_*` parameters); neither model was run. The LM5164-Q1 model ties GND to node 0, so it cannot simulate an inverting converter.
- `TPS54360BDDAR` efficiency is recorded from both the linear and the light-load plots; read independently, they agree within 0.4 points from 0.2 to 0.95 A.

### Linear regulators

- `line_regulation_mV_V` and `load_regulation_mV_A` are magnitudes per volt and per ampere. Sheets print them as mV over a span, %, %/V or %/mA; the note of each converted value keeps the printed number.
- `current_short_A` is the current into a short. Foldback parts (`AP2112K`, `AP2127K`, `XC6206`, `ME6211`) print only that, 50 to 150 mA; their `current_limit_A` is a gap, because the limit at full output is above `iout_max_A`. A load that draws more than the short-circuit current while the output is low can keep such a part from starting.
- Output capacitor: `cout_esr_mohm` matters for the bipolar 1117 types. `LM1117` needs 0.3–22 Ω, `NCP1117LP` 20 mΩ–20 Ω, and `AMS1117` asks for 22 µF of solid tantalum, so a ceramic capacitor alone is outside the stated range. `TLV733P` is stable without a capacitor.
- `LP2985` and `UA78L` are sold with two different chips under one number; the records hold TI's new-chip rows. The `LP2985` models are of the legacy chip (50 dB of rejection at 1 kHz against 78 dB in the table).
- `LM317DCYR` has no input limit to ground: `vin_V` is a gap and `vin_minus_vout_V` holds the 3–40 V.
- TI's behavioural LDO models share one circuit. Its two RC sections give the ripple rejection in closed form (`regulator.model_psrr_dB`), checked against an ngspice run of the full `LP5907` 3.3 V model (its enable switch thresholds had to be changed to turn it on): within 0.1 dB up to 10 kHz. Above that the model's input filter and output network matter, so `psrr_vs_frequency_model` stops there. The `TLV733P` dropout table (330 mV at 0.14 A) contradicts its data sheet (125 mV at 0.3 A).
- `LP5912`: the printed line regulation of 0.8 %/V does not fit the printed ±2 or ±3 % tolerance over the same input span.
- The 1.1–1.2 V parts of the `AP2112K` and `AP2127K` list about 1 V of "dropout": the minimum input voltage, not the pass transistor.
- The TI model libraries for `TLV700` and `TLV1117LV` are encrypted; the records say so and take nothing from them.

### Inductors

- Isat and Irms definitions differ by maker: Coilcraft uses a 10/20/30 % inductance drop and a 20 K or 40 K temperature rise. Sunlord SWPA and cjiang FNR tables print a "Typ." column and a lower "Max." (rated) column; these are stored separately as `isat_rated_A` and `irms_rated_A`. MWSA0603S tables give Irms(typ) at a 40 K rise and Irms(max) at 20 K. `cond` names the definition in every record.
- The XAL `loss_model` is a fit to the Coilcraft small-signal SPICE model (Doc 267), not a large-signal core-loss measurement. No Sunlord, cjiang, SXN, Bourns, TDK, Taiyo Yuden or Abracon record has a loss model or vendor SPICE model: `loss_model` is a gap.
- Some vendor curves disagree with the vendor's own table. MWSA0603S-100MT's temperature curve reaches 20 K at 3.14 A, while the table gives 3.8 A for 20 K. SWPA6045S100MT's 2026 curve reaches 40 K at 2.96 A against 2.70 A typ. SWPA4030S4R7MT's 2023 curve has its 30 % drop at 3.42 A against 3.20 A typ. `DFE322520F-2R2M=P2`'s netlist DCR (41.3 mΩ) exceeds its 40 mΩ maximum. `MSS7341-332NLD`'s SPICE R2 (20 mΩ) exceeds its 18 mΩ maximum DCR, and the model SRF is 76.9 MHz against 85 MHz.
- Vishay `IHLP-2525CZ-01` and `IHLP-2020CZ-01` cover 0.22–1.5 µH in both sizes (plus 2.2–10 µH). `partgen_ihlp.py CACHE all` reads the table row, the L(I) and temperature-rise curves, the SPICE element and the core-loss constants of each value; `--check` rebuilds the two hand-made records to within 0.2 % of full scale. At the table Isat the L curves of the generated parts are 15–25 % below their 0 A value (Vishay: "approximately 20 %").
- `IHLP2020CZERR33M01`: the 2016 loss table and the SPICE element have a DCR of 5.3 mΩ, the 2026 data sheet 5.7 mΩ.
- In these IHLP SPICE elements a single parallel resistor carries all AC loss, and it gives far less than Vishay's own loss formula at switching frequencies: use `loss_model` for loss.
- Murata records from `partgen_murata_inductor.py`: `isat_A` and `irms_A` are the ratings of the sheet. Most LQM multilayer parts are rated by heating only and saturate well below that current: `LQM21PN2R2NGCD` is rated 0.8 A but has lost 30 % of its inductance at 0.63 A, `LQM21PN4R7NGRD` (0.8 A) at 0.08 A (20 °C). For parts without a saturation rating `isat_A` is the typical 30 % point of the curve, or a gap when the curve ends first.
- Murata's `loss_model` is a fit to small-signal AC resistance; its largest fit error (0.8 to 32 %) is in the record's `note`. The netlist of `LQM31PN1R5M00L` resonates near 26 MHz against 75 MHz measured; netlists of `LQM2HPN2R2MJ0L` and `LQH3NPN2R2MJRL` are more than 30 % off below half the resonance.
- Taiyo Yuden NR records hold table values only: `inductance_vs_current` and `loss_model` are gaps, and `inductance_drop_vs_current` has just the 0 and 30 % points.
- cjiang FXL and Abracon AOTA curves are digitized pictures, with `loss_model` a gap. The FXL heating graphs read about 32 K at the current the table gives for 40 K in nearly every part. `FXL0630-4R7-M` has 54 % of its inductance left at the typical saturation current where the table says about 70 %.
- Several DC-bias curves fall less at the table Isat than the Isat definition: `SPM5030` reaches 20 % at 3.71 A against a 4.0 A Isat, `SRP4020` 16.5 % at 2.3 A, and `MSS7341-332NLD` 10/20/30 % at 3.12/3.52/3.77 A against 2.74/3.28/3.72 A. The reverse also occurs: `XAL1010-472MED` reaches 30 % at 23.3 A against a 25.4 A table Isat. Plotted temperature rise at rated Irms is 19–22 K against a 40 K definition (SRN, SRP4020, DFE322520F). Records keep both; the table is the rating.

### MOSFETs

- Primary `rds_on_mohm` and gate charges are at VGS 4.5 V (the LM27402 drive); the 10 V values carry a `_10V_` name.
- Check: integrating each digitized Coss curve from 0 to 15 V gives Qoss 20.3 nC (BSZ050N03LS, table 20), 30.4 nC (SiSA04DN, table 30.5) and 18.0 nC (NTTFS4C06N, no table value). Where a model exists too (table / curve integral / model): `BSC0902NS` 16 / 15.74 / 15.28 nC, `BSZ019N03LS` 25 / 25.15 / 24.36 nC, `BSC010N04LS` 84 / 84.5 / 84.3 nC (at 20 V).
- Vendor models can sit outside the table: the `IRLML6344TRPBF` level-1 model has VTO 1.276 V (above the 1.1 V maximum Vth), RG 3.53 Ω against 1.7 Ω, and Rds(on) 19.8 mΩ against 22 mΩ at 4.5 V.
- TI NexFETs above 30 V: the printed Coss curve integrates to far less than the table Qoss (curve / table): `CSD18540Q5B` 52 / 83 nC and `CSD18563Q5A` 26 / 36 nC at 30 V, `CSD19531Q5A` 59 / 97 nC and `CSD19537Q3` 25 / 44 nC at 50 V. The 30 V `CSD17313Q2` is closer (3.5 / 3.8 nC). Coss itself agrees with the table at its one test voltage within 9 %, so the choice between curve and table moves the output-charge loss by up to 1.8×. Both are recorded (`qoss_nC`, `qoss_fig5_nC`).
- `CSD19531Q5A` and `CSD19537Q3` have no 4.5 V row: `rds_on_mohm` is at VGS 6 V and `qg_nC` at 10 V. Read `cond` before multiplying them.
- TI's PSpice file for `CSD19531Q5A` (Rev. C) lacks the 1e15 factor its sibling files have in the Cgd and Cds sources, so as written it has no drain capacitance (confirmed in ngspice: Coss 0.002 pF). The PSpice body diodes store far less charge than the rated Qrr at these voltages.
- `CSD18563Q5A` Crss at 30 V: 3.9 pF in the table, 10 pF in the figure.
- P-channel: `CSD25310Q2`, `CSD25402Q3A`, `CSD25404Q3` (20 V). Their pinouts exchange source and drain against the N-channel parts in the same packages, so the exposed pad is source.
- Use in a stage: `stage15.synthesize(..., switches=dict(fets={position: record}, drive_V=, limit_A=))` takes external MOSFET records (`switches.py`). On-resistance comes from the table row at the drive voltage, then the digitized curve, then the model curve, then the next lower rated voltage; a drive below the lowest rated one or beyond VGS max is refused. Output charge is the Coss curve scaled to the rated Qoss. P-channel is accepted only in high-side positions; `spice15` connects source, drain, gate drive and body diode from `polarity`. Not priced: dead-time body-diode conduction, and the gate-dependent edge time (a fixed edge is used).
- `python spicefet.py --record RECORD LIB SUBCKT` runs a vendor MOSFET model in ngspice at the record's own test conditions and stores `*_model` parameters and curves: on-resistance, threshold, capacitances, Qoss, gate charge, body diode. A typical value the model misses by more than 25 % is named in `notes`. 19 records hold these results.
- `python partgen_nexfet.py CACHE PART --spice` writes a NexFET record from TI's data sheet and model. Package (pinout and lands) and page 1 ratings are declared per part in the file; the rest is parsed, and curve and table are compared.
- Faults in TI's PSpice files, found by running them: `CSD19531Q5A` has no drain capacitance. `CSD19532Q5B` senses its Cgs on the drain node, so gate charge is 105 nC against 48 nC. `CSD17581Q3A` is the `CSD17577Q3A` netlist with three values changed, half the rated charge. On-resistance and threshold of the first two are sound.
- Table Qoss of the NexFETs stays above both the figure integral and the model for 40 to 100 V parts (table / figure / model, nC): `CSD18504Q5A` 21 / 16.6 / 16.6, `CSD18534Q5A` 19 / 14.6 / 14.2, `CSD18543Q3A` 24 / 15 / 15, `CSD19532Q5B` 128 / 75.6 / 75.6, `CSD19533Q5A` 75 / 39.9 / 41, `CSD19538Q3A` 12.3 / 6.8 / 5.5; the exception is `CSD18510Q5B` 35 / 35.5 / 47.6. Figure and model are probably the same measurement, so their agreement does not settle it. The solver uses the table (the larger loss).
- Alpha & Omega publishes no SPICE models. Its Miller plateaus (3.3–4.0 V) and Qoss (8.5–20 nC) differ from the CSD17577 constants in `buck/real8c.py` (finding 13). `AON7264E` Qrr is 65 nC, and `AO3400A` VGS max is ±12 V.
- NCE, Winsok, HUAYI and the other Chinese makers publish no SPICE model, and only `NCEP3065QU` prints a land pattern. Their capacitance tables often disagree with their own figures: Crss 15.3 vs 39 pF (`NCEP3040Q`), 164.4 vs 88 pF (`NCE3020Q`), 15.5 vs 51 pF (`NCEP3065QU`), Coss 220 vs 521 pF (`WSD4070DN33`), Crss 10.2 vs about 64 pF (`HYG025N06LS1C2`, 200 kHz vs 1 MHz). Records keep the table value and note the figure; Qoss comes from the figure.

### ESD and surge protectors

- `vclamp_vs_ipp` is line to reference. Its `cond` says whether it is typical or a maximum and which pulse it holds for: 10/1000 µs (Vishay), 8/20 µs, or a 100 ns transmission line pulse (TLP). Values for different pulses are not comparable.
- Where a sheet has one clamping row, the first point is VBR at its test current, plus a diode drop where the row includes a steering diode; `cond` says so. The `ESD5Z` rows mix a typical value at 5 A with a maximum at the rated current.
- `TPD4E02B04` and `TPD1E0B04` snap back: after triggering at `vbr_V` they hold at `vhold_V`. The curve starts after the snapback. A line driven above `vhold_V` by a source that can supply the current stays clamped.
- `TPD2E001`, `TPD3E001`, `TPD4E001` and `TPD4E004` steer into an external supply pin; TI rates their clamp as VCC plus a voltage. `TPD3E001` and `TPD4E004` have no line-to-ground clamping voltage, so `protection.py` refuses them.
- Subcircuit accuracy in ngspice at 25 °C: the first and last clamp points within 1.5 %, negative clamp points within 3 %, line capacitance at one bias within 3 %. Between the end points the model is a straight resistance. Not modelled: snapback, leakage, lead inductance, heating.
- Maker's models: the ST and ProTek sheets print theirs, onsemi has one for `NUP2105LT1G`; the evaluated curves are `vclamp_vs_ipp_model`. The onsemi model clamps above its own typical table values, 38.7 V against 33 V at 5 A and 44.7 V against 37 V at 8 A, so the subcircuit follows the sheet.
- `SMAJ` capacitance is typical at the stand-off voltage only; `SMBJ` has two points (0 V and the stand-off voltage).

### Bipolar transistors

- `SS8050` and `S8050` are generic type numbers; the records hold JSCJ's limits (1.5 A and 0.5 A). Other makers' parts of the same name differ in current, pinout and package.
- A sheet gives hFE at several currents: `hfe_ratio` is the row with the main limits, `hfe_at_A` its current, and `hfe_vs_ic` the shape. Where a sheet prints normalized gain (27 records), `hfe_vs_ic` is a gap and `hfe_normalized_vs_ic` a fraction: multiply it by the table value at the current where it is 1.
- VCE(sat) holds only at its `vce_sat_beta_ratio` (IC/IB, usually 10 or 20). A base drive sized from hFE instead does not saturate the transistor.
- Storage and fall time are a gap where the sheet prints none (45 of 66 records, among them every BC8xx and TIP12x).
- Models: `spicebjt.py` evaluates the maker's Gummel-Poon cards: hFE, VBE, VCE(sat), VBE(sat) and depletion capacitance, stored as `*_model` curves of 15 parts. It agrees with ngspice within 0.1 mV and 0.1 % of the current (`test_bjt.py`). Records keep the evaluated curves, six key parameters and the link; the card itself is licensed and is not copied.
- Model hFE at the table's test point is inside the limits for all 15. Model capacitance can be far off: `MMBT4401LT1G` Cob up to +357 % and Cib −58 %, `BC857BDW1T1G` Cib −94 %. Use the curve there.
- `TIP120`…`TIP127` are Darlingtons with base-emitter resistors; the model of `TIP120` is a subcircuit of two cards, solved as such. Below about 10 mA the resistors take most of the base current.
- Printed figures with faulty axes: the capacitance axis of `BC856`…`BC858` is off its grid at the bottom (±5 % stated), and the current axis of `2N3906` Figure 15 is mislabelled below 10 mA (recorded from 10 mA up).
- A name with another suffix is another part: `BC847BS` is a dual and `BC847BW` is SC-70. `corpus_coverage.py` does not count them for `BC847BLT1G`.

### Diodes

- Every record names the cathode pin in `package.pins`. `PDS340-13` has three pads: two anode leads and a large cathode tab.
- `qrr_nC` is a gap in every Schottky record (not published).
- Each record fits VF = `vf_knee_fit_V` + `rd_fit_ohm`·IF to its forward curve, with `_100C_`/`_125C_` variants where hot curves are published. At 25 °C the 3 A parts give 0.032–0.057 Ω (finding 15). ST publishes only maximum forward curves, so ST fits use the `max` field.
- MDD and CJ publish no junction-to-lead or junction-to-case resistance: `theta_K_W` is a gap for `SS14`, `SS34`, `SS54`, `SS210` and `B5819W`.
- `SBR3U40P1-7` is a Super Barrier Rectifier, not a metal-semiconductor Schottky. Its SPICE `CJO` (500 pF) is a quarter of its Fig. 4 junction capacitance at 0 V (about 2.2 nF).
- A VF line fitted over 0.5–3 A misses by 34–72 mV at 6 A (`STPS3L40S`, `PDS340`). Refit over the current range in use, as `SS54` is fitted over 1–5 A.
- `cj_pF` is at 4 V reverse bias except `MBRS340T3G` (12 V; 215.5 pF at 4 V).
- Models: `spicediode.py` evaluates vendor SPICE cards with PSpice's diode equations. ngspice 41 does not give the same answer for `V3PM10-M3/H`, `V8PM10-M3/H` and `VSSA310S-E3/61T`: it limits `VJ` to 2 V and `M` to 0.9 (the cards have 6–10 V and 1.4–1.7), and applies `IKF` by another law. It also ignores `T_MEASURED` and `T_ABS`.
- Nine Vishay parts (`partgen_vishay_diode.py`), model against data-sheet curve at 25 °C, for VF at rated current (0.1 A for `BAV21W-E3-08`) and junction charge over the curve:

| Part | VF model / curve, mV | Charge model / curve, nC |
|---|---|---|
| `SS3H10-E3/57T` | 663 / 741 | 5.82 / 5.67 |
| `SS2PH10-M3/84A`, SPICE3 file | 797 / 770 | 2.68 / 2.68 |
| `SS2PH10-M3/84A`, PSPICE file | 730 / 770 | 2.82 / 2.68 |
| `V3PM10-M3/H` | 670 / 670 | 5.56 / 6.48 |
| `V8PM10-M3/H` | 696 / 692 | 14.3 / 16.8 |
| `VSSA310S-E3/61T` | 710 / 710 | 3.60 / 4.19 |
| `SS3P6-M3/84A` | 697 / 687 | 2.27 / 2.27 |
| `BAV21W-E3-08` | 952 / 902 | 0.0281 / 0.0288 |
| `1N4148W-E3-08`, `BAT46W-E3-08` | no vendor model | |

- Model capacitance of the three trench parts (`V3PM10`, `V8PM10`, `VSSA310S`) is 67–75 % below the curve at 100 V. Model leakage is up to 56 times off the curve (`SS3H10`): take leakage from `ir_vs_vr`.
- `qc_nC` is the integral of the typical CJ curve, the charge a switch node moves; it is not the reverse-recovery charge `qrr_nC`, which stays a gap.
- `V8PM10-M3/H` typical leakage at 70 V, 25 °C: 10 µA in the table, 1.6 µA on the curve. Both are recorded.
- `BAT46W-E3-08` curves stop at 60 °C.
- File names are the MPN alone, so the generic `SS34` from a second maker (onsemi C154551) collides with the MDD record; it was skipped.

### Capacitors

- Availability: every 47 µF part in 1206/1210 from Murata and Samsung is rated 16 V or less; Murata's 47 µF parts at ≥ 25 V are 2220. TDK lists one 25 V 47 µF 1206 (`C3216X5R1E476M160AC`, catalogue facts only). The highest rating at 22 µF in 1206/1210 is 35 V (`CL32B226KLV6PNE`, `C3216X5R1V226M160AC`); none is rated 50 V.
- Checks: the netlist ESR(f) and |Z|(f) match the vendor curves within 0.8 % (Murata, 0 V and 12 V) and 0.6 % (Samsung, 0 V). Recomputing the Murata `GRM32ER71E226KE15` 12 V netlist gives ESR 2.10 mΩ at 500 kHz.
- Where a data sheet prints only a tolerance, `capacitance_uF` min/max are typ × (1 ± `capacitance_tolerance_pct`/100); most records do not mark this `computed`.
- Catalogue capacitance (1 kHz, 1 Vrms) overstates small-signal capacitance at 0 V by up to 1.8× in the Murata netlists; 0603/0805 10 µF 25 V parts keep 1.5–1.7 µF at 12 V.
- KEMET K-SIM scales ESR with capacitance under bias (0.32× at 12 V); Murata netlists keep ESR flat or rising with bias. K-SIM's 20 K ripple rating for `C1206C106K3RACAUTO` (11.7 A, Rθ 18 K/W) is about 2.8× what Murata's measured heating implies (150–380 K/W, frequency dependent): small-signal ESR does not predict self-heating.
- Samsung serves one netlist for several parts (`CL32A107MPV`/`MQV`; `CL10A105KB8`, `CL10B105KA8`, `CL10B105KO8`); those records say so, and their curves are not part-specific.
- Curve units differ by vendor: Samsung DC-bias and temperature curves are `capacitance_change_pct`, Murata `capacitance_uF`, the TDK read-offs `capacitance_fraction`. Check the `y` unit before combining curves.
- Design values at 48 V: `GRM31CR61H106KA12` (10 µF, 50 V, 1206, X5R) keeps 0.90 µF for small ripple (0.01 Vrms) and 0.66 µF at the catalogue 1 Vrms; read `capacitance_vs_dc_bias` before counting 50 V parts on a 48 V input.
- `python partgen_murata.py CACHE "PART=use"` writes a Murata record from Murata's data and netlists and refuses a part whose netlist misses the measured curves.
- Lands: Samsung records carry the Product Manual §5-4 reflow lands (3216: ±1.475 mm, 1.25×1.80 mm; 3225: ±1.565 mm, 1.38×2.80 mm). The Murata records of the third round carry the reflow land table of the Murata reference sheet; the earlier Murata records and the TDK records have none.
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
18. `stage15` `ASSUMPTIONS` ESR 3 mΩ (input) and 4 mΩ (output) are above every 22 and 47 µF netlist value at 400–600 kHz and 0 V (1.89–3.14 mΩ), but below the 10 and 4.7 µF parts at 500 kHz and 0 V: 3.6–6.9 mΩ (Murata), 8.1 mΩ (`C1206C106K3RACAUTO`). At 12 V bias `CL31A226KAHNNNE` reaches 4.10 mΩ at 500 kHz.
19. `library13.json` gives the TDK 1206 lands as ±1.475 mm, 1.15×1.8 mm without a source; Samsung's 3216 table has the same centres with lands 0.10 mm longer.
20. `haslam/src/haslam/excite/parts.json` entry `(?i)^SY8089` (sourced to the SY8089 data sheet: 1.2–1.8 MHz, 0.15 Ω, `v_sw_max_V` 8.5) also matches `SY8089A1AAC`, whose data sheet gives 1.5 MHz, 130 mΩ high side and LX absolute maximum 6.0 V. The pattern should match only the variant its source covers.
21. `parts.json` has three MT3608 entries: the first gives `v_sw_max_V` 28, the other two 30. The `MT3608` record gives SW absolute maximum 30 V; 28 V is the maximum output voltage.
22. `haslam/src/haslam/circuit/structures.py:62` maps any `SY8\d{3}` to 1 MHz and 2 A. The records give 500 kHz for `SY8113IADC`, `SY8120IABC` and `SY8205FCC` (current limits 3–5 A min) and 1.5 MHz for `SY8089A1AAC`.
23. `library13.json` `fixtures.discrete` D1 (Schottky 40 V, SOD-123, no MPN) draws lands at ±1.7 mm, 1.0×1.2 mm without a source. `B5819W` (JLC C8598, Basic) fits the slot; its data sheet gives 0.8×1.0 mm at ±1.62 mm.

## Sources not reached

| Host | Result | Effect |
|---|---|---|
| `www.analog.com` | HTTP/2 errors and connection resets | LTC3119 and LT3959 data sheets came from the `docs.ampnuts.ru` mirror; the PDFs carry ADI's revision marks and their sha256 is recorded. Re-check against analog.com. |
| `www.monolithicpower.com` | JavaScript challenge | MP3437 and MP28167-A data sheets came from `docs.rs-online.com` |
| `www.ti.com` | 404 for the TPS61088 non-Q1 data sheet and product page | TPS61088 facts are from the -Q1 data sheet plus the non-Q1 model |
| `assets.nexperia.com` | 403 | Nexperia data sheets came from `datasheet.lcsc.com` copies; no Nexperia MOSFET model was reached |
| `www.rohm.com` SPICE | login required | RBR3MM40B has no model |
| Coilcraft HTML, REDEXPERT | bot challenge | Coilcraft PDFs and models were reachable; WE loss data was not |
| `product.tdk.com` | 403 for characteristic sheets, product pages and catalogues | TDK catalogue facts came from `datasheet.lcsc.com` copies (C series Mar 2023, CGA Aug 2019); no TDK curves |
| `www.vishay.com` | an empty file (HTTP 200) for the V8PM6 data sheet, twice | no record for that part |
| Mouser, Digi-Key, Arrow | bot check, 403, stream reset | not used |
| `ww1.microchip.com`, `www.microchip.com` | 403 | Microchip data sheets came from `datasheet.lcsc.com` copies; no Microchip model was checked |
| `www.st.com` product pages | HTTP/2 INTERNAL_ERROR | ST data sheets were reached; product-page model links were not checked |
| `www.onsemi.com` | a data-sheet URL served HTML; model pages are dynamic | no onsemi SPICE model (MBRS340T3G, MC34063A) |
| `www.diodes.com` | 404 for older data-sheet and SPICE text paths, 403 on the SPICE listing | data sheets found under `ds*.pdf` names; B340A, PDS340 and DFLS240L models listed but not reached |
| `www.silergy.com` | product pages answer "Can not show this product info." | Silergy facts from `datasheet.lcsc.com` copies |
| `pim.murata.com`, `search.murata.co.jp` | 403 for 3 of 9 spec sheets; 404 | those Murata records cite `datasheet.lcsc.com` copies; their page references were not re-checked (the `pim` sheets come in 30- and 33-page editions, one page apart) |
| SimSurfing (`ds.murata.co.jp`) | HTTP 500 for `GRM32ER71H106KA12` | no record for that part |
| `ds.yuden.co.jp` | 404 for spec-sheet PDFs | Taiyo Yuden facts from `datasheet.lcsc.com` copies plus the reachable models |
| `ds.yuden.co.jp` graph, download and spec-sheet paths | closed by `robots.txt` | no L against current or loss for the NR inductors |
| `www.diodes.com/assets/Datasheets/` | closed by `robots.txt` | Diodes Inc facts of the fourth round from `datasheet.lcsc.com` copies; no models |
| `www.we-online.com`, REDEXPERT | 403 | `744230900`, `7447798720`, `74479335329222` (on 5 to 14 corpus projects) have no record |
| `ksim3.kemet.com` SPICE export | "ModelState Invalid" | KEMET frequency-dependent RLC is described in `models` notes only |
| `toshiba.semicon-storage.com` | 403 | data sheets from `datasheet.lcsc.com`; no Toshiba model or land pattern |
| `www.infineon.com` part page for IRLML6344TRPBF | 404 | data sheet and model came from `www.infineon.com/assets/...` paths |
| `www.ncepower.com`, `www.winsok.com.cn` | slider captcha; proxy 502 | NCE and Winsok data sheets from `datasheet.lcsc.com` |
| `www.lcsc.com/datasheet/...` | HTML viewer, not the PDF | the PDF is behind `wmsc.lcsc.com/wmsc/upload/file/pdf/v2/lcsc/<name>.pdf`, which redirects to `datasheet.lcsc.com/datasheet/pdf/<hash>.pdf` |

## Open questions

- The solver reads MOSFET records only (`switches=`, from Python; no request field or command-line option). `stage15.synthesize` still takes its L, DCR, C and ESR choices from constants, and `buck/caps5.py` and `catalog13.json` keep their own copies of curves. Wiring `partlib` into `stage15` and `caps5` (L(I), C(V), ESR(f), diode VF line, land sizes) is the next step.
- TDK curves for the two in-use capacitors remain unverified read-offs; they need TDK's characteristic data or SEAT models.
- Qrr is unpublished for every Schottky record. Vendor SPICE models were not obtained for `RBR3MM40BTR`, `MBRA340T3G`, `MBR0540T1G`, the AOS, NCE, Winsok, Toshiba and Nexperia MOSFETs and most MPS and Chinese controllers.
- No solver uses the `bjt`, `protection`, `zener` or `charger` records yet; `protection.py`, `zener.py` and `charger.py` evaluate them.
- `TP4056`, `TP4057` and `TP4054` are made by many companies with different constants (1100 or 1200 V/R_PROG for the TP4056). A record holds for the maker it names only.
- No solver uses the `regulator` records yet; `regulator.py` is static only (no loop, no transient response).
- Common corpus parts the library cannot hold: it has no class for ferrite beads or LEDs. `SP0503BAHTG`, `SM712`, `PESD1CAN` and `RCLAMP0524P` have no record: the only copies found are scans of second-source sheets without text. Most corpus inductors name only a value (`10UH`), which no record can match.
- Schema limits the records work around (each noted where it applies): no rated-vs-typical field (Sunlord "Max." columns are stored as `isat_rated_A`, `irms_rated_A`); no clone or second-source link (`SX1308`, `LN2220PAR` → `MT3608`); no Darlington VCE(sat) switch field (`XL1509-*`); one `lands_mm` rectangle cannot carry a solder-mask opening and the copper under it separately, nor a C-shaped pad (`MSS7341-332NLD` uses three rectangles); file names are MPN only, so generic MPNs collide across makers; no `pA`, `mV/°C`, `V/°C`, `cm2` or `mJ` units.
- Slot conventions still differ: `esd_hbm_V` appears as min, typ, max or ± across controller records (a withstand rating belongs in `min`); `body_mm` is [D, E1, A] in the ST and MC34063 records but [L, W, H] along the lands elsewhere.
- The ADI data sheets came from a mirror; confirm the revisions against analog.com.
