# 224-LED light bar and mirror servo for a scanned red display

I'm rebuilding the look of that red stereoscopic console from 1995. Each eye looked through a lens at a single column of 224 red LEDs, and a mirror rocking at 50 Hz smeared the column into a picture 384 pixels wide. I have the lens, a mirror on a spring flexure and a voice coil that moves it. I need the board that does the rest, for one eye.

The lens magnifies everything, so the column must be dead straight and evenly pitched: 0.5 mm, about 112 mm end to end, no emitter more than 0.05 mm off its line. If you can't pack LEDs that tightly, two staggered columns are fine, because the offset can be corrected by firing one column later than the other. Neighbouring LEDs that differ by more than about 10 % show up as horizontal stripes.

The mirror moves like a pendulum, not a ramp. I use the middle 5 ms of one swing in each 20 ms period. Even there, equal picture columns last about 12 µs in the centre and nearly 17 µs at the edges, so the column clock has to follow a table. I'd like four brightness levels per pixel, made inside that time. Peak LED current of 5 to 10 mA is bright enough through the lens.

A slotted photo-interrupter on the frame, on a 10 cm lead, sees a flag on the mirror and is the only position feedback. The picture must stay put to within a quarter of a column, about 3 µs from sweep to sweep. The coil is 8 ohms, needs up to 150 mA either way, and the flexure resonates somewhere between 47 and 53 Hz depending on temperature and my gluing. The servo should hold amplitude as well as frequency.

What worries me most is that the two halves of the board run at exactly the same 50 Hz. With all LEDs on, the column can take over 2 A for 5 ms, then nothing for 15. If that dent in the supply reaches the coil drive or the interrupter, the mirror moves differently for a bright picture than for a dark one, and the image breathes.

Connections:
- 5 V, 2 A wall adapter.
- Picture data from a small computer over 15 cm of ribbon, 3.3 V logic. A frame is 21.5 kB, 50 times a second. The mirror is the timing master, so tell the host when to send the next frame.
- A sync line in and out, so a second identical board can run the other eye half a period later.
- USB for loading firmware and tuning the servo.

If the mirror sticks, stalls or hasn't started, the LEDs must go dark within one period, even if the firmware has crashed. A stationary column at full drive is hundreds of times brighter than the picture, and somebody's eye is 5 cm away.

The LED column has to sit along one long edge so the lens holder can come right down to it, and the board screws to the optical frame, so it must not bow as it warms. No longer than 135 mm; width isn't critical. Processor or FPGA, driver type, servo method and layer count are yours.
