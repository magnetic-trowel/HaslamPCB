# Leaf-clip fluorometer for stress screening in the field

A handheld instrument for a plant breeding group. A technician clips it on a leaf and reads photosynthetic yield, which falls under drought, cold or herbicide days before the leaf changes colour. About 300 leaves a day, by hand, in open fields.

**Measurement**
- Weak light pulses of 1 to 3 µs excite the leaf. Only the fluorescence they cause, beyond 700 nm, is the signal.
- Dark-adapted leaf, clip shuttered: the minimum level F0, then the maximum Fm during a 0.8 s saturating flash. The result is (Fm - F0)/Fm, about 0.8 when healthy, repeatable to 0.01.
- Same yield measurement in daylight with the clip open, up to full sun.
- Before the flash, the probe pulses must average below 0.2 µmol/m²/s at the leaf, or they disturb F0. During it they can come at 10 kHz or faster.

**Light**
- Saturating flash: 6000 µmol/m²/s, blue or red, over a 1 cm² spot. I estimate 1 A of LED current.
- Flash level steady within 2 % after the first 50 ms, on a half-empty battery too.

**What makes it hard**
- In sun the photodiode carries around 100 µA of steady current. The pulses we want can be under 0.5 µA.
- The flash LED sits a centimetre or two from that photodiode and switches on mid-measurement. The amplifier must be reading correctly again within 10 ms.
- If a probe pulse makes the flash current dip even slightly, the leaf answers in step with it. Averaging will not remove that error.

**Electrical and mechanical**
- One protected 18650 cell, charged over USB-C, which also downloads the readings. A full day per charge.
- Small display, trigger button, storage for 2000 time-stamped readings.
- LEDs and photodiode are on this board, at the clip end, facing the leaf from the same side through filters we supply. The leaf lies about 1 cm away. Board no wider than 35 mm there.
- 0 to 45 °C, dew, dusty hands.

Processor, LED types, detector and the sampling scheme are yours to pick. The clip, shutter, optics and calibration standards are ours.
