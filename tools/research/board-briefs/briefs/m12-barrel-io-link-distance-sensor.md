# Linear inductive distance sensor in an M12 barrel, IO-Link

We lose shifts to clamps that close "nearly" enough to trip a proximity switch. I want a sensor that screws into the same M12 hole, tells us the actual gap to a mild steel target from 0 to 4 mm, and still acts as a plain switch when no IO-Link master is present.

The board is a strip at most 9 mm wide and 45 mm long, sliding into a steel tube with a 10.2 mm bore, so component height runs out towards the edges. It gets potted. At the front end it takes the two leads of our wound ferrite coil, about 30 µH, happy near 1 MHz. At the back it takes the solder tails of a standard four-pin M12 male insert.

- Supply: 18 to 30 V from the port, sometimes reversed, on 20 m of unshielded cable beside motor leads.
- Pin 4: PNP switch up to 200 mA into small relays, or IO-Link at 38.4 kbaud. Survive shorts.
- Reading: 10 µm resolution, a new value every 5 ms, drift within ±0.1 mm at full range from -10 to 60 °C.

Drift is the hard part. The output stage and regulator can turn half a watt into heat in that tube, and a loaded output must not move the reading.

One status LED at the back, and programming pads reachable until potting. Microcontroller: your choice.
