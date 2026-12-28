# Firing board for a battery pack's pyrotechnic disconnect

The pack is 400 V nominal, 450 V charged, and carries up to 600 A in normal peaks. Its melting fuse handles a dead short but is far too slow at 1500 to 3000 A. We are adding an off-the-shelf automotive pyrotechnic disconnect, and this board decides when to fire it. It sits inside the pack, -40 to 85 °C.

**Sensing.** A 50 µΩ shunt in the pack negative: 75 mV at the 1500 A trip point, at pack potential. Fault current rises at up to 20 A/µs. A fault can flow in either direction. Start the firing pulse within 100 µs of crossing the threshold, but ignore inverter disturbances under 20 µs. The threshold must hold within 10 %.

**Firing.** The initiator is 1.7 to 2.5 Ω on a metre of twisted pair. It needs at least 1.75 A for 0.5 ms, rising faster than 8 mA/µs. It is only guaranteed not to fire at 0.4 A or below, which a single shorted transistor would easily exceed, and that metre of cable is an aerial. No single failed component, ESD strike, brown-out or connector plugged in live may fire it.

**Supply.** Vehicle 12 V: 8 to 16 V working, 6 V in cranking, load dump clamped to 35 V. A crash may tear this wiring off, so for 50 ms afterwards the board must still be able to detect a short and fire once. The 12 V, CAN and initiator wiring all share vehicle ground. The shunt does not, and needs reinforced insulation from them.

**Health.** While armed, keep checking the initiator's resistance, the stored energy and each switch in the firing path. Any test current stays well under 100 mA, even if the test circuit fails. Report over CAN at 500 kbit/s, plus one wire that signals a fault when it goes open. Any processor may only supervise; the trip must work with it hung.

**Service.** I want a removable arming plug, with the board visibly safe when it is out, and a way to run a complete trip into a dummy resistor without arming the real thing.

Integrated firing driver or discrete is your decision, as are the isolation scheme and how the energy is stored.
