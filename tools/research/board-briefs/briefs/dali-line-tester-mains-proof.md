# Pocket DALI line tester that shrugs off 230 V

DALI control pairs usually share a five-core cable with the mains, so sooner or later an electrician finds 230 V where the 16 V bus should be. I want a two-lead battery tool that is safe to clip on before anyone knows which it is.

**Order of work.** It looks for mains first and warns. If there is none, it measures the bus voltage (0 to 30 V, within 0.2 V), then what the bus supply can deliver, up to 250 mA. After that it decodes traffic at 1200 bit/s and can send commands. On a dead line it can act as the supply itself: 16 V, limited to 50 mA, enough for a dozen fittings. It must refuse on a live bus.

**The hard part.** The leads must take 264 V AC between them indefinitely, either way round, with no fuse to change. Yet the same two leads pass 250 mA with less than 1 V lost in the tool. The nasty case is someone closing the breaker while the tool is loading or powering the line: up to 373 V peak arrives on a path that is switched on. It has to survive that and go back to working.

Also:

- A dead pair running 100 m beside mains picks up tens of volts by capacitance. That is not a miswire; tell the two apart.
- Loading a 22.5 V bus at 250 mA is over 5 W, in a pocket case. It also looks like a bus failure to the fittings if it lasts about half a second, so take the reading in well under 100 ms.
- DALI is not a touch-safe circuit. The user's fingers, the buttons and the USB-C charging port need reinforced insulation from the leads, for CAT III 300 V, including while charging.

Single lithium cell, eight hours of listening with the screen on, two hours powering a line at full current. Small graphic display, four buttons, buzzer.

The case is 150 x 75 mm outside, shrouded 4 mm lead sockets at one end, USB at the other. Dusty sites, -10 to 45 °C. It won't be sold as a voltage prover. How you block, isolate and sense is up to you.
