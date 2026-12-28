# Unattended 10 GHz beacon for a hilltop mast

Our microwave group (all licensed) is replacing a home-made beacon that other amateurs use to align dishes, check receivers and notice rain scatter. The new one has to sit in a box on a mast for five years, and be exactly where people expect to find it. One board, from GPS antenna and DC input to a 10 GHz SMA.

**Signal**
- 10368.820 MHz for the carrier and the lowest data tone, within 50 Hz whenever GPS is locked. That is 5 parts in 10⁹.
- 100 mW at the output connector is the aim; 50 mW is the least we'd accept, over the whole temperature range. The antenna is ours: a slotted waveguide, 50 ohm feed.
- The cycle repeats every two minutes: a JT4G message, a Morse callsign, then plain carrier. JT4G is four tones 315 Hz apart at 4.375 symbols per second, lasting 47 seconds and starting one second after a UTC minute, give or take 0.2 s.
- No clicks or wandering when the tone changes. Phase noise of -70 dBc/Hz or better at 1 kHz offset, so the note sounds clean.
- Every unwanted output at least 50 dB below the carrier, harmonics of the final frequency excepted (40 dB).

**Frequency generation**
- The traditional recipe is a synthesizer near 1152.09 MHz, multiplied by nine, with the ninth harmonic picked out by filters. We know how to tune that kind of chain, but we aren't tied to it, or to those stage frequencies.
- If you do multiply, everything on the synthesizer grows with it: times nine adds 19 dB to noise and spurs, and the tone spacing shrinks to 35 Hz at the source.
- The eighth and tenth harmonics sit only 1152 MHz either side of the wanted one. Filters may be printed, bought, or copper pipe caps with brass tuning screws. We'll solder and tune the caps by hand, but they must still be on frequency in January.
- We need a way to check each RF stage with a power meter while tuning.

**Keeping time**
- GPS on an SMA with bias for an active antenna, up to 10 m of coax.
- If GPS drops out, stay within 1 kHz for 24 hours, then go silent. Off is better than wrong.

**Power and control**
- 11 to 15 V DC from a battery-backed supply shared with a radio link, 10 W maximum. The feed picks up lightning-season transients.
- An isolated input lets the site keeper shut off the transmitter with a contact closure, independent of firmware. Our licence requires it.
- USB for loading the message and firmware. Report lock, output level and board temperature there, and show lock and transmit on LEDs.

**Housing**
- Sealed diecast box, -20 to +50 °C outside and warmer inside, no fan. Heat leaves through the box wall.
- 10 GHz output on one short side; GPS, power and control on the opposite one.

**Concerns**
- The old beacon warbled: converter ripple reached the oscillator tuning and came out as sidebands at 10 GHz. It also shifted every time the transmitter keyed, because the output stage warmed the reference.
- Laminate is your call. Ordinary board material is lossy and variable at this frequency, so show us that the output power survives it, or pay for something better.
