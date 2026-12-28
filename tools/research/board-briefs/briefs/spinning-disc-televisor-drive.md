# Drive electronics for a 30-line spinning-disc television

The hand-wound choke has finally burned out in my replica of a 1930s disc television: a 50 cm aluminium disc with a spiral of 30 small holes, a light behind it and a lens in front. The rest of the old electronics is a pile of valves. I'd like one modern board to replace the lot, and a few others in my club want the same thing. We show these at school open days, so it has to come up on its own and hold a picture while I talk.

## The signal

Pictures arrive as audio, from a phone, laptop or CD player on a 3.5 mm stereo jack: vision on the left channel, sound on the right. There are 30 lines, scanned vertically, 12.5 pictures a second, so 375 lines a second. Each line has about 70 picture elements, which puts the finest detail near 13 kHz. Level is anywhere from 0.3 to 2 V peak to peak, and some sources come out upside down, so I need an invert switch as well as contrast and brightness knobs. The sound just goes to a line-level output for a powered speaker.

The audio path throws away DC, so the board has to put the black level back. If it doesn't, dark scenes turn grey. Each line starts with a short sync pulse. On modern recordings the pulse is blacker than black, about 30 % of the total signal. On faithful copies of the original transmissions it's only at black level, so dark picture content looks just like sync, and an all-black scene has none. I'd like both kinds to work, and the disc to coast through a second or two of missing or rubbish sync without wandering off.

## The light

The lamp is a white LED plate behind a diffuser: six LEDs in series, about 19 V at 350 mA full brightness, on half a metre of wire. The light has to follow the picture smoothly from truly dark to full, flat from the picture rate up to 15 kHz. Black should be below half a percent of full brightness. Any chopping of the LED current that the disc can turn into a pattern will show up on the screen, so I picture a proper analogue current drive, but convince me otherwise if you like. The LED must go dark if the disc isn't turning, because children will look straight into it.

## The disc

The motor is a 12 V brushed DC type, directly on the disc shaft: about 1 A when spinning up, less at speed, 4 A if it jams. It has to run at 750 rpm. A ring of 30 extra holes near the hub passes through a slotted optical sensor on a 40 cm lead, giving one pulse per line. The board should lock those pulses to the sync in the signal.

Once locked, I want the picture to stay within about one picture element, which is 40 microseconds or a sixth of a degree of disc. The disc weighs half a kilo and has a lot of inertia. Reaching speed in 20 seconds and locking within another 10 would be lovely. It also stores about 50 joules at speed, and slowing it down must not lift the supply rail.

Locking to lines alone can leave the picture split, because any of the 30 lines could end up first. The old signal has no marker for the start of a picture, so give me a button that slips it by one line at a time.

## Power and construction

It runs from a 24 V, 2 A desktop adapter.

What spoils these sets is the motor getting into the picture. Because it turns once per picture, brush noise repeats in the same place every time and stands still on the screen as dark bars. The motor and the lamp share a supply with a signal of a few hundred millivolts, and the laptop providing that signal may be earthed through its own charger. Bars should be invisible on a plain grey picture, which I'd put at under 1 % of full brightness.

The board sits on a wooden baseboard under the disc, in still air at room temperature. Four mounting holes, please, with the audio jacks and knobs along one edge and the motor, lamp and power connections on the opposite one. Screw terminals for the wires. Big parts and labelled test points are welcome. An indicator for "locked" is useful, and so is one for "sync seen".

Use a microcontroller or do it all in analogue; I don't mind, as long as anyone in the club can program it over a simple header if there is one. Two layers if you can. I don't need neon lamp drive, colour, a camera side, or a radio receiver. The 32-line format some clubs use has the same picture rate with 400 lines a second. Supporting it by a jumper would be a bonus, not a requirement.
