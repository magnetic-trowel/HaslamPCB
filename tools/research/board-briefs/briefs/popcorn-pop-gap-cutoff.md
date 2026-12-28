# Popcorn listener that cuts the microwave off in time

One board in a small plastic case that clings by magnets to the side of a household microwave oven, hears the popcorn through the steel, and switches the oven off when the popping dies down. The other pieces exist, so interfaces first.

| Connection | What it is |
|---|---|
| Sensor | 27 mm piezo disc, about 20 nF, bonded to the case floor and pressed against the oven wall; its two wires are about 3 cm long |
| Cable to relay box | 3 m, unshielded, three wires: 5 V, ground, hold line. Connector on our side is your choice, but it must latch |
| Hold line | the box keeps the oven's socket live only while this line is driven to at least 3 V at 5 mA; released, the socket goes dead |
| User | one button, one knob, two lamps, a sounder that carries across a kitchen |

**Supply and limits.** 5 V ±10 % from the relay box, 200 mA for everything including the sounder. Expect ripple from the box's switching supply. The case takes a board of 60 x 45 mm at most, with parts no taller than 12 mm. Outside of the oven: up to 50 °C, greasy steam.

**Behaviour.** The socket is normally live. Pressing the button arms the listener for one bag. When the gap between pops reaches the knob setting, 1.5 to 3 seconds, sound the alarm and release the hold line within a quarter of a second. The thin start of the bag must not look like the thin end. If nothing recognisable has been heard after six minutes, cut off anyway. After a cut-off, or when lost power comes back, the socket stays dead until the button is pressed: an oven with a mechanical timer starts again the moment its power returns. A crash, a pulled cable or a lost supply must also end with the oven off.

**The listening problem.** I have not measured enough ovens to give one signal level. Plan for pops from some tens of microvolts to tens of millivolts at the disc, on top of fan rumble and the buzz of the high-voltage transformer. A missed pop stretches the gap and stops the bag early; a door click or turntable rattle counted as a pop burns it. I would like at least 19 of 20 separate pops caught once the bag has slowed to one per second.

The oven also leaks. US rules allow an oven in service 5 mW/cm² at 5 cm, which is about 137 V/m at 2.45 GHz, and we sit a hand's width from the door seal. In a transformer oven the magnetron runs in bursts at mains frequency, so any junction that rectifies that field produces a 50 or 60 Hz buzz with harmonics all through the pop band. Both the sensor leads and the 3 m cable are aerials for it. My breadboard heard the magnetron far better than the corn.

**Left to you.** The front end, the split between analogue detection and firmware, and the processor. I do need to record what the detector hears during a real bag through some service connection, because I will tune it on a dozen ovens. No wireless, no app. The relay box and its mains wiring are not part of this job.
