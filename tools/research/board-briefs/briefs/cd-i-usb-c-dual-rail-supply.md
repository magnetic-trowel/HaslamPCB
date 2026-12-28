# USB-C supply for a CD-i player: +5 V 3 A, -5 V 0.2 A

**Need.** Replace the failed external brick of an early-1990s Philips CD-i player. The console cannot be replaced. Protecting it ranks above every other requirement.

**Input.** USB-C receptacle, power only. Load is 15 W + 1 W, more than a 5 V 3 A charger delivers, so it needs the charger's 9 V. Must run from a 20 W phone charger (9 V, 2.22 A) as well as a 27 W one, so full load must draw under 2.2 A even when the cable sags to 8.5 V. If 9 V is not granted, both outputs stay off and an LED says so.

**Outputs.** Measured at the board terminals:

| Rail | Load | Tolerance | Ripple |
|---|---|---|---|
| +5 V | 0.3 to 3 A | ±3 % | 20 mV p-p |
| -5 V | 0 to 0.2 A | ±5 % | 10 mV p-p |

Inrush: assume 1000 µF inside the console on +5 V. It must not trip the charger or the supply's own protection.

**Noise.** Both rails reach analogue video and audio circuits. Switching residue below about 5 MHz shows as moving bars on the picture; anything that drops to audio rate at light load is heard. Expect the small inverter to be the worse offender.

**Sequencing.** Rails rise and fall together, within 10 ms of each other. Neither may stay up alone, including when the other is shorted or the cable is pulled. Neither rail may be dragged to the wrong polarity.

**Overvoltage.** A single failure in the +5 V converter puts 9 V on the console. Something independent of that converter must stop +5 V exceeding 6 V, and stay tripped until the cable is removed.

**Switch.** A two-pin header for a panel switch on 300 mm of wire carrying only a few milliamps. Off means both outputs discharged below 0.5 V within a second.

**Mechanical.** USB on one short edge, output terminals opposite. Fits a closed plastic case, no vents, 40 °C room, no fan. Case is printed to suit.

**Output lead.** Screw terminals: +5 V, -5 V, ground. I wire the console plug by hand.

**Open.** Converter types, trigger part, protection method. No firmware wanted.
