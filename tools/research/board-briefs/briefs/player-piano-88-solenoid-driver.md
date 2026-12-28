# 88-key solenoid driver for restored player pianos

When the pneumatics of an old player piano are beyond saving, we fit a rail of solenoids under the keys, and we need one board that drives all of them with real dynamics. The pianos stand in hotels and bars. The boards we have used so far either play everything at one volume or fail in ways that take a piano out of service for a week. A failure here costs me a van trip, and a coil that sticks on inside a hundred-year-old wooden case frightens me more than that.

**What it drives.** 88 key solenoids plus two larger ones for the sustain and soft pedals. All are plain two-wire 24 V coils fed on twisted pairs up to 1.5 m long.

| Load | Strike | Hold |
|---|---|---|
| Key coil, about 16 ohm | up to 1.5 A for 20 to 60 ms | 0.3 A in the coil |
| Pedal coil, about 8 ohm | up to 3 A for 100 ms | 0.6 A in the coil |

A key coil at full voltage makes 36 W and is built to live with about 1.5 W, so it survives a strike but not a stuck one.

**How it should play.** Each key needs its own strike strength and length, then its own hold level. Soft notes are the hard ones: I want at least 64 usable strengths per key and timing good to 1 ms, because every old action is different and we will calibrate key by key. A key must repeat eight times a second. From the end of a MIDI message to current in the coil, 5 ms at most, unless the note is queued as below. While notes are held the board and coils must be silent, so no whine that a guest could hear from the next bar stool.

Firmware lets no more than 12 keys strike at once; in a bigger chord the extra notes wait their turn. It can hold 22 notes and both pedals together, and must do that for an hour in a closed piano at 45 °C ambient without anything on the board becoming too hot to touch.

**Inputs.** USB-C to a small computer as a standard MIDI device, and a 5-pin DIN MIDI input for people who bring a keyboard. The computer is often powered from another outlet, and our last board dropped off USB whenever a loud chord landed. That must not happen. Processor choice is yours as long as it has free tools. Calibration data stays on the board.

**Power.** One 24 V, 25 A enclosed supply on half a metre of heavy cable. Expect about 21 A when 12 keys and the sustain pedal strike together, and steps of that size many times a minute. The cable can be plugged in live by a tired technician, and one day it will be connected backwards; neither may destroy the board. Logic power comes from the same 24 V. The coils must never run from USB.

**When things go wrong.** This matters more to me than features.

- If the processor hangs, resets or is being reprogrammed, every coil is off within 50 ms, without help from firmware.
- If one output transistor fails short, its coil must lose power within a second. Losing a group of keys, or the whole piano, is acceptable. A smouldering coil is not.
- A shorted coil or chafed pair must not burn the board or take other keys with it for good.
- The board reports which key is open, shorted or stuck, so I can send the right spare the first time. On the computer is enough, plus a few status LEDs.
- An emergency-stop loop on a two-pin connector removes coil power when it opens.

**Fitting it.** The board goes on the shelf behind the lower door, at most 320 x 160 mm, screwed down, components on top only. That is 90 pairs leaving one board, so think about how someone lying on the floor with a torch plugs them in. I want keyed, latching plugs in groups of eight or so, in key order, that cannot be fitted one place along. Coil plugs may use the two long edges. The supply enters at one end, and USB and DIN sit at the other, away from it. Dust is certain; water is not expected.

The return current of a full chord and the logic share this board, and all 90 coils kick back when they release. That is where our previous supplier went wrong: missed notes, and stray keys twitching during loud passages. How you generate 90 independent drive levels, how the coils are grouped and protected, and how faults are detected are all yours. I would pay for four layers and thicker copper if the current needs it, but not for exotic parts that will be gone in five years. The solenoids, their rail, the supply and the MIDI player software are not part of this job.
