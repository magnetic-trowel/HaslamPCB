# Two-zone fence alarm that listens through ordinary coax

Copper cable has gone missing from our heritage railway's yard twice, both times through a cut fence, and the commercial fence sensors cost more than the cable did. Flexed coax makes its own small electrical charge, and we would like to build on that.

Each zone is up to 300 m of RG-59 or RG-58 tied along a chain-link fence. The board sits in a plastic box at the gate and watches two zones. It should tell somebody climbing or cutting from a gusty night, and close the matching input on our existing alarm panel.

From the flexing on our test length we expect events between about 1 pC and 2 nC, mostly from 5 to 300 Hz. The cable itself is 20 to 30 nF, and with that connected I'd like the noise floor under 0.2 pC rms. Yard lighting cables run beside the fence, so allow for up to 1 nC of 50 Hz hum, right in the middle of that band.

Thieves may cut or short the coax first. That should raise a fault within ten seconds. We can fit whatever part you specify at the far end, but nothing powered.

The rest is simple:

- Supply 12 or 24 V DC from the alarm panel, 10.5 to 28 V in practice, under 100 mA
- Three relay outputs with changeover contacts, 30 V at 1 A: zone 1, zone 2, and a fault output that also drops out if power is lost
- A sensitivity knob and an alarm lamp per zone
- A headphone socket to hear either zone while walking the fence during setup

Three hundred metres of outdoor wire also collects nearby lightning. There is an earth rod at the gate. We accept losing a board to a direct strike, not to every storm in the valley. The surge parts must not add noise or crackle when damp. Relays clicking, or somebody tapping the box, must not look like a climber either.

It lives outdoors from -20 to 50 °C. Volunteers will solder replacements, so avoid leadless packages where possible. How the filtering and decision are split between analogue parts and a small microcontroller is up to you.
