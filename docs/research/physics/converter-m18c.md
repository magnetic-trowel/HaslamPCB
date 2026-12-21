# M18c. Sourced controllers and profile-driven layouts

**Superseded flyback geometry.** The original MSD1260 pad assignment connects incorrect winding pairs. Do not fabricate those layouts. Use [M18d](converter-m18d.md) for corrected flyback results.

[Measured runs](converter-m18c-evidence.json) · [Reproduction](../../../tools/research/converter/README.md#m18c-stock-aware-research)

The caller supplies the line range, output voltage, time fractions and load in watts or mA, ambient temperature and isolation requirement. A flyback needs a planar corridor. The solver chooses among implemented devices, generates and routes each board, exports one minimum-loss option and retains alternatives. This is a DC input research model at 25 °C. All results carry release=false.

## Evidence and scope

* The [LTC3549](https://www.analog.com/en/products/ltc3549.html) won eligibility for 2–4.3 V. The [datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/3549f.pdf#page=4) supplies the Burst Mode curves. MODE is low and the exposed pad is grounded. The model uses a [4.7 µH inductor](https://www.coilcraft.com/en-us/products/power/shielded-inductors/ferrite-drum/lps/lps3015/lps3015-472/), 22 pF feed-forward, 4.7 µF input, 10 µF output and a nominal 353.2 kΩ / 180 kΩ divider. [Distributor snapshot](https://www.digikey.com/en/products/detail/analog-devices-inc/LTC3549EDCB-TRPBF/1621268).
* The [TPS62260](https://www.ti.com/lit/ds/symlink/tps62260.pdf) is modeled but its 2 V minimum leaves no allowance for copper drop at the low endpoint. [Distributor](https://www.digikey.com/en/products/detail/texas-instruments/TPS62260DDCR/1908042).
* The primary-sensing [LT8302](https://www.analog.com/en/products/LT8302.html) drives the three flybacks. [Datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/LT8302-8302-3.pdf) and [distributor](https://www.digikey.com/en/products/detail/analog-devices-inc/LT8302ES8E-PBF/4488938). The [LT1615](https://www.analog.com/en/products/lt1615.html) is a [stocked lead](https://www.digikey.com/en/products/detail/analog-devices-inc/LT1615ES5-TRMPBF/1116116) only. Its isolated feedback circuit remains unimplemented.
* The library records procurement snapshots separately from model approval. Recheck before ordering. Selection found one eligible controller per brief. This tests routing and operating-point optimization within each provider, with no evidence of global controller optimality.
* The flyback uses [MSD1260 geometry](https://www.coilcraft.com/getmedia/c6d9e4ee-662c-4501-bbc6-9c8c66a985b2/msd1260_cm.pdf), primary feedback, bias, clamp and individual [100 µF capacitors](https://www.digikey.com/en/products/detail/kemet/C1210C107M4PACTU/4437452). The model assumes 65 µF per unit at 3.3 and 5 V and 35 µF at 12 V. It solves unequal branch currents with shared return impedance. Support lands, diode drops, effective capacitance, clamping, magnetic losses, thermal contacts and nominal resistor values require qualification. Clamp assignments share provisional physical footprints. The 4 mm corridor is a geometric constraint only. Neither the windings nor these layouts have safety isolation approval.

## Results

Calculate efficiency as time-weighted output energy divided by time-weighted input energy. Rank by the highest average loss among low, midpoint and high line. The cell spends 80%, 15%, 5% at 5, 25, 50 mA, delivering 18.5525 mW on average. The other three spend 95% at 0.1 W and 5% at rated power.

| Brief | First pass | After up to two retries | Search incl. retries | Peak search RSS MiB | Direct frontier / assignments | Loss leader | Cycle efficiency |
|---|---:|---:|---:|---:|---:|---|---:|
| 1.81 V | 185/256 | 250/256 | 237.6 s | 886 | 56/250 | LTC0075 | 78.04% |
| 5 V 5 W | 75/104 | 104/104 | 137.9 s | 936 | 230/312 | h0004:0 | 82.95% |
| 12 V 4.2 W | 82/104 | 104/104 | 131.7 s | 1142 | 261/312 | h0099:2 | 87.16% |
| 3.3 V 4.95 W | 87/104 | 104/104 | 148.2 s | 1166 | 239/312 | h0067:0 | 77.97% |

Each recovered slot can have a different placement, host and bank. Six cell input routes remained open. During the first two flyback cohorts, direct routing still probed a two-row escape template. It rejected 39 starts. Recovery and the final code skip that unnecessary probe. Exact fresh first-pass counts may therefore change. The M12 solver digest and three M13 controller review bindings were refreshed after checking that all other exported fixture data stayed identical.

## What verification establishes

* Cold reimport of 562 distinct layouts, with three clamp assignments per flyback. An independent all-pairs comparison on 8 cell and 12 flyback axes matched all 1,995,576 signs including ties. Exact frontier recall was 786/786 with zero extras. This tests acceleration on the generated set. It cannot measure missed designs outside the search.
* Worker times across flybacks give 1.79× for scoring and about 1.08× including extraction. Cell field plus score improved about 1.03×. Wall times include generation, routing and recovery. Replay including sampled refinement and SPICE took 171 s for cell and 148–175 s per flyback cohort. RSS is sampled process-tree memory. Runs shared a workstation. No controlled cross-version speedup is implied.
* Finer spatial steps (1.2 to 0.9 mm cell, 1.6 to 0.95 mm flyback) on leaders and hash samples changed cycle loss by at most 0.228 µW cell and 0.111 mW flyback over 9 and 75 assignments. Bank share moved by up to 2.06 percentage points. A second linear solve agreed within 5e-16 at fixed mesh. No sampled assignment became infeasible. This is a sensitivity check, without a full refined-frontier guarantee.
* Independent ngspice integration of prescribed intervals covered 200 PFM and 25 PWM states (maximum 57 nW conduction difference, 0.322 µA peak difference) and 88 boundary and 88 skipped flyback states (maximum 0.0167% secondary peak, 0.0122% charge and 0.0463% clamp error). These checks share circuit parameters and switching assumptions with the solver.
* Sixteen self-timed startup and load-step ngspice cases at the two line ends and two timestep limits use current trips, blanking, soft start and assumed sensing filters of 20 or 150 ns. All passed rate checks. Worst simulated sag was 3.88 mV cell and 74.1 mV flyback. These decks sense output directly. They do not establish proprietary controller stability, primary sampling accuracy, full protection behavior or end-to-end efficiency.
* The LTC model interpolates approximate 1.8 V data in log current and line voltage, subtracts common losses before adding the residual and routed copper, and clips outside 2.5–4.2 V. Nine other readings from the same graph differ by up to 4.41 percentage points. The two-point stress scenario is insufficient as an error bound. The low-line packet model can extend across clock periods. Measurements near 2 V and 4.3 V are missing. A nominal 0.14 mV calculated DC error excludes feedback tolerance and leakage.

## Follow-up

Measure near-dropout packet timing, collect better low-current loss curves, and compare additional eligible parts under the same hosts. Qualify support parts and actual clamp networks. Exercise primary waveform sampling, minimum loads, faults and temperature variation. Revisit the 3.3 V winner's 79 °C estimate and 106 mV ripple bound. Keep the routing guards active while reducing extraction time and input route failures.
