# House word clock: 10 MHz in, eight BNC outputs

Master clock for a small studio with six to eight digital boxes: converters, a console, a digital reverb, a recorder. Today they are chained one to the next by coax, and every few hours something clicks. This board replaces the chain with one source and one cable per box. It is switched on in the morning and nobody should think about it again until night.

**Rates**

- 44.1, 48, 88.2, 96, 176.4 and 192 kHz, square wave, 50 % duty.
- One family (44.1 or 48) is active at a time. Within the family, outputs 1-4 and outputs 5-8 can sit at different multiples, because the old reverb only takes the base rate.
- All outputs at the same rate have rising edges within 5 ns of each other at the connectors. A slower group lines up with an edge of the faster one, the same way after every power-up.

**Outputs**

- Eight BNCs, 75 ohm source impedance, normal word clock practice: 5 V logic behind 75 ohm, so about 2.5 V into a terminated cable.
- Cables are 1 to 30 m of 75 ohm coax. Some of the equipment has a terminator, some has a switch for one, and some has nothing and doesn't say so in the manual.
- An unterminated, shorted or hot-plugged output must not visibly disturb the other seven. Any output can stay shorted all day.

**Reference input**

- One BNC, 10 MHz, sine or square, 0.5 to 5 V peak to peak, 50 ohm. Ours comes from a GPS-disciplined box in another room, on another mains circuit.
- With no reference, the board runs from its own oscillator, within 2 ppm of nominal from 10 to 40 °C including the first year's ageing.
- If the reference vanishes or goes bad mid-session, the outputs carry on: no missing pulse, no short or long period, no step in phase. When it comes back, the board eases onto it over several seconds. I don't need any fixed phase between the 10 MHz and the audio clocks, only the same frequency on average.
- Changing family is allowed to interrupt the outputs. They should stop cleanly and restart cleanly.

**Clock quality**

- Edge jitter under 20 ps RMS at any output, counted from 10 Hz to 20 kHz, both locked and on the internal oscillator.
- No single tone in that band above 5 ps RMS. A steady tone in the clock turns into sidebands around the music, and it bothers me more than the same amount of noise.

The arithmetic is the awkward part of this job. 10 MHz has no small-number relationship to 44.1 kHz, or to the usual audio master frequencies in that family, so a synthesiser either compares phase very slowly or does something fractional, and both can leave repeating patterns inside the audio band. The clock-multiplier chip that many older designs used has been discontinued. Whether you use one crystal oscillator per family, a modern jitter-cleaning PLL or some mixture is up to you, but please show in the notes where the spurs are expected and what removes them.

The reference cable is the second trap. On a 1 V peak-to-peak sine at 10 MHz, one millivolt of mains hum moves the zero crossing by about 30 ps, more than my whole budget, and the two rooms do not share an earth. The eight output shields go to eight more mains-earthed boxes, so expect current in those too.

**Controls**

- Front edge: a button or small switch for family, one per output group for the multiple, and LEDs for the rate, for "locked", and for "running on internal". The last one should be obvious from across the room.
- Settings survive a power cut, and the unit comes back by itself at the rate it left.
- A microcontroller is fine if you want one. If it crashes or resets, the clocks must not notice. No network, no app.

**Power**

- 12 V DC wall adapter, 9 to 15 V accepted, barrel jack, protected against a reversed plug. The adapters are cheap switchers and noisy.
- With all eight outputs terminated and high together, the drivers take about 0.27 A from their 5 V supply, and that current switches at the sample rate, in step with the very edges we care about.

**Mechanics**

- Half-rack metal box with no fan. Board no larger than 200 x 110 mm.
- All nine BNCs and the power jack on the rear 200 mm edge, with room to get fingers round each plug. Controls on the opposite edge.
- Cables get tugged, so the BNCs need real mechanical anchoring.

Out of scope: video sync, AES3 or S/PDIF outputs, an internal rubidium or GPS receiver, and master clock outputs at 256 times the sample rate.
