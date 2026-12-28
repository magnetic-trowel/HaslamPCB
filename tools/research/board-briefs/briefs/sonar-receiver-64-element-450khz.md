# 64-element imaging sonar receiver for our survey robot

In the harbour where our university team's underwater vehicle works, the camera sees only brown, so it is getting a forward-looking sonar. We can afford two assembled boards, not five. We need the receiver on one PCB: 64 channels in, pictures out over Ethernet.

The array is a line of 64 piezo elements at 450 kHz, 1.67 mm apart (half a wavelength), so about 107 mm long. It sits in its own potted head outside the pressure tube. All 64 signals arrive inside through a bulkhead at the front, on up to 150 mm of micro-coax or flex, whichever suits your connector. Each element looks like roughly 300 pF, a bit over a kilohm at our frequency, single-ended with its own return. A separate projector does the transmitting, so there is no transmit/receive switch, but the receive elements hear the outgoing ping directly, at up to about a volt, and the channels must have recovered by the time an echo from 1 m returns, 1.3 ms after the key.

What we want from it:

- All 64 elements recorded together on every ping, not scanned in groups.
- Range 1 to 50 m, so about 67 ms of listening per ping, at 10 pings per second.
- At least 128 beams across 120 degrees, formed on the board. The pulse has about 30 kHz of bandwidth.
- Input noise around 3 nV/√Hz or better, in the band around 450 kHz.
- Between 1 m and 50 m a target's echo drops by roughly 80 dB. Split that between time-varying gain and converter range however you like, but all channels must follow the same gain curve.
- Channels matched to within a few degrees of phase after a one-time calibration, and neighbour-to-neighbour crosstalk below -40 dB, connector included.

Beam data is only about 50 Mbit/s, but we also want to record the filtered, decimated signals of all 64 elements for our own processing. That is a bit over 100 Mbit/s, so gigabit. The board generates the transmit key: an isolated output, 5 V level, to a power stage half a metre away, which makes its own 450 kHz pulse while the key is high. The same clock must time the key and the sampling.

Power is the vehicle's 24 V lithium pack: 29.4 V full, 21 V flat, dips to 18 V when the thrusters kick, and it is live when we plug in. We've budgeted 20 W. The tube is aluminium, sealed, 100 mm inside diameter, in water from 2 to 30 °C, and the tube wall is the only place for heat to go. The board can be at most 85 mm wide and 200 mm long, with the array connection at the front end and power, Ethernet and key at the back.

Our worry is self-noise. The faint end of the picture is under a microvolt at the input, and the thruster drives switch at 20 kHz with harmonics well past 450 kHz. Your own regulators and logic will be centimetres from the inputs. Anything that repeats with the ping lands at the same range every time and draws a ring that looks like a real object.

We write FPGA code and are comfortable with the AMD (Xilinx) tools, so prefer that family. Front-end chips, memory, supplies and clocking are your call. We need JTAG, a console and a way to inject a test tone into the inputs.
