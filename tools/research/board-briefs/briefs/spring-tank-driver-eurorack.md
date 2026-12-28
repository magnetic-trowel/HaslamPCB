# Eurorack spring reverb module that works with any tank

Hey, you know more about analogue than I do, so could you design this one? I've collected a shelf of spring tanks out of dead guitar amps and organs, and the input coils are all over the place: 8 ohm, 150, 250, up to 600. Every module I've tried suits one and sounds feeble or crunchy on the rest.

It's a normal 3U Eurorack module, 10 HP, on the usual ±12 V ribbon. I'd like to keep it under 100 mA per rail. The tank lives outside the rack on two RCA leads, up to 1 m each.

A coil's impedance climbs with frequency, so plain voltage drive goes dull at the top. The 8 ohm tanks take about 28 mA RMS with 80 mA peaks; the 600 ohm ones only about 3 mA, but several volts of swing. Full drive should hold flat up to 3 kHz. A switch for the tank type is fine. No standing DC through the coil please, under 1 mA, because it spoils the springs' centring. Annoyingly, some tanks have the input RCA shell bonded to the metal pan, and others don't. Both must work.

What comes back is a few millivolts from a coil of roughly 2 kilohms, and it needs to reach normal modular level, around 10 V peak to peak. That's where my breadboard fell over: drive leaked into the return and it howled before I'd turned anything up. With feedback at zero, drive and mix at maximum, I want silence between notes, not hum or squeal.

Panel stuff:
- audio in, wet/dry mix out
- knobs for drive, tone, feedback and mix
- 0 to 5 V control inputs for drive, tone and feedback
- a light that shows when the driver is running out of room

Feedback sends the wet sound back into the tank. Past the top of the knob it should swell into a controlled, rounded drone, not slam the rails.

Unplugging a tank while it's running mustn't hurt anything. All analogue, and how you do the voltage control is up to you. Jacks and pots soldered straight to the board, please; the RCA sockets can go on the panel or the back.
