# Venetian blind tilter with no encoder and no limit switches

A battery board that lies inside the headrail of a venetian blind and turns the slat rod. No sensor on the rod: it works out the slat angle from the motor's own current.

**Mechanical**
- The headrail is a steel channel, open at the top. Board no wider than 25 mm and no taller than 12 mm with parts; length up to 90 mm.
- Motor and battery sit in line with it, on short leads.

**Motor**
- 6 V brushed gearmotor, 150 mA running, 700 mA stalled.
- Full travel is half a turn of the rod, about 5 seconds.
- Each motor turn makes six small ripples in the current, a few tens of milliamps high, so roughly 5,000 from end to end.

**Position**
- Slats within 10° of the requested angle after ten part-way moves in a row. After that it may find an end stop again.
- The count is easiest to lose at start-up, while the motor coasts to a stop, and when the slats' weight helps it along and the current falls.
- Finding the end stop must be gentle. Full stall torque frays the ladder cords, so sense the stop early and limit the push.
- It should remember its position through a flat battery, or know that it doesn't.

**Power**
- Two bare 800 mAh Li-ion cells in series, centre tap brought out, 6.0 to 8.4 V. The motor needs holding to about 6 V, and chopping the supply puts its own ripple in the current.
- Six months between charges at four full moves a day. The motor uses under 1 mAh a day, so standby decides the result.
- Charges overnight in place from any 5 V USB-C supply. In a sunny window the rail can reach 55 °C; charging must wait until the cells are cool enough.

**Radio**
- Bluetooth LE, answering a phone or a home hub within two seconds. Module or chip is your choice, but it lives in a metal trough. The end nearest the window frame has a plastic cap; the USB socket and button sit there too.

One button for pairing and manual tilt. The motor driver, ripple method and charger are open.
