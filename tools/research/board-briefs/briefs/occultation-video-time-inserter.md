# Pocket GPS time stamper for occultation video

When an asteroid or the Moon passes in front of a star, the star blinks out, and the exact moment is what I'm after. A sensitive analog camera sends composite video to a USB grabber on a laptop, and I need a little box in between that writes UTC onto every video field.

It should handle NTSC and PAL and work out which by itself. On each field I want hours, minutes, seconds and four decimals, a running field count, and a status mark, all in a strip along the bottom. The time shown is when that field's vertical sync began, and I'd like it right to 0.1 ms against UTC. Lunar events are over in a tenth of a second, and people combine timings from several sites, so a wrong stamp is worse than none.

That is my main worry: errors that look perfectly believable. If GPS drops out behind a tree, keep counting for ten minutes and stay within 0.3 ms, but show that it's coasting and for how long. After that, or if the satellites haven't yet told it the current leap-second offset, it must plainly say the time isn't valid.

Video in and out are 75 ohm, 1 V, on BNCs with a couple of metres of coax. The picture itself is my measurement, as I read star brightness from it, so please add no noise, hum or level shifts outside the text strip. If the box loses power, video should still get through. The characters need crisp edges so software can read them.

Power is the 12 V battery that also runs the camera and sometimes a dew heater, so 9 to 15 V, with the odd reversed plug. The laptop may be on a mains charger, and that loop has given me hum bars before. Under 200 mA, please.

The GPS antenna is an active 3.3 V puck on 3 m of cable, SMA. The receiver has to hear it right next to your video clock.

Add a pulse-per-second LED to point the camera at as a check. It lives in a pocket-sized metal box, outdoors, -15 to 35 °C, often dewy.

The chips are up to you.
