# Cable tester for 144-wire harnesses that also spots bad crimps

A crimp holding on by two strands still beeps. That's the trouble with how our small cable shop checks its harnesses, which have 18, 36, 72 or 144 wires, run up to about 10 m, and get tested with a buzzer and a lot of patience.

What I want is a box where you plug in a cable known to be good, press Learn, and from then on every cable gets a pass or a list of faults: open, shorted, swapped, or connected but too resistive. A full 144-wire test should finish within 5 seconds.

**The connections.** There are 144 points for each end of the cable, 288 altogether. The shop's connectors vary, so each end goes through a plug-in adapter: a plain passive board that we'll make per connector family. You pick the two adapter connectors on the main board. They'll be swapped several times a day for years. Don't assume a fault runs from one end to the other. Two pins shorted inside the same plug is one of the commonest mistakes here.

**The resistance part.** Good wires measure anywhere from 50 milliohms to 2 ohms depending on gauge and length, so the test is really "is this wire worse than it was in the good cable?" On wires below half an ohm I want to catch an extra 20 milliohms, with readings repeating to about 5 while the cable stays plugged in. Longer, thinner wires change by more than that when the room warms up, so an extra 5 % is fine there. At 10 mA, 20 milliohms is only 200 microvolts, and any electronic switch I can afford at this quantity is itself a few ohms and drifts as it warms. How you get round that is yours, but every extra part gets multiplied by 288. I accept that the adapter contacts will be included in the reading.

**Shorts and oddities.** Anything under about 50 kilohms between wires that shouldn't be joined counts as a short. A few harnesses have diodes or a 120 ohm resistor inside, and those should be learned as what they are, not reported as a fault. Please keep the open-circuit test voltage to 5 V or less. My first attempt, on 36 pins with shift registers, had outputs fighting each other through a shorted cable until one died. No cable, however badly wired, should be able to hurt this box.

Also, a long screened cable dragged across a carpet arrives charged, and somebody will plug it in while a test is running. Every one of the 288 points has to take that, but protection that leaks or adds its own path would spoil the short test.

**The rest.** It runs from a 12 V plug-in supply. USB to a PC carries the full fault list and saved cable definitions, but the box must also work alone: a small display on a header, Learn and Test buttons, a foot switch jack, red and green lamps, and room to store 50 cables. Any microcontroller I can program over USB is fine.

I'd like the two adapter connectors side by side along the front, with power and USB at the back. Board size is up to you, and I expect the wiring from those connectors to the switches to drive it, so choose the layer count that makes it sensible. High-voltage insulation testing is a different machine; leave it out.
