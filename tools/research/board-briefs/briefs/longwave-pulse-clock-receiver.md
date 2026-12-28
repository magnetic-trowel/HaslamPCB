# Longwave timing receiver to back up the GPS clock

At the harbours I service, the radar recorders, radio logging and phone system all take their time from a GPS receiver. When GPS gets jammed they drift apart and I get the phone call. There is still a 100 kHz eLoran transmitter in the north of England. I want a box in the equipment room that listens to it and keeps the clocks right without satellites.

What it gives out: one pulse per second (5 V logic able to drive 50 ohms) and a 10 MHz sine for 50 ohms, about 1 V rms, both on BNC. While the station is being received, the pulse should stay within 200 ns of where I set it, not counting slow seasonal changes in the radio path, which nobody can help. If the station goes off, I'd like no more than 10 µs of wander in the first hour, even if the room changes by 2 °C. A third BNC takes the 5 V pulse from a GPS receiver, connected only on a good day so the box can learn its fixed delay.

The aerial is two ferrite rods at right angles in a plastic housing. Each rod is 200 mm long with a winding of about 1 mH, and comes in on its own 2 m screened twisted pair; pick any locking plug. The signal at the winding runs from under 1 µV to about 100 µV. Both rods have to be sampled at the same moment.

What people who used to run these receivers tell me:

- The station sends groups of eight short bursts, 1 ms apart. A copy of each burst bounces off the sky and turns up a few tens of microseconds late, sometimes stronger than the real one. Only the first few cycles of the burst can be trusted. A narrow filter smears the two together; a wide one lets in rubbish.
- Any delay in the filter goes straight into my one-second pulse. If it delays by 40 µs and shifts by 1 % between winter and summer, that is 400 ns gone.
- Everything from 90 to 110 kHz is the wanted signal, just where cheap power supplies make their noise. A friend's attempt heard its own voltage converter better than the transmitter. Network and processor activity can get in the same way.

Power is a 12 V plug-in supply, and assume it's a nasty one: 10 to 15 V with plenty of hash on it. Under 8 W while warming up and about 4 W after that.

It needs a processor strong enough to match the burst pattern across thousands of repeats, 100 Mbit Ethernet for a status page and for serving network time, and a USB port for loading software. Front lights for power, station heard, locked, and running on its own. A volt-free relay contact, 30 V 1 A, should close for the alarm panel if lock is lost or the power fails.

The board goes in a metal rack box. The aerial plugs come in at one end, and I'd like network, power and relay at the other. Height above the board is limited to 30 mm. The room stays between 5 and 40 °C.

Filtering, oscillator and how it is steered, and processor are your decisions. The aerial itself, position finding and other countries' stations can be left out.
