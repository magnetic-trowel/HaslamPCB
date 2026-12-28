# Shelf power strip that wakes the amplifier last

My network and hi-fi shelf runs from one 12 V, 20 A supply. Everything gets power at once, so the speakers thump when it goes on and again when it goes off. I want a board between the supply and the four boxes on the shelf that brings them up one at a time, amplifier last, and takes them down in reverse.

**Outputs**
- Four, 12 V, up to 4 A each, all four loaded at once
- In order: router, disk box, streamer with its DAC, amplifier
- Up to 2200 µF inside each load; no reboots when the next one starts
- A short on one output shuts off that output only

**Timing**
- The gap between steps set with a screwdriver, 0.5 to 10 s
- One panel switch starts either sequence
- One light per output

**When somebody pulls the plug**

There is no time for an orderly shutdown then, and I don't expect the board to carry the whole shelf. But my amplifier has big capacitors of its own and plays on for a good part of a second after its supply goes, amplifying the streamer's dying gasp. So I also need a mute output: a two-wire connection that pulls the amplifier's 3.3 V mute line to ground. It should close within 2 ms of the 12 V falling below 10.5 V, and stay closed for at least a second with no power coming in. The amplifier's own feed opens at the same moment. If the power comes straight back, the sequence starts from the top.

In normal use the mute lifts only after the amplifier has had power for a second. A brief sag to 11 V when the disks spin up is not a power failure.

**Other things**
- The streamer and the amplifier are also joined by their audio cable screens. Bass notes pull 4 A pulses through the amplifier's return, and I don't want to hear them in the DAC.
- Closed plastic case, no fan. At the full 16 A nothing on the board should be more than 30 °C above the room.
- Terminals that take 2.5 mm² wire for the input, something unpluggable for the outputs.
