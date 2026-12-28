# Solar charger I don't have to unplug to hear anything

Every tracking charger I've tried puts hash across 80 to 20 metres as soon as the sun comes out. My portable HF station is a folding solar panel, a lithium battery and a 100 W transceiver, so I pull the panel lead, listen, plug it back in, and watch the battery sag through the afternoon. I want a charger that can share a table with the receiver and stay on.

The panel is a 100 to 150 W folding type, about 18 V at its best point and never above 25 V open circuit, on 5 m of two-core cable. The battery is a four-cell LiFePO4 pack of 20 to 50 Ah with its own protection board, on about half a metre of wire, charged to 14.4 V. Give me 10 A of charge with proper maximum power tracking.

The radio runs from a load output on the charger so I can see what it uses. It draws around 1 A on receive and 21 A on transmit peaks, following my voice. The load path must not lose more than 0.2 V at 22 A, because transceivers get unhappy below about 11.7 V. It should disconnect the load when the battery is nearly empty without chattering as I key up.

Now the noise. In my tests a ferrite ring on the panel lead did nothing when the hash was arriving through the radio's power lead, and on a friend's station the panel wiring itself was the transmitter. All three pairs of wires leaving this box are antennas, and the worst of it is current flowing the same way on both wires of a pair. My target, at the full 10 A, is 10 dBµV or less on each lead from 1.8 to 30 MHz, measured with a 50 ohm line network and a 9 kHz average detector. That is far below the car-radio limits. I'll live with isolated harmonics up to 20 dBµV, but not with a raised floor between them: I can tune around a birdie that stays put, and I can't tune around hiss. That applies at light load too, when some converters skip pulses.

I'd accept 94 % efficiency at full power. It goes in a closed die-cast aluminium box with no fan at up to 40 °C in the sun, and the box can be the heatsink.

A few things that will happen to it:

- The battery's protection board will open while it is charging at 10 A. The load output must stay under 15.5 V when that happens, because the radio is still connected.
- The panel or the battery will be connected backwards, or in the wrong order.
- I'll be transmitting 100 W into a wire a few metres away. The charger shouldn't reset or shut off the load.
- It will be left connected overnight. Under 1 mA from the battery in the dark.
- Mornings are cold, and this chemistry must not be charged below 0 °C. A sensor on a lead at the battery is fine.

Three LEDs and a button are enough. Charge and load readings can come out over a USB port that I'll only use at home, so the noise target doesn't apply then. No Bluetooth.

The converter type, switching frequency, filtering and how the board meets the box are up to you. I care more about a quiet band than about size or cost.
