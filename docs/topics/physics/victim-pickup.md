# Victim pickup: each pin judged by what it responds to

Scope: how `haslam.excite` judges the copper's pickup at a victim pin (`pickup.peak`): which pads are receivers, each receiver class's response and budget, their priors and sources, and what the criterion leaves out. Not here: how the pickup voltage itself is computed (the bilinear form, the two bands) -> [hot-loop evaluation](hot-loop-evaluation.md) and `haslam.excite.observe`. The placer's coupling term reads the same receivers before there is copper (§5).
Keys: pickup.peak, victim, receiver, haslam.excite.receivers, rx_budget_V, rx_f_Hz, loop crossover, precision enable, enable threshold, hysteresis, leading-edge blanking, LEB, current-sense comparator, TS deglitch, thermistor pin, pin function, victim pin class, rate_victims, u_legacy

Tags: [C] computed by the code named; [P] primary source (datasheet); [I] inference.

## 1. The criterion

The pickup at a victim pad, from one aggressor, is two terms (`haslam.excite.harm.peak`):

- the fundamental, a sinusoid of amplitude v_f = |Z_f| c₁ I at f_sw;
- the edge spike, v_e = |L_e| I_off / t_i, lasting the commutation time t_i. Its area L_e I_off (V s) does not depend on t_i.

Before: u = (v_f + v_e) / bound, with bound a DC accuracy budget (1 % of V_ref, 1 mV at analog, sense and reference pins). The edge term is >99 % of the pickup on converter boards, so a nanosecond spike was compared with a DC budget [C].

Now each receiving pin is a single pole f_rx (none: the pin sees the spike as it is) and a budget B for what passes it [C, `haslam.excite.receivers`]:

    effect = v_f / sqrt(1 + (f_sw / f_rx)²) + v_e (1 − exp(−2π f_rx t_i))        u = effect / B

the pole's response to a sinusoid and its value at the end of a rectangular pulse of t_i. The wideband evaluator filters the victim's whole waveform by 1 / (1 + j f / f_rx) before its peak; the capacitive edge pickup (`haslam.em.cprice`) passes the spike, lasting t_v + R C_node, through the same pole. `values` stay the pin's peak volts; the observation's `reference` is the pin peak the receiver tolerates from that waveform (V / u).

## 2. Receiver classes

The class comes from the pin's function (its name, cleaned of overbar marks) and its IC's subtype (`haslam.circuit.roles`), before the victim net's class.

| Class | Pins | f_rx | B |
|---|---|---|---|
| none (dropped) | ground and supply pins (GND, VSS, EP, a driver's COM; VIN, VDD ...); outputs (PG, FLT, STAT, ALERT, IMON, OUT, SW ...); an unnamed pin on a ground net | – | – |
| logic | CMOS inputs: MODE, SYNC, SEL, a reset, an enable of a non-power IC | none (a stated deglitch or bandwidth) | 0.3–0.5 V_DD: JESD8 V_IL/V_IH at 30/70 % guaranteed, the switching point near 50 % |
| enable | EN, SHDN, CE, RUN, UV of a power IC (regulator, charger, PMIC, load switch, driver) | none | pin level minus the falling threshold (on), rising threshold minus the level (off); level unknown: from the hysteresis to the rising threshold |
| monitor | a charger's TS / NTC / THERM | the deglitch as a pole, 1 / (2π t_dg) | 5–20 % of the bias |
| loop | FB, COMP, SS, ADJ, PROG / ISET / ICHG / ILIM, a power IC's REF / BYP; a charger's sense pins | the loop crossover f_c = r f_sw of the pin's own converter; a linear loop: none unless stated | 1 % of the regulation reference (the divider's V_ref, else 0.5–1.25 V, 1 V typ as before) |
| comparator | a switching controller's or driver's CS / ISNS / SENSE | its own converter's edges: the blanking time as a pole, except where the part's record says hysteretic (such a part states none); any other aggressor: the propagation delay as a pole | 5–20 % of the comparator threshold, the record's `reference_V` where it is a sense voltage |
| reverse | an ideal-diode controller's ANODE or CATHODE (K, A, C) | the reverse response time as a pole | from the regulated forward drop to the reverse threshold; both from the part's record, else assumed. Past it the gate turns off and the body diode conducts |
| amplifier | op-amp and current-sense-amplifier inputs, ADC and MCU analog pins, references of non-power ICs | the part's bandwidth: stated, else its record's (`f_bw_Hz`), else for a current-sense amplifier or a power monitor the range over the recorded ones of its kind, assumed; none for any other pin (a sampling ADC sees the spike) | 1 mV, as before |
| direct | crystal and RF pins | none | unchanged (10 mV, 1 mV) |
| input | a controller's input pin (section 6) | none | its absolute ratings above and below the bus |

Why the loop pole: a disturbance n at a feedback pin moves the output by n T / (1 + T) (in FB units), T the loop gain; that is flat below the crossover and falls as f_c / f above it: a single pole at f_c. A leading-edge-blanked comparator ignores what arrives inside its blanking window after its own switch turns on, and its own turn-off spike arrives after it has decided; a single pole at the blanking time is a conservative stand-in for that window.

Facts override every prior: `parts.<ref>.pins.<pin name>` with `V_th_rise_V`, `V_hys_V`, `margin_V`, `V_ref_V`, `f_c_Hz`, `f_bw_Hz`, `t_deglitch_s`, `t_blank_s`, `t_pd_s`, `V_cs_V` (points or [lo, hi]). Every receiver parameter is a ledger row (subject: the observer, names `rx_*`), sampled at the corners with the aggressors' parameters; the adverse vertex takes each at its harmful end.

## 3. Priors and their sources

From the electrical-characteristics tables of the datasheet library's 156 power-IC datasheets (regulators, LDOs, chargers, PMICs, load switches, drivers) [P]:

| Prior | Value (typ, lo–hi) | Evidence |
|---|---|---|
| precision enable, rising threshold | 1.2 V, 0.4–1.5 V | n = 28, median 1.21 V, 0.80–1.50 V (AP6320x, LMR3363x, LMR514xx, MP1584, TPS563xx, TPS6x...); low end: guaranteed V_IL of logic-threshold enables, median 0.4 V (n = 78) |
| enable hysteresis | 0.10 V, 0.04–0.35 V | n = 26, median 0.10 V |
| enable deglitch | none | stated in 2 of ~100 datasheets (TPSM33606 4–28 µs; TPS61158 3.5 ms) |
| TS window | hot 47–48 %, cold 71–73.5 % of bias | BQ24193, BQ25306 |
| TS deglitch | 1.3 ms, 1 µs–150 ms | MCP73871 0.4–3.2 ms, TP4056 150 ms; none stated by the TI parts |
| crossover / f_sw | 0.1, 0.026–0.33 | design rules n = 8 (f_sw/10 most often, up to f_sw/3); worked and measured examples n = 6, 0.026–0.10 (ADP2384, AP64501, MP1584, TPS54331, TPS563300) |
| f_sw when unstated | 1 MHz, 0.3–3 MHz | the evaluator's cell prior; library median 1.0 MHz (n = 82) |
| CS comparator threshold | 150 mV, 50–300 mV | n = 5 (NCP12700, LTC3783, MAX1771, MC34063, LT3754) |
| blanking time | 100 ns, 50–170 ns | LEB n = 3 (100–160 ns); minimum on-time as proxy, n = 27, 50–170 ns |
| comparator delay | 50 ns, 20–100 ns | NCP12700 ≤ 75 ns; LM5109B 30 ns |

| ideal diode: regulated drop to reverse threshold | 31 mV, 8.1–78 mV | n = 5 data sheets: LM74700-Q1 20 + 11 mV, LM74800-Q1 10.5 + 4.5, LM74720-Q1 16.4 + 5.65, LM5050-1 22 + 28, LM5051 12 + 45 (typical only) |
| ideal diode: reverse response | 0.45 µs, 25 ns–0.875 µs | the same five: 0.45, 0.5, 0.47 µs; 25 ns and 34 ns (no gate charge) |
| current-sense amplifier without a record | 192 kHz, 2 kHz–1.3 MHz | n = 28 board records: median of their typical values, least and largest (`haslam.parts.board.sense_bandwidth`) |
| power monitor without a record (a pin named as a bus: SDA, SCL, SDO ...) | 412 Hz, 54 Hz–8.9 kHz | n = 12 board records, the same way |

An amplifier's record gives its small-signal bandwidth. A power monitor (INA219, INA226 ...) averages its input over one conversion of time T: 0.443 / T, from its shortest to its longest setting. The bandwidth of a shunt monitor with a current output (INA138, INA139, INA168, INA169) falls as the load resistor on the board rises: its record gives bandwidth times resistance, and the resistor from its output to ground is read from the board; where none is found, the range over the resistors in the data sheet is used, assumed. An op-amp's record gives its typical gain-bandwidth product, about what its closed loop passes at a gain of 1; at a gain of G it passes 1/G of that, so the value is on the safe side. It has no spread: the sheets give a typical value only. What a pin far below the spike's bandwidth passes is the spike's area, whatever its peak.

No prior where the library has no source: a linear regulator's loop bandwidth, and the bandwidth of an op-amp without a record (the class holds comparators and RF amplifiers too, five decades), of a comparator, an instrumentation amplifier or a Hall sensor that is classed with the current-sense amplifiers (INA300, INA333, ACS712). Those pins get no filter unless the facts state one.

## 4. Not modelled

1. Rectification: a spike larger than an amplifier's linear input range can shift its offset (EMIRR). With EMIRR 40–90 dB at 100 mV peak and a spike duty t_i f_sw ~ 1 %, the shift is far below the 1 % budget [I]; not computed.
2. Ripple-based (constant on-time) controllers compare FB each cycle; their minimum off-time blanks the switching edges, so the loop class holds for the edge term, but a fundamental comparable to the injected ripple is not checked [I].
3. Blanking is a pole, not a window (conservative).
4. A power monitor samples at a fixed rate (500 kHz ± 30 % in the INA219 and INA226) before it averages. A spike train at a harmonic of that rate is sampled at one phase and does not average out [P]. The price does not change; where a converter's switching frequency may lie at such a harmonic, within both spreads, the finding's basis names it. The sheets of the INA228, INA229, INA237, INA238 and INA260 give no rate.
5. An edge both inputs of a current-sense amplifier share (its common-mode rejection falls with frequency) is not judged apart from the difference.
6. The other pins of power-path parts keep what they had: a load switch's IN on a sensed net and an overvoltage pin (OV, OVLO) are read as analog inputs at 1 mV, and a SENSE pin as a current-limit comparator, also on an ideal-diode controller (LTC4412).

## 5. The placer reads the same receivers

`haslam.physics.victims.Receivers` builds each victim net's receivers from the brief and the parts' pads, through `receivers.build` itself, and `CouplingComp` prices what passes them:

- inductive: |M| times the effect of 1 nH (`harm.pair_u`: the fundamental at f_sw and the edge, each through the pole), against the pin's budget;
- capacitive: the spike's charge division through the pole, 1 − exp(−2π f_rx (t_sw + Z_v C)) (`cprice.rx_gain`), Z_v the divider's R_top ‖ R_bot and C with the capacitors on the victim's net, each behind its ESL (`cap_one`'s k2, k3).

Before, the term held the raw nanosecond peak to a DC budget: a feedback pin of a 500 kHz buck read about 40 times over budget where the evaluator read under 1 [C]. A net with several receivers is priced at the one an aggressor reaches first; a net whose IC pins are all outputs or supplies is no victim; a net no IC pin is on keeps the class budget (`priors.VICTIM_CLASS`) and the raw peak. The pin facts above reach the placer through `facts.apply` (the brief part's `pins`). Pins without a sourced pole (sampling ADCs, amplifiers, a linear regulator's FB) still see the whole spike, as in the evaluator.

## 6. A controller's input pin

A supply pin is held to 5 % of its rail, a logic noise margin. The input pin of a converter controller whose switches are parts of their own feeds only the controller's regulator; the logic runs on that regulator's output (VCC, with its own capacitor), which keeps the 5 %. The input pin is held to what it stands (`haslam.excite.observe.controller_inputs`, `PinRoom`):

- upwards, to 0.85 x its absolute maximum, as a switch is;
- downwards, to its rating below ground. On a 5 V bus a 100 V part has 80 V upwards but only 5.3 V downwards;
- an enable pin on the same net has a limit of its own: a dip to its threshold.

The supply observer holds the size of a peak, not its sign, and both edges of an aggressor occur: the smallest of these is the limit for both directions. It is never less than the 5 %.

The ratings are the part's record's. Without one, the absolute maximum is the next standard one from 1.25 x the bus. The rating below ground is then -0.3 V: 155 of the 160 converter and charger records that state one say so, the others -0.2 to -0.5 V. Both are marked assumed and asked (`parts.<ref>.pins.<pin>.margin_V`). At a corner the limit is taken at that corner's bus voltage, the one the noise is priced at. The ledger row (`rx_budget_V`) gives its range over the bus's interval. An assumed rating steps up with the bus, so the range covers those steps too.

The limit is per pin. Any other pin of the controller on that net keeps the net at 5 %: its logic or driver supply (VCC, VM), a drain or current sense (VDRAIN, CSP), a strap. So does a controller whose only other supply pin is fed from the input through a resistor. A stated `margin_V` is the peak deviation the pin stands in both directions, up and down: on a 12 V bus a 45 V pin stands 26 V up but only 12.3 V down. It always replaces its own pin's limit, wider or tighter, on any supply pin; the other pins on the net keep theirs, and the least holds. One that exceeds the way down is kept, and a note says so.

Not judged: a dip under the part's undervoltage lockout that lasts long enough to trip it. Some records give the threshold, mostly at VCC behind its capacitor (LM5122, LM5146); none says how long a dip must last, and a threshold alone would price a nanosecond dip as a reset. Nor is a high-side current that the controller senses from this pin. An input pin named VDD (TPS40305) keeps the 5 %, as does a controller that the brief takes for its own low-side switch.
