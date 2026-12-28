# Pi board that logs a camper van's CAN bus and goes to sleep with it

In the camper vans I fit out, more and more of the kit talks on one CAN bus: the battery monitor, the charger, the diesel heater gateway. When a customer rings to say the heater cut out on Tuesday night, I'd love to have a record. A Raspberry Pi Zero 2 W can easily keep one, but left running it takes about 2 W, or 4 Ah a day, and that flattens a 100 Ah leisure battery in less than a month of storage.

I'm after a board that plugs onto the Pi's 40-pin header, powers it from the leisure battery and listens to the bus. When the bus has been silent for ten minutes the Pi shuts down, and once it really has, the board cuts its power completely. When traffic starts again the Pi comes back by itself.

**The bus.** 250 kbit/s, ordinary CAN, on a pluggable screw terminal: high, low and ground. It already has both its terminators. My board only listens. It must never be able to upset the bus, even with the wrong settings or a crashed Pi, so I don't want that left to software.

**Sleeping.** Under 1 mA from the battery with the Pi off, including whatever is listening for traffic. Losing the messages from the half minute the Pi needs to boot is fine.

**Shutting down.** Pulling the power on a Pi while it writes is how you end up with a dead card, and I've had two. If it still hasn't finished after 90 seconds, cut it anyway. Watch the awkward moment too: traffic often comes back while the Pi is halfway through shutting down. It should finish, lose power, and start again, not sit there halted for a month.

**Supply.** 9 to 16 V on 3 m of cable from a fused feed. Pumps and fans on the same battery put the usual switching spikes on it, but there's no alternator directly behind it. Someone will connect it backwards. The Pi with its USB stick needs 5 V at up to 1.5 A. The board lives in a closed locker beside the heater that reaches 45 °C.

**Fit.** It should bolt to the Pi Zero's four holes. It can be bigger than the Zero, as long as the memory card and USB sockets stay reachable. I never power the Pi by USB while it's in the van.

The choice of CAN parts is yours, as long as standard Raspberry Pi OS already has the driver. One light for "Pi powered" is enough.
