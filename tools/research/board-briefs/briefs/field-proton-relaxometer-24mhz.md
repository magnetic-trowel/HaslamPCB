# 24 MHz proton relaxometer electronics for a hand-carried magnet

We measure moisture and oil in seed lots and soils by how fast their proton signal dies away. The magnet is a 2 kg permanent block the size of a thick paperback, about 0.57 T, with a 5 mm sample tube inside a seven-turn coil. Until now it has been driven by a rack of instruments. I want the electronics on one board so that a technician can take the whole thing to a grain store with a laptop.

A measurement is a train of radio pulses: one 90-degree pulse, then up to 5000 pulses of 180 degrees, with the sample answering by a faint echo in each gap. The board makes and amplifies the pulses, shares the one coil between transmitting and receiving, and digitises the echoes.

The coil lives in the magnet's tray with its own trimmers, already matched to 50 ohms with a loaded Q of about 30, on 30 cm of coax. About 5 W into 50 ohms should give a 90-degree pulse close to 7 microseconds. Pulse lengths from 2 to 50 microseconds, gaps from 100 microseconds to 5 milliseconds, and four selectable phases in 90-degree steps cover everything we do. The magnet drifts by roughly 0.11 % per degree, about 26 kHz, so the frequency must be settable from 22.5 to 25.5 MHz.

Our last attempt failed. The pulse is over 20 V peak on the cable. A wet sample answers with something like 100 microvolts, a dry seed with a few, and the coil is still ringing when the pulse ends. Short-lived signals are the interesting ones, so the receiver must be back to its normal gain and noise within 15 microseconds of the pulse. Ours took 80: the switch, the first amplifier and the filters behind it each needed time to recover.

The second trouble was quieter. Our signal source never stopped, and some of it reached the coil through the idle power stage and sat right on top of the echoes. From full pulse to the receiver's noise floor is about 155 dB. While we listen, neither carrier leaking through nor hiss from the power stage may be visible above that floor. Turning the source off and on again is no cure if it comes back at a different phase, because we add up repeated scans and the echoes must line up across the whole train.

I would like a receiver noise figure of 3 dB or better including whatever protects it, and 100 kHz of usable bandwidth either side of the carrier. The in-phase and quadrature samples from every echo should reach the laptop over USB. They can follow after the train if the link can't keep up.

Power is a 12 V battery pack, 10 to 15 V, shared with nothing. The last echo must be excited as strongly as the first. A day in the field is a few hundred scans, none longer than five seconds, so I would like under 1 W between scans.

The board mounts in the lid of the carrying case, 160 x 100 mm at most, probe connector on one short side, USB and battery on the other. It sees 0 to 40 °C. No hand-tuned duplexer, please: the published design we copied needed capacitors chosen with a spectrum analyser for each unit. One alignment step from the laptop is fine.

Processor, converters, receiver architecture and transmit/receive switching are your choice. The magnet, coil and laptop software are ours.
