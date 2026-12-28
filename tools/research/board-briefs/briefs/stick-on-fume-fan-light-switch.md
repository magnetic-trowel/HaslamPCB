# Fume fan switch that watches the soldering station's lamp

My soldering station has a green "in use" LED that lights when the iron leaves its stand. A scrap of copper-clad taped over that LED ran my fume fan until it gave up. I'd like a proper replacement with one fault put right: the old one stopped the fan the moment I parked the iron, while the tip was still smoking.

It should be about 25 x 20 mm and stick to the station's front panel with a light sensor facing down over the LED. When the LED lights, the fan starts within half a second. When it goes out, the fan carries on for about a minute (45 to 90 seconds is fine). Picking the iron up again restarts the wait.

Since the board hides the original lamp, I want a small LED on top that copies it. It should show what the sensor sees, not whether the fan is running, because that is how I'll set the one sensitivity trimmer, from above, with the board in place. My old copy lamp could light its own sensor, through the board material as much as round the edge, and then the thing latched on.

Other things I know:

- The station LED isn't bright, and on a phone camera it flickers at a couple of hundred hertz.
- My bench lamp puts well over 1000 lux on the panel, and some will creep under the edges.
- The fan is a two-wire 12 V brushless type, 0.5 A running and roughly double for a moment at start. It chops its own current and makes the supply jump.
- Power is a 12 V, 1.5 A plug-in adapter. Supply and fan each have about a metre of thin cable. I may well swap plus and minus once.

The underside has to sit nearly flat, nothing over 2 mm. The top can rise to 8 mm. Cables should leave from one short edge so they don't peel it off.

No microcontroller: I want to mend this one with a meter and a soldering iron. How you get the minute's delay is up to you, but it will live in flux smoke and finger grease.
