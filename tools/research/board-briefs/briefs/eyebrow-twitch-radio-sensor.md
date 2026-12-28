# Two-gram twitch sensor for an eyebrow or fingertip

For someone whose only dependable movement is an eyebrow, a fingertip or a toe, this is the switch that runs everything else. It sticks to the skin, detects the twitch, and radios a receiver I already have on the wheelchair, up to 3 m away.

From the start of a twitch to the radio packet: 30 ms at most. The motion can be as small as 0.2 mm over a tenth of a second, around 10 to 20 mg of acceleration. The decision is made on the sensor; the threshold comes over the air.

Finished weight, with cell, cover and adhesive, is 2 g. Mass and stiffness blunt the movement being measured, so aim for about 12 x 18 mm and thin. Use a Nordic nRF52-series radio, since my receiver code depends on it.

Power is a single lithium polymer cell of about 12 mAh, soldered in. It has to last a 16-hour day, so average below 0.5 mA with the link always up. It recharges overnight, off the body, from a 5 V cradle through two exposed contacts that will meet sweat and be put in backwards. Charge gently.

Two things to respect. The antenna lies against skin, which detunes and absorbs. And transmit pulses sag a tiny cell; none of that may look like a twitch.

A small status light, please. The receiver, cradle and enclosure are mine.
