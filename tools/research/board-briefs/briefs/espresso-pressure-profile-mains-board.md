# Mains control board for a single-boiler espresso machine

**Purpose.** Adding pressure profiling to a refurbished home espresso machine currently takes a development board, a hobby dimmer, a relay module and a lot of hand-crimped mains wire. We want one board that replaces all of it and can be fitted by a technician in half an hour. First batch is 50.

**Supply.** 230 V, 50 Hz, 207 to 253 V, from the machine's earthed inlet, already fused at 10 A. The board makes its own low-voltage supplies.

**Loads, all at mains voltage**

| Load | Rating | Control |
|---|---|---|
| Boiler element | 1.4 kW resistive | proportional, 93 °C brewing, about 145 °C steam |
| Vibratory pump | 48 W, built-in series diode | 0 to 100 % flow |
| Three-way valve | 12 W solenoid | on/off |

The pump takes current only in alternate half cycles, being a coil behind a diode. Firmware will both skip strokes and shorten them, so the hardware must let us fire at any chosen point in the cycle. The boiler should switch in whole cycles, spread out to keep flicker in the kitchen lights down. Both depend on the same mains timing signal, and on our prototype the valve switching off produced false timing edges that made the pump stutter. We need timing repeatable to 100 µs with the valve operating.

**Sensors and controls**
- Pressure transducer in the brew line, 0 to 16 bar, 0.5 to 4.5 V on a 5 V supply. We regulate at 100 readings a second and want 0.05 bar resolution.
- PT1000 clamped to the boiler, two wires, 0.5 °C accuracy after calibration.
- Brew and steam switches, converted to dry contacts.
- Display on a four-pin lead: 5 V at up to 500 mA, and a 3.3 V serial port at 115200 baud.
- USB for service, which a technician may plug into a laptop while the machine is live.

The transducer body and boiler are bonded to protective earth. All of these connections, and the USB port, must be safe to touch: reinforced insulation from mains to IEC 60335-1, assuming pollution degree 3.

**Failure behaviour.** A triac normally fails short, and a boiler stuck on is the accident we care about. A second temperature sensor must open the boiler circuit with a separate switching element at about 165 °C, latched until power is removed, without relying on the microcontroller or its firmware. A firmware hang must also leave the boiler and pump off. The original thermal fuse stays as the last resort.

**Processor.** STM32 family; our firmware is already there.

**Mechanical.** The cavity takes a board of 120 x 90 mm with 35 mm of height above it. Mains wires arrive on 6.3 mm push-on terminals along one long edge; sensors, display and USB sit on the opposite edge. Air beside the boiler reaches 70 °C, which rules out many small encapsulated supplies at their full rating. If the boiler switch is a triac it will dissipate 6 to 7 W. There is a flat, earthed steel panel along one short edge that may be used as a heatsink. The board will be conformally coated apart from terminals.

**Your decisions.** Switching devices, isolation method, low-voltage supply, interference suppression and how the safety cutout is built. Please leave room for a mains filter that can be populated or bridged. Wi-Fi, scales and 120 V versions are out of scope.
