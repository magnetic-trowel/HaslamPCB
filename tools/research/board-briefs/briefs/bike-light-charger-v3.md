# Bicycle headlight board with USB-C charging

I make aluminium bike lights, about fifty at a time, and need a new board for the next run, a commuter headlight: one white LED behind a lens, a rechargeable cell in the same case, a USB-C port so people can use the cable they already own, and an input for a hub dynamo. Riders leave these out in the rain and forget about them all summer.

The power source is a single 5000 mAh 21700 lithium-ion cell, 3.0 to 4.2 V, bare, with no protection circuit. It reaches the board on two short leads, with a 10 k thermistor taped to it on two more. The board has to protect the cell against overcharge, over-discharge and short circuits, and must not charge it below freezing.

Full brightness is 400 lumens out of the LED, and I want at least four and a half hours of that from a full charge. You choose the LED, soldered to this board. Add medium (half), low (a tenth) and a daytime flash. Brightness stays constant until the charge is nearly gone, then drops to low so the rider can get home. The steady modes must not visibly flicker.

Charging is from any 5 V USB-C source. With a 5 V, 3 A charger a full charge should take about five hours; on a weaker port it simply goes slower. With a power bank plugged in mid-ride the light has to keep working, and charging takes whatever is left over.

The usual 6 V, 3 W hub dynamo is roughly a half-amp AC current source, from 8 Hz at walking pace to 80 Hz on a fast descent, where it can reach about 70 V peak unloaded. From about 15 km/h it should run medium alone and charge the cell with any surplus; below that the cell takes over invisibly. USB may be connected too. Many hubs join one side of the winding to the axle, and so to my case.

Seen from the front, the board stands upright behind the lens, 48 mm wide and 34 mm high, with the LED in the centre and the lens holder covering a 22 mm circle around it. The USB-C port is in the middle of the bottom edge, behind a rubber flap, with the two dynamo wires at that edge's left-hand end. The push button is in the middle of the top edge, pressed from above. A small charge indicator shines out at the right-hand end of the top edge. The cell lies behind the board. Parts may be 4 mm tall in front and 8 mm behind.

Heat has one way out: a flat aluminium boss, 18 mm across, that presses through a thin thermal pad against the back of the board directly behind the LED. The lens holder clamps the board against it, without screws. The case is about 110 x 55 x 42 mm. In 30 °C air it should hold full brightness while riding; parked, it may dim to keep the case below 55 °C.

Two things went wrong last time. The LED driver upset a wireless cycle computer a hand's width away, worst in the dimmed and flashing modes. And the board drained the cell in storage: this time, no more than 5 % of a full charge in six months.

Any small microcontroller is fine if I can program it on the assembled board. The lens, beam and case are my job.
