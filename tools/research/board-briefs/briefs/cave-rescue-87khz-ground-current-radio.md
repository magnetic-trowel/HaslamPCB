# Through-rock voice radio for a cave rescue team, 87 kHz

When our volunteer cave rescue team has a casualty underground, one radio stays at the surface with the controller and one goes in with the party, and they talk through a few hundred metres of limestone with no cable between them. Our present sets are a home-built design from about 2001. They still work, but parts are obsolete. I want a new main board that talks to the old sets, because neighbouring teams will keep theirs for years.

That fixes the signal: single sideband voice, upper sideband, suppressed carrier at 87 kHz within 10 Hz, audio from roughly 300 Hz to 2.6 kHz, press to talk. Suppress the unwanted sideband by at least 40 dB.

There is no antenna in the usual sense. Two insulated wires run out in opposite directions to metal stakes or wet copper tape, 25 to 100 m apart, and we push current through the ground. The same pair is the receiving antenna. What the set sees depends on the ground: under 100 ohm in wet mud, a few kilohms on dry rock, and now and then a short or an open wire. I'd like 5 W peak envelope power into anything from 100 ohm to 1 kohm, with a simple operator-selected match if you need one, and reduced power but no damage outside that. Hold the output to 75 V RMS whatever the load, because people handle those stakes with wet hands.

On receive, speech should be just readable at 0.2 µV from a 300 ohm source. Underground it is very quiet, and the limit should be the earth, not our electronics. On the surface the same wires collect mains harmonics, a time-signal station at 77.5 kHz and static from storms miles away. A set just across the entrance chamber may be many millivolts, so the gain control needs a wide range, and it must recover quickly after transmitting.

Power is an external 12 V lithium iron phosphate pack, 6 Ah, 10 to 14.6 V, which someone will connect backwards. One pack must last 24 hours in the cold with ten percent of the time spent talking. The old set takes about 60 mA listening, and I'd like to stay near that.

Panel connections are a sealed handset with electret microphone, earpiece and talk button, an 8 ohm speaker of about 1 W, a volume and on/off control, a momentary beacon button that sends beeps, a power LED, and two binding posts for the earth wires. Add a short tone when the talk button is released; the other end cannot otherwise tell you have finished.

The catch is having all this in one sealed box. The transmitter puts tens of volts on the posts where, a moment later, a fraction of a microvolt has to be heard. Any converter or clock product landing between 87 and 90 kHz sits on top of the voice. One prototype was deafened by its own power supply. The surface wires also pick up lightning-induced surges, and those arrive at the receiver input first.

The board should fit within 160 x 75 mm, tolerate condensation and work from -5 to 40 °C. Our volunteers repair these, so avoid parts that can't be changed with hot air.

I don't mind whether the sideband is made with analogue phasing or in a processor. Loop antennas, text messaging, battery charging and the radio licence are not your problem.
