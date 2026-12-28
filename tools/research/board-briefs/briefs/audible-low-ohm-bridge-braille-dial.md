# Audible low-ohm meter with a braille dial

A milliohm display is no use to me: I repair amplifiers and motors blind. I want a handheld that beeps whenever the resistance between its probes is below the setting of a big knob. I turn the knob until the beep just stops and read the braille scale.

Three ranges on a rotary switch I can feel: 0-1, 0-10 and 0-100 ohms. The lowest must read within 20 milliohms, and the beep point should repeat within 2. Lead and switch resistance has spoiled that range before, so use four-wire probes.

It has to be gentle: never more than 0.6 V or 10 mA into the board under test, on any range. At 10 mA, 2 milliohms is only 20 microvolts. The beeper pulls pulses from the same batteries, and a tone that stutters at balance is useless to me.

Windings must read their true DC resistance. Letting go of a 1 henry winding must not hurt it, nor must touching a 24 V rail by mistake.

Two AA cells. It should turn itself off after a few idle minutes and then draw under 5 microamps. Accuracy must not shift as the cells run down, and a different sound should tell me they are low.

Small speaker, earphone socket, no lights. The knob and switch mount on the board through the lid, leaving room for a 90 mm dial. I'd prefer no microcontroller.
