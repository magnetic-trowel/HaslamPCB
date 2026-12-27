# Three-frequency metal detector electronics for wet sand and iron-rich fields

Wet salt sand and red soil defeat the detectors our recovery group uses to search beaches and ploughed fields for lost rings and old coins. They work on one frequency at a time. On the sand they chatter until you turn them down so far that they miss things, and on the soil inland every hot rock sounds like a coin. They also drift: set the ground balance in a warm van, walk out into the wind, and ten minutes later a ring reads as foil. I want one board that transmits three frequencies at the same time, looks at the phase of all three, and still means the same thing an hour later.

**The coil.** We already have the search heads: a waterproof double-D with separate transmit and receive windings, on a 1.2 m cable with a five-pin screw-locking circular connector (two per winding, one shield). The transmit winding is about 300 µH and 1.2 ohms with the cable. The receive winding is about 1.5 mH and 15 ohms, roughly balanced so that it picks up little directly from the transmitter. "Little" means up to 10 mV at the worst tone, and it wanders as the head flexes and warms.

**Transmit.** Roughly 5, 15 and 40 kHz, all continuous, with peak coil currents near 0.5 A, 0.1 A and 0.04 A respectively. The exact frequencies should be adjustable by several percent, to dodge interference and because a distorted 5 kHz tone puts its third harmonic right on top of 15 kHz. The coil hands most of its energy back every cycle, so I don't want a driver that turns it into heat. Field strength must not sag as the battery runs down.

**Receive.** A small ring at depth is around a microvolt at exactly the frequencies we are transmitting, so no filter will separate it from our own leakage. Noise referred to the receive winding should be under 20 nV RMS in a 10 Hz bandwidth at each tone, with the transmitter running. The input has to take 50 mV peak from wet sand or a buried horseshoe without clipping, and recover within 50 ms if something bigger does overload it.

Phase is what tells a coin from foil. A tenth of a degree on a 10 mV residual looks like 17 µV of false signal, far larger than the ring. The measured phase between actual coil current and received voltage should therefore hold to 0.1 degree at 40 kHz, which is only 7 ns, from -5 to 45 °C and across the whole battery range.

**Processing and controls.** A microcontroller with hardware floating point does the demodulation, ground tracking and target identity in firmware; I would like an ARM Cortex-M because our programmer knows them. It drives:

- a small monochrome SPI display with backlight, on a flat cable
- five buttons
- 32 ohm wired headphones on a 6.3 mm panel jack, loud enough to hear over surf, with a tone that follows the target strength within 50 ms
- a USB-C port for charging, firmware and streaming raw channel data to a laptop

Bluetooth headphones are out: the delay makes pinpointing hopeless, and I don't want a radio in the box.

**Power.** Two 18650 cells in series, 3.4 Ah, so 6.0 to 8.4 V. It has to run 10 hours at moderate volume with some left for a cold morning, which allows about 1.8 W on average from the pack. Charging from an ordinary 5 V USB supply can take all night. Cells must be protected and kept balanced, and the detector need not work while charging. Every switching converter on the board is a transmitter as far as the receive coil is concerned. On the old machine you could hear the backlight supply, and turning the headphones up moved the target number.

**Box and abuse.** It rides in a sealed plastic box on the rod under the operator's forearm, with salt air, spray, knocks and vibration. The board can be up to 130 x 75 mm. Coil and headphone connectors are on the end facing the ground, USB behind a rubber plug at the other end, and the battery holder is off the board on a cable. The coil lead gets unplugged with the power on and gets water in it, so an open, shorted or half-connected coil must be reported and must not break the driver.

What I need from you is the electronics. The driver type, converters, gain plan, charger and processor are yours to choose. The heads, box and detection firmware are ours, but leave a header for programming and somewhere sensible to probe the drive current and each receive stage. Four layers is fine. If you have to trade something away, give up transmit power before phase stability.
