# Infrared HAT that reaches the whole living room

My Raspberry Pi 4 sits on a shelf and runs the home automation. I'd like it to control the TV, the soundbar and the air conditioner without pointing anything at them. The infrared boards I've tried have one or two small LEDs facing one way: fine for the TV, useless for the air conditioner above the door. This one should light up the room and let the walls do the rest.

**Sending**
- Six 940 nm emitters facing different ways, covering everything except straight down and the wall behind the shelf. The USB and Ethernet end faces that wall, which helps, since those sockets would block the light.
- About 1 A pulses through each emitter. That is beyond ordinary 5 mm remote-control LEDs, so expect a high-power type.
- Carrier anywhere from 36 to 57 kHz, on for a quarter to a third of each cycle. The Pi generates the complete signal, carrier included.
- Goal: every device in an 8 m room responds the first time, by direct light or one bounce.

**Learning**
- A receiver for copying the original remotes, held 5 to 10 cm from the board.
- It has to pass the carrier itself to the Pi, so software can measure its frequency to within 1 kHz. The usual 38 kHz receivers strip it off.

**Power**
- Everything comes from the Pi's header.
- Six emitters in parallel at 1 A would be 6 A pulses and 2 A average while the carrier is on. The Pi can't spare that. I'd like under 0.8 A averaged over one message, and the carrier pulses must not show up on the Pi's 5 V.
- Air conditioner messages are long: up to 300 ms, with the carrier present roughly half the time. The last bits need to be about as bright as the first. The longest single carrier burst is 9 ms.

**When software goes wrong**

This is the part I care about most. If a program crashes with the output stuck on, 1 A flows continuously in emitters that only stay cool because they are pulsed. The board has to stop that by itself, within a fraction of a millisecond. A runaway program that keeps sending carrier for minutes is the slower version of the same fault, and nothing may overheat then either. The emitters must also stay dark while the Pi boots and when it is shut down. A Pi 4 can leave 5 V on the header with 3.3 V gone.

Since nobody can see 940 nm light, please add a small visible LED that shows when the board is really transmitting. The finished board should be safe for someone looking at it from 20 cm.

**Fitting**
- Raspberry Pi HAT+ rules, including the ID memory, and the usual 65 x 56.5 mm outline with four holes.
- My Pi wears a clip-on heatsink and fan, so leave at least 15 mm clear underneath.
- It runs without a lid. The camera and display connectors should stay reachable.
- Two layers. I'm happy to have it assembled.

How the emitters are aimed (side-facing parts, wide lenses, small angled boards I solder on) is up to you, as are how they are grouped and driven and which GPIO pins you use. I don't need Bluetooth, buttons or a second receiver for everyday remotes.
