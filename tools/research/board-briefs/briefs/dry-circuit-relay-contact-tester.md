# Handheld tester for relay contacts, in the panel

Relays that switch almost nothing, like PLC inputs and alarm loops, grow a film on their contacts and quit without warning. Our food plant's control panels are full of them, and my multimeter either punches through the film or can't see milliohms. I want something I can clip on with the relay still in its socket.

There are two circuits to clip to:

- **Contacts:** four-wire Kelvin clips on 1 m leads. Measure 1 mΩ to 100 Ω, to 2 % plus 0.2 mΩ, never putting more than 20 mV across an open contact or 100 mA through a closed one. That is the usual dry-circuit limit.
- **Coil:** a second pair that only listens. The plant operates the relay, anything from 5 V DC to 230 V AC. I want pull-in, bounce and release times, to 0.1 ms on DC coils. On AC coils half a mains cycle is close enough.

The first closure is the valuable one, because working the relay wipes the film off. Catch timing and resistance on that single operation.

The contact circuit should be dead when I test. One day it won't be. If the clips land on 24 V DC or 230 V mains, the tester must show LIVE, push no current into the plant, and work normally afterwards, with no fuse to change. Coil and contacts can sit on different phases, or one on mains and the other on 24 V, so keep them fully separate. Assume a category III 300 V installation, and my hands around a plastic case.

Even at 100 mA, 1 mΩ is only 100 µV. The clips and leads are different metals warmed by my hand, and whatever stands off the mains sits in that same path, leaking and making microvolts of its own.

It runs from two AA cells, an hour of testing a day for a month. No charging socket or USB, since the leads may be live. A small display and two buttons, plus Bluetooth to pull the last few hundred results to a phone.

The board should fit a one-hand case, about 150 x 75 mm. How you make, protect and measure the signal is yours to choose.
