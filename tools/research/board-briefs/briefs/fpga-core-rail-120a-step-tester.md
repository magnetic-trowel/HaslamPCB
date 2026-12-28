# 0.8 V, 120 A core supply with a built-in load step

We are designing an accelerator card around a large FPGA, and its core supply is the part I trust least. Before we commit it to a fourteen-layer board I need an instrument that answers one question: does this regulator, with this capacitor bank, hold the rail when the logic wakes up? The board is that regulator, plus the means to hit it with a known current step and see the truth on an oscilloscope. It lives on a lab bench with a fan blowing across it.

**The rail.** 0.80 V nominal, adjustable over PMBus from 0.72 to 0.88 V, 120 A continuous at 25 °C ambient. At the load point it must stay within 3 % of the setpoint through everything at once: DC error, ripple, and a 60 A step in either direction, say 40 to 100 A and back. That is 24 mV either side of the setting. Spread over 60 A, regulator, copper and capacitors together must look like less than 0.4 milliohm, and nearer 0.3 once the static errors have had their share. I expect load release to be the harder direction, since at 0.8 V there is little voltage to pull the inductor current down.

**Input.** A 12 V bench supply, 10.8 to 13.2 V, on a metre of cable. Expect 8 to 10.5 A at full load and about 5 A of sudden change during a step. Survive reversed leads.

**The load area.** Lay out a 45 x 45 mm region that stands in for the FPGA: ceramics where the package would have them, bulk capacitors around it. All specifications apply at its centre. The steady part of the load is an external electronic load on heavy lugs, so the 120 A must leave the board without the lugs or their copper disturbing the measurement.

**The stepper.** Inside the load area, it switches 60 A on and off in under 1 µs, adjustable from about 20 A. It fires from an on-board repetitive source or an external 3.3 V trigger. Pulses of 50 µs at 1 kHz are plenty, which averages under 3 W in the load. A stuck trigger must not be able to cook it: 60 A held on is 48 W. At this voltage a few nanohenries in the step path is enough to spoil the edge.

**Measurements.** Coaxial connectors for rail voltage at the load centre and for the actual step current, both usable to 50 MHz. The step's magnetic field is centimetres from a signal where 1 mV matters. We also want to measure loop gain with a frequency response analyser.

**Control.** A PMBus header at 3.3 V logic for our USB adapter: voltage setting, current, temperature and faults. Enable switch, power-good LED. The regulator must start with safe settings even when nothing is plugged into that header.

Every 0.1 milliohm carrying the full current costs 12 mV, half the allowance, and about 1.4 W. Plan on 12 to 17 W of loss in the regulator.

Number of phases, integrated converters or a controller with power stages, switching frequency and the capacitor mix are yours. If you want the output to droop deliberately with load, propose it, but the 3 % window still applies. Six layers and heavier copper are acceptable. Please supply the calculated impedance against frequency, to compare with what we measure.
