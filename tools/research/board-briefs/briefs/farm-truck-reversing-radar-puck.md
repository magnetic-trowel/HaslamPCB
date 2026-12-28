# Reversing and blind-spot radar puck for farm trucks and trailers

Ultrasonic parking sensors last about a month on farm trucks that work off dirt tracks. They cake over, go blind and nobody notices until something gets hit. For eleven trucks and nine trailers I want a sealed radar puck, about 80 mm across, that bolts behind a plastic bumper or in its own plastic nose on a trailer.

It should pick up a standing person at 12 m straight behind and at 5 m when they are 45 degrees off to the side, and a vehicle at 15 m. The near limit is 0.3 m. Ten updates a second, with the warning on the bus within 200 ms. Distance zones plus left, centre or right are enough. Use the 76-81 GHz vehicle band, since 60 GHz isn't cleared for trucks everywhere we go. I'd expect a single-chip radar with the antennas in the package and its own processor; we will supply the chip if the assembler doesn't stock it.

One sealed cable, up to 10 m, carries power, CAN and two position-select wires that the harness ties to ground, so any spare works as left, right or rear. CAN is 250 kbit/s J1939 to our cab display, with up to four pucks on the bus. Software updates should go over CAN.

Supply is 9 to 32 V from 12 V or 24 V vehicles, with crank dips (a restart is fine if it is working again within 2 s), 36 V jump starts for minutes, reversed batteries, and load dump clamped near 60 V for up to 400 ms. The radar chip averages about 2 W, with much higher bursts every frame. Its RF supplies tolerate only microvolts to tens of microvolts of ripple at some frequencies, and anything above that can appear as an object that isn't there.

The antennas look out through the lid, so whatever sits near them, and the gap to the plastic, changes what the radar sees. The heat has to leave through the back, into an aluminium plate, in still air, -30 to 65 °C.

Wet mud will blind radar too. When that happens I want a "cannot see" message, never a clear zone. This is a driver aid, not a certified safety system.
