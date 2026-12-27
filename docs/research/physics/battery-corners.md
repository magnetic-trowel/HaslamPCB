# M19n.26 battery converter corner checks

The rail28 incumbent and delivered p1 used a TPS628437DRLR with EN tied
to VIN, VSET grounded, a 1 µH LPS3015-102MRC and a CL21A106KAYNNNE
output capacitor. The model boundary is the converter capacitor terminals.
The source profile supplies open-circuit voltage versus discharged charge
and 120 mΩ series resistance. All results below use the supplied 25 °C
case. The estimates exclude external wiring and unrelated host loads.

## Reproduction

Use the production search's `power-model.json` and the paired export from
`battery19n26.py --compare`. Generate it once, then repeat the audit
without another field extraction.

```sh
export PYTHONPATH=haslam/src:tools/research/converter:tools/research/buck
python tools/research/converter/battery19n26.py incumbent/out.kicad_pcb \
  --compare final-p1/out.kicad_pcb --deck power-model.json > sweep.json
python tools/research/converter/battery_corners26.py power-model.json sweep.json \
  --boards incumbent/out.kicad_pcb final-p1/out.kicad_pcb
```

The command checks the host matrix, recalculates runtime, copper loss
and loop inductance and requires agreement with the saved sweep. The
export hashes board bytes before and after extraction, the canonical
deck and the paired results. The audit rejects old unbound exports.
Omitting `--boards` leaves `boards_checked` false. These checks detect
stale or mismatched artifacts and do not authenticate the producer.
The fresh rail28 replay checked both boards against their production
fitness hashes (`6215a9e7d8` and `d9683400ed`) and the exported pair.

## Independent numerical check

The check covers both requested voltage endpoints plus every distinct
discharge-curve voltage at 5, 25 and 50 mA. A bracketed root solve finds
the loaded source voltage. With the screen's pulse timing and initial
current held fixed, a DOP853 integrator advances winding current, charge
and squared-current integral in each state. State resistance from the
finest saved host matrix (0.36 mm) multiplies the squared-current
integral. Only one state conducts at once in this pulse model.

All 72 board and corner combinations used PFM. Across both boards,
maximum disagreement with the closed-form pulse model was below
1.1 × 10⁻¹⁵ A in peak current, 1.9 × 10⁻¹⁴ A in cycle mean and
1.3 × 10⁻¹⁵ W in copper dissipation. This verifies integration under
shared timing assumptions. It cannot validate controller timing,
the empirical loss transfer or behavior of assembled hardware.

The time fractions 80%, 15%, 5% give 10.25 mA average current and
18.450 mW output. Integrating the piecewise-linear source curve gives
3.7021 Wh. Dividing by modeled runtime yields mean input power. The
historical `battery_W` in these sweeps represents mean **loss** including
source resistance. The historical `efficiency` uses worst-line loss.

| 0.36 mm sweep | Runtime h | Mean loss mW | Mean input mW | Profile efficiency |
| --- | ---: | ---: | ---: | ---: |
| Incumbent | 182.6003 | 1.82433 | 20.27433 | 91.0018% |
| p1 | 182.6250 | 1.82160 | 20.27160 | 91.0140% |

The 0.0123 percentage point difference is a model estimate. The
digitized efficiency surface transfers from another package and starts
at 2.5 V. The discharge curve ends at 3.12 V open circuit. All three
extra 2 V endpoint cases use clipped efficiency data and fall below
the 2.2 V current-limit test range. Loaded input reached 1.9942 V.
If the 2 V requirement applies at the device pins, the source must
provide additional headroom.

## Component tolerance

The [Coilcraft LPS3015 data](https://www.coilcraft.com/en-us/products/power/shielded-inductors/ferrite-drum/lps/lps3015/)
give ±20% initial inductance at 100 kHz and zero DC bias. Use the
LPS3015-102MRC's 75 mΩ maximum DCR at 25 °C throughout. At each endpoint,
hold the nominal loaded input voltage and on-time fixed, recompute
zero-current turnoff and solve packet rate from charge balance. Evaluate
both limits of the library CL21A106KAYNNNE capacitance at 1.8 V bias,
with ESR interpolated at that rate. Each row reports maxima over the
supported cases. The copper column is an individual load and line
estimate for the two state paths, before applying time fractions.

| L µH | Cases per board | Peak A | Ripple screen mV | One-clock step mV | Incumbent copper µW | p1 copper µW |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.8 | 72/72 | 0.677 | 36.71 | 5.21 | 127.02 | 106.63 |
| 1.2 | 70/72 | 0.456 | 22.96 | 5.01 | 85.62 | 71.75 |

At 2 V and 50 mA with 1.2 µH both capacitance endpoints require a
timing change. The audit flags these cases and leaves their performance
unresolved. The supported cases test the sensitivity of the pulse model.
The 0.677 A maximum is conditional on those assumptions. The audit
applies no device acceptance threshold to that estimate.
They do not characterize the actual controller's timing adaptation,
current-dependent L, winding AC loss or tolerance distributions.

## Startup and load changes

The [TI TPS62843 data sheet, revision C](https://www.ti.com/lit/ds/symlink/tps62843.pdf)
gives timing and current-limit conditions in §6.5 and explains startup
in §7.3.2. Use the electrical table's 0–95% timing definition for this
calculation. Integrating the library's bias-dependent differential
capacitance up to 1.71 V requires 13.52 µC nominal (12.17–14.87 µC
under the stored capacitance tolerance). At 0.7 ms the average capacitor
current would be 19.31 mA, before any load current. The enable delay
is separate. The table supplies no lower bound on duration, so these
figures cannot bound peak inrush. Source ramp, UVLO transitions, initial
charge, load turn-on and actual soft-start waveform remain unverified.

The request specified no `step_s`. The 0.575 mV screen value for a
45 mA step accounts only for ESR. If the incremental load were supplied
entirely by the capacitor for one 1.5 MHz clock period, the same
low-capacitance scenario gives up to 5.09 mV including ESR. Waiting a
whole pre-step 5 mA packet interval would give up to 193 mV in the
linearized model. These are sensitivity scenarios. A real controller
may respond before the next packet. Neither delay establishes actual
closed-loop sag. The vendor transient plots at other output settings
cannot qualify this 1.8 V assembly. Keep startup and transient acceptance
open pending measured or independently validated control behavior,
load slew, source impedance versus frequency and rail limits.

## Cold enable and an explicit load change

`battery_start26.py` separates three questions.

1. **Can the source sustain the nominal load?** For a Thevenin source
   with resistance R, maximize `V × (Voc − V) / R` over allowed input
   voltage V. This optimistic ceiling ignores conversion losses. A
   shortfall rules out the load. Passing leaves startup unresolved.
2. **Can an averaged buck supply a linear 0–95% ramp?** The check uses
   a resistive load, fixed effective output capacitance at nominal bias,
   capacitor ESR, winding DCR, typical switch resistances and the
   inductor voltage required to increase load current. It solves the
   final ramp duty and source sag together. The prescribed trajectory
   neglects pulse timing, ripple and initial winding current buildup.
3. **What happens when the controller sets its own timing?** Optionally
   supply the unmodified [TI SLVMDZ5 model](https://www.ti.com/lit/zip/slvmdz5)
   locally. The command verifies the library digest and uses the cold
   start setting, VIN-tied EN and grounded VSET. It reports rail values
   and current extrema over the sample window. Truncated or failed
   simulations leave that case unresolved. The first 95% crossing is
   compared with the sum of data-sheet maximum delay and ramp times
   from the input entering the operating range. Pin conditions and the
   switching model can differ from the timing test in the data sheet.

Example from the rail28 power deck, using ngspice with XSPICE support.
Run once per input endpoint. Omit the ZIP for just the independent
passive network and averaged headroom tests.

```sh
python tools/research/converter/battery_start26.py power-model.json slvmdz5.zip \
  --volts 4.3 --ramp_s 50e-6 --step_at_s 1.7e-3 --slew_s 1e-6 \
  --end_s 1.9e-3 --steps 120e-9 60e-9 --timeout 480
```

The input ramp and step timing are illustrative. The resistive load
draws 5 mA at 1.8 V initially. Its conductance then ramps to the value
for 50 mA at 1.8 V. Both capacitances use the library's effective value
at the final DC bias and ESR at 1.5 MHz. This differs from the
voltage-dependent charge integral above. The simple bench tests source
and component behavior without adding the host copper or unrelated loads.

| Open-circuit input | Unloaded input reaches 1.8 V | Input capacitor peak | Averaged final duty at 0.7 ms | Averaged final duty at 1 ms |
| --- | ---: | ---: | ---: | ---: |
| 2 V | 45.344 µs | 114.78 mA | 0.85867 | 0.85779 |
| 4.3 V | 21.167 µs | 169.89 mA | 0.39877 | 0.39851 |

The passive check excludes converter current. It compares the exact RC
solution during and after the ramp with an independent ngspice 42
transient. Worst voltage discrepancies over both endpoints fell from
91.6 to 29.0 to 8.17 µV at 120, 60 and 30 ns maximum time steps.
Neither endpoint fails the optimistic source or prescribed-ramp checks.

### TI model results

For 4.3 V the vendor model reached 95% at both tested time steps, within
the 1.56 ms comparison interval. These are simulations of the stated
bench. The library digest starts with `21ce1d88fd26d859`.

| Maximum step | From VIN crossing 1.8 V to 95% | Peak before load change | Peak winding current before change | Minimum output after change |
| --- | ---: | ---: | ---: | ---: |
| 120 ns | 994.13 µs | 1.83395 V | 0.58595 A | 1.800809 V |
| 60 ns | 994.64 µs | 1.83277 V | 0.58626 A | 1.800816 V |

As a separate challenge, use `--warm --step_at_s 20e-6 --end_s 80e-6
--steps 120e-9 60e-9 30e-9` in place of the cold timing options.
This selects the model's fast initialization with a precharged output
and a constant source. It provides no evidence of cold startup. Minimum
output after this earlier load change was 1.792941, 1.792914 and
1.792998 V respectively. The largest deficit below nominal was 7.09 mV.
Peak current varied by 13.22 mA and the final sample by 3.53 mV. A
change of initial condition and timing moved the minimum by more
than time-step refinement. The 0.575 mV ESR-only estimate misses that
sensitivity. These runs do not bound every pulse phase.

At 2 V the 60 ns cold run exceeded 240 s wall time. A diagnostic
120 ns run with extra shunt capacitance exceeded 400 s and a 60 ns
precharged run exceeded 100 s. **Low-line startup and transient behavior
remain unresolved.** Timeouts give no evidence of a hardware failure.
Qualification still needs the actual source ramp, initial load and
slew, voltage limits, device variation and independent model correlation.
