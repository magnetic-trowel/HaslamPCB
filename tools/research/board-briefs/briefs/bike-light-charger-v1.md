# Bicycle headlight board with USB-C charging

I make aluminium bike lights, about fifty at a time, and need a new board for the next run, a commuter headlight: one white LED behind a lens, two rechargeable cells in the same case, and a USB-C port so people can use the cable they already own. Riders leave these out in the rain and forget about them all summer.

The power source is two 5000 mAh 21700 lithium-ion cells in series, 6.0 to 8.4 V, bare, with no protection circuit. They reach the board on three short leads, the third from the joint between the cells, with a 10 k thermistor taped to them on two more. The board has to protect each cell against overcharge, over-discharge and short circuits, keep the two evenly charged over years of use, and must not charge them below freezing.

Full brightness is 400 lumens out of the LED, and I want at least nine hours of that from a full charge. You choose the LED, soldered to this board. Add medium (half), low (a tenth) and a daytime flash. Brightness stays constant until the charge is nearly gone, then drops to low so the rider can get home. The steady modes must not visibly flicker.

Charging is from any 5 V USB-C source. With a 5 V, 3 A charger a full charge should take about five hours; on a weaker port it simply goes slower. With a power bank plugged in mid-ride the light has to keep working, and charging takes whatever is left over.

Seen from the front, the board stands upright behind the lens, 48 mm wide and 34 mm high, with the LED in the centre and the lens holder covering a 22 mm circle around it. The USB-C port is in the middle of the bottom edge, behind a rubber flap. The push button is in the middle of the top edge, pressed from above. A small charge indicator shines out at the right-hand end of the top edge. The cells lie side by side behind the board. Parts may be 4 mm tall in front and 8 mm behind.

Heat has one way out: a flat aluminium boss, 18 mm across, that presses through a thin thermal pad against the back of the board directly behind the LED. The lens holder clamps the board against it, without screws. The case is about 110 x 55 x 42 mm. In 30 °C air it should hold full brightness while riding; parked, it may dim to keep the case below 55 °C.

Two things went wrong last time. The LED driver upset a wireless cycle computer a hand's width away, worst in the dimmed and flashing modes. And the board drained the battery in storage: this time, no more than 5 % of a full charge in six months.

Any small microcontroller is fine if I can program it on the assembled board. The lens, beam and case are my job.
