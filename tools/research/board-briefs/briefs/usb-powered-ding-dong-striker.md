# Ring an old two-tone chime from a USB port

I rescued a 1960s ding-dong chime and want it on the wall without the mains bell transformer it came with. A USB-C phone charger is already there, so that's the supply.

The trouble is the punch. On my bench supply each coil measures 8 ohms and wants about 16 V for 60 ms, call it 2 J, for a proper ring. The charger mustn't have to give more than 500 mA, even while the board fills up after plugging in, so it must save up.

Two doors, two ordinary pushbuttons, each on up to 15 m of old bell wire that shares its route with mains cable. The front button fires one coil (the plunger hits one bar, then its spring throws it back onto the other), the back button fires the other coil (single note). One press, one strike. A held or shorted button, or crashed firmware, must never leave a coil on.

- Ready again within 2 seconds of a strike, always at the same loudness
- If both doors ring together, play one after the other
- Lightning crackle, light switches, power cuts and plugging in must not ring it

The coil has to let go quickly, or the plunger drags and the "dong" is a thud.

It sits inside the chime's cover, screw terminals for coils and buttons. A small microcontroller is fine, none is better.
