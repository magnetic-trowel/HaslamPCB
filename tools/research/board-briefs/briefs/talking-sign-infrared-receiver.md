# Handheld receiver for infrared talking signs, no microcontroller

Blind travellers carry a small receiver to hear the infrared talking signs in our transit station and at two street crossings. The old receivers are dying, and every one has had the same fault from new: walk out into the sun, point it across the street and it goes deaf. I want a replacement that I can repair at a bench with a scope and an iron.

A sign sends its spoken message as infrared around 850 to 950 nm, switched at 25 kHz and frequency-modulated by the speech, about 2.4 kHz of deviation. The receiver detects that, recovers speech from 300 Hz to 3 kHz and plays it on a small 8 ohm speaker in the case, or on a 3.5 mm earphone jack that cuts the speaker off. The user presses and holds a button to listen, sweeps the thing about, and walks towards the clearest sound.

That sweep is how people find the door. As the aim drifts off the sign, the voice has to turn gradually into hiss, just as it does now. No squelch: to the user, the noise is information. Loudness of the voice shouldn't depend on distance, only its clarity.

The hard number is sunlight. With the photodiodes facing the sun, expect up to 2 mA of steady photocurrent, even behind an infrared-pass filter. The weakest sign I want to hear is about 20 nA peak at 25 kHz on top of it, and it should still be understandable. The shot noise of that much daylight already uses up most of the margin, so whatever takes away the steady current can't bring as much noise again. The change from shade to full sun as someone steps out from under a canopy must not leave it silent for more than a quarter of a second. Indoors the enemy is lamps: fluorescent and LED fittings flicker, with harmonics close to the carrier.

Photodiodes with a wide view and a daylight-blocking package are easy to get; how many, and how you collect the light, is open. The currents above are for about 15 mm² of silicon; more area catches more sign, but also more sunlight and capacitance. I'd like useful pickup about 20 degrees either side of straight ahead.

Power is two AA cells, alkaline or rechargeable, used until they're down to 1.9 V for the pair. At an hour's listening a day, a set should last at least a month at normal volume, which means about 50 mA average with speech playing and nothing at all with the button up. The speaker needs 100 mW on peaks with fresh cells. Volume is a thumbwheel.

The case is a slim one, 60 mm wide inside, with the photodiodes looking out of the short front end. The speaker, thumbwheel and jack end up a few centimetres behind them. The last prototype I built howled at full volume in dim light, because the speaker current found its way back into the front end through the supply and the air.

Stick to ordinary parts with leads or legs I can see: 0805 or larger, nothing with pads hidden underneath. Any adjustment should be one trimmer at most, set with a signal generator and an infrared LED, and it should stay put from -10 to 45 °C. I also need test points after the front end, after the filtering and at the recovered audio. The demodulator type is yours.
