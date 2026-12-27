# Stereo drive amplifier for a feedback record-cutting head

Two cutting heads have burned out on my small record lathe this year. The replacement amplifier has to protect the third.

**The head.** Two moving-coil channels, each with a drive coil (copper, 5 ohm cold, about 50 µH) and a sense coil beside it. The sense coil gives about 10 mV at normal level, proportional to stylus velocity; at 10 kHz that takes roughly 0.5 A. The head resonates strongly near 1 kHz, and sense-coil feedback is what makes it flat.

**What the board does.** Balanced +4 dBu stereo in, RIAA recording curve, feedback loop, power stage. I need up to 4.5 A peak into each coil; average programme stays under 8 W per channel. Within 1 dB of the RIAA curve from 30 Hz to 15 kHz, then a deliberate roll-off above the audio band. Heads differ, so loop gain needs trimming per channel.

**Protection.** Neither coil may pass 150 °C, judged from the coil itself. If one channel overheats, loses its sense signal, oscillates or puts out DC, disconnect both and latch, without a thump.

**Supply.** 48 V DC, 5 A brick.

**The catch.** The treble boost is nearly 20 dB at 20 kHz, so cymbals heat the coil most. The drive current also couples straight into the sense coil and its wiring; at high frequencies that makes the loop oscillate. All four coils share one 1 m cable, two wires each.

Linear or switching output is your call.
