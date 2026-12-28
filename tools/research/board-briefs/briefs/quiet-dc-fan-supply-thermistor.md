# Silent DC speed control for two-wire cabinet fans

**Need:** small supply that turns 12 V into a smooth 5-12 V for ordinary two-wire fans and follows a thermistor. Goes inside a hi-fi amplifier cabinet. Customers hear the present PWM controller buzz between tracks.

**Load:** one to three 12 V brushless fans in parallel, 0.25 A each at 12 V, falling to roughly 0.1 A at 5 V. Any mix, any number, including one fan alone at lowest speed. Two-pin 2.54 mm headers with a friction lock, one per fan.

**Input:** 12 V DC, 11.4 to 12.6 V, two-way screw terminal. The preamplifier shares this supply. Ripple sent back into it to stay below 20 mV peak to peak.

**Control:** 10 k NTC on a 50 cm lead clipped to the heatsink. Fans at 5 V up to 35 °C, rising evenly to full at 55 °C. A few degrees of error is fine. Fans never stop. No microcontroller, no firmware.

**Full speed:** within 0.5 V of whatever the input is. An ordinary step-down that gives up at 85 or 90 % is no use here; we lose the airflow just when it matters.

**Starting:** old fans stick at 5 V. Give every power-up about 2 s of full voltage, then settle without hunting.

**Noise:** DC on the fan wires, not chopped. Nothing from the converter between 20 Hz and 20 kHz, electrical or acoustic, at any load. Light load is where the last sample sang.

**Faults:**
- Thermistor open or shorted: full speed. The lead gets pulled off during servicing, and the amplifier then cooks quietly.
- One fan shorted: board survives and recovers once it is unplugged. The 12 V must not collapse and mute the preamplifier.

**Heat:** board sits in the warm exhaust, up to 60 °C, no heatsink. Total loss at most 0.8 W at any speed. A linear regulator would be lovely and quiet but reaches about 2.2 W mid-range.

**Size:** 50 x 35 mm, 15 mm tall, two M3 holes. Two layers, assembled one side.

Your choice: converter, frequency, control circuit, protection.
