# 10 V travelling standard that arrives still warm

Four of us compare voltmeters by posting a reference round in a loop. One that cools on the way comes back slightly different, and nobody can say by how much. I want one that never cools.

The heart is an ovenised buried zener, LTZ1000A or an equal, at roughly 7.2 V. Scale that to 10 V, buffer it, and bring it to a pair of low-thermal copper binding posts. Targets: 1 ppm drift per year once aged, 0.1 ppm/K overall from 15 to 35 °C, and noise below 0.4 µV rms from 0.1 to 10 Hz. From no load to 2 mA, the voltage at the posts should move less than 1 ppm. A shorted output must do no harm. I will trim it once against a known standard, so no user adjustment.

Power in transit is a 4S LiFePO4 pack, 12.8 V and 6 Ah, which couriers accept. It must keep the oven regulated for 72 hours in a parcel anywhere from 0 to 45 °C, which leaves about 0.8 W for everything. On the bench a 12 V DC input keeps it hot and recharges the pack overnight, without a dip when the plug goes in or out.

One ppm is 10 µV. A milliamp through ten milliohms of copper uses all of it. So does a fifth of a degree between the two reference leads, because the zener's Kovar pins against copper make about 40 µV per kelvin. Meanwhile the oven holds a hot spot on the same board, and its current changes with every draught.

The other enemy is the charger. The output must float: above 10 gigohm and under 200 pF to the 12 V input while someone is measuring, or common-mode current will flow out through the leads and into their meter. Charging may pause during a measurement if that helps.

I'd like a front panel light that says the oven has been hot without interruption since I last reset it. A low battery light too.

It goes in a shielded box the size of a thick paperback, pack included. Tell me which resistors set the ratio and what they contribute to the drift. I can solder those and the zener myself.
