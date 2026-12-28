# Eight-channel vibrating-wire logger with LoRa, for boreholes and embankments

## Why we need it

The wireless loggers we rent for vibrating-wire sensors work well, but the price per channel rules them out on small jobs. The sensors are piezometers and strain gauges in dams, cuttings and tunnels: a steel wire inside is plucked electrically, rings at a pitch set by its tension, and we read the pitch. We want our own logger: eight sensors on one box, read hourly, reporting by radio, left alone for five years.

## The sensors

Each sensor arrives on a shielded four-core cable, up to 500 m long, much of it buried. One pair goes to the coil and the other to a thermistor inside the sensor. The coil is about 180 ohms, the thermistor 3 kilohms at 25 °C, and the cable adds roughly 50 ohms per kilometre in each conductor. A few older gauges have coils nearer 100 ohms.

To take a reading, the logger sends a sine sweep of about ±5 V into the coil, covering a band we choose for each sensor between 400 and 6000 Hz, for half a second or so. Then it stops and listens on the same two wires. What comes back is a tone of a few millivolts from a good sensor, tens of microvolts from a tired one on a long cable, fading over about a second.

We need the frequency repeatable to 0.01 Hz on a healthy sensor, and right to 0.01 % of reading over the full temperature range and the life of the box. Thermistor readings within 0.5 °C are enough, given that we enter the cable length. We also want signal strength and some measure of noise with each reading, so a broken cable, a shorted coil or a dying sensor is reported as a fault and not logged as a pressure. A barometer on the board is needed to correct the piezometers.

## Radio, processor and service access

LoRaWAN, for both the European 868 MHz and the US 915 MHz bands from one design, with a 50 ohm connector for an antenna on the outside of the box. Uplinks once an hour, and we have to assume the slowest data rate at some sites. The processor is your choice; it must generate the sweep and work out the pitch from about one second of samples per sensor. Give it non-volatile memory for at least two years of hourly readings, a clock that survives a battery change, a USB-C port for setup and download, and a button with an LED so the installer can test each channel on site.

## Power

Four C-size 3.6 V lithium thionyl chloride cells in holders on the board, changed by a technician in the field. No solar. These cells dislike pulses, sag when cold and after long idle spells, and must never be charged, by USB or by each other. By our estimate a full hourly scan plus transmission costs about 0.3 mAh, so to keep a decent margin over five years the box should draw no more than 20 µA or so between scans, with every measuring circuit truly off.

## What has gone wrong before

- The front end drives volts and then has to hear microvolts moments later. In our first trial the amplifier was still recovering when the best part of the ring had gone.
- The sites have pumps on variable-speed drives. Long cables pick up mains and its harmonics, which fall right in our band, mostly as the same voltage on both wires.
- Lightning. We don't expect to survive a direct hit, but surges of 1 kV between any core and earth from nearby strikes are routine, and one struck cable must not take out the other seven channels. The box has an earth stud and the shields end there. Whatever protects an input also sits across a very small signal for its whole life, so its leakage and mismatch count, wet and at 60 °C.
- Our second trial could hear its own power converter. The measurement matters more than efficiency for the second or two that we are listening.
- Channel-to-channel coupling: an idle sensor answering a neighbour's sweep looks like a perfectly good reading.

## Mechanical

The enclosure is a die-cast aluminium box, sealed except for a breather membrane that lets the barometer follow the outside air, and the board must stay within 220 x 140 mm, cells included. Sensor cables come through glands along one long side to pluggable screw terminals, five ways per sensor including the shield. Antenna and USB belong on the opposite side, away from wet hands and surge current. It works from -30 to +60 °C, with condensation likely when someone opens it in the rain.

How you multiplex, drive, amplify and protect the channels is open, as is whether the radio is a chip or a certified module. Gateway, server software and in-cable surge arrestors are outside this job.
