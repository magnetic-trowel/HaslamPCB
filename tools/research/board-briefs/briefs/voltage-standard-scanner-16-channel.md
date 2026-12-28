# 16-channel two-pole scanner for voltage and resistance standards

A calibration lab needs to step a set of 10 V references and standard resistors past one 8.5-digit meter, unattended, for months. The board sits in a foam-lined aluminium box at 23 °C. Success is a switch that adds no more than 0.01 ppm to a 10 V comparison, or 0.1 ppm at 10 kohm, our highest resistor.

**Switching**
- 16 inputs, two poles each (HI and LO), every one connectable to output bus A, bus B or neither.
- Either bus can be polarity-reversed under program control.
- Signals up to 30 V DC and 100 mA.
- A four-wire resistor uses two inputs, one on each bus.

**Error budget**
- Residual thermal voltage, HI against LO through any path: under 100 nV within 5 s of a relay operating, repeatable to 30 nV. Reversing the bus does not remove what the input contacts add.
- Insulation between any two open signal conductors: at least 10¹¹ ohm at 50 % humidity.
- No measurable continuous heat near the contacts. Average dissipation on the whole board: under 0.5 W.

**Protecting the standards**
- Two inputs on one bus shorts two references together, which can shift them for weeks. No software crash, reset or mid-switch power cut may cause it.
- Relays do weld and stick. The board must find a contact that failed to open before it closes the next one, then refuse and report. The check may not load or disturb a standard.
- At power-up, assume the relays could be in any state.

**Control and power**
- USB-C to the lab PC for power (5 V, 500 mA) and simple text commands.
- The PC's ground must not reach the signal side, and USB noise must not appear on the buses.
- A trigger input that steps a stored sequence and a "settled" output for the meter, 5 V logic, isolated from the signals.

**Mechanical**
- Bare copper wires clamp straight to the board, inputs along one long edge, the two buses at an end. No plated-brass jacks in the path.
- Maximum 240 x 150 mm, with room for a flat lid over the relays to even out temperature.

Relay type, drive and contact-checking schemes are open.
