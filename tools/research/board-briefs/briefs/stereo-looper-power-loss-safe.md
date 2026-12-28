# Stereo looper pedal, 3 min 50 s, loop survives a pulled plug

**Purpose.** Main board for a floor looper used by a solo performer. Record, overdub, play, stop, undo, clear. Loop comes back after power-off, including power-off by someone tripping over the cable.

**Format.** 48 kHz, 24-bit packed, stereo: 288 kB/s. One loop of at least 3 min 50 s held whole in RAM: 66.2 million bytes, so a full 64 MiB with almost nothing spare. Memory type and bus width open.

**Processor.** STM32H7 (Cortex-M7), existing firmware. Exact part and package open. Needs external memory, eMMC, audio serial port, SWD on a small header.

**Storage.** Soldered eMMC, 8 GB is plenty. No SD socket; the last version had one and it shook loose. Audio streams to eMMC while recording, and the previous overdub layer lives there for undo. Acceptance:
- Take committed within 1 s of the stop press.
- Power removed at any instant, including mid-write: previous committed loop intact, take in progress loses no more than its last second.
- The chip can stay busy for a few hundred milliseconds after a write is issued. Assume nothing about when the plug comes out.

**Audio in/out.** Four 6.35 mm mono jacks: L/R in, L/R out.
- Input 1 megohm, takes a bare passive pickup through 6 m of cable. Must also accept 2 V rms from a keyboard without clipping.
- Output drives 10 kohm and 6 m of cable, 2 V rms maximum.
- Dry signal stays analogue. No converter latency on what the player hears of themselves.
- With no power, input passes to output.
- Loop path, input to output: 100 dB dynamic range A-weighted or better. No audible tones in silence with a loop running.

**Controls.** Two footswitches (momentary, panel-mounted, wired). Three pots: loop level, input level, overdub decay. One RGB LED per switch, readable on a sunlit stage.

**Power.** 9 V DC barrel, centre negative, 2.1 mm, from a pedalboard supply shared with other pedals. Real range 8.5 to 12 V, often with switching hash on it and a common ground through the audio cables. Survive reverse polarity and a mistaken 18 V. Budget 300 mA average at 9 V, 400 mA peak; many supply outputs stop at 500 mA. Hot-plugging is normal and must not make the neighbouring pedals pop.

**Mechanical.** 125B-size die-cast box, roughly 122 x 66 x 39 mm outside. Board no larger than 112 x 58 mm; clear the corner lid bosses. Jacks and DC inlet on the short top edge and upper sides, footswitches at the lower end, pots and LEDs through the face. Jack and pot bodies take most of the height, so the space behind them is not free. Jacks may be board-mounted or wired. 0 to 40 C.

**Known problem.** Firmware moves audio in blocks of 48 samples, so memory traffic, eMMC current and CPU load all pulse at 1 kHz, the middle of the hearing range. On the prototype this came through as a whine, worst with a guitar plugged in and its volume turned down halfway. The input node ends up a few centimetres from the memory bus whatever the layout; it also sees the 9 V input and the LED drive.

**Open.** Codec, input stage, bypass method, supply scheme, how the power-loss requirement is met. Four layers expected; six needs a reason. Assembly on both sides is acceptable.

**Out of scope.** MIDI, USB audio, tap tempo, battery operation, enclosure drawing.
