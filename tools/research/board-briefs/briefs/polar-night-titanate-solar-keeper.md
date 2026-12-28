# Solar charger and battery keeper for stations that sit through the polar night

Lead-acid batteries have cost us too many polar stations. They run flat in the dark, freeze and split. Each station is a weather logger, a seismometer, one solar panel and one battery, all in an insulated box dug into the snow. We are moving to lithium titanate, six 20 Ah cells in series, and I need the board that goes between panel, battery and instruments.

**Panel.** A 50 or 100 W, 36-cell type on up to 15 m of cable. The label says 22.5 V open circuit, but in deep cold it gets close to 29 V. With sun coming off the snow as well as the sky I plan on 8 A. The charger should track the panel's best point. Charging at 8 A is enough.

**Battery.** Cells are 2.3 V nominal, 2.7 V full, and I don't want them below 1.8 V. The board has to look after each cell: over and under voltage, short circuit, and keeping the six level over years without a visit. The maker allows charging down to -30 °C. Below that no current may go in, so I will fit a 20 W, 12 V heater pad under the pack. The pad runs on panel power only, never from the battery.

**Loads.** Two switched outputs, each good for 2 A. Both instruments accept 9 to 18 V, so battery voltage is fine.

- The logger averages 2.5 mA all winter and is the last thing to be switched off.
- The seismometer takes about 1 W and is shed first, at a level I can set.

**The dark.** Plan on five months with no charge, 3600 hours. A cold pack gives me perhaps 60 % of its 276 Wh. The logger eats about 125 Wh of the 165 and I want the rest kept as margin, so the board itself has to live on 100 µA average, everything included. That covers cell monitoring and whatever leaks back towards the panel at night.

**The morning after.** This kills other controllers. If the pack does run flat and disconnects itself, the station must come back when the sun does, with nobody there: from the panel alone, at -50 °C, with a battery that is empty and too cold to charge. The first sun is a few watts for an hour, then gone. I don't want it starting and dropping out a hundred times, or taking more out of the battery than it puts in. Bring the instruments back only once there is some charge behind them.

The box ranges from -50 °C in winter to +40 °C on a summer afternoon. I know most parts are only rated to -40 °C. That is acceptable if you list which ones, say what you expect them to do at -50 °C, and don't rely on the doubtful ones for the restart. I can cold-test finished boards in a freezer.

Blowing snow charges up the panel and the cables, and they spark to whatever is at the end of them. Panel and load terminals need to take that. They also need to take being wired backwards by someone in mitts, so use big screw terminals that accept 4 mm² wire.

A 3.3 V serial line to the logger should report voltages, currents and pack temperature. If that needs a processor, choose one. No display. One light that works only when a button is pressed.
