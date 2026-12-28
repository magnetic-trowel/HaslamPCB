# Battery-free classroom clock electronics with WWVB time setting

**Purpose.** Schools have a clock in every room and nobody to change the cells. We want a replacement board for a 30 cm plastic-cased wall clock that runs from room light, shows the right minute, and never needs a ladder. Target life is ten years.

**Light.** A 50 cm² amorphous silicon cell sits behind a window in the dial. At 200 lux it gives about 240 µW near 3 V; assume that for 8 hours on school days and darkness otherwise. The hands must keep moving through a four-day dark weekend. In a longer closure they may stop, but the clock should keep time internally for two weeks, remember where the hands are, and step them forward when the lights return. If it ever goes completely flat it must restart from light alone.

**Movement.** No second hand. One stepper coil, about 200 ohm, takes a 1.5 V, 50 ms pulse once a minute, polarity alternating. A missed step means a wrong clock.

**Radio.** Time comes from WWVB: 60 kHz, amplitude-coded at one bit per second, received on a tuned ferrite rod. We need a lock at 50 µV/m. Allow up to 30 minutes of listening a night, and no more than a second of drift per day if a night fails. The rod may be mounted on the board or up to 15 cm away on leads, but it has to lie horizontally.

**The difficulty.** Our first prototype synchronised on the bench from a battery and never on its own harvester. The converter's bursts, the coil pulses and even logic running from a watch crystal have energy at or near 60 kHz, and the rod hears all of it. Metal close to the rod also pulls its tuning.

**Budget.** Average load has to stay well below the average harvest, so count storage leakage as a load. It can easily exceed the electronics.

**Fit.** The space below the movement is 120 x 45 mm and 15 mm deep. Two controls are reachable from the back: time zone, including no daylight saving, and a button to tell the board the hands are at twelve.

Harvester, storage type, processor and receiver are your choice. Storage must not be something a school has to replace.
