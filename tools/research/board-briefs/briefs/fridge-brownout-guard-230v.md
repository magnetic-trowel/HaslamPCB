# Plug-in brownout guard for a household fridge

Where I live the mains sags for hours and drops out for a second at a time, and both kill fridge compressors. I want a cheap guard that sits between the wall socket and the fridge and that a local repair shop can fix with a soldering iron. No microcontroller, no transformer, through-hole parts where possible.

What it does:

- Disconnects the fridge when the mains (50 Hz) stays below about 200 V, or within a few cycles of passing 265 V. Within 5 V is good enough.
- Waits three minutes after the mains is healthy again before reconnecting, including after first plug-in. Another dropout during the wait starts the three minutes over. A supply hovering at a limit must not make the relay chatter.
- Shows three lamps: fridge on, waiting, mains bad.

The load:

- A single-phase compressor fridge, about 1 A running and 10 A for up to a second while starting. A relay switches it.
- On our long village feeder that start can pull the line down to 160 V. The guard must hold the relay in and ignore a dip it caused itself.
- A real outage longer than about 0.1 s still has to count, because the compressor is then restarting against pressure.

The awkward parts:

- The guard is powered from the same mains it is judging. The relay has to pull in firmly at 200 V without the supply parts cooking at 265 V in a closed box at 45 °C.
- When the neutral breaks somewhere up the road, the socket can sit near 400 V for an hour. The fridge must be off, and the guard must not burn. Surviving is preferred; a blown fuse is acceptable.
- Lightning surges are common.
- Everything on the board is live, including the low-voltage side. The plastic case is the insulation, so lamps are viewed through it and nothing metal reaches outside. Sockets here can be wired either way round. Pulling the plug must not leave a shock on its pins.

Mains in and out land on screw terminals; earth passes straight through. Keep it to 80 x 60 mm, one or two layers. Timing and sensing are up to you.
