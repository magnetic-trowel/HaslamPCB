# M18f. Preset 1.80 V buck selection

[Campaign evidence](converter-m18f-evidence.json) · [Reproduction commands](../../../tools/research/converter/README.md#m18f-preset-bucks)

## Decision

At 2–4.3 V input and 25 °C the load draws 5, 25 and 50 mA for 80%, 15% and 5% of time. The 1.80 V set point omits the previous 10 mV allowance. Time-weighted delivered power is 18.45 mW. Weight watts before taking the ratio. The load states contribute 39.0%, 36.6% and 24.4% of output energy. No output ripple threshold was used.

| Family leader | L | Worst sampled efficiency | Loss | Uniform voltage estimate | Placement envelope |
|---|---:|---:|---:|---:|---:|
| TPS628437DRLR | 1 µH | 90.32% | 1.977 mW | 91.96% | 120 mm² |
| MAX38640AELT+T | 2.2 µH | 89.67% | 2.126 mW | 91.37% | 139 mm² |
| TPS62840DLCR | 2.2 µH | 89.37% | 2.195 mW | 91.40% | 106 mm² |
| M18e LTC3409A control | 2.2 µH | 80.19% | 4.556 mW | — | 135 mm² |

All three selected boards use nominal 22 µF output capacitors. A 10 µF substitution has the same modeled loss on both TI designs. The larger value wins a ripple tie-break. No specific MLCC or bias curve is qualified. Only the occupied component envelope is counted in the area proxy. The model favors the TPS628437 at 4.3 V, while the difference among the three new families fits within the uncertainty of reading the curves. The 10.13 percentage point gain and 56.6% lower estimated dissipation versus the matched M18e control come primarily from controller choice and different vendor data. New controller estimates reflect typical application performance and transferred package and passive assumptions.

## Search and assumptions

The preset provider reads a [local evidence table](../../../tools/research/converter/catalog18f.json). Separate nominal rail selection from a series-resistor allowance. The supply and switched pins are selected separately from enable and sense pins. Candidate boards use an output sense connection on the OUT net. A dedicated Kelvin trace is not guaranteed.

The first stage evaluates vendor surfaces and checks the available process geometry. Seven electrically scored inductor/capacitor options across three routable packages reduce to five ahead of extraction. A zero-layout screen compares nominal and stressed loss, battery loss, ripple, peak, transient droop and nominal capacitance. The shared 2.2 µH reference of the MAX38640 also competes against 3.3 and 4.7 µH under fixed and event-scaled residual energy. Reference inductor winding loss is embedded in the interpolated data. Only incremental winding loss is added for a changed inductance. The 1 µH and 2.2 µH reference DCR transfer is approximate. Core and capacitor ESR losses cannot be separated from the reference data. Stress and nominal are identical for unchanged inductance. The stress score does not bound vendor curve error.

Placement alternates fresh starts and mutations of package-specific Pareto parents, including component rotations, power widths and optional ground fills. Each unique board goes through KiCad checks and full four-port R/L extraction. Compatible substitutions share a solve. The sampled-line objective evaluates endpoints, midpoint, manufacturer line anchors and supplied battery states. The DC solution and integrated pulse moments give routed copper loss. Cells use battery source sag and source loss in the optional source model. The battery current estimate neglects the small routed copper term in the sag iteration. A uniform-in-voltage Simpson estimate is supplied when the discharge distribution is unknown. It is not a battery life prediction. Supplying a discharged mAh versus open-circuit voltage curve enables adaptive integration of hours per mAh, with additional subdivisions at efficiency knots. The time histogram and discharge curve represent separate objectives. A scalar effective capacitance fraction and an optional load-step response time provide droop sensitivity, without modeling closed-loop recovery.

## Component evidence

* [TPS62843](https://www.ti.com/lit/ds/symlink/tps62843.pdf), Tables 4, 5-1, 8-1 and Figure 8-5. TPS628437 VSET grounded. Efficiency data transfers from the YKA application to DRL. 4–25 µF effective output range.
* [TPS62840](https://www.ti.com/lit/ds/symlink/tps62840.pdf), Figure 16 and component tables. VSET, MODE and STOP low. Use power-save operation. Verify the 100% mode transition and its set-point offset separately.
* [MAX38640](https://www.analog.com/media/en/technical-documentation/data-sheets/max38640-max38643.pdf), 1.8 V typical characteristic toc08 read from the [archived sheet](https://xonstorage.z8.web.core.windows.net/pdf/maxim_max38640aeltt_apr22_xonlink.pdf). AENT curve used with AELT footprint proxy. 768 kΩ selection. Confirm exact µDFN lands before building.
* [ST1PS01DJR](https://www.st.com/resource/en/datasheet/st1ps01.pdf), Figures 4 and 24. 88.50% electrical estimate. [SGM6029CYG/TR](https://www.sg-micro.com/rect/assets/3323f5dc-718f-4b81-b820-398ddb702989/SGM6029.pdf), page 7 PSM. 87.83% electrical estimate. Both pilot escapes failed. Their 0.15 mm pad gaps under the assumed land patterns require a finer process than this provider's 0.20 mm rule. Revisit with ball-named pads and qualified fab constraints.
* [MAX38656AANT+](https://www.analog.com/media/en/technical-documentation/data-sheets/max38656.pdf) remains on hold. Ratings and voltage selection are catalogued. A usable 1.80 V surface was unavailable. No sibling curve was substituted.
* [LPS3015](https://www.coilcraft.com/en-us/products/power/shielded-inductors/ferrite-drum/lps/lps3015/) provides common inductor lands and maximum DCR. Confirm availability, package-specific data, frequency response, DC-bias and temperature derating before use.

## Validation and open work

Two matched 240-attempt campaigns using base seed 4721309 generated 240 distinct boards each. The M18e run evaluated 1,080 assignments, the M18f run 400 after screening. Geometry budgets are matched, individual package trials and parent lineages differ. The preset run retained 62 Pareto points. A separate all-pairs dominance check agreed on membership. Repricing the initial archive with the revised pulse law preserved all 62. This test covers the scored population only. It cannot establish global optimality or absence of screening losses.

Thirty separate readings at 5, 25 and 50 mA differed from log-load interpolation at 1, 10 and 100 mA by a mean absolute 0.33 percentage points and at most 1.00 point. They are from the same charts and were visible during development. The measured line range is narrower than the brief, particularly at 2 V where all efficiency curves are clamped to their lowest observed line. Error there is unknown.

Re-extraction of 21 boards, including the three leaders, agreed to 4.86e-17 ohm and 9.93e-24 H. In 189 independent ngspice checks of the prescribed high/low intervals, peak error stayed below 1.61 µA and conduction loss error below 0.070 µW. These checks isolate the circuit integration. They do not test proprietary feedback or full converter loss.

[TI SLVMDZ5](https://www.ti.com/product/TPS62843) and [SLUM691](https://www.ti.com/product/TPS62840) were imported locally with ngspice 41 PSpice compatibility. Only numeric output and model hashes are recorded. Tests used 10 µF, nominal reference inductance, resistive loads and an initialized output. Nineteen of 24 warm operating points completed after retries. Mean voltage differed from 1.80 V by at most 6.62 mV on these runs. Short windows at light load can contain too few pulses for a reliable rate. Switch-node ringing also makes edge counting unreliable at low line. The stored initial results used a 95% VIN crossing. Reproduction now counts inductor excursions with hysteresis. Integration attempts with alternate settings did not recover the missing points.

One TPS628437 point at 3.6 V and 5 mA fit an on-time multiplier by minimizing squared log peak and rate errors. On seven other readable rate points above 2 V, mean absolute relative frequency error fell from 36.85% to 3.37%. Peak error across eight separate points fell from 16.70% to 5.53%. The TPS62840 remains less reliable at 21.65% mean rate error above 2 V. Do not use either model to certify low-line ripple or startup. All four cold-start simulations timed out, as did additional low-line cold-start retries. No startup qualification is claimed. Independent switching validation does not extend to the MAX38640. Verify the final output capacitors, real startup and measured efficiency on hardware.

## Performance

The initial six-board profile spent 35.3 of 46.4 s in the KiCad subprocess under contention. An iteration replaced rejected placement polygon allocations with exact axis-aligned rectangle distances. The full search took 365.1 s and 973 MiB peak process-tree RSS while competing with vendor transients. The earlier control took 153.3 s and 1078 MiB with different machine load. Alternating warm single-worker trials on 18 fresh seeds per method took 19.36 s for presets and 19.09 s for the adjustable control. There is no demonstrated end-to-end speedup. Keep the expensive KiCad validation, investigate persistent DRC workers, and improve model coverage before further tuning geometry.
