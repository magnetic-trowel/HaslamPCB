# M18d. Controller, magnetic and layout competition

[Verification evidence](converter-m18d-evidence.json) · [Commands](../../../tools/research/converter/README.md#m18d-controller-competition)

## Scope and decision

Use the LTC3409 and 2.2 µH as the better-supported efficiency experiment at 1.81 V. Keep the LTC3549 and 4.7 µH for lower predicted ripple. The highest estimated efficiency belongs to a design with unresolved low-line regulation. No output tolerance or ripple cutoff was imposed. These are research layouts at 25 °C with nominal parts.

The previous M18c flyback layout is superseded. The [MSD1260 winding diagram](https://www.coilcraft.com/getmedia/79bacbf1-ec2a-4e20-9b30-12448424231b/msd1260.pdf) connects pins 1–3 and 2–4. Its diagonal pairs cannot span the straight domain boundary used here. Prior adjacent-pair layouts are invalid. Discarded exploratory runs with that pattern are excluded. The isolated synthesis command now uses M18d. The old study scripts remain numerical controls only.

## Controller and component evidence

Six additions bring the library to 383 records. Part files bind package geometry, pin maps, source links, indexed inventory and model gaps. Stock changes and must be rechecked. These parts are qualified for the specified numerical screens only.

* The [LTC3409](https://www.analog.com/media/en/technical-documentation/data-sheets/3409fc.pdf) and [LTC3409A](https://www.analog.com/media/en/technical-documentation/data-sheets/3409af.pdf) provide adjustable feedback, low input voltage and 1.7 MHz operation with SYNC low. The model uses 0.613 and 0.612 V references respectively, MODE low, 200 mA minimum burst peak and 10 pF feed-forward. Both use approximate readings of the LTC3409 page 4 curve. The A transfer is a hypothesis. Their tiny modeled difference cannot identify superior silicon. The [LTC3549](https://www.analog.com/media/en/technical-documentation/data-sheets/3549f.pdf) remains the third entrant. Input drop rules still exclude TPS62260.
* The [LPS3015 family](https://www.coilcraft.com/getmedia/5d262731-85ef-4348-8ab4-1044b4fc3cb8/lps3015.pdf) permits 2.2, 3.3 and 4.7 µH substitutions on matched copper. Maximum DCR is 110, 130 and 200 mΩ. Curves are for 1.8 V and reference inductance. The plotted inductor can differ in DCR and core loss. The solver subtracts reference conduction, divider, bias and estimated capacitor loss, applies the residual per pulse and adds actual calculated losses. A second scenario retains fixed overhead when pulses become less frequent. Neither scenario supplies a confidence bound. Line values outside 2.5–4.2 V use the nearest curve.
* Flyback providers include [LT8302](https://www.analog.com/media/en/technical-documentation/data-sheets/LT8302-8302-3.pdf), [LT8304 and LT8304-1](https://www.analog.com/media/en/technical-documentation/data-sheets/lt8304.pdf), [LM25183](https://www.ti.com/lit/ds/symlink/lm25183.pdf) and [LM25184](https://www.ti.com/lit/ds/symlink/lm25184.pdf). TI uses a separate NGU layout with switch pin 1, 12.1 kΩ set resistor and soft-start capacitor. TI active current is retained at idle. Minimum switch-current limit is checked against the nominal waveform. Maximum switch frequency, minimum on-time, sampling interval, clamp, diode and voltage constraints are screened. The limit check does not guarantee tolerance corners.
* [Coilcraft ZA967x, document 1628](https://www.coilcraft.com/getmedia/0f8fd810-1bf0-425a-b891-560cf65450ea/za967x.pdf) provides 1:1, 3:1 and 4:1 options. The model uses nominal open inductance, maximum leakage and DCR, an operating ceiling of 300 kHz and 5 A as a characterization boundary. One to three packages can be wired in series on both sides. Each package occupies an 11.5 mm pitch in a composite research footprint. Each has pins 1/2 and 3/4 primary, 5/6 and 7/8 secondary. VIN and secondary return are dotted. A repeated package increments the pad numbers by eight. Every pin must be connected. The field model assumes equal split within each paired termination. The two drives corresponding to alternate contacts have a common difference, which is projected once to avoid a singular port basis. SPICE integrates each package with a separate coupled-inductor element.
* The output bank spans two to four nominal 100 µF devices with assumed bias derating and unequal sharing. Three clamp settings are screened. The same parasitic switching-energy priors, approximate core losses and thermal contacts are reused across families. A string has one aggregate thermal contact. Divider values, clamp and diode lands, magnetics matching, isolation and actual transient control require review before fabrication.

## Fresh runs

The cell profile delivers 18.5525 mW average at 5/25/50 mA for 80/15/5% of time. Flybacks deliver 0.1 W for 95% and rated output for 5%. Efficiency is output energy over input energy at the worst of three sampled lines. Each flyback cohort has 48 fresh host slots matched across two package families. Frozen fixtures retain the connector locations, seam and bank count. Layouts can differ between hosts, so best-of-cohort differences include host effects. Equal-footprint variants share extraction. At most two deterministic retries are allowed per slot.

| Application | Distinct routed / starts | Feasible assignments | Frontier | Search s | Peak RSS MiB | Loss leader |
|---|---:|---:|---:|---:|---:|---|
| 2–4.3 V to 1.81 V | 266/272 | 1206 | 384 | 184.7 | 895 | 86.97% provisional |
| 18–30 V to 5 V, 5 W | 96/96 | 288 | 190 | 47.0 | 1123 | 82.80% |
| 9–15 V to 12 V, 4.2 W | 96/96 | 720 | 563 | 76.4 | 1207 | 88.19% |
| 15–24 V to 3.3 V, 4.95 W | 96/96 | 653 | 382 | 105.8 | 1207 | 76.81% |

Times exclude independent audits and setup of fixtures. Workloads shared the host. After a workstation interruption the last flyback cohort and tests were rerun. Six cell inputs failed routing. All five flyback controllers were screened per brief. Two passed for 5 V, all five passed for 12 V and 3.3 V. LT8302 won all three minimum-loss comparisons. The closest LM25184 designs gave 82.04%, 87.56% and 76.15%. These differences are smaller than plausible absolute model error. The 3.3 V area winner reduced peak temperature from 89.39 to 80.39 °C for a change from 76.81 to 76.77%.

## Verification and limitations

Direct extraction replay covered 88 assignments including every controller and magnetic group winner, area and thermal leaders for the flybacks, and deterministic samples. Maximum cycle loss change was 6.36 nW. The 591 independent ngspice conduction cases include 189 buck states and 402 flyback states. Maximum buck conduction disagreement was 89 nW. Maximum flyback errors were 0.043% for secondary peak, 0.020% for charge and 0.142% for clamp loss. Timing and parameters are shared with the underlying models. Absolute controller efficiency and full-frontier preservation have not been independently validated.

Twelve behavioral startup and load-step cases covered input endpoints. Twelve additional 2 V tests compared 10 ns and 5 ns limits under two switch-reset laws. The 4.7 µH LTC3409A model with only a current comparator ended at 1.973–2.010 V. The independent voltage comparator restored 1.810–1.811 V at 5 ns. At low headroom, charging the capacitor can prevent the minimum peak from being reached. These are hypothetical control laws, not a measured defect in the controller. The 2.2 µH LTC3409 ended at 1.810–1.849 V with current-only reset. The hardware must resolve actual packet termination and tolerance. The flyback startup challenge uses equivalent series inductance and direct output sensing. It does not validate proprietary primary-side regulation.

The 4.7 µH estimate drops from 86.97% to about 79.86% under fixed residual loss. The 2.2 µH LTC3409 estimate stays near 80.28%, versus 78.04% for the LTC3549. Treat the 2.24-point gain as a hypothesis. Instrument packet energy, load steps and low-line waveforms before making a hardware decision.
