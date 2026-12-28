<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Parts library: sourced records of electronic parts

Scope: `haslam/src/haslam/parts/` (package `haslam.parts`): the two kinds of record, their fields, the facts each class needs, and the code that reads them. Not here: how to add a part -> [adding-parts](../workflow/adding-parts.md); every full record with its ratings -> [parts-index](parts-index.md); caveats and cross-checks of single records, sources not reached -> [converter-parts-library](../../research/physics/converter-parts-library.md); a part without a number (`10uH`, `0.1uF 0402`) -> [generic-parts](generic-parts.md); the local datasheet library -> [datasheet_prompt](../../../tools/research/physics/datasheet_prompt.md).
Keys: coupled inductor, transformer, common-mode choke, windings, polarity dots, parts library, part library, haslam.parts, part record, board record, part table, parts.json, haslam.part/1, partlib, component data, datasheet facts, required facts, REQUIRED, gaps, record layout, curve methods, polarity, topology, package lands, part lookup, match regex, ambiguity, ambiguities, data sheet against SPICE model, conflicting data, part variants, clock_kHz, tj_limit_C

## Layout

| Path | Content | Read by |
|---|---|---|
| `haslam/src/haslam/parts/records/<class>/<MPN>.json` | full records: one orderable part, every required fact given or declared a gap | converter solvers, `regulator`, `charger`, `zener`, `protection`, `switches`, `battery_protector` |
| `haslam/src/haslam/parts/board/<name>.json` | [board records](#board-records): a part family named by a regular expression, nothing required | the board physics (`haslam.excite.beliefs.parts_table`) |
| `haslam/src/haslam/parts/library.py` | the format: `check`, `missing`, `load`, `records`, `interpolate` | everything |
| `tools/parts/` | generators, datasheet figure readers, SPICE model readers, corpus coverage | people and agents adding parts |

The board physics reads both kinds ([part lookup](#part-lookup)); `python -m haslam.parts compare` lists where they disagree without saying why (none: tested).

## Record layout

One JSON file per orderable part: `haslam/src/haslam/parts/records/<class>/<MPN>.json`, with `/` in the MPN written `_`. Classes: `controller` (switching), `regulator` (linear), `inductor`, `capacitor`, `mosfet`, `bjt`, `diode`, `protection` (ESD and surge protectors), `zener`, `charger` (linear, one lithium cell), `gate_driver`, `load_switch` (load and USB power switches, eFuses, ideal diodes, power multiplexers), `reference` (shunt and series voltage references), `optocoupler` (transistor, darlington and logic outputs), `ferrite_bead`, `coupled_inductor` (two equal windings), `transformer`, `common_mode_choke`, `bridge` (bridge rectifiers, silicon and Schottky), `igbt` (IGBTs with or without their diode, and modules), `jfet` (junction FETs), `sense_resistor` (resistors that measure a current), `fuse` (fuses that open once), `resettable_fuse` (polymer PTC), `ntc` (NTC thermistors that measure a temperature), `inrush_limiter` (NTC thermistors in series with a mains input), `supervisor` (supply-voltage supervisors, voltage detectors and reset chips), `battery_protector` (one lithium cell, external MOSFETs or switch inside), `led` (visible and infrared), `crystal` (quartz), `resonator` (ceramic, with its capacitors inside), `photodiode`, `phototransistor`.

| Field | Content |
|---|---|
| `schema`, `status` | `haslam.part/1`; `research record` for a full record, `board record` for a [board record](#board-records) |
| `mpn`, `manufacturer`, `class`, `summary`, `family`, `variants` | identity; `variants` lists ordering codes the facts also cover |
| `polarity` | `N` on a linear regulator that works below ground (absent on the others; its values are magnitudes too, and `regulator.operating_point` then takes and returns negative voltages). MOSFETs and bipolar transistors, required: `N` or `P` (NPN or PNP). It alone carries the sign: every other number of such a record is a magnitude, also where a P-channel or PNP data sheet prints negatives; `library.check` refuses a negative one |
| `topology` | protectors only, required: `elements` rows [kind, pin, pin], `lines`, `reference` and, with steering diodes, `supply`. Kinds: `avalanche` [cathode, anode], `bidirectional` [pin, pin], `steering` [anode, cathode]. Pins with the same function name are one node |
| `chips` | LEDs only, required: `{colour: [anode pin, cathode pin]}`, one entry per chip; the pins are named `A...` and `K...`. This is the polarity. In a record of several chips `red_vf_V` belongs to the red one, a name without a colour to each chip alone. Chips of one colour are numbered (`red_1`, `red_2`); a pin that is the anode of one chip and the cathode of another names both, `A_RED/K_GREEN` |
| `technology` | capacitors that are not ceramic, required for them: `aluminium electrolytic`, `aluminium polymer`, `aluminium hybrid` (polymer and liquid), `tantalum` (MnO2), `tantalum polymer`, `niobium oxide`, `film polypropylene`, `film polyester`, `film PPS`, `film PEN`. It selects the [required facts](#required-facts-per-class); `package.pins` must name anode and cathode, except of a film capacitor, which has no polarity. Absent: ceramic |
| `windings` | `coupled_inductor`, `transformer` and `common_mode_choke` only, required: `rows` [name, start pin, finish pin, relative turns], `measured` (the windings, in series, across which the inductance and the leakage with the others shorted were measured), `dots`, `src`, `loc`; optional `parallel`: groups of equal windings that the sheet connects in parallel, sections of one winding, whose inductance and leakage are those of the group. The start is the dotted end. A tapped winding is two rows (`primary_a`, `primary_b`) that share the tap. `dots`: `printed`, `by function` (line and load side of a choke) or `not printed`, which needs a gap `windings.dots` |
| `sources[]` | `id`, `kind` (datasheet, model, web, characterization, application-note, errata, other), `url` (https), `revision` as printed, `retrieved` date, `sha256` of the fetched bytes |
| `params{name_unit}` | `{min, typ, max}` as published, `cond` (test conditions), `src`, `loc`; optional `type` (peak, valley, ...), `method`, `note`, `uncertainty`, and `same_as` and `shared_as` on a value that repeats one figure of a ratings table ([equal table values](#equal-table-values), [diodes](#equal-curves), [inductors and beads](#shared-tables-of-coils)) |
| `curves{name}` | `x`, `y` as `quantity_unit`, `points`, `cond`, `method`, `src`, `loc`; `uncertainty` is required when `method` is `digitized`; `undrawn` lists the `[x, x]` between two points where the figure shows no line (`note` says why; only `stable_current_vs_load_*`, whose reader knows it), and `interpolate` refuses there; optional `note`, and `same_as` on a curve the maker also serves for another part ([equal curves](#equal-curves), [inductors and beads](#shared-tables-of-coils)). In LED records `same_as` names the record whose figure this curve repeats: `curve.get('same_as', record['mpn'])` names the evidence; `table_check` {`result`: agrees or contradicts, `rows`: params compared} on a curve run from a maker's model, written by `tools/parts/modelcheck.py`. `switches` reads such a curve only where it agrees and the sheet has neither the row nor the figure |
| `equations{name}` | setting formula as text, `src`, `loc`, and a worked `check` |
| `loss_model` | inductor core-loss fit: `expr`, `coefficients`, `valid` range, `method`, `src`, `loc` |
| `package` | `name`, `body_mm` [L, W, H] (L the longer side of the moulded body, without leads), `pins` {pin: function}, `lands_mm` rows [pin, x, y, w, h] about the package centre, top view, x right, y down (KiCad), `src`, `loc`; optional `lands_are`, `copper` or `mask_opening` (the solder mask opening is printed and the copper runs on under the mask), for all lands or as {land: which}, and `mask_margin_mm`, the least distance the sheet prints for that copper beyond the opening. Without `lands_are` nobody has recorded which it is |
| `models[]` | vendor SPICE, IBIS, S-parameter or thermal models: `kind`, `url`, `note`; vendor files are never committed. A file with a proprietary licence notice (listed by hash in `parts/marked_models.json`) is linked only: `library.write` takes its values out and `library.check` refuses them |
| `gaps[]` | `{key, reason}` for every required fact that could not be sourced; where the record holds the fact under a related key (`theta_jl_K_W` for `theta_jc_K_W`, `t_off_ns` for `storage_time_ns`, `cib_vs_veb` for `cib_pF`) the reason names that key, or `library.check` refuses it |
| `ambiguities[]` | `{kind, keys, says, used}`: where the sources do not agree or a value can be misread ([ambiguities](#ambiguities)) |
| `notes` | modelling caveats |

For parts with several windings, `type` of every `isat_*` and `irms_*` says which windings carry the current: `sum of the windings`, `each winding`, `one winding` or `not stated`. `cond` of `isolation_kV` says Vrms or Vdc. A limit the sheet names is kept; where it names none, a test voltage between windings is a `min` and a volt-time product, like a rated current, a `max` that is not to be exceeded. `library.check` refuses a key that would let a reader take such a part for one with a single winding (`inductance_uH` in a transformer), and the reverse; it also refuses a leakage inductance at or above the inductance and inductances in nH. The board physics reads none of the three classes.

The `cond` of every MOSFET `rds_on_vs_temperature*` curve states its VGS and ID, or that the figure states no VGS; `library.check` refuses it otherwise.

### Ambiguities

Read `ambiguities` before using a value it names. `keys` are the params, curves or `equations.<name>` concerned (empty: the record as a whole), `says` states what each source gives, `used` what the record holds.

| `kind` | Disagreement | What the record holds |
|---|---|---|
| `model` | the maker's SPICE or netlist model lies outside the data sheet: 1 % beyond its limits, or 5 % from a lone value | data-sheet value under the plain name, model value under the `model_` name |
| `model` | a curve run from the maker's model misses a row of the data sheet's table by more than 25 % (`tools/parts/modelcheck.py`) | both; no evaluator reads that curve |
| `figure` | a figure against a table or another figure | both: table in `params`, figure in `curves` |
| `document` | two places of the documents | each value as printed at its `loc` |
| `variant` | parts that share a name (LMR51430X at 500 kHz, Y at 1.1 MHz) | the range over the versions, or the version `cond` names |
| `condition` | a value that holds at another condition than a reader may expect (Qg at 10 V or 4.5 V) | the value at its `cond` |

`library.annotate(record)` writes `model`, `figure` and `document` entries from the record's own params and notes; `library.write` (used by every generator) calls it. `library.check` refuses a `model_` value outside the data sheet without an entry.

Land orientation check: top-view pin numbers run counterclockwise, so the signed area of the numbered land centres taken in pin order is negative in y-down coordinates. A positive area means the record was written y up (or mirrored), or a package that really is numbered clockwise (TPS61230A, RNS0007A): the drawing decides, never the rule. Pins of equal function (two anode leads) make the test meaningless.

Units: the name of every quantity ends in a unit token from `library.UNITS` (`dcr_mohm`, `theta_ja_K_W`, `inductance_uH`, `esr_mohm`, `frequency_Hz`). A frequency inside a name is in kHz below 1 MHz and in MHz from there: `esr_500kHz_mohm`, `esr_1MHz_mohm`, never `_1000kHz`; the checker refuses the other spelling.

### Passive parts and diodes

| Fact | Convention |
|---|---|
| `isat_A`, `irms_A`, `isat_rated_A`, `irms_rated_A` | makers rate at different inductance drops and temperature rises. The criterion stands beside each: `isat_drop_pct`, `irms_rise_K`, `isat_rated_drop_pct`, `irms_rated_rise_K` (`typ`). The checker demands it; compare ratings only at equal criteria. Where a sheet gives each current twice, the lower (guaranteed) column stands as `max` in `isat_rated_A`/`irms_rated_A`, whatever its heading, and the higher as `typ` in `isat_A`/`irms_A` |
| `rated_current_A` | one rated current without saturation and heating apart: the sheet gives only the lower of the two, or does not say which it is. `cond` says what the sheet states; never compare it with an `isat_A` or `irms_A` |
| `irms_ambient_max_C`, `irms_105C_A`, `irms_125C_A` | where the sheet derates by ambient temperature: up to where `irms_A` holds, and the rating above it |
| `capacitance_vs_dc_bias` and its variants | always `capacitance_uF`, checked; `note` says when the maker prints percent or a fraction. `capacitance_vs_temperature` still has three units: read its `y` |
| `esl_nH`, `esl_100MHz_nH` | series inductance with the reactance of the capacitance taken out: from 1.2 to 2 times the self-resonant frequency, and at 100 MHz (smaller in large ceramic parts). `tools/parts/capesl.py` computes both; the tests compare every record with it. Where digitized curves do not determine it (impedance and ESR closer together than the reading error, as in many tantalum parts) `esl_nH` comes from the sheet's own inductance curve where it has one, else it is a gap and `esl_100MHz_nH` holds what the curves give at 100 MHz. The inductance of a ceramic part falls with frequency; where it falls to 1/1.6 or less at ten times the resonance, an ambiguity says so and `esl_100MHz_nH` or `esl_1GHz_nH` holds the lower value (KEMET, Yageo and KYOCERA AVX records). Film parts: the value the sheet prints, or the resonance in its impedance figure; the tests allow 0.14 to 1 nH per mm of body and leads |
| `mass_g` | mass of one part (never `weight_g`) |
| `body_mm` | sizes only, not an orientation: the longer side comes first and does not say which way the body lies on `lands_mm`. The height is the maximum for inductors, diodes and transistors, also where length and width are nominal; `loc` or `note` says which. `body_thickness_mm` holds minimum, nominal and maximum where the sheet gives a tolerance. Some of the oldest transistor records still hold the nominal height: read `loc`. Capacitors and beads hold the maximum where `loc` says "body height: the maximum", the others the nominal height: take the maximum from `body_thickness_mm` there |

### Equal curves

Makers serve one curve for several tolerances, grades and ratings of a ceramic capacitor. `same_as` on a curve names the record that stands for its group: same maker, case and capacitance, equal within the reading errors, the highest rated voltage, then first by name. That record has no field, so a fit counts each `curve.get('same_as', record['mpn'])` once per curve name. Flat curves of class 1 parts are not grouped. `python tools/parts/equalcurves.py MPN ...` writes the field after the generators have run, for any maker (`--check` only reports); it also adds an ambiguity where the curve is that of a part of higher rating or another dielectric, and where a part keeps more capacitance under bias than one of higher rating.

The bias curves of all KEMET class 2 ceramics are one shape stretched along the voltage axis: each holds one number, the voltage at -20 % (`note` of the curve). A fit must not take their shape as evidence from many parts.

Diodes and Zener diodes: a chip is sold in many cases, a figure is drawn once for a series, and makers take over figures and registered tables. `same_as` therefore also stands on the rows of forward voltage, leakage, Zener voltage and impedance of an equal table: `params[k].get('same_as', record['mpn'])`. The record named has the highest rated voltage, then comes first by name; it may be of another maker. `python tools/parts/equaldiodes.py MPN ...` writes the field after the generators have run, which drop it (`--check` only reports); its docstring says how much must agree. The numbers of a marked record are still those of its own sheet.

### Equal table values

The ratings table of an aluminium capacitor series prints one ESR (or impedance) and one ripple current per can size, for several capacitances and voltages, and makers print each other's tables. Two fields of a param name the record that stands for all parts with that figure; that record does not have the field itself:

| Field | Group | Evidence counted once by |
|---|---|---|
| `same_as` | one series, one can size, equal value | `p.get('same_as', mpn)` |
| `shared_as` | the same can size and value in all series that share the table | `p.get('shared_as', p.get('same_as', mpn))` |

Two series share a table when at least three different values agree, and so do three quarters of the sizes and voltages both have. ESR or impedance at 100 kHz, impedance in the cold and ripple current are judged apart; ripple currents are compared whatever their ambient temperature, since a table is printed again for 125 °C. The rule compares printed values and cannot say who measured. `python tools/parts/equaltables.py MPN ...` writes the fields after the generators have run (`--check` only reports, `--links` lists the series that share a table). The meaning of `same_as` on a curve is unchanged.

Curve methods:

| `method` | Meaning |
|---|---|
| `table`, `text` | numbers printed in the document |
| `vendor-data` | numbers from vendor downloadable or interactive data |
| `model` | computed from vendor model element values with our own code |
| `digitized` | read off a datasheet figure; `uncertainty` states the reading error |
| `computed`, `fit` | derived from sourced numbers; `loc` or `note` says how |

### Shared tables of coils

Makers of small inductors and ferrite beads print each other's ratings tables, and one maker prints one chip under several series and tolerances. On the resistance, resonance, Q and rated current of a table, `same_as` names the record that stands for the equal rows of one maker (same case, same nominal value) and `shared_as` the one that stands for the value over all makers that share the table; that record has no field, so a fit counts each `p.get('shared_as', p.get('same_as', mpn))` once. On a curve `same_as` may name a part of another maker. A note names the other maker's part. `python tools/parts/equalcoils.py MPN ...` writes the fields after the generators have run, which drop them (`--check` only reports, `--links` lists the series that share a table); its docstring says how much must agree. Nothing says who measured: the numbers of a marked record are still those of its own sheet.

## Required facts per class

`library.REQUIRED` (`haslam/src/haslam/parts/library.py`): a record passes only when each fact is present or listed in `gaps` with a reason.

| Class | Required facts |
|---|---|
| controller | `vin_V`, `clock_kHz`, `reference_V`, `current_limit_A`, `on_time_min_ns`, `quiescent_uA`, `tj_max_C`, `theta_ja_K_W`, `equations.clock_setting`, `equations.output_setting`; with more than one output `iout_total_A`, the current of all outputs together (its `cond` names them), beside `iout_max_A`, that of the largest one (`tools/parts/output_totals.py`) |
| regulator | `vin_V`, `vout_V`, `iout_max_A`, `dropout_mV` (with `dropout_at_A`), `quiescent_uA`, `current_limit_A`, `line_regulation_mV_V`, `load_regulation_mV_A`, `psrr_dB` (with `psrr_at_Hz`), `cout_min_uF`, `cout_esr_mohm`, `tj_max_C`, `theta_ja_K_W`, `dropout_vs_current`, `ground_current_vs_current`, `psrr_vs_frequency`; `equations.output_setting` when the record has a `reference_V` or `set_current_uA`. `current_limit_A` is the limit while the output is still up; a value measured with the output at ground is `current_short_A`, never the limit. `cout_min_uF` holds as `min` only what the sheet demands (a mere test value is `typ`), `cout_esr_mohm` the allowed series resistance of the output capacitor in milliohms; where the sheet draws the stable region, its borders are the curves `esr_min_vs_current`, `esr_max_vs_current`, `esr_min_vs_cout`, `esr_max_vs_cout` (`esr_ohm`) and `cout_min_vs_esr` |
| inductor | `inductance_uH`, `dcr_mohm`, `isat_A`, `irms_A`, `srf_MHz`, `temperature_max_C`, `inductance_vs_current`, `loss_model` |
| capacitor, ceramic (no `technology`) | `capacitance_uF`, `rated_V`, `temperature_max_C`, `esl_nH`, `capacitance_vs_dc_bias`, `esr_vs_frequency`, `impedance_vs_frequency`, `capacitance_vs_temperature` |
| capacitor, electrolytic, polymer, tantalum or niobium oxide | `capacitance_uF`, `rated_V`, `temperature_max_C`, `dissipation_factor_fraction`, `esr_100kHz_mohm` (an aluminium electrolytic may give `impedance_100kHz_mohm` instead), `ripple_current_<frequency>_<ambient>C_A` (gap key `ripple_current_A`; `library.rated_ripple` reads frequency and ambient from the name), `leakage_current_uA`, `endurance_s` |
| capacitor, film | `capacitance_uF`, `rated_V` (DC), `temperature_max_C`, `dissipation_factor_fraction`, `dv_dt_V_us` (highest slew rate of the voltage), `esr_100kHz_mohm`, `ripple_current_<frequency>_<ambient>C_A` (gap key `ripple_current_A`), `esl_nH` |
| coupled_inductor | as `inductor`, `inductance_uH` and `dcr_mohm` of each winding, and `isolation_kV`; `leakage_inductance_uH` or `coupling_ratio` |
| transformer | `magnetizing_inductance_uH`, `leakage_inductance_uH`, `dcr_<winding>_mohm` of every winding (a tapped one end to end), `isolation_kV`, `isolation_capacitance_pF` (between windings), `temperature_max_C`; `volt_time_V_us` or `isat_A` |
| common_mode_choke | `dcr_mohm` of each winding, `rated_current_A`, `rated_V`, `isolation_kV`, `leakage_inductance_uH` (what differential current sees), `temperature_max_C`, `common_mode_impedance_vs_frequency`, `differential_mode_impedance_vs_frequency`; `common_mode_impedance_100MHz_ohm` or `common_mode_inductance_uH` |
| mosfet | `vds_max_V`, `vgs_max_V`, `vgs_th_V`, `rds_on_mohm`, `qg_nC`, `qgs_nC`, `qgd_nC`, `qoss_nC`, `qrr_nC`, `rg_ohm`, `body_diode_vf_V`, `tj_max_C`, `theta_jc_K_W`, `rds_on_vs_temperature`, `capacitance_vs_vds` |
| bjt | `vceo_max_V`, `vebo_max_V`, `ic_max_A`, `pd_W`, `hfe_ratio` (with `hfe_at_A`), `vce_sat_V` (with `vce_sat_at_A`, `vce_sat_beta_ratio`), `vbe_on_V`, `ft_MHz`, `cob_pF`, `cib_pF`, `storage_time_ns`, `fall_time_ns`, `tj_max_C`, `theta_ja_K_W`, `hfe_vs_ic`, `vce_sat_vs_ic`, `vbe_on_vs_ic`, `cob_vs_vcb` |
| diode | `vrrm_V`, `if_avg_A`, `ifsm_A`, `vf_V`, `ir_uA`, `cj_pF`, `tj_max_C`, `theta_K_W`, `vf_vs_if`, `ir_vs_vr`, `cj_vs_vr` |
| protection | `vrwm_V`, `vbr_V` (with `vbr_at_mA`), `ir_uA`, `vclamp_V` (with `vclamp_at_A`), `ipp_A`, `ppk_W`, `rdyn_ohm`, `cj_pF`, `esd_contact_kV`, `tj_max_C`, `vclamp_vs_ipp`, `cj_vs_vr` |
| zener | `vz_V`, `vz_at_mA`, `zz_ohm`, `zzk_ohm`, `zzk_at_mA`, `ir_uA`, `ir_at_V`, `tempco_mV_K`, `vf_V`, `vf_at_mA`, `cj_pF`, `pd_W`, `theta_ja_K_W`, `tj_max_C`, `zz_vs_iz`, `vz_vs_iz`, `cj_vs_vr` |
| charger | `vin_V`, `uvlo_rising_V`, `vreg_V`, `icharge_max_A`, `prog_gain_V`, `iprecharge_ratio`, `vprecharge_V`, `iterm_ratio`, `recharge_drop_V`, `rds_on_mohm`, `quiescent_uA`, `battery_leakage_uA`, `tj_reg_C`, `tj_max_C`, `theta_ja_K_W`, `icharge_vs_tj`, `equations.charge_current` |
| gate_driver | `channels_count`, `supply_V` (of the output stage), `uvlo_rising_V`, `uvlo_falling_V`, `source_current_A`, `sink_current_A`, `rout_high_ohm`, `rout_low_ohm`, `propagation_delay_on_ns`, `propagation_delay_off_ns` (named after the rising and the falling edge of the output, also of an inverting driver), `rise_time_ns`, `fall_time_ns`, `switching_load_nF`, `switching_supply_V`, `quiescent_uA`, `tj_max_C`, `theta_ja_K_W`; `delay_matching_ns` with more than one channel; with a floating high side (`hs_max_V`) `boot_supply_V`, `boot_quiescent_uA`, `boot_leakage_uA`, `dead_time_ns`, `dvdt_immunity_V_ns`; with an isolation barrier (`isolation_kV`) `input_supply_V`, `dvdt_immunity_V_ns`. A synchronous rectifier controller (`control`) gives `turn_on_threshold_mV`, `turn_off_threshold_mV` and `regulation_mV` as drain-to-source voltages with their sign: negative while the body diode or the channel conducts from source to drain |
| load_switch | `channels_count`, `vin_V`, `vin_abs_max_V`, `iout_max_A`, `rds_on_mohm` (at 25 C and `vin_at_V`; of one path in a multiplexer), `quiescent_uA`, `shutdown_uA`, `current_limit_A`, `rise_time_us`, `discharge_ohm`, `reverse_leakage_uA` (switch off, output above the input), `tj_max_C`, `theta_ja_K_W`, curves `rds_on_vs_vin`, `rds_on_vs_temperature`; `equations.current_limit_setting` and `equations.rise_time_setting` when a pin sets them |
| reference | `reference_V` and `tolerance_pct` (at 25 C), `tempco_ppm_C` or `reference_deviation_mV`, `load_capacitance_uF` (stable range), `tj_max_C`, `theta_ja_K_W`, curve `reference_vs_temperature`; shunt: `cathode_min_mA`, `cathode_max_mA`, `dynamic_impedance_ohm`, curve `impedance_vs_frequency`; adjustable shunt besides: `cathode_max_V`, `reference_input_uA`, `reference_vs_cathode_mV_V` (printed negative: `min` is the largest magnitude), curves `gain_vs_frequency`, `phase_vs_frequency`, `equations.output_setting`; series: `vin_V`, `dropout_mV`, `quiescent_uA`, `iout_max_mA`, `line_regulation_ppm_V`, `load_regulation_ppm_mA`, `noise_uV`. Curves `stable_current_vs_load_vka*` give the cathode current above which a load capacitor is stable, by cathode voltage |
| optocoupler | `channels_count`, `input_vf_V`, `input_abs_max_mA`, `isolation_kV` (rms, one minute), `isolation_capacitance_pF`, `creepage_mm`, `ambient_max_C`; transistor output: `ctr_pct` (range of the grade at `ctr_at_mA` and 25 C), `vce_sat_V`, `vceo_V`, `collector_max_mA`, `dark_current_nA`, `rise_time_us`, `fall_time_us`, `switching_load_ohm`, `bandwidth_kHz`, curves `ctr_vs_current`, `ctr_vs_temperature` (axis `ctr_pct`, or `ctr_ratio` to the value at `ctr_at_mA` and 25 C); logic output (a pin `VCC`): `supply_V`, `input_threshold_mA`, `quiescent_uA`, `output_low_V`, `output_max_mA`, `propagation_delay_on_ns`, `propagation_delay_off_ns`, `switching_load_ohm`, `dvdt_immunity_V_ns` |
| ferrite_bead | `impedance_100MHz_ohm`, `dcr_mohm`, `rated_current_A`, `temperature_max_C`, `impedance_vs_frequency`, `resistance_vs_frequency`, `reactance_vs_frequency`, `impedance_vs_dc_bias` (at 100 MHz) |
| bridge | `vrrm_V`, `io_avg_A` (output of the whole bridge; each diode carries half of it, so `if_avg_A` of a single diode is refused here and `io_avg_A` in a diode record), `ifsm_A`, `i2t_A2s`, `vf_V` (at `vf_at_A`; `cond` says `per diode`, two diodes conduct in series), `ir_uA`, `cj_pF`, `tj_max_C`, `theta_K_W`, curves `vf_vs_if`, `ir_vs_vr`, `cj_vs_vr`, all of one diode; pins `AC1`, `AC2`, `PLUS`, `MINUS` (`AC3` with three phases) |
| igbt | `switches_count` (all numbers are of one switch and the diode across it), `vces_max_V`, `vge_max_V`, `vge_th_V`, `ic_max_A` (at the higher case temperature its `cond` names; the rating at 25 C is `ic_25C_A`), `icm_A`, `vce_sat_V` (at `vce_sat_at_A`), `eon_mJ` (with the loss that the recovering diode causes in the switch; that in the diode itself is `diode_erec_mJ`, at `diode_vf_at_A`), `eoff_mJ` (at `switching_at_A`, `switching_at_V`, `rg_test_ohm`), `qg_nC`, `cies_pF`, `coes_pF`, `cres_pF`, `short_circuit_us`, `diode_vf_V` (at `diode_vf_at_A`), `diode_qrr_nC`, `diode_trr_ns`, where printed `if_max_A` (rating of the diode, at the case temperature of its `cond`; at 25 C `if_25C_A`), `tj_max_C`, `theta_jc_K_W`, `diode_theta_jc_K_W`, curves `vce_sat_vs_ic`, `eon_vs_ic`, `eoff_vs_ic`, `diode_vf_vs_if`; the names of the mosfet and bjt classes that it does not share (`vds_max_V`, `rds_on_mohm`, `id_A`, `vceo_max_V` ...) are refused, and `vf_V` and `if_avg_A` of a diode; pins `G`, `C`, `E` |
| jfet | `polarity` (channel type, at the top level), `vgd_max_V` (reverse voltage of the gate junctions), `ig_max_mA`, `vgs_off_V`, `idss_mA`, `igss_nA`, `gfs_S` and `rds_on_ohm` (at VGS 0 unless `cond` says otherwise), `ciss_pF`, `crss_pF`, `noise_nV_rtHz`, `pd_W`, `tj_max_C`, `theta_ja_K_W`, curves `id_vs_vgs`, `id_vs_vds`; all values are magnitudes; it conducts without a gate voltage, so the names of the mosfet and bjt classes that it does not share (`vgs_th_V`, `rds_on_mohm`, `id_A` ...) are refused; pins `G`, `D`, `S` |
| sense_resistor | `resistance_mohm`, `resistance_tolerance_pct` and `tempco_ppm_C` (signed limits, `min` and `max`: makers also give one-sided ones), `esl_nH` (inductance in series), `emf_uV_C` (thermal voltage), `pd_W` (up to `power_at_C`, falling to nothing at `power_zero_C`; the `cond` of `power_at_C` starts with `ambient` or `terminal`, where that temperature is taken), `temperature_min_C`, `temperature_max_C`; pins `1` and `2`, or `FORCE1`, `FORCE2`, `SENSE1`, `SENSE2` |
| fuse | `rated_current_A`, `rated_V` and `breaking_A` (`cond` says AC or DC), `resistance_mohm` (cold), `drop_mV` (at the rated current, hot), `i2t_A2s` (melting), `open_at_pct` and `open_s` (it opens within this time at this percentage of the rated current), `temperature_min_C`, `temperature_max_C`, curve `time_vs_current`; the names of the next class are refused; pins `1`, `2` |
| resettable_fuse | `ihold_A`, `itrip_A`, `rated_V`, `fault_max_A` (largest fault current at the rated voltage), `resistance_mohm` (a new part), `r1_mohm` (an hour after a trip, after soldering or either: `cond` says which the sheet states), `trip_at_A` and `trip_s`, `pd_W` (dissipated while tripped), `temperature_min_C`, `temperature_max_C`, curves `ihold_vs_temperature`, `time_vs_current`; the names of the class before are refused; pins `1`, `2` |
| ntc | `resistance_ohm` (at 25 C, without self-heating), `resistance_tolerance_pct` and `b_tolerance_pct` (signed limits; `cond` of the second is `b25_50_K` or `b25_85_K`, the B value that it holds for), `b25_50_K`, `b25_85_K`, `dissipation_mW_K`, `time_constant_s`, `pd_W`, `temperature_min_C`, `temperature_max_C`, curve `resistance_vs_temperature` (table of the sheet in steps of 5 K); pins `1`, `2` |
| inrush_limiter | `resistance_ohm` (cold, at 25 C), `resistance_tolerance_pct`, `imax_A` (continuous), `r_hot_ohm` (at `imax_A`), `cload_max_uF` at `cload_at_V` (largest capacitance to charge, r.m.s. mains voltage), `dissipation_mW_K`, `time_constant_s`, `temperature_min_C`, `temperature_max_C`, where printed `pd_W`, `energy_J`, `b25_50_K`, curves `cload_vs_voltage`, `resistance_vs_current`, `imax_vs_temperature` (derating with the temperature of the air); `imax_A`, `r_hot_ohm`, `cload_max_uF`, `cload_at_V` and `energy_J` are refused in an `ntc` record; pins `1`, `2` |
| supervisor | `threshold_V` (falling supply, limits over the ambient range in its `cond`; `threshold_to_C` and `threshold_hot_V` where a hotter range has wider limits, `threshold_25C_V` for limits at 25 C; an adjustable part gives it at the sense pin), `threshold_tolerance_pct`, `hysteresis_mV` or `hysteresis_pct`, `reset_timeout_ms` (from the rising supply to the release; `reset_timeout_hot_ms` above `reset_timeout_to_C`), `valid_output_V` (lowest supply for a defined output), `output_low_V`, `vin_V`, `vin_abs_max_V`, `supply_A`, `supply_max_A` (read by the board physics), `trip_delay_us`, `ambient_max_C`, `tj_max_C`, `theta_ja_K_W`, curve `glitch_vs_overdrive` (`duration_us` of the longest dip that gives no reset over `overdrive_mV` or `overdrive_pct` below the threshold; as single points `glitch_us`, a dip that gives no reset, which says nothing about a longer one, with `glitch_at_mV` or `glitch_at_pct`, and `reset_pulse_us`, a dip that surely or typically resets, with `reset_pulse_at_mV` or `reset_pulse_at_pct`). By pin: `MR` `mr_low_V` or `mr_low_ratio` (of the supply), `mr_pulse_ns`; `WDI` `watchdog_timeout_ms`; `CT` `equations.timeout_setting`; `SENSE` `sense_current_nA` and `sense_V`, the voltage allowed at the pin, an adjustable part also `equations.threshold_setting`; an open drain `open_drain_leakage_uA`. `outputs` (only this class): a list of `{pin, stage, active}`, stage `push-pull`, `open drain` (also an open collector), `open drain with pull-up` or `open emitter`, active `low` or `high` |
| battery_protector | `supply_V`, `vbat_abs_max_V`, `overcharge_V`, `overcharge_release_V`, `overcharge_delay_ms`, `overdischarge_V`, `overdischarge_release_V`, `overdischarge_delay_ms`, `discharge_overcurrent_delay_ms`, `short_circuit_delay_us`, `charge_overcurrent_delay_ms`, `quiescent_uA`, `powerdown_uA` (after an overdischarge), `ambient_max_C`; with external MOSFETs (a pin `OD`, `DO` or `DOUT`) the voltages across them `discharge_overcurrent_V`, `short_circuit_V`, `charge_overcurrent_V` (negative), and `discharge_overcurrent_over_temp_V`, `charge_overcurrent_over_temp_V` where the sheet prints limits over temperature; with the switch inside `discharge_overcurrent_A`, `short_circuit_A`, `charge_overcurrent_A`, `rds_on_mohm`, `tj_max_C`, `theta_ja_K_W`. Makers that sell a part under one marking (DW01A) have a record each, the maker in brackets behind it |
| led | `vf_V` at `vf_at_mA` (and at the junction temperature `vf_at_C`, if not 25 C; the curve too), `if_max_mA` (continuous), `ifp_max_mA` (pulses of the condition), `vr_max_V`, `ir_uA`, `cj_pF`, `vf_tempco_mV_K`, `pd_W`, `tj_max_C`, `theta_ja_K_W`, `temperature_min_C`, `temperature_max_C`, `viewing_angle_deg` (between the directions of half intensity), curves `vf_vs_if`, `if_max_vs_temperature`; light: one of `intensity_mcd`, `flux_lm`, `radiant_intensity_mW_sr`, `radiant_power_mW`; colour: one of `wavelength_nm` (dominant), `wavelength_peak_nm`, `cct_K`. A name of a rectifier or Zener rating (`vrrm_V`, `if_avg_A`, `ifsm_A`, `vz_V`) is refused |
| crystal | `frequency_Hz`, `load_capacitance_pF` (between the two pins), `esr_ohm` (largest), `shunt_capacitance_pF` (C0), `motional_capacitance_fF` (C1), `drive_level_uW`, `frequency_tolerance_ppm` (at 25 C, signed limits), `temperature_min_C`, `temperature_max_C`; over temperature `frequency_stability_ppm`, or for a tuning fork `tempco_ppm_C2` about `turnover_C`. Pins `XTAL1`, `XTAL2`, `GND`, `NC` |
| resonator | `frequency_Hz`, `frequency_tolerance_pct`, `frequency_stability_pct`, `load_capacitance_pF` (of each built-in capacitor to ground), `esr_ohm` (largest), `shunt_capacitance_pF`, `temperature_min_C`, `temperature_max_C` |
| photodiode | `photocurrent_uA` at `photocurrent_at_mW_cm2` and `photocurrent_at_nm`, or `photocurrent_visible_uA` at `photocurrent_visible_at_lx` of the lamp its condition names; `dark_current_nA`, `vr_max_V`, `cj_pF` (without bias), `wavelength_peak_nm`, `half_angle_deg` (from the axis), `rise_time_ns`, `pd_W`, `tj_max_C`, `theta_ja_K_W`, `temperature_min_C`, `temperature_max_C`, curves `cj_vs_vr`, `dark_current_vs_temperature` (read in the logarithm of the current), `sensitivity_vs_wavelength` (relative). Pins `A`, `K`, `NC` |
| phototransistor | the photocurrent as for a photodiode; `dark_current_nA`, `vceo_V`, `veco_V`, `collector_max_mA`, `vce_sat_V`, `cce_pF`, `wavelength_peak_nm`, `half_angle_deg`, `rise_time_us`, `pd_W`, `tj_max_C`, `theta_ja_K_W`, `temperature_min_C`, `temperature_max_C`, curves `dark_current_vs_temperature`, `sensitivity_vs_wavelength`. Pins `COLLECTOR`, `EMITTER`, `NC` |

Limits that fall with temperature: `rated_V` and `rated_current_A` hold up to the temperature in their `cond`. Where the maker derates them the limit at the hot end is `category_V` or
`rated_current_125C_A`, on a straight line between; `surge_V` and `surge_125C_V` likewise.

`equations.clock_setting.set_by` of a controller: `fixed`, `resistor`, `capacitor`, `pin`, `register`, or `none` (no clock: hysteretic, or a frequency that follows the load:
`clock_min_kHz` and `clock_max_kHz` hold its limits, a highest frequency is not entered as `clock_kHz`). Any but `fixed` and `none` needs `clock_range_kHz` or a
gap for it: `clock_kHz` then holds for the data sheet's test circuit only. `library.annotate` fills it where the text is plain.

`en_high_V`, `en_low_V` stand in the column the sheet prints. A sheet gives either the level to apply (high: a `min`, low: a `max`) or the spread of the
threshold (high: up to `max`, low: down to `min`); the part is surely on above the largest number of `en_high_V`.

Records add any further facts under their own names (for example `switch_low_side_mohm`, `current_limit_valley_A`, `isat_30pct_A`, `inductance_vs_current_125C`).

## Board records

A board record is a `haslam.part/1` record with `status` `board record`, without required facts. It may hold `gaps` and `package`; the [power modules](#power-modules) do. More fields:

| Field | Content |
|---|---|
| `match` | regular expression tested against a part's value, footprint and part-number fields; limits in `library.match_problem` (at most 48 characters, no repetition, at least 5 letters or digits every match contains) |
| `control` | on a `gate_driver` record without a logic input only: what switches its outputs, `drain voltage` (synchronous rectifier controllers) or `oscillator` (half-bridge drivers with a clock of their own) |
| `function` | on an `ic` or `driver` record only: what the part does, one of `library.FUNCTIONS`; it selects the [share of a printed maximum](#a-sheet-that-prints-only-a-maximum) |
| `library` | file name of the datasheet copy in the local datasheet library; absent on a record written or corrected by hand, which `build_part_table.py` never changes |

Classes: those of the full records and `driver` (any chip that drives motors or gates; the full record of one without power switches has the class `gate_driver`, and `compare` takes the two together), `mcu`, `module`, `ic` (any other integrated circuit that is only a load on its supply: memory, logic, op-amp, interface, sensor, codec, an LED with a built-in driver; the evaluator reads its `supply_A` like an `mcu`'s, and the bandwidth of an amplifier or a power monitor). Best match: the pattern matching the longest text from a word boundary; a match in the value beats one in the footprint; ties go to hand-written records, then to the first file name. A `driver` also takes its own supply current.

`board.facts(record)` gives the evaluator's numbers:

| Evaluator fact | From | Rule |
|---|---|---|
| `f_sw_Hz` | `clock_range_kHz` when a part on the board, a pin or a register sets the clock (`set_by`), else `clock_kHz` with `clock_buck_kHz`, `clock_boost_kHz`, `clock_buck_boost_kHz` | the value, [least, largest] or [least, typ, largest]; none when the clock is settable and no range is published |
| `r_on_ohm` | `switch_mohm`, else `switch_high_side_mohm`, else `switch_low_side_mohm` (a boost: low side first, its high side is the rectifier); MOSFETs `rds_on_mohm` with `rds_on_10V_mohm` | same |
| `f_bw_Hz` (class `ic`) | `bandwidth_kHz` of an amplifier; else 0.443 / `conversion_time_us` of a converter that averages its input; else `gain_bandwidth_MHz` of an op-amp | same |
| `f_bw_ohm_Hz` (class `ic`) | `bandwidth_kHz` times `bandwidth_load_kohm`, of an amplifier whose bandwidth the board's load resistor sets | Hz ohm, one value or [least, largest] |
| `f_sample_Hz` (class `ic`) | `sampling_kHz` of a converter that averages its input | same |
| `f_osc_Hz` (class `ic`) | `power_oscillator_MHz` of an isolator with a DC/DC converter inside | same |
| `V_cs_V` (class `controller`) | `reference_V` where its `cond` names the sense pins (an LED driver that regulates its sense voltage) | V, one value or [least, typical, largest] |
| `c_sw_F` | `coss_pF` | same |
| `cj_F` | `cj_pF` of a diode and its `cj_vs_vr` from 1 V | same |
| `vf_V` | `vf_V` of a diode and its `vf_vs_if` curves from 25 °C up, at the forward current it carries in the circuit (`board.forward_V`) | [lowest warm curve, typical at 25 °C, the typical raised by what the printed maximum lies above it at its own current]; below the curve the junction law V = n V_T ln(1 + I/I_s) with n of its lowest part, held between 1 and 2; above it its last slope, a lower estimate, through a typical drop printed there. A curve above the part's own printed maximum is lowered to it (a lower barrier or less resistance: the range between the two). All three say ASSUMED and are asked for |
| `v_sw_max_V` | `sw_abs_max_V` | the upper limit |
| `v_ds_max_V` | `vds_max_V` of a MOSFET | max, else typ, else min |
| `I_out_max_A`, `I_d_max_A`, `I_f_max_A` | `iout_max_A`, `id_A`, `if_avg_A` | typ, else max, else min |
| `I_sw_max_A` | `current_limit_A` of a converter with its switch inside; only where no output current is rated | min, else typ, else max. It bounds the inductor current; the output current follows by the topology's duty |
| `I_supply_A` | `supply_A`, `supply_min_A`, `supply_max_A` | [low, typ, high]. Low: `supply_min_A` typ (quietest state in use), or the assumed share of its max where the sheet prints that alone, if not above `supply_A` typ; else typ/3. High: `supply_max_A` max, else its typ (busiest state, such as a radio transmitting), if not below typ; 3 typ where neither holds: [which state](#typical-low-and-high). An FPGA: [low, high], [below](#programmable-logic). A sheet with only a maximum: [below](#a-sheet-that-prints-only-a-maximum) |

### The largest input voltage

`vin_max_V` is the largest input voltage for operation: the recommended operating maximum, or the top of the input range that the sheet specifies. The absolute maximum is `vin_abs_max_V`. A test refuses a `vin_max_V` whose place in the sheet is the absolute maximum table.

### Typical, low and high

- `supply_A` typ is the current of the part while it does its work. Three times that is a fair high end only when this is a moderate state (a processor at a middle clock, an amplifier without its load). Where the sheet's typical value already is the busiest state (all sensors on, dominant bus, link at full rate) and the sheet prints no maximum, the record says so with a `supply_max_A` whose `typ` equals that of `supply_A`: the high end is then that value.
- Radios, all alike: `supply_max_A` is the peak while transmitting, not a duty-cycle average, because it sets the voltage drop; `supply_A` is the average while active (receiving, or the sheet's mean over a duty). The same holds for any part that works in bursts, such as the infrared source of a CO2 sensor.
- Load that the part switches and the board feeds beside it (a built-in LED with its own supply pin, the transformer of an Ethernet transceiver through its centre taps): the sheet's own application circuit decides. Fed from the same supply as the chip, it is in all three currents of the state (100BASE-TX and 10BASE-T with the transformer), an LED at its pulse current in `supply_max_A`. Fed from a separate supply, it is left out of them, and stands as its own value, `led_supply_A`, with its condition; the evaluator does not read it. A sheet that shows both circuits counts as the same supply, and the record holds both values. The text says which case it is, and says so where the sheet gives no number. External LEDs are loads of their own.
- `supply_min_A` is the quietest state in use, not a sleep mode the board may never enter. It may hold `max` alone.

### Programmable logic

The current of an FPGA is a property of the design loaded into it. The data sheets print the current of a blank, idle device and refer to an estimator tool. `supply_A` of such a part has the `type` `range over designs` (`board.DESIGN_RANGE`), `min` or `supply_min_A`, `max` and no `typ`; the evaluator gets [`supply_min_A` typ or `supply_A` min, `supply_A` max] and takes the geometric mean as nominal value. Accepted ends: the maker's own range (iCE40 UltraPlus and Ultra), the typical range that a board maker prints for the core rail (Artix-7, Spartan-6, Zynq-7000 on Digilent boards), the static current and the rating of the core supply on a board (ECP5, XC7A15T), or the leakage and the maker's stress test (GateMate). The range covers the core rail. The other rails stand in `supply_<rail>_static_A` and the power-on minima in `supply_<rail>_start_A`; the evaluator reads neither.

No record: iCE40 LP and HX, MachXO2, MachXO3, Gowin, Spartan-7, Kintex-7, Spartan-6 LX9, MAX II, MAX 10 and Cyclone. Of these no figure of a running design was found, only static, power-on or programming currents, and a static current is no substitute for one.

CPLDs are different: their sheets print the current of counters at a stated clock, the standing current of the sense amplifiers, or a formula. `tools/parts/cpld_sheets.py` records the first two as ordinary `supply_A`, `supply_min_A` and `supply_max_A` with the clock in `cond`. Where only the formula exists (MAX 3000A, MAX 7000) the record is a range over designs with `method` `computed`: all macrocells at low power without a clock, to all at full power at the fastest clock with the toggle share the sheet calls typical. Values read by eye from a figure have `method` `digitized` and an `uncertainty`.

### Power modules

A complete DC-DC or AC-DC converter sold as one part (the size of a 78xx regulator, a SIP, a brick, a potted mains module) is a board record of class `controller`. A full record of that class describes a chip that the designer builds a converter around: reference voltage, on-time, junction temperature and switch resistance, none of which the sheet of a module prints.

| Key | Content |
|---|---|
| `vin_min_V`, `vin_max_V` | input range; a range printed as a nominal voltage and a tolerance is multiplied out, with `vin_nominal_V` and `vin_tolerance_pct` beside it |
| `vin_ac_min_V`, `vin_ac_max_V` | the same of a mains module, RMS |
| `vout_V`, `iout_max_A` | nominal output and rated current; of a dual output those of each side, said in `cond` |
| `vout_negative_V` | magnitude of a second output below the common pin; every dual module states it |
| `efficiency_full_load_pct`, `efficiency_vin_min_pct`, `efficiency_vin_max_pct` | at full load: nominal, lowest and highest input |
| `clock_kHz`, `ripple_mV` | switching frequency (least and largest where it varies with the load); ripple peak to peak, with the bandwidth and the capacitors of the measurement in `cond` |
| `quiescent_uA`, `no_load_W` | input current or power without load |
| `cout_max_uF` | largest capacitance the output starts into |
| `theta_ca_K_W` | thermal resistance from case to ambient. The heat solve does not read it yet |
| `isolation_kV`, `isolation_capacitance_pF` | test voltage from input to output, DC or AC in `cond`, as `min` (the part withstands at least this); the capacitance carries the common-mode current |
| `ambient_max_C`, `case_max_C` | with derating or without, in `cond` |

A value stands in the slot (`min`, `typ`, `max`) of the column it is printed in; `cond` says so where the sheet names none. A pattern stops at the end of the maker's part number, because a suffix (`TEN 5-2411WI`) is often another product; a suffix for packing is allowed by name.

What the sheet does not print is in `gaps`: `partgen_module.py` refuses a module when one of `MODULE_FACTS` is neither a fact nor a gap. Of a series with many voltage variants the library keeps what boards name and a spread of input, output and power (`RECORDED` in `module_sheets_more.py`); the generator writes any other declared part when its number is given. The evaluator reads `f_sw_Hz` and `I_out_max_A` from it.

### The part's own peak and its load's current

`supply_max_A` is the largest current that the part itself takes from its supply, whatever its ratio to `supply_A`: a LoRa radio transmits at 25 times its receiving current, an RS-485 transceiver drives a terminated bus at 80 times its idle current. The current of a load that only passes through the part (a motor through its driver, a USB port through its switch) is `iout_max_A`, also where the sheet lists it as a supply pin current. No size tells the two apart, so the evaluator applies no ratio test: the record's key says which one it is, and a test holds that every consumer's stated peak is the evaluator's high end.

### A sheet that prints only a maximum

`supply_A` holds `max` alone, never an invented `typ`. The evaluator then takes that maximum as the high end (or `supply_max_A`, when a busier state has its own), a share of it as the nominal value and a third of the nominal value (or `supply_min_A`) as the low end; the source text says `ASSUMED (typical)` with the share, its group, count and quartiles.

The share is the median typical over maximum of the records whose sheet prints both for one operating state, within the part's group: its `function`, else its class, with the classic AVR processors (ATtiny, ATmega, AT90) apart from the others, because their sheets print maxima much further above the typical value. A group of fewer than 10 such parts belongs to the other parts, whose share is over just those groups. `board.same_state` compares the whole of the two conditions: temperature and the word maximum aside, what one says must not differ from what the other says (another clock, supply voltage, memory or set of peripherals is another state).

`python -m haslam.parts shares` computes the table from the records, for `board.TYP_OF_MAX`. A test fails only when a median has moved by more than 0.05 and by more than half the quartile range of its group (`board.moved_shares`), so records can be added without touching the table. On 2026-12-25:

| Group | Median | Parts | Quartiles |
|---|---|---|---|
| other parts | 0.70 | 245 | 0.53 to 0.79 |
| amplifier | 0.72 | 171 | 0.60 to 0.80 |
| can | 0.69 | 51 | 0.64 to 0.71 |
| classic AVR | 0.61 | 34 | 0.47 to 0.67 |
| converter | 0.67 | 71 | 0.55 to 0.75 |
| `driver` (class) | 0.60 | 10 | 0.50 to 0.68 |
| led | 0.65 | 30 | 0.54 to 0.71 |
| logic | 0.58 | 115 | 0.53 to 0.63 |
| `mcu` (class) | 0.82 | 150 | 0.73 to 0.88 |
| memory | 0.60 | 99 | 0.50 to 0.71 |
| motor driver | 0.63 | 38 | 0.50 to 0.75 |
| port expander | 0.59 | 35 | 0.52 to 0.68 |
| rs485 | 0.58 | 46 | 0.50 to 0.63 |
| rtc | 0.57 | 15 | 0.40 to 0.68 |
| sensor | 0.70 | 160 | 0.55 to 0.78 |
| usb or ethernet | 0.77 | 38 | 0.50 to 0.89 |

No share applies to a maximum that is the greatest power of the whole chip, printed for the design of the supply and not for running code (the i.MX RT sheets; where one prints both, the i.MX RT1170, running code takes 0.13 of it). Such a `supply_A` has the `type` `greatest power of the chip`: the evaluator then gets the quiet state and that maximum as a range without a stated nominal value, and nothing where no quiet state is printed.

Only for the maximum of an operating current: a state in which the part does its work, at a stated clock where the current depends on one. Not for a standby, quiescent or static current: the static ICC maximum of CMOS logic (74HC, 74AHC, 74LVC) bounds the leakage, and the current in use follows from the clock and the load of the outputs, which the sheet does not know. Their records leave `supply_A` out and state what the sheet does: `quiescent_uA` (static ICC), `power_dissipation_capacitance_pF` (the current is C V f per switching gate, besides the output loads), `input_capacitance_pF`, the output levels at a load current and the propagation delay. Such a record gives the evaluator no fact.

`tj_limit_C` (board records) is the junction limit as the datasheet library holds it, absolute or operating by its `cond`; full records separate `tj_max_C` (operating) and `tj_abs_max_C`.

Origin: the 175 entries of the former `haslam/src/haslam/excite/parts.json`, rebuilt from the datasheet library with their pages, conditions and document hashes, then corrected on 2026-12-24 (part lookup effect: [neutrality-ab](../verification/neutrality-ab.md#2026-12-24-parts-library)).

## Part lookup

`haslam.excite.beliefs.lookup(text)` (`board.lookup`) answers for a board's value, footprint and part-number text:

`lookup(text, value)` also gives the value on its own, as the evaluator, the circuit resolver and the stage ledger do; it then decides against the footprint, which often is that of a similar part (`beliefs.part_words`):

- the value names a part with a record: of the footprint only the names that spell that part out count (`ESP32` on `ESP32-S3-WROOM-1`);
- the value names a part without a record (letters and two or more digits; not a quantity, size, order code or land pattern): of the footprint only a name that the value begins with counts (`LM2596-5.0` on `LM2596`), else there is no fact, never those of the similar part (`BMP580` on a `BMP388` footprint);
- the value names no part (`~`, `MCU`): the footprint counts, without its library nickname (`RP2040_minimal:LED_0603` is no RP2040).

The text that is left is searched in this order:

1. The text holds the whole part number of a full record (controller, MOSFET, diode): that record. TI's small-reel code ending in T finds the R record.
2. Else the text is a board record's own part number: that record, then the family of step 3 for facts it lacks. At a current, a diode's drop comes from the family's records with a curve instead. A part with both records counts once.
3. Else the text starts part numbers of full records (at least 5 characters, not stopping inside a number): the range over those records, and over the board record whose pattern covers the whole text. The source text begins `AMBIGUOUS (variant)` and lists each part's value.
   A diode's drop: a type number (`SS14`, `1N4007`, `LL4148`) is not one known part, even where step 1 finds one maker's record: any maker can sell it, and the library knows only whose records it holds. It gets the range over the records of that type from several makers, else over those of the same kind and ratings; its source text begins `AMBIGUOUS (maker)`, names the makers whose records there are, and it is asked for. One maker's part it is with an ordering code of a record (`SS34-E3/57T`, `PMEG4030ER,115`), or where a footprint field (`Manufacturer`, `Mfr`, `Maker`, `Brand`) names the maker of a record, by any of the names that the record gives (`MDD`, `Microdiode`). A diode no record names gets the range over its kind (`board.kind_V`), kept to the voltage, current and package that its value, footprint and `Description` state.
4. The board record that matches best fills in what is left.
5. With no match, a text that names a kind (Schottky diode, N- or P-MOSFET) gets a [generic range](generic-parts.md); else the evaluator uses its priors.

The generated `haslam/src/haslam/parts/lookup.json` lists every board record's pattern with the texts that each of its matches starts with (`lookuptable.starts`). Only the patterns that can start at a word of the text are compiled, and only the records that win are read.

The source text of a fact carries the record's ambiguities about it. A board that names the full part number gets the exact values. A name that many makers sell under the first maker's prefix (`MAX809`) gets nothing while the library holds no record of that first maker (`ORIGIN` in `board.py`).

## Commands

From `haslam/src`:

| Command | Result |
|---|---|
| `python -m haslam.parts` | checks every record; exit 1 on a schema problem or a required fact neither given nor declared a gap |
| `python -m haslam.parts find NAME` | the records of a part, the facts the board physics takes for that text with their sources, and every ambiguity |
| `python -m haslam.parts generic CLASS [KIND] FACT=VALUE...` | low, typical and high of a part without a number ([generic parts](generic-parts.md)) |
| `python -m haslam.parts compare` | facts where a board record and a full record of the same part do not overlap within 1 % and no ambiguity says why; exit 1 if any |
| `python -m haslam.parts shares` | the assumed typical over maximum supply currents, computed from the records ([below](#a-sheet-that-prints-only-a-maximum)); exit 1 when a median has moved away from `board.TYP_OF_MAX` |
| `python -m haslam.parts index` | the [index page](parts-index.md); also writes `lookup.json` ([part lookup](#part-lookup)) and the [class tables](generic-parts.md#tables-of-the-rows) of the generic parts |
| `python -m haslam.parts.regulator MPN --vin 5 --iout 0.3 [--vout 3.3] [--ta 25]` | operating point: output limits, dropout, ground current, loss, junction temperature |
| `python -m haslam.parts.charger MPN --rprog 2 --vbat 3.7 [--vin 5] [--ta 25] [--theta 60] [--esr 0.1]` | charge current, phase, what limits it, loss, junction temperature; no input-current limit or system load |
| `python -m haslam.parts.gate_driver MPN --qg 20 --f 200 (kHz) [--qsw 6 --vplateau 3] [--vdd 12] [--ron 0] [--roff 0] [--rg 1] [--cboot 0.1]` | output resistance fitted to the published edge, switching time at the plateau, drive loss and junction temperature, bootstrap ripple |
| `python -m haslam.parts.load_switch MPN --vin 5 --iout 1.5 [--ta 25] [--theta K/W] [--cout 47] [--vbias 5]` | drop, loss and junction temperature with the resistance at that temperature and input, typical and maximum (a printed maximum, as it stands over the range it names, never the typical curve; it steps up just above 25 C, where the maximum over the range takes over from that of 25 C), margin to the current limit, inrush into the output capacitor, power in a short circuit |
| `python -m haslam.parts.reference MPN [--r1 10000 --r2 10000] [--ta -40 85] [--swing 1] [--vin 4.5 5.5] [--load 0 2] [--cload 1 --current 5]` | output with the divider, error by cause with sum and root of squares, range of the bias resistor of a shunt, stability with a load capacitor |
| `python -m haslam.parts.optocoupler MPN [--current 1] [--ta -40 85] [--feedback VOUT VKA IC_MA] [--pullup VCC OHM] [--crossover HZ] [--drive V VOL --resistor OHM --tol 5]` | range of the transfer ratio at a current and over temperature, largest diode resistor of an isolated feedback, saturation margin of a pull-up, phase lag of the published pole, diode current of a logic type against its threshold; a ratio away from `ctr_at_mA` and 25 C is an estimate from the curves, named as not guaranteed, and refused without them |
| `python -m haslam.parts.bridge MPN --io 1 [--shape dc or sine] [--theta 60] [--ta 25]` | conduction loss and drop of the two diodes in series, junction temperature with a given thermal resistance; behind a capacitor the loss is higher, as it says; a peak beyond curve and table is refused, with how far they go |
| `python -m haslam.parts.igbt MPN --i 20 --v 400 --f 20 [--duty 0.5] [--tc 100]` | conduction, turn-on and turn-off loss of one switch and conduction loss of its diode in a hard-switched leg, both junction temperatures from the case; hot values where the sheet has them. A current above the rating of the diode is marked; a diode loss that the record cannot give is named and left out of the sum |
| `python -m haslam.parts.jfet MPN --rs 470 [--rd 2200 --vdd 12]` | drain current, gate voltage and transconductance with a source resistor and the gate at ground, at the low, typical and high ends of IDSS and cut-off voltage; with a drain resistor the voltage left and the gain |
| `python -m haslam.parts.sense_resistor MPN --i 20 [--t 85] [--dt 5] [--didt 50]` | voltage, power against the rating at that temperature, error from tolerance, temperature and thermal voltage, and the voltage of its inductance at a current slope in A/µs |
| `python -m haslam.parts.fuse MPN --i 1.2 [--pulse 20 --us 100]` | share of the rated current, loss and drop from the cold and the hot resistance, and I²t of a square pulse as a share of the melting integral |
| `python -m haslam.parts.resettable_fuse MPN --i 0.4 [--t 60] [--v 24]` | hold current at that temperature and the margin to it, drop with a new and a used part, current that flows once it has tripped |
| `python -m haslam.parts.ntc MPN (--t 60 or --ohm 3000) [--v 3.3 --pull 10000]` | resistance at a temperature or the reverse, from the table of the record or, as it then says, from its B value; what the tolerances make of the reading in K; voltage and self-heating in a divider |
| `python -m haslam.parts.inrush_limiter MPN --v 230 [--uf 220] [--i 1.5] [--ta 50]` | peak current when switched on cold, capacitance against the printed limit for the next higher voltage, current against the rating (with `--ta` derated as the sheet prints it, refused where it prints no derating), loss from the hot resistance |
| `python -m haslam.parts.supervisor MPN --rail 3.3 --tol 3 [--dip 0.4 --us 20] [--ta 60]`, adjustable with `--r1 100000 --r2 4990 [--rtol 1]` | whether every part, no part or some parts reset at the lowest steady voltage and in a dip of that depth and duration, and the voltages where the reset is released, against that lowest voltage. A dip outside the printed curve, or that the one printed point does not settle, is NOT DECIDED BY THE DATA SHEET; dip durations are typical values. A voltage outside `sense_V` or `vin_V` is refused |
| `python -m haslam.parts.battery_protector MPN [--rds 25 (mohm, one MOSFET) --rds-max 35] [--fets 2] [--shunt 0] [--amps 3 --ms 5]` | discharge, short-circuit and charge current up to which the switch holds, typically opens and opens, with the delays and the temperature of each limit (25 C only in most sheets); what a current of a given length does and on what the answer rests |
| `python -m haslam.parts.led MPN --ma 10 [--t 25] [--colour red]`, `--v 5 --r 150`, `--spice` | forward voltage, dynamic resistance and loss at a current, or the current through a series resistor, against the current and power rating at that ambient temperature (`not given` beyond the end of the derating curve, and above 25 C where the record has none; the condition of the curve is printed); a SPICE subcircuit fitted to the typical curve |
| `python -m haslam.parts.crystal MPN [--stray 3] [--c 18] [--gm 5]` | capacitors that give the rated load, or the load and frequency shift of given ones; critical transconductance and margin, largest voltage across the crystal; bounds only, and no verdict on the margin, where the record has no C0; also for resonators |
| `python -m haslam.parts.photo MPN --lux 200`, `--irradiance 0.5 [--nm 850]`, `[--supply 3.3 --load 10000] [--t 60]` | light current in proportion to the light, dark current; with a load resistor its voltage, whether the part saturates, a dissipation above its rating, and the corner frequency of load and capacitance |
| `python -m haslam.parts.zener MPN [--ma 2] [--tj 85]` | Zener voltage and a SPICE subcircuit; zz = NBV·VT/I + RS from a typical curve that shows it, else a printed typical value, else the table maxima (never above them); the basis and any scaling of a curve are printed; a missing fact is named |
| `python -m haslam.parts.protection MPN [--amps 5]` | clamping voltage at a pulse current and a SPICE subcircuit (leakage at VRWM, VBR and clamping points as printed; some parts need ngspice's pwl source), each assumption a comment |
| `python -m haslam.parts.bead MPN [--amps 1]` | SPICE subcircuit of a ferrite bead fitted to its impedance curves, without bias or at a DC current inside the maker's bias data; \|Z\| error as a comment |
| `python -m haslam.parts.windings MPN [--currents 1.2 0.8] [--k 0.98]` | SPICE subcircuit of a coupled inductor, transformer or choke (inductance and resistance of each winding, dotted end first; the couplings give the recorded leakage back with all other windings shorted, and the output names the couplings that are assumed and warns of dots the sheet does not print), and the magnetizing current against `isat_A`; linear, no core loss or capacitance; refuses a record without the facts |

The evaluators of `gate_driver`, `load_switch`, `reference`, `optocoupler`, `bridge`, `igbt`, `jfet`, `sense_resistor`, `fuse`, `resettable_fuse`, `ntc`, `inrush_limiter`, `supervisor`, `battery_protector`, `led`, `crystal`, `resonator`, `photodiode` and `phototransistor` refuse a supply, input, current or temperature outside the record (`parts/refuse.py`): one line on stderr, exit status 2. A junction above its limit is computed and marked `ABOVE THE LIMIT`.

From Python: `library.load(path)`, `library.records()`, `library.interpolate(record, curve, x, logx=False, logy=False)` (never extrapolates), `regulator.psrr_dB(record, f)`, `charger.charge(record, cell, mah, rprog)`.

Tests: `pytest haslam/tests/test_parts_library.py haslam/tests/test_excite_part_table.py` (format, every record); `python -m unittest discover -p 'test_*.py'` in `tools/parts` (evaluators and model readers against the records, and against ngspice when `NGSPICE` names it).
