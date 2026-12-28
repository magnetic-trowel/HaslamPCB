# Proportional valve amplifier for joystick conversions on older tractors

Older tractors and forestry cranes come to us with lever valves and leave with joysticks. The hydraulics are two spools, each with a pair of proportional coils (raise/lower, left/right). We need one controller that fits all of these machines.

**Interfaces, all through one sealed automotive connector forming the wall of the box**

| Item | Detail |
|---|---|
| Supply | 12 V or 24 V vehicle battery, same unit, no selector |
| Valve outputs | four coils, up to 1.5 A each, wiring up to 5 m |
| Joysticks | two axes, each with two opposed 0.5 to 4.5 V tracks, ratiometric to a 5 V supply we provide, 20 mA per axis |
| CAN | 250 kbit/s, for setup, diagnostics and optional remote commands |
| Enable | operator-presence switch to battery positive |

The coils are 12 V types, 5 ohm at 20 °C, on both kinds of machine. After an hour's work they run 100 °C hotter and their resistance is up by nearly 40 %, so a fixed duty cycle makes the crane slow down through the morning. Regulate the current. We want the true average within 2 % of full scale from 100 mA to 1.5 A, cold or hot, at any battery voltage from 12 to 30 V. The spools stick unless the current carries a small ripple, so we need adjustable dither, 30 to 150 Hz and up to 300 mA peak to peak, that doesn't shift the average. It may shrink where battery voltage or a low setting leaves no room. Only one coil of a pair is ever on, so two coils is the worst real load.

**Stopping.** A ram that keeps moving can kill someone. Any single fault, including a failed output transistor, a hung processor, a broken joystick wire, or a chafed coil wire touching battery or chassis, must leave the spools centred: affected coil current below 100 mA within 100 ms. There must be two independent ways to cut the coils, and the unit has to prove both work at every power-up without moving anything. Both wires of every coil return to the unit; we don't rely on chassis. Loss of the enable switch stops everything whatever the software is doing. After any stop, outputs stay off until the joysticks have been seen at centre.

**The electrical system is rough.** Expect 6 V while cranking, during which nothing may twitch, and a battery connected backwards. Many alternators have no surge clamp: if the battery lead falls off, assume 100 V on a 12 V machine and 200 V on a 24 V one, decaying over a few tenths of a second. The unit may shut down during that, but must survive and recover.

The box is sealed, has no fan, and bolts to a cab frame or crane post: -30 to +70 °C, constant vibration, diesel and pressure washing. We will pot or coat the board. It should fit a housing with about 120 x 100 mm inside, 25 mm above the board.

One more thing learnt the hard way: the joystick readings must not move when coils switch. On an earlier unit the coil and joystick returns shared a wire, and one axis crept whenever the other was used.

Processor, output topology and the survival strategy are yours. Four layers is fine. We write the firmware and handle the formal safety assessment.
