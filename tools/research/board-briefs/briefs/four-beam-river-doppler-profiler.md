# Four-beam 1 MHz current profiler for a tethered river float

A small float, towed across a river on a rope during spring melt, has to measure water speed at many depths on the way across. Commercial profilers that do this are far beyond a student team's budget. We have the transducers, the float and people to write the signal processing. We need the board, with at most one respin.

Four 1 MHz piezo discs look down and outward, each tilted 20 degrees from vertical. Near resonance each one is roughly 100 ohms in parallel with 700 pF, on 25 cm of coax. The board fires a coded burst of up to 340 µs on all four at once, then listens to the echo from silt and bubbles. Speed comes from how far the echo's phase turns over about 200 µs. For 1 cm/s of horizontal flow that is only a third of a degree, so we average many pings.

What we want from it:

- Drive of about 200 V peak to peak at each disc, with the phase of every carrier cycle under our control. Ping rate up to 10 per second, with less than 10 % droop across a burst.
- Depths from 0.3 m to 10 m in 25 cm cells. The nearest echo starts arriving about 90 µs after a full-length burst ends, so the receivers must be out of overload and settled by then.
- Echoes run from several millivolts close in to a few microvolts at the bottom of the range, so gain has to change with time during each ping. About 250 kHz of bandwidth around 1 MHz.
- All four channels sampled simultaneously from the same clock that makes the burst, with crosstalk between channels below -50 dB at all gains.
- Complex baseband from every ping stored on a removable card. We estimate 33 GB for an eight-hour day.

The errors that frighten us are the ones that don't average out. Anything on the board that sits at a constant frequency near 1 MHz, such as a converter harmonic or leaking clock, looks like an echo from water moving at one fixed speed. A tone at one percent of the echo can already pull the answer by more than 1 cm/s. Our breadboard's boost converter told us the river had stopped.

Heading and tilt are measured too, heading to 2 degrees after calibration. Transmit parts and battery currents are close by, so tell us if the compass belongs on a short cable. A probe in the hull gives water temperature, needed to 0.5 °C because it sets the speed of sound.

Power is a removable 4S lithium-ion pack, 12 to 16.8 V and about 95 Wh, charged off the board. It must last eight hours. Someone will connect it backwards. A telemetry radio we already own takes 5 V at up to 300 mA and talks 115200 baud at 3.3 V. USB is for setup and firmware, on the bench only.

The board slides into a sealed plastic tube, so it can't be wider than 90 mm or longer than 170 mm, with 25 mm of clearance above it. Transducers connect at one end, battery and radio at the other. The river keeps it between 0 and 25 °C.

Processor or FPGA, transmitter topology and receiver chips are your call. Keep parts under roughly $300 a board.
