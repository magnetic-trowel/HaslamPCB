# Interference recorder for an airfield that keeps losing GPS

Twice this winter the approach at our local airfield lost GPS for a few minutes, and nobody could say whether it was a jammer in a passing van, a faulty transmitter or the receiver itself. My student team has one semester and about 450 euros of parts per unit to build two roof stations that settle the question. A station listens constantly and, when something happens, saves enough raw signal that a radio inspector would accept it as evidence. It only receives.

**How we see it working.** One active antenna covering L1, L2 and L5 feeds everything. A u-blox ZED-F9P watches L1/L2; we have the modules and our software already reads its spectrum and gain reports. A second receiver of your choice covers L1/L5. They report only once a second and hide a lot behind automatic gain, so we also want:

- a power detector that watches the upper band (around 1575 MHz) and the lower band (1165 to 1250 MHz) separately and reacts within 10 ms;
- a tuner and converter that can be pointed at any of the three signals and record 20 MHz of spectrum as I/Q, 8 bits or better. Each capture is 200 ms long and must include the 50 ms before the trigger.

A capture should reach our server within ten seconds.

**The measurement has to stay honest while it is being overloaded.** From the quiet noise floor to 50 dB above it, reported power should be right to 1 dB, and beyond that the station must say it is saturated, not report a smaller number. Transponders at 1030 and 1090 MHz and distance-measuring sets from 960 to 1215 MHz, partly inside our lower band, send hard microsecond pulses; those are not events. Cheap front ends drift with temperature; an outdoor F9P reads higher every night. We want the board to be able to check its own gain against something known, on command.

**Our first prototype jammed itself.** Its Ethernet clock ran at 25 MHz, and its multiples at 1575, 1225 and 1175 MHz land on all three signals. A tiny spur looks like an attack. With the antenna replaced by a 50 ohm load, nothing the board makes may stand more than 1 dB above the noise in five averaged captures at 10 kHz resolution, with the network busy and a capture running.

**Time.** Events are stamped from GNSS, but we care most when GNSS is gone. After an hour without it the stamp should still be within 5 ms.

**Connections and power**

| | |
|---|---|
| Antenna | one 50 ohm coax, 2 m, to a mast antenna with about 35 dB gain; we supply its 5 V, up to 60 mA, up the coax, and it must survive a short |
| Network | 100 Mbit Ethernet over 40 m of outdoor cable |
| Power | the same cable, ordinary 802.3af PoE; please stay under 7 W |
| Service | USB for setup on the bench |

The mast is the highest thing on the hangar. Despite an arrester at the building entry, nearby strikes will put surges on both cables.

The electronics live in a sealed aluminium box below the antenna, from -20 to 45 °C and in full sun. Antenna goes in at one end, network at the other. Four layers, or six if you can show why. Antenna, server and event classification are our job.
