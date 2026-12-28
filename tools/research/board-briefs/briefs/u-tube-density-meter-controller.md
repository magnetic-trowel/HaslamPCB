# Density meter controller: vibrating glass U-tube, optical pickup, Peltier block

This is the controller for a benchtop density meter used by small distilleries and breweries. A 1 ml sample fills a borosilicate U-tube; density follows from the square of its vibration period. Target 0.0001 g/cm³ accuracy, 0.00002 repeatability, after an air and water calibration. Result within 3 minutes of filling.

**Tube.** Resonance about 320 Hz with water, higher with air. Plan for 280 to 450 Hz. Q around 1000 with water, much lower with syrupy samples. The scale is roughly 17 ppm of period per 0.0001 g/cm³.

**Drive.** Piezo element on the tube mount, about 10 nF, up to 20 V peak to peak, amplitude adjustable. The loop must start by itself on any fill and hold a constant small amplitude. Firmware must also be able to cut the drive and record the ring-down (about 1 s time constant with water), since damping is used for the viscosity correction and to flag bubbles.

**Pickup.** Infrared LED and photodiode either side of the tube, on a 15 cm cable shared with the piezo wires. The vibration is a small modulation on a much larger steady photocurrent, about 1 % of 20 µA.

**Phase.** Any phase error between tube motion and drive pulls the tube off its natural frequency. At Q = 1000, one degree costs about 9 ppm, half the error budget. Piezo voltage leaking into the pickup has the same effect, and it changes with amplitude, so calibration does not remove it. Whether to measure while driven or during free decay is open.

**Temperature.** The block runs at a set point between 15 and 25 °C using a 12 V, 3 A Peltier, heating and cooling. Stability 0.005 °C over a measurement, absolute accuracy 0.03 °C. Sensor is a four-wire PT100 in the block, 20 cm cable. A second PT100 sits on the heatsink; 0.5 °C is enough there.

**Shared board.** The Peltier current is amps, bidirectional and continuously adjusted, while the temperature reading needs millikelvin resolution and the pickup sees nanoamps of ripple as phase noise. Slow on/off control of the Peltier shows up in the density. Whether its drive is switching or linear is open, but there is no room for a large extra heatsink.

**Safety.** Samples contain ethanol. If the block passes 50 °C the Peltier must lose power in hardware, independent of firmware.

**Timebase.** Calibrations are kept for weeks, so the clock that times the period must stay within 1 ppm from 15 to 35 °C ambient.

**Interfaces.**
- 12 V DC barrel input, 5 A adapter. Reverse-polarity protected.
- 12 V fan for the heatsink, 200 mA, speed controlled.
- USB-C, device only, for results and firmware. The adapter powers the unit, not USB.
- Header for a small SPI display and a rotary encoder with push switch.

**Mechanical.** Mounts beside the cell block in the instrument base, 100 x 80 mm maximum. Cell connections on one short edge; power, USB and fan on the opposite one. Tall parts up to 25 mm are acceptable.

**Not included.** Tube, optics, block and display are ours. No pump, no battery, no wireless.
