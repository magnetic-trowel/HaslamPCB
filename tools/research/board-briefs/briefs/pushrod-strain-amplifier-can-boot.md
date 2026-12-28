# Pushrod strain amplifier that pots inside a connector boot

Hi,

The full-bridge strain gauges glued to our race car's suspension pushrods are fine; the metre of millivolt wiring to the logger is not. The commercial CAN amplifiers we've tried are 22 mm wide. We'd like one that vanishes into the heat-shrink boot behind a small circular connector.

**The board**

9 mm wide, 38 mm long at most, 5 mm thick including parts on both sides. Wires solder on: four to the gauge at one end, four to the car at the other. After that it is potted for good, so please give us pads for programming and test beforehand.

**Gauge side**

350 Ω full bridge on 100 to 250 mm of twisted wire. Full load gives about 1 mV per volt of excitation, either sign, so roughly ±3 mV on a 3 V-class supply. We need at least 500 samples/s with noise under 0.5 µV RMS at that rate, and zero drift below 5 µV between 20 and 100 °C.

**Car side**

Nominal 12 V: 9 to 16 V running, dips to 6 V, alternator and ignition spikes, and the occasional reversed battery in the paddock. CAN at 1 Mbit/s, one frame per sample, with calibrated load and board temperature. It's a drop on an existing bus, so no termination. Zero, gain, CAN ID and firmware updates must all work over CAN.

**What worries me**

Heat, first. It sits near a brake in 100 °C air, and a potted sleeve this size rises about 25 °C for every 0.2 W inside it. Dropping 14 V linearly at 30 mA would push the parts past 125 °C.

Then the obvious fix, a switching supply, ends up millimetres from a signal we want to resolve below a microvolt. The CAN driver is just as close.

Last, every joint between unlike metals is a small thermocouple. If one bridge input runs a degree warmer than the other, we'll read that as load.

Converter, processor, excitation scheme and supply are your call. We'll do the potting, the connector and the logger setup. Four layers is fine, and so is six if the width demands it.

Cheers
