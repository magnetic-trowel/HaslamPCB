# Hand-cranked fetal heartbeat listener for rural clinics

Most of the fetal Dopplers in our forty rural clinics sit in a drawer waiting for batteries. I want one a trained midwife can crank.

One minute of cranking should give at least five minutes of listening. The hand generator gives rectified DC, 3 to 15 V depending on the arm, about 3 W at a steady pace. Store it in capacitors, not a battery.

A wired probe with separate transmit and receive crystals sends continuous 2 MHz ultrasound and picks up echoes of a few microvolts. Each crystal looks like roughly 100 ohms, through 1.5 m of cable. The heartbeat is a Doppler shift, mostly 100 Hz to 1 kHz. It plays through a small 8 ohm speaker, loud enough for a noisy ward, and a display shows 60 to 240 beats per minute, within 3. Add a volume knob and a charge indicator.

The crystals sit millimetres apart, so leakage thousands of times larger than the echo comes with it. Our last prototype whined whenever the power converter ran and howled at full volume.

Ultrasound output must stay below 20 mW/cm² at the probe face whatever the firmware or the crank does, and must stop when charge is too low for honest readings.

The handheld case gets dusty and dropped. Our workshop repairs with an ordinary iron, so avoid hidden pads if you can.
