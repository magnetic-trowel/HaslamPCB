# Isolated desktop source-measure unit, ±20 V, 10 nA to 200 mA

**Interfaces**

- Host: USB-C, data only, instrument commands over a virtual serial port. The host PC is earthed; the measuring side must float, rated to ±60 V from PC ground.
- Power: 24 V DC, 2 A desktop adapter. The measuring side must float from this as well.
- Device under test: force and sense for the high side, force and sense for the low side, plus a driven guard. High-side force and sense go to two panel triaxial jacks on short internal leads; the low side and guard go to 4 mm sockets.
- Panel: output button, "live" lamp, "clamped" lamp.
- One interlock input, contact closure. Open means output off, regardless of firmware.

**Limits**

- Four quadrants: ±20 V at up to ±200 mA, sourcing or sinking.
- Current ranges in decades from 10 nA to 10 mA, then a single 200 mA top range. Voltage ranges 2 V and 20 V.
- Accuracy after calibration: 0.05 % of range for voltage and for 1 µA to 10 mA; 0.1 % at 100 nA and 200 mA; 0.5 % at 10 nA, with 1 pA resolution when read slowly.
- Readings: 10 per second with mains hum rejected, plus a coarser mode of about 1000 per second for sweeps.

This unit goes into a small component-test bench I put together for repair shops and university labs. Commercial instruments start around $4,000 a channel and most transistor work needs two, so these must be affordable in pairs. Two units will often share one device, hence the isolation. Switching noise pushed across the barrier flows out through the device under test.

It forces voltage and measures current, or the reverse. Either way the other quantity is bounded by separate positive and negative clamps, set by the user and enforced in analog hardware. A shorted device must never see more than its clamp for longer than about 50 µs on the 1 mA range and above. Handover between regulating and clamping has to be clean in both directions, with no latch-up and no oscillation, into anything from a bare lead to 1 µF. Slow is fine into large capacitors on the bottom ranges.

The hard part is range switching. The element that carries 200 mA on the top range is still connected, switched off, when the instrument is trying to resolve picoamps, and its leakage lands directly in the reading and doubles about every ten degrees. Board insulation counts too: 200 GΩ at 20 V is already 1 % of the lowest range. Changing range with the output on must not kick the device by more than 50 mV into a 1 kΩ load, and must never break the current path.

Sinking full current at 20 V can put close to 9 W into the output stage, indefinitely. The current-sense parts and voltage reference are on the same board and must not follow it. A quiet fan is allowed.

The board slides into an extruded aluminium case for a 160 x 100 mm card, with measurement connectors at one short end and USB and power at the other. Used at 15 to 35 °C. The input must survive ±30 V applied from outside, powered or not, on any range.

Processor, converters, range-switch technology and amplifier arrangement are open. Calibration will be done through software against a 6½-digit meter, constants stored on board, no trimmers. No display, no pulse mode.
