# USB-C charging outlet for open boats and motorcycles: requirements

**Purpose.** A 45 W USB-C outlet that is permanently wired to the battery of an open boat or a motorcycle and lives uncovered in the cockpit or on the handlebar. The outlets we fit today come back with green contacts after one season, usually with nothing ever plugged in. This one has to recognise that its socket is wet, keep voltage off it until it dries, and tell the owner that this is why the phone isn't charging.

**What goes wrong.** The contacts of a USB-C socket are half a millimetre apart. A drop of sea water bridges them with a resistance that can be a few hundred ohms when fresh and climbs through tens of kilohms as it dries. Two things follow. The bridge can look like the pull-down resistor of a real device, so an ordinary charging controller cheerfully turns on 5 V into salt water. And any DC voltage left standing on a contact, even the weak pull-up used to look for a device, plates metal from one contact to the next for as long as the film is there.

**Moisture behaviour**
- Check before every application of power, and keep checking while idle and while charging.
- When wet: remove bus power and leave no steady bias on any contact. Testing for dryness has to be done in short, sparse pulses, with an average current through the film in the region of a microamp or less.
- Come back unaided once the socket has been dry for about a minute.
- Treat anything below roughly 100 kilohms between contacts as wet, and don't mistake a dry phone, a laptop or an electronically marked cable for water. Some of those present resistances of their own on the very pins that are convenient for sensing.

The sensing works with microamps at the most exposed contacts on the product, and those same contacts need ESD protection and must survive being bridged to 20 V indefinitely. Clamps leak, more so when hot, and add capacitance to pins that also carry the power negotiation signal. We expect this to be the hardest part of the design.

**Output.** USB Power Delivery source, 45 W total: 5, 9 and 15 V at up to 3 A and 20 V at up to 2.25 A, on ordinary 3 A cables. Charging only, no data to the vehicle. Older phones that don't negotiate should still get 5 V.

**Input.** 12 V and 24 V systems with one product, 9 to 32 V for full power, which is about 5.5 A at the bottom end. The installer adds a 7.5 A fuse. During engine cranking the input may sag to 6 V; losing the output then is acceptable as long as it returns by itself. It must survive reversed leads, and an alternator load dump of 58 V lasting 400 ms on 24 V vehicles. Switching off for that event is fine. The leads may be 3 m long and share a loom with ignition wiring.

**Battery drain.** The outlet is never switched off, so with nothing plugged in it may take no more than 100 µA from a 12.8 V battery, averaged and including the moisture checks. That is under 1 Ah in a year. It should also stop charging before it flattens a starter battery, on either system voltage.

**Indicator.** One LED visible from outside, with patterns distinguishable in daylight for: ready or charging, wet, battery too low, and fault (short or too hot). It may stay dark when idle, but must explain itself when someone plugs in and gets nothing.

**Mechanical and thermal.** The socket is a sealed-body type that looks out through the panel at one short end. Behind it is a sealed plastic box for a board of at most 75 x 40 mm, with 18 mm of height over it. The two power leads leave at the opposite end. We coat the board, but the coating has to stop short of the socket's contacts, so water that creeps past them reaches bare solder joints with battery-fed voltage not far away. Decide where the wet zone ends and what is allowed inside it.

There is no airflow. In a sunlit console the air around the box reaches 50 °C. At 45 W even a 92 % efficient converter leaves close to 4 W in there, so we accept a lower power offer when it gets hot, announced properly to the device, but not a sudden cut-out.

**Radio.** The boat's VHF antenna at 156 MHz and an FM radio are often within a metre or two, and the wiring makes a good aerial. A charger that opens the squelch will be unplugged and returned.

**Left to you.** Converter arrangement, whether a dedicated power delivery controller or a microcontroller runs the port, which contacts do the sensing, and how the test signal is made. We build in lots of 500 with ordinary assembled parts, so avoid anything with a single thin source of supply. Four layers is acceptable.
