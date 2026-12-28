<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Brief assumptions: every circuit value resolved once, before the run

Scope: how the physics brief gives every circuit value a stage reads a number, what it assumes when the board does
not state one, and how the commander's facts replace those assumptions. Not here: the facts file format ->
[intent-driven-objectives](intent-driven-objectives.md) and `haslam/src/haslam/intent/facts.py`; the evaluator's
own corner intervals and questions -> [functional-evaluator](functional-evaluator.md).
Keys: assumptions, fixed_default, FIXED DEFAULT, assumed, resolve, bound, V_IN_TYP, haslam.circuit.resolve, need, MissingValue, volts_assumed, excite.assumed,
questions, facts key, F_SW_PRIOR, V_IN_RANGE, I_SHARE, VOLTS_FLOOR, VOLTS_SELV, no fallbacks

## The rule

1. The brief (`haslam.circuit.brief.build`, netlist and parts only, before placement) is the one place that resolves
   circuit values. `haslam.circuit.resolve.resolve` runs at its end, after the facts are applied.
2. It guarantees these values (never `None`):

   | where | values |
   |---|---|
   | `nets[n]` for every rail and every net a structure names as `rail`, `rail_in`, `rail_out`, `vin`, `vout` | `volts` |
   | commutation cell `excite` | `V`, `I`, `f_sw_Hz`, `t_sw_ns` |
   | power path `excite` | `V`, `I` |

3. A value the board states (net name, regulator part number, divider, battery chemistry) or the facts state
   stands. Every other value is estimated from the parts and marked: a net's `volts_assumed`, a structure's
   `excite.assumed[field]`, each `{source, basis, interval, fact}`.
4. `brief["assumptions"]` lists them once: subject, what, value, interval, source (`part_table`, `derived`,
   `prior`), basis, and `fact`, the facts key that states it (`nets.<n>.V_V`, `cells.<id>.I_A`,
   `parts.<ref>.f_sw_Hz`, `cells.<id>.t_i_s`, `nets.<rail_out>.I_A` for a power path). A prior is a fixed
   default, not read from this board's parts (a class value such as the 12 V converter input or an f_sw by
   converter kind, or a cell's current as 0.6 x its weakest rating): its row has `fixed_default: true`, its basis
   starts "FIXED DEFAULT, not derived from this board's parts", and priors come first.
   `python -m haslam.circuit.brief BOARD` prints them: the commander's questions before a run.
5. The commander answers in the board's facts (`<board>.haslam_intent.json`, section `facts`, or `--facts`). The
   brief is built again; a stated value always wins and leaves the list.
6. Stages read the brief and keep no defaults (`need(d, key)` raises `MissingValue`: a brief bug, caught by tests).
   Placement-dependent quantities (loop inductance, copper loss) are computed by the stages, never asked.
7. An assumption's typical is central, not a bound. A stage that must be safe over it reads the end that is worst for
   it (`bound(d, key, 'lo'|'hi')`): the router sizes a converter's input copper at the low end of an assumed input
   voltage (the most current).

## How a missing value is estimated

| value | order (first that applies) |
|---|---|
| a converter's bus volts | the interval left by the part's own input or output range (`circuit.part_limits.limits`: the library's record, else the switcher table), what the board bounds the bus to, and the stated volts on the cell's other side (a buck's input is above its output); without a part range, `V_IN_RANGE` 3.3-48 V capped at the switch rating / `RATING_MARGIN`. Typical: `V_IN_TYP` 12 V where it lies inside, else the geometric mean |
| a controller's input net behind a 0-ohm resistor from its bus | the bus's volts, also where the net's name says another voltage ("5V_VIN" of a 5 V buck), unless the bus is assumed and the name's lies in its range. Stated for either net, it is stated for both; two different statements both stand and are reported (`brief["facts"]["unmatched"]`). A resistor whose value says it is left off ("0R DNP", "0R NM") ties nothing |
| a power path's end | the other end's volts (a pass element does not change the voltage) |
| any other rail | the interval the board bounds it to (lowest capacitor rating on it, an unknown battery pack, `roles._rail_voltage`; the converters on it, `resolve._converter_bounds`), else the span of the board's stated rails, else `VOLTS_FLOOR`-`VOLTS_SELV` 0.8-60 V; typical = geometric mean |
| a cell's I | `I_SHARE` 0.6 (0.15-1) x its weakest known rating: the inductor's own text (`circuit.values.current_rating`: A or mA, never read from a URL or file name), the controller's rated output (`circuit.part_limits.rated_output`: the record of exactly this number, a board record too, else the range over the family that the text names; the DC plan's ceiling is the most of the family, `limits`; else `I_out_max_A` in the part table), else its row in `circuit.part_limits.SWITCHER_TABLE` (each checked against its data sheet), else the controller's class prior by package (`excite.loads.CLASS_A`, datasheet library) |
| a cell's f_sw | part table, switcher table, else `F_SW_PRIOR` by kind: motor driver 20 kHz (1-100k), discrete half bridge 100 kHz (20-500k), integrated converter 1 MHz (0.3-3M) |
| a cell's t_sw | part table `t_i_s`, else the brief's class default for its switch kind (a gate driver with external FETs is a discrete bridge) within the evaluator's class range `excite.params.T_I` |
| a power path's I | its pass elements' ratings and dissipation (`structures._path_current`) |
| an inductor whose value field states none: "0nH", "0u" or "0H", or a 0 on a converter's switch pin (`roles._unfilled_inductors`) | a value coded in its part number, else the evaluator's 10 uH stand-in (`excite.models.L_DEFAULT`). `fact` is the part's value field, no facts key; the evaluation asks for it in `questions` (`unstated_inductance`). Elsewhere "0", "0R" or "0E" in an inductor's or a bead's position is a 0-ohm link, a resistor to every stage |
| a part whose value field holds a part number of digits only (`742792625`) or a body size (`1206`) (`roles._number_for_value`) | the value another field states, else the parts library's record of the number, else the median that boards fit in that body, with their 5-95 % range (`circuit.values.CLASS_VALUES`, [component-priors](../../research/physics/component-priors.md#part-numbers-in-value-fields)). `fact` is the value field; one row and one question (`unstated_value`) for all parts of one text |

## Open questions

- The evaluator still keeps richer estimators of its own for a cell's current (`excite.loads.stage_default`, the
  stage's role x weakest rating) and its edge (`excite.params.T_I` geometric mean); the brief's I and t_sw differ
  from them where the board states neither. One estimator, in the brief, is the target.
- Per-part supply currents (`route.critical_rails` class priors `IC_A`, the DC plan's class loads), heat-source
  dissipation priors (`physics.priors.source_power_prior`) and switch `V_abs` are not yet brief-resolved values.
