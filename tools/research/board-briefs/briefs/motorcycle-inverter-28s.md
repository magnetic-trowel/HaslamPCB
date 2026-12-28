# Motor inverter for my electric motorcycle conversion, 28S pack

You've built more of these than I have, so tell me where I'm being daft.

I'm converting a 125-class road bike. I've been through two VESC-type controllers that stop at 60-75 V and I've outgrown them. The new pack is 28S lithium-ion: 118 V straight off the charger, about 101 V nominal, 84 V when I should have gone home already. The motor is a mid-mounted permanent magnet machine, roughly 100 µH between any two leads. It wants 100 A rms per phase continuously and 200 A peak of the sine (about 141 A rms) for 20 seconds pulling out of junctions. By my sums that's around 12 kW steady and 17 kW flat out, so the pack leads see up to 170 A or so. Switching somewhere around 16 kHz, so it doesn't whine.

One device per switch won't do it. I expect three or four 150 V MOSFETs in parallel for each of the six positions, and this is the bit that frightens me. I've seen photos of home-made boards where one FET of the group did all the work and died first. They need to share while they're on and also during the few tens of nanoseconds when they're changing over. And 150 V parts on a 118 V pack don't leave much room for ringing. If you'd rather use 200 V parts and eat the extra resistance, make the case. I'd listen.

What it bolts to: I have an aluminium cold plate, 220 x 140 mm, that gets to 65 °C on a bad day. Budget something like 150 W of heat going into it at the continuous rating. The board shouldn't be bigger than the plate, and the compartment leaves 55 mm above the plate for board, capacitors and everything. Battery cables come in from one short end and the three phase cables leave from the other. They're 25 mm² with M6 lugs, and I will tug on them, so the joints can't rely on solder to stay put. I can cut and drill copper bar if you tell me what shape. I don't believe PCB copper alone will carry this, and I'd rather not pay for anything exotic from the board house.

The pack floats. Neither end touches the frame, and I want it to stay that way, because the frame, handlebar wiring and laptop are all things I hold. Everything on the rider's side has to be properly isolated from the pack:

- 12 V from the bike's existing converter, 9 to 15 V, for the control side and the contactor
- CAN at 500 kbit/s to the battery management system and dash
- a 5 V Hall throttle with two tracks, a brake switch, a kill switch and a sidestand switch
- motor position: Hall sensors today, a sin/cos encoder later, both 5 V, plus the winding thermistor, all in one cable that runs 60 cm right beside the phase leads
- USB or a debug header for tuning, possibly while the thing is live

Firmware is field-oriented control on an STM32G4, which I already have running on a small dev board. It needs phase currents good to a couple of percent up to 250 A peak, and pack voltage. I'd like FET temperature for each phase too.

Now the protections, because I write bugs. Overcurrent has to switch all six positions off in hardware within a few microseconds, whatever the processor is doing, and stay off until it's told otherwise. A shoot-through or a shorted phase cable is a much faster disaster than an ordinary overload, so don't assume one trip covers both. The kill switch also has to work without firmware. With 12 V missing or sagging, or the processor in reset, every FET must be held off.

The board also runs the main contactor (12 V coil, 2 A to pull in, less to hold) and pre-charges the capacitors before it closes. If pre-charge isn't getting anywhere, say because something is shorted, it should give up without cooking itself. The capacitors must also bleed below 60 V within a minute of the contactor opening.

One more nasty case: the contactor or the BMS opens while I'm regenerating, at maybe 5 kW. There's nowhere for that power to go except the capacitors, and I reckon that's under a millisecond before the FETs are over their limit. Firmware alone doesn't sound fast enough. The motor's own back-EMF stays below 110 V peak line to line at top speed, so with the FETs off it can't overvolt them by itself, though it will still push current into a low pack.

It'll get vibration, road spray outside the box and condensation inside it, from -10 to 45 °C air. I'll coat the board.

Gate drivers, current sensors, capacitor type and how the board and bars stack up are yours. I'm not after a charger, a 12 V converter or a dash.
