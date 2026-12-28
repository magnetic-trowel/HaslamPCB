# LED replacement for a dead VFD tube, 1983 tuner, plug-compatible

**Request.** Board that solders into the pin row of a failed vacuum-fluorescent display and shows the same digits and legends with LEDs. Host microcomputer, its high-voltage drivers and its scan stay untouched. One set on the bench, about 40 more waiting with the same tube.

**Success.** Set behaves as original, dimmer button included. Reception no worse than with the display unplugged.

**Tube interface.**

| Item | Value |
|---|---|
| Pins | single row, 2.0 mm pitch, 28 positions along bottom edge |
| Grids | 7 (5 digits, 2 legend groups) |
| Anodes | 14 |
| Filament | 2 pins, 3.2 V AC 50 Hz, 160 mA |
| Order | 1 and 28 filament, 3-9 grids, 12-25 anodes, rest empty |

**Levels, relative to host logic ground.**
- Line on: +5 V, driven hard.
- Line off: pulled to -30 V by about 100 kΩ.
- Filament winding: centre-tapped, biased to about -26 V.
- Logic ground does not appear on the tube pins. One flying wire to it is acceptable.

**Timing.** Each grid on for up to 1 ms, whole scan 7 ms. Blanking between grids about 30 µs. Host dims by shortening grid pulses, down to 100 µs. LED brightness must follow that.

**Loading.** Not more than 20 µA or 20 pF added per line. More, and the off edges run into the next grid's slot and digits ghost. Holds with our board unpowered too: no clamping the lines, no being powered through them.

**Power.** Only from the set. The transformer has no replacement.
- Filament winding: load it no harder than the tube did, 160 mA RMS. With rectifier peaks we estimate 90 mA DC is realistic.
- -30 V rail: 5 mA to spare at most. Not on the tube pins, so using it costs a second flying wire.

**Display.**
- Five 7-segment digits, 12 mm high. Decimal point and clock colon lie inside the digit area. Off-the-shelf digit modules can't do that; expect individual LEDs behind a printed mask.
- 18 legends: STEREO, FM, AM, MHz, kHz, memory numbers and so on.
- Around 60 separately lit elements, 45 lit at worst.
- Blue-green, near the original colour. LEDs of that colour need about 3 V, tight against the filament supply.
- Even brightness, no visible flicker, no ghost glow in unlit segments.
- We print the mask and film. Give us LED positions; allow 4 mm above the board for the mask.

**Interference.** The hard one. The ferrite AM antenna is 100 mm behind the display. AM is 531 to 1602 kHz, the IFs are 450 kHz and 10.7 MHz, and FM is 87.5 to 108 MHz. The tube switched far less current than low-voltage LEDs will. Test: weak AM station, display on versus disconnected, no audible difference. Same for FM.

**Mechanical.** Original glass 130 x 32 mm. Board stays inside that outline. 9 mm total depth available including mask; behind it is the tuner's main board, so no tall parts at the back. Pins must take the original holes. Inside of set reaches 50 °C.

**Firmware.** We write it. Provide a small microcontroller and a programming header reachable with the board fitted.

**Open.** Level sensing method, choice of reference potential, whether LEDs are scanned or held on steadily, driver type, supply topology, layer count.

**Out of scope.** Other tube outlines, transformer repair, any change to host software.
