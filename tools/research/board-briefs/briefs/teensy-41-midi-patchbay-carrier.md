# MIDI patchbay carrier for a Teensy 4.1

My desk has five synths from four decades, one USB keyboard and no sensible way to connect them all. I've written the routing code already. What I need is a tidy board to plug a Teensy 4.1 into, which can live in a low desktop box behind the keyboards.

**Ports**

- Four MIDI inputs and four MIDI outputs on ordinary 5-pin DIN sockets, 31250 baud, all eight in a row along the rear edge. The box is 200 mm wide inside.
- One USB-A socket at the front for a class-compliant keyboard, wired to the Teensy's USB host pins. Allow it the full 500 mA, because keyboards with lit keys take it.
- One USB-C socket at the rear, power only, from a 5 V 3 A phone charger.
- The Teensy's own USB socket, reachable at one side, for updates and for MIDI to my computer.

**Lights**

- One small activity light per DIN port, visible from the front, short flashes readable as flashes.

**What has to be right**

- Every input isolated from the instrument sending to it, as MIDI intends. Two of the synths are on a different mains outlet, and a hum loop through the MIDI cables is what I'm trying to get rid of. Watch where the cable shields go too.
- The outputs must drive old 5 V gear through 5 m cables. The Teensy's pins are 3.3 V and do not tolerate 5 V.
- The charger and the computer will often be plugged in together, in either order. As sold, the Teensy joins its USB 5 V to its supply pin. I'm willing to cut the pads underneath that separate them, but no current may flow back into the computer. With only the computer connected, the box needn't work.
- Plugging in a keyboard must not reset the Teensy, and a shorted USB cable must not take the MIDI side down.

**Building it**

- Teensy in sockets so I can remove it.
- Two layers, parts on one side if possible, through-hole for anything that gets pulled on.
- Everything else is your choice.
