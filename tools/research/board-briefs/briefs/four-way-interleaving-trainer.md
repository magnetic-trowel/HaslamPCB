# Interleaved sampling trainer with adjustable mismatch

Four slow converters taking turns can act as one fast one, and this board has to teach a signal-processing class what goes wrong when they do. Students see the ghosts that appear when the four aren't identical, then write software to remove them. The lab has fourteen benches, two groups a day and very little time between them to fix anything, so I need sixteen boards that behave the same in week ten as in week one.

**What it does.** One input feeds four separate 10-bit converters, each sampling at 65 MS/s, a quarter period apart. Together they give 260 MS/s. I want four individual packages, not a quad part, because the students should be able to point at each one. Something in the class of the ADC10065 would do. An FPGA collects the four streams and stores one unbroken record of at least 65,536 combined samples, which then goes to a PC over USB. Streaming isn't needed. Five captures and uploads a second feels live enough. Our other lab boards use the Lattice ECP5 and its open tools, so stay with that family.

**The deliberate faults.** Each channel gets its own gain, offset and delay adjustment, set from the PC:

| Fault | Range | Step no coarser than |
|---|---|---|
| Gain | ±5 % | 0.05 % |
| Offset | ±5 % of full scale | 0.05 % |
| Delay | ±100 ps | 1 ps |

These same adjustments also cancel the board's own errors, which is where I expect the design to be won or lost. Converters of this kind differ from one another in the instant they actually sample, and the data sheets don't promise by how much. If the natural spread uses up a range there is nothing left to teach with, so allow for both. After trimming, the leftover images should be below -65 dBc with a 10 MHz input and below -60 dBc at 100 MHz. The second figure leaves about 3 ps rms between channels. It should still be true after a three-hour session in a room that drifts by 3 °C, starting from settings stored on the board.

**Things that would spoil it**

- A delay can be trimmed. A difference in bandwidth between the four input branches cannot, because its error changes with frequency. Students would chase a ghost forever.
- The input feeds four sampling switches that kick back in rotation. If one converter's kick hasn't settled when the next one samples, the channels talk to each other, and that looks just like a mismatch without being one.
- The added delay must not bring added jitter. I'd like at least 52 dB signal to noise at 100 MHz with all four running, and the converters themselves spend about half of that allowance. A clock that has passed through the FPGA worries me.
- Forty data lines toggle beside the input. Their noise repeats at the channel rate, so it lands exactly on the offset tones we ask students to measure.

**Input.** SMA, 50 ohm, 1 MHz to 100 MHz, AC coupled, -3 dB no lower than 150 MHz. Full scale is around 0.6 to 1 V peak to peak at the connector, your choice, but print it on the board. Somebody will set the generator to 10 V peak to peak into 50 ohm and leave it there through lunch. That must not break anything or need a repair from me.

I also want a built-in test tone, unrelated in frequency to the sampling clock, that can be switched into the input from software. With it I can check a returned board in two minutes without finding a generator. It needs a known, stable frequency between 60 and 100 MHz, not great purity. When it's off it must be truly off.

**Bench connections.** USB-C to the PC for both data and power. Our PCs' ports supply 5 V at up to 1.5 A, and I'd like the board under 1 A. Add a second SMA with one converter's sampling clock on it, buffered, so a group can see it on a scope without disturbing the converters. The FPGA must load itself at power-up, with a header for recovery. One LED should warn of input overload.

**Physical.** Boards sit bare on standoffs, get stacked in drawers, and are handled by hundreds of people. Put both SMAs on one edge and the USB on the opposite one, with mounting holes at the corners. Mark the four channels clearly and make them look alike, so the block diagram on the slide matches what's on the bench. No fans. Nothing should be too hot to touch in a 28 °C room.

**Yours to decide.** How the four clock phases are made and trimmed, where in the chain gain and offset are applied, how the input is split, the USB method, the supplies, and the layer count, within reason for sixteen boards. The PC software and course notes are ours, and I don't need a higher sampling rate if it costs matching.
