<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Parts library: sourced records of electronic parts

Scope: `haslam/src/haslam/parts/` (package `haslam.parts`): the two kinds of record, their fields, the facts each class needs, and the code that reads them. Not here: how to add a part -> [adding-parts](../workflow/adding-parts.md); every full record with its ratings -> [parts-index](parts-index.md); caveats and cross-checks of single records, sources not reached -> [converter-parts-library](../../research/physics/converter-parts-library.md); the local datasheet library -> [datasheet_prompt](../../../tools/research/physics/datasheet_prompt.md).
Keys: parts library, part library, haslam.parts, part record, board record, part table, parts.json, haslam.part/1, partlib, component data, datasheet facts, required facts, REQUIRED, gaps, record layout, curve methods, polarity, topology, package lands, part lookup, match regex, ambiguity, ambiguities, data sheet against SPICE model, conflicting data, part variants, clock_kHz, tj_limit_C

## Layout

| Path | Content | Read by |
|---|---|---|
| `haslam/src/haslam/parts/records/<class>/<MPN>.json` | full records: one orderable part, every required fact given or declared a gap | converter solvers, `regulator`, `charger`, `zener`, `protection`, `switches` |
| `haslam/src/haslam/parts/board/<name>.json` | [board records](#board-records): a part family named by a regular expression, nothing required | the board physics (`haslam.excite.beliefs.parts_table`) |
| `haslam/src/haslam/parts/library.py` | the format: `check`, `missing`, `load`, `records`, `interpolate` | everything |
| `tools/parts/` | generators, datasheet figure readers, SPICE model readers, corpus coverage | people and agents adding parts |

The board physics reads both kinds ([part lookup](#part-lookup)); `python -m haslam.parts compare` lists where they disagree without saying why (none: tested).

## Record layout

One JSON file per orderable part: `haslam/src/haslam/parts/records/<class>/<MPN>.json`, with `/` in the MPN written `_`. Classes: `controller` (switching), `regulator` (linear), `inductor`, `capacitor`, `mosfet`, `bjt`, `diode`, `protection` (ESD and surge protectors), `zener`, `charger` (linear, one lithium cell), `gate_driver`, `load_switch` (load and USB power switches, eFuses, ideal diodes, power multiplexers), `reference` (shunt and series voltage references), `optocoupler` (transistor, darlington and logic outputs).

| Field | Content |
|---|---|
| `schema`, `status` | `haslam.part/1`; `research record` for a full record, `board record` for a [board record](#board-records) |
| `mpn`, `manufacturer`, `class`, `summary`, `family`, `variants` | identity; `variants` lists ordering codes the facts also cover |
| `polarity` | `N` on a linear regulator that works below ground (absent on the others; its values are magnitudes too, and `regulator.operating_point` then takes and returns negative voltages). MOSFETs and bipolar transistors, required: `N` or `P` (NPN or PNP). It alone carries the sign: every other number of such a record is a magnitude, also where a P-channel or PNP data sheet prints negatives; `library.check` refuses a negative one |
| `topology` | protectors only, required: `elements` rows [kind, pin, pin], `lines`, `reference` and, with steering diodes, `supply`. Kinds: `avalanche` [cathode, anode], `bidirectional` [pin, pin], `steering` [anode, cathode]. Pins with the same function name are one node |
| `sources[]` | `id`, `kind` (datasheet, model, web, characterization, application-note, errata, other), `url` (https), `revision` as printed, `retrieved` date, `sha256` of the fetched bytes |
| `params{name_unit}` | `{min, typ, max}` as published, `cond` (test conditions), `src`, `loc`; optional `type` (peak, valley, ...), `method`, `note`, `uncertainty` |
| `curves{name}` | `x`, `y` as `quantity_unit`, `points`, `cond`, `method`, `src`, `loc`; `uncertainty` is required when `method` is `digitized`; `table_check` {`result`: agrees or contradicts, `rows`: params compared} on a curve run from a maker's model, written by `tools/parts/modelcheck.py`. `switches` reads such a curve only where it agrees and the sheet has neither the row nor the figure |
| `equations{name}` | setting formula as text, `src`, `loc`, and a worked `check` |
| `loss_model` | inductor core-loss fit: `expr`, `coefficients`, `valid` range, `method`, `src`, `loc` |
| `package` | `name`, `body_mm` [L, W, H] (L the longer side of the moulded body, without leads), `pins` {pin: function}, `lands_mm` rows [pin, x, y, w, h] about the package centre, top view, x right, y down (KiCad), `src`, `loc` |
| `models[]` | vendor SPICE, IBIS, S-parameter or thermal models: `kind`, `url`, `note`; vendor files are never committed. A file with a proprietary licence notice (listed by hash in `parts/marked_models.json`) is linked only: `library.write` takes its values out and `library.check` refuses them |
| `gaps[]` | `{key, reason}` for every required fact that could not be sourced; where the record holds the fact under a related key (`theta_jl_K_W` for `theta_jc_K_W`, `t_off_ns` for `storage_time_ns`, `cib_vs_veb` for `cib_pF`) the reason names that key, or `library.check` refuses it |
| `ambiguities[]` | `{kind, keys, says, used}`: where the sources do not agree or a value can be misread ([ambiguities](#ambiguities)) |
| `notes` | modelling caveats |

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
| `isat_A`, `irms_A`, `isat_rated_A`, `irms_rated_A` | makers rate at different inductance drops and temperature rises. The criterion stands beside each: `isat_drop_pct`, `irms_rise_K`, `isat_rated_drop_pct`, `irms_rated_rise_K` (`typ`). The checker demands it; compare ratings only at equal criteria |
| `irms_ambient_max_C`, `irms_105C_A`, `irms_125C_A` | where the sheet derates by ambient temperature: up to where `irms_A` holds, and the rating above it |
| `capacitance_vs_dc_bias` and its variants | always `capacitance_uF`, checked; `note` says when the maker prints percent or a fraction. `capacitance_vs_temperature` still has three units: read its `y` |
| `esl_nH`, `esl_100MHz_nH` | series inductance with the reactance of the capacitance taken out: from 1.2 to 2 times the self-resonant frequency, and at 100 MHz (smaller in large ceramic parts). `tools/parts/capesl.py` computes both; the tests compare every record with it |
| `body_mm` | the height is the maximum for inductors and diodes, also where length and width are nominal; `loc` or `note` says which. `body_thickness_mm` holds minimum, nominal and maximum where the sheet gives a tolerance. Capacitors still hold the nominal height in `body_mm`: take the maximum from `body_thickness_mm` |

Curve methods:

| `method` | Meaning |
|---|---|
| `table`, `text` | numbers printed in the document |
| `vendor-data` | numbers from vendor downloadable or interactive data |
| `model` | computed from vendor model element values with our own code |
| `digitized` | read off a datasheet figure; `uncertainty` states the reading error |
| `computed`, `fit` | derived from sourced numbers; `loc` or `note` says how |

## Required facts per class

`library.REQUIRED` (`haslam/src/haslam/parts/library.py`): a record passes only when each fact is present or listed in `gaps` with a reason.

| Class | Required facts |
|---|---|
| controller | `vin_V`, `clock_kHz`, `reference_V`, `current_limit_A`, `on_time_min_ns`, `quiescent_uA`, `tj_max_C`, `theta_ja_K_W`, `equations.clock_setting`, `equations.output_setting` |
| regulator | `vin_V`, `vout_V`, `iout_max_A`, `dropout_mV` (with `dropout_at_A`), `quiescent_uA`, `current_limit_A`, `line_regulation_mV_V`, `load_regulation_mV_A`, `psrr_dB` (with `psrr_at_Hz`), `cout_min_uF`, `cout_esr_mohm`, `tj_max_C`, `theta_ja_K_W`, `dropout_vs_current`, `ground_current_vs_current`, `psrr_vs_frequency`; `equations.output_setting` when the record has a `reference_V` or `set_current_uA`. `current_limit_A` is the limit while the output is still up; a value measured with the output at ground is `current_short_A`, never the limit. `cout_min_uF` holds as `min` only what the sheet demands (a mere test value is `typ`), `cout_esr_mohm` the allowed series resistance of the output capacitor in milliohms; where the sheet draws the stable region, its borders are the curves `esr_min_vs_current`, `esr_max_vs_current`, `esr_min_vs_cout`, `esr_max_vs_cout` (`esr_ohm`) and `cout_min_vs_esr` |
| inductor | `inductance_uH`, `dcr_mohm`, `isat_A`, `irms_A`, `srf_MHz`, `temperature_max_C`, `inductance_vs_current`, `loss_model` |
| capacitor | `capacitance_uF`, `rated_V`, `temperature_max_C`, `esl_nH`, `capacitance_vs_dc_bias`, `esr_vs_frequency`, `impedance_vs_frequency`, `capacitance_vs_temperature` |
| mosfet | `vds_max_V`, `vgs_max_V`, `vgs_th_V`, `rds_on_mohm`, `qg_nC`, `qgs_nC`, `qgd_nC`, `qoss_nC`, `qrr_nC`, `rg_ohm`, `body_diode_vf_V`, `tj_max_C`, `theta_jc_K_W`, `rds_on_vs_temperature`, `capacitance_vs_vds` |
| bjt | `vceo_max_V`, `vebo_max_V`, `ic_max_A`, `pd_W`, `hfe_ratio` (with `hfe_at_A`), `vce_sat_V` (with `vce_sat_at_A`, `vce_sat_beta_ratio`), `vbe_on_V`, `ft_MHz`, `cob_pF`, `cib_pF`, `storage_time_ns`, `fall_time_ns`, `tj_max_C`, `theta_ja_K_W`, `hfe_vs_ic`, `vce_sat_vs_ic`, `vbe_on_vs_ic`, `cob_vs_vcb` |
| diode | `vrrm_V`, `if_avg_A`, `ifsm_A`, `vf_V`, `ir_uA`, `cj_pF`, `tj_max_C`, `theta_K_W`, `vf_vs_if`, `ir_vs_vr`, `cj_vs_vr` |
| protection | `vrwm_V`, `vbr_V` (with `vbr_at_mA`), `ir_uA`, `vclamp_V` (with `vclamp_at_A`), `ipp_A`, `ppk_W`, `rdyn_ohm`, `cj_pF`, `esd_contact_kV`, `tj_max_C`, `vclamp_vs_ipp`, `cj_vs_vr` |
| zener | `vz_V`, `vz_at_mA`, `zz_ohm`, `zzk_ohm`, `zzk_at_mA`, `ir_uA`, `ir_at_V`, `tempco_mV_K`, `vf_V`, `vf_at_mA`, `cj_pF`, `pd_W`, `theta_ja_K_W`, `tj_max_C`, `zz_vs_iz`, `vz_vs_iz`, `cj_vs_vr` |
| charger | `vin_V`, `uvlo_rising_V`, `vreg_V`, `icharge_max_A`, `prog_gain_V`, `iprecharge_ratio`, `vprecharge_V`, `iterm_ratio`, `recharge_drop_V`, `rds_on_mohm`, `quiescent_uA`, `battery_leakage_uA`, `tj_reg_C`, `tj_max_C`, `theta_ja_K_W`, `icharge_vs_tj`, `equations.charge_current` |
| gate_driver | `channels_count`, `supply_V` (of the output stage), `uvlo_rising_V`, `uvlo_falling_V`, `source_current_A`, `sink_current_A`, `rout_high_ohm`, `rout_low_ohm`, `propagation_delay_on_ns`, `propagation_delay_off_ns` (named after the rising and the falling edge of the output, also of an inverting driver), `rise_time_ns`, `fall_time_ns`, `switching_load_nF`, `switching_supply_V`, `quiescent_uA`, `tj_max_C`, `theta_ja_K_W`; `delay_matching_ns` with more than one channel; with a floating high side (`hs_max_V`) `boot_supply_V`, `boot_quiescent_uA`, `boot_leakage_uA`, `dead_time_ns`, `dvdt_immunity_V_ns`; with an isolation barrier (`isolation_kV`) `input_supply_V`, `dvdt_immunity_V_ns` |
| load_switch | `channels_count`, `vin_V`, `vin_abs_max_V`, `iout_max_A`, `rds_on_mohm` (at 25 C and `vin_at_V`; of one path in a multiplexer), `quiescent_uA`, `shutdown_uA`, `current_limit_A`, `rise_time_us`, `discharge_ohm`, `reverse_leakage_uA` (switch off, output above the input), `tj_max_C`, `theta_ja_K_W`, curves `rds_on_vs_vin`, `rds_on_vs_temperature`; `equations.current_limit_setting` and `equations.rise_time_setting` when a pin sets them |
| reference | `reference_V` and `tolerance_pct` (at 25 C), `tempco_ppm_C` or `reference_deviation_mV`, `load_capacitance_uF` (stable range), `tj_max_C`, `theta_ja_K_W`, curve `reference_vs_temperature`; shunt: `cathode_min_mA`, `cathode_max_mA`, `dynamic_impedance_ohm`, curve `impedance_vs_frequency`; adjustable shunt besides: `cathode_max_V`, `reference_input_uA`, `reference_vs_cathode_mV_V` (printed negative: `min` is the largest magnitude), curves `gain_vs_frequency`, `phase_vs_frequency`, `equations.output_setting`; series: `vin_V`, `dropout_mV`, `quiescent_uA`, `iout_max_mA`, `line_regulation_ppm_V`, `load_regulation_ppm_mA`, `noise_uV`. Curves `stable_current_vs_load_vka*` give the cathode current above which a load capacitor is stable, by cathode voltage |
| optocoupler | `channels_count`, `input_vf_V`, `input_abs_max_mA`, `isolation_kV` (rms, one minute), `isolation_capacitance_pF`, `creepage_mm`, `ambient_max_C`; transistor output: `ctr_pct` (range of the grade at `ctr_at_mA` and 25 C), `vce_sat_V`, `vceo_V`, `collector_max_mA`, `dark_current_nA`, `rise_time_us`, `fall_time_us`, `switching_load_ohm`, `bandwidth_kHz`, curves `ctr_vs_current`, `ctr_vs_temperature` (axis `ctr_pct`, or `ctr_ratio` to the value at `ctr_at_mA` and 25 C); logic output (a pin `VCC`): `supply_V`, `input_threshold_mA`, `quiescent_uA`, `output_low_V`, `output_max_mA`, `propagation_delay_on_ns`, `propagation_delay_off_ns`, `switching_load_ohm`, `dvdt_immunity_V_ns` |

`equations.clock_setting.set_by` of a controller: `fixed`, `resistor`, `capacitor`, `pin`, `register`, or `none` (no clock: hysteretic). Any but `fixed` and `none` needs `clock_range_kHz` or a
gap for it: `clock_kHz` then holds for the data sheet's test circuit only. `library.annotate` fills it where the text is plain.

`en_high_V`, `en_low_V` stand in the column the sheet prints. A sheet gives either the level to apply (high: a `min`, low: a `max`) or the spread of the
threshold (high: up to `max`, low: down to `min`); the part is surely on above the largest number of `en_high_V`.

Records add any further facts under their own names (for example `switch_low_side_mohm`, `current_limit_valley_A`, `isat_30pct_A`, `inductance_vs_current_125C`).

## Board records

A board record is a `haslam.part/1` record with `status` `board record`, without required facts, `gaps` or `package`. Two more fields:

| Field | Content |
|---|---|
| `match` | regular expression tested against a part's value, footprint and part-number fields; limits in `library.match_problem` (at most 48 characters, no repetition, at least 5 letters or digits every match contains) |
| `library` | file name of the datasheet copy in the local datasheet library; absent on a record written or corrected by hand, which `build_part_table.py` never changes |

Classes: those of the full records and `driver` (any chip that drives motors or gates; the full record of one without power switches has the class `gate_driver`, and `compare` takes the two together), `mcu`, `module`, `ic` (with `function`, what it does: `library.FUNCTIONS`). Best match: the pattern matching the longest text from a word boundary; a match in the value beats one in the footprint; ties go to hand-written records, then to the first file name.

`board.facts(record)` gives the evaluator's numbers:

| Evaluator fact | From | Rule |
|---|---|---|
| `f_sw_Hz` | `clock_range_kHz` when a part on the board, a pin or a register sets the clock (`set_by`), else `clock_kHz` with `clock_buck_kHz`, `clock_boost_kHz`, `clock_buck_boost_kHz` | the value, [least, largest] or [least, typ, largest]; none when the clock is settable and no range is published |
| `r_on_ohm` | `switch_mohm`, else `switch_high_side_mohm`, else `switch_low_side_mohm` (a boost: low side first, its high side is the rectifier); MOSFETs `rds_on_mohm` with `rds_on_10V_mohm` | same |
| `f_bw_Hz` (class `ic`) | `bandwidth_kHz` of an amplifier; else 0.443 / `conversion_time_us` of a converter that averages its input; else `gain_bandwidth_MHz` of an op-amp | same |
| `f_bw_ohm_Hz` (class `ic`) | `bandwidth_kHz` times `bandwidth_load_kohm`, of an amplifier whose bandwidth the board's load resistor sets | Hz ohm, one value or [least, largest] |
| `f_sample_Hz` (class `ic`) | `sampling_kHz` of a converter that averages its input | same |
| `c_sw_F` | `coss_pF` | same |
| `cj_F` | `cj_pF` of a diode and its `cj_vs_vr` from 1 V | same |
| `vf_V` | `vf_V` of a diode and its `vf_vs_if` curves from 25 °C up, at the forward current it carries in the circuit (`board.forward_V`) | [lowest warm curve, typical at 25 °C, the typical raised by what the printed maximum lies above it at its own current]; below the curve the junction law V = n V_T ln(1 + I/I_s) with n of its lowest part, held between 1 and 2; above it its last slope, a lower estimate, through a typical drop printed there. A curve above the part's own printed maximum is lowered to it (a lower barrier or less resistance: the range between the two). All three say ASSUMED and are asked for |
| `v_sw_max_V` | `sw_abs_max_V` | the upper limit |
| `v_ds_max_V` | `vds_max_V` of a MOSFET | max, else typ, else min |
| `I_out_max_A`, `I_d_max_A`, `I_f_max_A` | `iout_max_A`, `id_A`, `if_avg_A` | typ, else max, else min |
| `I_sw_max_A` | `current_limit_A` of a converter with its switch inside; only where no output current is rated | min, else typ, else max. It bounds the inductor current; the output current follows by the topology's duty |
| `I_supply_A` | `supply_A`, `supply_max_A` | [typ/3, typ, max]; 3 typ where max is absent or above 10 typ |

`tj_limit_C` (board records) is the junction limit as the datasheet library holds it, absolute or operating by its `cond`; full records separate `tj_max_C` (operating) and `tj_abs_max_C`.

Origin: the 175 entries of the former `haslam/src/haslam/excite/parts.json`, rebuilt from the datasheet library with their pages, conditions and document hashes, then corrected on 2026-12-24 (part lookup effect: [neutrality-ab](../verification/neutrality-ab.md#2026-12-24-parts-library)).

## Part lookup

`haslam.excite.beliefs.lookup(text)` (`board.lookup`) answers for a board's value, footprint and part-number text:

1. The text holds the whole part number of a full record (controller, MOSFET, diode): that record. TI's small-reel code ending in T finds the R record.
2. Else the text is a board record's own part number: that record, then the family of step 3 for facts it lacks. At a current, a diode's drop comes from the family's records with a curve instead. A part with both records counts once.
3. Else the text starts part numbers of full records (at least 5 characters, not stopping inside a number): the range over those records, and over the board record whose pattern covers the whole text. The source text begins `AMBIGUOUS (variant)` and lists each part's value.
   A diode's drop: a type number (`SS14`, `1N4007`, `LL4148`) is not one known part, even where step 1 finds one maker's record: any maker can sell it, and the library knows only whose records it holds. It gets the range over the records of that type from several makers, else over those of the same kind and ratings; its source text begins `AMBIGUOUS (maker)`, names the makers whose records there are, and it is asked for. One maker's part it is with an ordering code of a record (`SS34-E3/57T`, `PMEG4030ER,115`), or where a footprint field (`Manufacturer`, `Mfr`, `Maker`, `Brand`) names the maker of a record, by any of the names that the record gives (`MDD`, `Microdiode`). A diode no record names gets the range over its kind (`board.kind_V`), kept to the voltage, current and package that its value, footprint and `Description` state.
4. The board record that matches best fills in what is left; with no match, the evaluator uses its priors.

The source text of a fact carries the record's ambiguities about it. A board that names the full part number gets the exact values.

## Commands

From `haslam/src`:

| Command | Result |
|---|---|
| `python -m haslam.parts` | checks every record; exit 1 on a schema problem or a required fact neither given nor declared a gap |
| `python -m haslam.parts find NAME` | the records of a part, the facts the board physics takes for that text with their sources, and every ambiguity |
| `python -m haslam.parts compare` | facts where a board record and a full record of the same part do not overlap within 1 % and no ambiguity says why; exit 1 if any |
| `python -m haslam.parts index` | the [index page](parts-index.md) |
| `python -m haslam.parts.regulator MPN --vin 5 --iout 0.3 [--vout 3.3] [--ta 25]` | operating point: output limits, dropout, ground current, loss, junction temperature |
| `python -m haslam.parts.charger MPN --rprog 2 --vbat 3.7 [--vin 5] [--ta 25] [--theta 60] [--esr 0.1]` | charge current, phase, what limits it, loss, junction temperature; no input-current limit or system load |
| `python -m haslam.parts.gate_driver MPN --qg 20 --f 200 (kHz) [--qsw 6 --vplateau 3] [--vdd 12] [--ron 0] [--roff 0] [--rg 1] [--cboot 0.1]` | output resistance fitted to the published edge, switching time at the plateau, drive loss and junction temperature, bootstrap ripple |
| `python -m haslam.parts.load_switch MPN --vin 5 --iout 1.5 [--ta 25] [--theta K/W] [--cout 47] [--vbias 5]` | drop, loss and junction temperature with the resistance at that temperature and input, typical and maximum (a printed maximum, as it stands over the range it names, never the typical curve; it steps up just above 25 C, where the maximum over the range takes over from that of 25 C), margin to the current limit, inrush into the output capacitor, power in a short circuit |
| `python -m haslam.parts.reference MPN [--r1 10000 --r2 10000] [--ta -40 85] [--swing 1] [--vin 4.5 5.5] [--load 0 2] [--cload 1 --current 5]` | output with the divider, error by cause with sum and root of squares, range of the bias resistor of a shunt, stability with a load capacitor |
| `python -m haslam.parts.optocoupler MPN [--current 1] [--ta -40 85] [--feedback VOUT VKA IC_MA] [--pullup VCC OHM] [--crossover HZ] [--drive V VOL --resistor OHM --tol 5]` | range of the transfer ratio at a current and over temperature, largest diode resistor of an isolated feedback, saturation margin of a pull-up, phase lag of the published pole, diode current of a logic type against its threshold; a ratio away from `ctr_at_mA` and 25 C is an estimate from the curves, named as not guaranteed, and refused without them |
| `python -m haslam.parts.zener MPN [--ma 2] [--tj 85]` | Zener voltage and a SPICE subcircuit; zz = NBV·VT/I + RS from a typical curve that shows it, else a printed typical value, else the table maxima (never above them); the basis and any scaling of a curve are printed; a missing fact is named |
| `python -m haslam.parts.protection MPN [--amps 5]` | clamping voltage at a pulse current and a SPICE subcircuit (leakage at VRWM, VBR and clamping points as printed; some parts need ngspice's pwl source), each assumption a comment |

The evaluators of `gate_driver`, `load_switch`, `reference` and `optocoupler` refuse a supply, input, current or temperature outside the record (`parts/refuse.py`): one line on stderr, exit status 2. A junction above its limit is computed and marked `ABOVE THE LIMIT`.

From Python: `library.load(path)`, `library.records()`, `library.interpolate(record, curve, x, logx=False, logy=False)` (never extrapolates), `regulator.psrr_dB(record, f)`, `charger.charge(record, cell, mah, rprog)`.

Tests: `pytest haslam/tests/test_parts_library.py haslam/tests/test_excite_part_table.py` (format, every record); `python -m unittest discover -p 'test_*.py'` in `tools/parts` (evaluators and model readers against the records, and against ngspice when `NGSPICE` names it).
