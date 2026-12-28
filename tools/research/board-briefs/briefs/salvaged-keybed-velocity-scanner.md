# MIDI board for keybeds pulled out of dead stage pianos

Most of the dead stage pianos that reach my workshop have a blown main board nobody makes any more, sitting on a perfectly good weighted keybed. I want one small board I can bolt under any of those keybeds so it plays again as a plain MIDI keyboard.

Every key has two rubber contacts that close one after the other, and how hard you played is the time between them: about 2 ms for a hard strike, 20 ms for a soft one. An 88-note bed is 176 contacts in a diode matrix. I want every contact looked at 10,000 times a second or better, so a hard strike is timed to about 5 %. Anything coarser and fortissimo comes out in steps. From the second contact closing to the note leaving on USB should be under 2 ms.

**The ribbons** are where the hobby scanners fall down.
- The Fatar beds I see most have two 20-way ribbons, left half and right half, with Micro-MaTch plugs. Those should push straight in.
- Others I will adapt with my own cable, so also give me two ordinary 2x10 box headers, 2.54 mm, carrying the same 40 lines.
- Makers don't agree on which wires are rows, and some beds have the diodes the other way round. One fellow turned 152 diodes by hand to suit his scanner. I won't. Any of the 40 lines must be able to drive or listen, decided by a setup file and not by jumpers.

The ribbons run up to 600 mm along a steel tray, and old carbon contacts can measure a few kilohms closed, with some chatter on first touch. If a line hasn't got back to rest before the next one is read, you get ghost notes. That is the thing to get right: full chords with both arms down must not invent or lose notes. And if I plug a ribbon in backwards or get the setup wrong, two outputs may fight each other. Nothing should burn.

**Other connections**
- USB-C for power and driver-free MIDI, also for setup and firmware updates. A phone charger must run it when there is no computer.
- A standard 5-pin DIN MIDI OUT. No MIDI IN.
- Sustain pedal, 6.35 mm jack: normally-open, normally-closed, or a half-damper type that is really a potentiometer.
- Expression pedal, 6.35 mm jack, about 10 kilohms. The common makes wire tip and ring opposite ways, and both must work without an adapter. A mono plug shorting the ring must do no harm.
- One status light and a setup button.

Keep it under 250 mA from USB.

It screws to the underside of the key frame, where I have about 25 mm of height. USB, DIN and pedal jacks go along one long edge, because they poke through the back panel. Ribbons come in from the opposite side, left-half connectors to one end and right-half to the other, so the cables lie flat. Keep it within 160 x 70 mm. People shuffle about on carpet and then touch pedal plugs, so those jacks need to take a static zap.

Your choice: the processor, whether the lines go straight to it or through other chips, and how you protect 40 lines without slowing them down. No aftertouch, display or sound generation. Two layers would suit my wallet.
