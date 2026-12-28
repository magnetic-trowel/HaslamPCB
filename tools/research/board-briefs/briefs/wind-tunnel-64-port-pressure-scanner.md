# 64-channel pressure scanner that rides inside a wind tunnel model

The models for our small student-run tunnel are drilled with 64 pressure taps. We want them all read at once by a board inside the model, so the tubes stay under 300 mm and only one umbilical leaves through the sting.

**Pressures**
- Tunnel speed is 10 to 25 m/s. At 15 m/s the dynamic pressure is only about 135 Pa; at 25 m/s it is 375 Pa, and suction peaks reach three times that.
- Every tap is measured against one common reference, the tunnel static line. Range at least -1500 to +500 Pa.
- After a wind-off zero, each channel should stay within 2 Pa plus 1 % of reading for a 10-minute run. Noise under 0.5 Pa rms in a one-second average.
- Four more channels, spread across the array, all look at the reference line. They show us the drift.

**Sampling**
- All 68 channels at 100 Hz, every channel in a frame taken within 5 ms, plus slower temperatures.
- A 5 V logic pulse from the force balance on a two-pin input marks the frame in progress.
- A channel that stops answering is reported as missing and does not take its neighbours down with it.

**Connections**
- 100 Mbit Ethernet to a laptop, 8 m of cable, streaming frames with a counter.
- 12 V from a bench supply on two separate wires in the same umbilical, 8 m long. Expect 10 to 13 V at the board, live plugging and the odd reversed connection. Under 3 W in total, because the model bay has almost no airflow.
- Firmware will be ours, on an STM32 with an Ethernet interface. SWD on a small header.

**Mechanical**
- The bay takes a board of 160 x 100 mm, with 18 mm of total height including tube fittings.
- Tubes are 1 mm bore silicone. Either the sensors have their own barbs, or we machine an aluminium manifold with a gasket that screws down over the sensor field. In the second case give us a regular grid, enough screw holes to seal it evenly, and nothing else tall under the plate.
- Tubes and manifold on one face. Umbilical connectors on the short edge facing the sting.

**What has gone wrong before**
- Our 8-channel trial drifted 5 Pa in the first minutes, worst at the end beside the regulator and network chip. Sensors in this class move about half a pascal per degree, so a warm corner looks exactly like lift. A uniform, slow temperature across the array matters more to us than a low one.
- Tightening the mounting screws shifted several zeros.
- We considered a valve to zero all channels mid-run, but one valve cannot connect 64 separate tubes to the reference, so leave it out. We zero with the fan stopped.

**Budget and freedom**
- About 500 euro of parts per board, which rules out 25 euro sensors.
- Differential sensors on a shared reference passage, or absolute barometric sensors with the reference channels subtracted, are both acceptable. If you go absolute, remember that the weather moves too and that every tap needs its own sealed port.
- How 68 sensors, most of which offer only one or two bus addresses, are wired and read in time is up to you.
