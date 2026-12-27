# Four 0-10 V damper outputs for a Raspberry Pi, powered from 24 VAC

A Pi in our plant room works out how much air each of four zones needs. This HAT turns that into four 0-10 V signals for the damper actuators. They run from a 24 VAC transformer in the same panel, so the board's output side should use that supply too. The Pi keeps its own 5 V adapter.

**Connections**

- 24 VAC in, 50 or 60 Hz, two terminals. It sits anywhere from 19 to 30 VAC.
- Four outputs, each a signal and a common terminal. Allow 5 mA per output, as we sometimes parallel actuators. Cable runs are up to 30 m, beside mains wiring.
- The Pi's 40-pin header. Standard HAT outline, with an ID EEPROM to the HAT+ specification, and clearance for a Pi 5 with its cooler.

**Performance**

- Within 50 mV of the set value at our terminals, 0 to 50 °C, without calibration on site.
- No visible hunting: ripple and noise below 20 mV.

**When the Pi dies**

- Each output has its own safe value of 0, 5 or 10 V, set on the board by a jumper or switch.
- All outputs go to their safe values if the Pi crashes, reboots, loses power or stops talking for 10 seconds. A frozen program that leaves its pins in some fixed state counts as dead.
- The same applies from the moment 24 V arrives until our software takes charge.

**What has bitten us before**

- In these actuators the signal common *is* one leg of the 24 VAC, and all four share the transformer. An earlier board with an ordinary bridge rectifier shorted the transformer through its own diodes as soon as an actuator was connected.
- That leg may also be earthed in the panel, while the Pi is earthed through its network cable or a monitor. We want no electrical connection between the Pi and the 24 V side.
- Electricians swap wires. 24 VAC landing on any output, or the two supply wires reversed, must never damage the HAT or the Pi.

Please add a light for "safe values active". How the Pi talks to the outputs is yours to decide.
