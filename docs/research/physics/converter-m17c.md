# M17c. Light-load component models

This research provider uses the M17b energy objective. Each line and stress
point supplies 0.1 W for 95% of the interval and rated power for the
remaining 5%. Integrated bucks now distinguish controller thresholds.
Packaged boosts account for the supply rail feeding the control circuit.
The reviewed parts catalog stays unchanged. Explicit profile overrides
take precedence over these estimates.

## Sources and assumptions

* [TI TPS6293x, SLUSEA4D](https://www.ti.com/lit/ds/symlink/tps62932.pdf),
  electrical characteristics pp. 6–7 and section 9.4.3. Typical PFM
  threshold is 530 mA for TPS62932 and 750 mA for TPS62933. Use the
  12 µA typical nonswitching draw during quiet time. The active portion
  retains M17b bias scenarios. Scale the active fraction by occupied
  packet duration with a minimum of one clock slot, capped at unity.
  Effective threshold includes ramp overshoot. Fit one delay with fixed
  530 mA intercept on M17b 3.1 V TPS62932 transients only. The 32.08 ns
  effective delay captures model and inductance errors together. Transfer
  to TPS62933 and faster clocks is an unverified assumption.
* [TI TPS61088](https://www.ti.com/lit/ds/symlink/tps61088.pdf), electrical
  characteristics. Refer the typical 1 µA VIN and 110 µA VOUT currents
  to their respective rails. These are nonswitching reference values.
  The active PWM model separately includes drive and switching losses.
* [TI TPS55340](https://www.ti.com/lit/ds/symlink/tps55340.pdf), p. 5.
  Use 0.5 mA as the nominal bias and at the lower sensitivity point.
  Switching losses are additional. This is a typical value, not a limit.
* [Analog Devices LTC3119](https://www.analog.com/media/en/technical-documentation/data-sheets/3119fb.pdf),
  p. 7 G17–G19 and p. 15 VCC regulator. With PWM tied high and the
  internal LDO supplied by VIN, account for control and drive together.
  The 1 MHz VCC current plot motivates an estimated 16 nC per cycle
  with 8–24 nC scenarios. Linear frequency scaling is an assumption.
  There is no measured accuracy claim for that estimate. Do not use the
  31 µA sleep current for PWM. Setting manual gate energy or bias
  overrides requires accounting for the combined drive convention.

Timing and conduction can be checked numerically. The vendor model does
not characterize all bias consumption. Core, gate and switched-node
energy remain uncertain. Thermal and control axes retain M17b scope.

## Reproduction

Use the [M17b environment](../../../tools/research/converter/README.md)
and a fresh OUT folder. VENDOR denotes the original TPS62932 transient
library verified against its catalog hash. Commands below run from the
converter research directory. Only pass --short when reproducing the
high-line fallback.

```sh
python freeze17c.py OUT
python study17c.py OUT
python vendor17c.py OUT VENDOR --short
python rank17c.py OUT
python study17c.py OUT --stages
python check17b.py OUT 2
python confirm17b.py OUT
python summary17c.py OUT
python -m unittest test_light17c test_profile17b
```

The buck cohort consists of 112 independent starts for each of two
frozen seeds. The rated field solution is shared by M17b and M17c
scoring. Cold direct controls include both leaders, three best new
candidates and six seeded random samples per batch after deduplication.
The other two topologies use joint placement and routing with the new
cycle objective, with one independent assignment per distinct verified
copper pattern. The SPICE decks share field parameters and switches.
Reported direction and frontier tests apply only to the sampled axes
and cohorts. Wall times include concurrency with other workloads.

## Holdout results

The 500 kHz vendor TPS62932 control used a 20 pF node and the same effective
5.264 µH inductor for the transient and analytical predictions. At 9, 12
and 15 V in, 3 V out and 0.1 W, mean absolute peak-current error fell from
30.06 to 4.79 mA and pulse-rate error from 11.85 to 4.01 kHz. Count
inductor-current pulses in 140 µs windows. At 15 V the 320 µs transient
stopped at 275.5 µs and a tighter-step retry timed out. A separate run
used 120–260 µs there. The other runs used 180–320 µs. One count
corresponds to 7.14 kHz, so avoid reading these rates as precise.
The 9 V case showed 1.87 mV half-window voltage drift. No input-energy
accuracy claim follows from this short test.

The 224 routed buck designs produced 221 eligible solutions. Three
geometry extractions failed while searching for a convex corner. Among
20 direct controls all 630 signed comparisons and 14/14 frontier members
agreed. The model revision reversed 1,358 of 12,100 cycle-loss comparisons
within the two batches. Both leaders changed from TPS62932 to TPS62933.
Under the updated assumptions their cycle-loss advantage over the old
leaders was 1.43 and 1.61 mW. A higher packet threshold can reduce the
number of commutations while raising RMS current. This trade-off depends
on uncalibrated per-event energy. The vendor transient is for TPS62932,
so do not treat either TPS62933 winner as vendor-verified.

The 58 boost and 34 crossing patterns produced 220 switching traces.
Reduced versus full cycle loss, ripple and temperature agreed in all
6,642 directional comparisons with 12/12 sampled frontier members.
Full versus SPICE conduction, ripple and peak current agreed in all
6,642 comparisons with 6/6 frontier members. Maximum conduction difference
was 122 µW. The reduced stage solver took 3.95 times less compute for
the electrical solves, or a 1.18 times overall speedup with common setup.
These checks do not independently validate control, bias or gate losses.
See [archived controls and assumptions](converter-m17c-evidence.json).
