# Two-antenna noise nuller for shortwave listeners

Half the members of our radio club live in flats, and for most of them the shortwave bands have vanished under a neighbour's solar inverter. We want to run a build evening around a box that fixes this the old way: take the main antenna, take a second small antenna that hears mostly the noise, adjust the second signal's strength and phase with knobs, and add the two so the noise cancels.

It should cover 1.8 to 30 MHz, in switched ranges if that helps, with 50 ohm BNCs for main antenna, noise antenna and receiver. For one steady source we'd like a 40 dB null at any phase relationship between the antennas. That takes better than 0.1 dB in amplitude and half a degree in phase, set by hand, so coarse controls alone won't do. The noise may arrive on the small antenna anywhere from 20 dB weaker to 10 dB stronger than on the main one.

A null that wanders is what kills these projects. It has to stay put when you take your hand off the knob, and still be 35 dB deep after half an hour. The main path should have roughly unity gain and, with the noise channel turned down, a noise figure under 10 dB. Both inputs also see big broadcast stations, so I'd ask for a third-order output intercept near +30 dBm; otherwise we'd swap inverter hash for phantom stations.

Several members share the antenna with a 100 W transceiver. The box must therefore pass transmit power straight through when the rig grounds its PTT line, when the box is off, and, because someone will forget the PTT lead, when it senses RF. The noise antenna will be a few metres from the transmitting one and has to survive that.

Power is 12 V nominal, 11 to 15 V, under 400 mA. In practice it will be a cheap switching adapter, whose own hash arrives by another route and can't be nulled.

Controls go along the front edge, connectors along the back, in a metal box. Members will solder the controls and connectors; small parts can come fitted. No microcontroller, no display, no oscillator of any kind on the board. The phase-shifting method is your choice.
