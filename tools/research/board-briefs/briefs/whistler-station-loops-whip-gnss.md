# VLF natural-radio field receiver: two loops, one whip, GNSS time

**Purpose.** Unattended year-round recording of whistlers, sferics and sudden ionospheric disturbances at volunteer stations. Receiver sits in a sealed box at the base of the antenna mast, in a field, 50 m from a building with a PC. One site visit per year. Three simultaneous channels are needed because direction finding uses both loops and the vertical electric field resolves the 180-degree ambiguity.

**Band.** 300 Hz to 46 kHz. The top end covers the naval transmitters used for flare monitoring. 96 kS/s is not enough once the anti-alias filter is allowed for. Use 192 kS/s, 24 bit, all three channels sampled together.

**Antennas**

| Input | Source | Notes |
|---|---|---|
| Loop N-S, loop E-W | 1 Ω in series with 1 mH, each | 12 turns, 1.7 m² triangle, balanced, 2 m lead |
| E-probe | 1.5 m whip, roughly 20 pF | base insulator bolts to the box, lead under 100 mm |
| GNSS | active patch, 3 m coax, 50 Ω | 3.3 V antenna feed, must survive a short |

**Magnetic channels**
- Total noise, loop included: 0.5 fT/√Hz or better at 10 kHz, 5 fT/√Hz at 1 kHz. At 10 kHz, 1 fT is about 1.3 nV from the loop.
- No clipping with a 2 nT peak sferic on top of 100 nT rms of 50 or 60 Hz. 50 Hz itself need not be recorded, but its harmonics fall in band and must not mix with anything.
- The two channels matched, or stable enough to be calibrated, to 1 % and 1 degree over temperature. Bearings depend on it.

**Electric channel**
- 1 µV/m per √Hz or better, 1 to 30 kHz.
- Linear with 1 V/m rms of mains field present.
- Must recover on its own from charged rain, snow and nearby lightning. Leakage at the input will rise in wet weather, and the low-frequency response should not collapse when it does.

**Timing.** Every sample must be traceable to UTC within 1 µs. That has to hold whatever the processor is busy with. If satellites are lost, keep recording and flag the data. Drift under 10 µs over a 10 minute outage would be good.

**Link and power.** One outdoor Cat5e cable, 50 m, carries both:
- two pairs for 100BASE-TX. Payload is about 14 Mbit/s before overhead, streamed over UDP or TCP;
- two pairs for DC, from a linear 12 V supply or a battery in the building. Allow 9 to 15 V at the board, after cable drop.

Total consumption 3 W maximum, GNSS antenna included. The supply must be galvanically isolated on the receiver board; 500 V functional isolation is sufficient. The mast has its own ground stake, and any DC or audio-frequency path back to the building earth puts mains current through the reference of the E-probe. Capacitance across the barrier matters for the same reason. Surge protection on every conductor that leaves the box. A direct strike is out of scope.

**Processing.** One microcontroller of the designer's choice with an Ethernet MAC and enough RAM to ride out a 200 ms network stall. Tasks: move samples, capture the timing pulse, read GNSS messages, report supply voltage and box temperature. No filtering or detection on the board; the PC does that. Firmware update over Ethernet, plus a debug header. A calibration tone, injected into all three front ends on command, is wanted so that gain and phase can be checked without a visit.

**Self-noise is the main risk.** The loops are a metre or two from this board and respond to femtotesla. Input transformers, if used, are magnetic sensors as well. The isolated converter, the Ethernet, the once-per-second activity of the GNSS receiver and any periodic processor load can all appear as lines in the spectrum. Our previous station recorded its own power converter for a whole winter. Requirements:
- with the loops connected and 2 m away, no self-generated line above 5 fT equivalent between 300 Hz and 46 kHz;
- that holds at any load the board can present to its supplies, and includes anything the ADC folds down into the band.

**Environment.** -30 to +50 °C, condensing at times. Box is polycarbonate, so it provides no shielding. A local screen over part of the board is acceptable.

**Mechanical.** Board up to 160 x 100 mm. Loop terminals and the whip stud wire on one short side; Ethernet/power and GNSS on the opposite short side. Mounting holes at the corners.

**Open.** Step-up transformer or direct low-noise input stage, current or voltage sensing of the loops, ADC, clock source and how it is steered or merely measured, isolation scheme, and board partitioning. Four layers expected; no more without a reason. Antennas, box, cable and PC software are ours.
