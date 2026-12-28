# Bedside recorder for a heartbeat film under the mattress

When a sleeper turns over, our bedside heartbeat recorder clips, then draws a flat line for a minute. It belongs to a home sleep study: volunteers who won't wear a watch get a film strip under the mattress and a box on the nightstand. Half the nights from homes with electric blankets are just hum. I want 30 replacements.

The film is a piezo strip, 600 x 40 mm, about 16 nF, with its own screen, on 1.5 m of shielded cable. It gives charge, not voltage. Rough figures:

| What | Charge | Band |
|---|---|---|
| Heartbeat | 2 to 10 pC | 1 to 20 Hz |
| Breathing | 100 to 500 pC | 0.1 to 0.5 Hz |
| Rolling over | 20 nC, sometimes more | whatever it likes |

I need all three in one recording, clipping only above 20 nC, with noise under 0.2 pC rms from 1 to 20 Hz and breathing not flattened, so flat down to about 0.05 Hz. After a roll or someone sitting on the bed, heartbeats should be readable again within 5 seconds of them settling.

Warmth matters too. When a body heats the film a few degrees over ten minutes, it pushes out a few nanoamps steadily, enough to pin one amplifier I tried. Damp is the other enemy: a fingerprint around the input was enough to upset the breathing signal.

It runs from whatever 5 V USB phone charger is by the bed. Those have no earth, so the whole box floats at some mains-frequency voltage, right beside the blanket wiring. Fifty and sixty hertz must be kept from eating the range before the converter, not just filtered afterwards.

Store at least 30 nights of 10 hours at 200 samples a second, with correct time and date even after a week in the post. If the plug is pulled, we lose seconds, not the night. Plugged into a laptop, it shows up as a drive. No radio.

One button marks "in bed". One light, dark overnight. Bursts from memory writes mustn't show in the trace. The film plug should lock.

Research only, not diagnosis. Amplifier, converter, processor and case size are up to you.
