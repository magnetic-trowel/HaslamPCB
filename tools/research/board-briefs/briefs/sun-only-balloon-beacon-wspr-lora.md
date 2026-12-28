# Sun-powered balloon beacon, WSPR plus LoRa

The tracker our school radio club flew under party balloons is no longer made, so I want our own. It drifts at 12 km for weeks, wakes with the sun, gets a GNSS fix, sends WSPR on 20 m (14.0956 MHz dial, about 10 mW) and a LoRa position packet at 868 or 915 MHz when the firmware says a ground station is in range.

No battery. Power is six thin solar cells in series: about 3 V loaded on a warm bench, up to 4.7 V open-circuit in the cold, 150 mA facing the sun and a third of that when the payload swings. Sunrise is a slow ramp, and trackers have hung halfway up it. Ours must always start cleanly, and not begin a WSPR message the sun plainly won't carry to the end.

A WSPR message lasts 111 seconds with tones only 1.46 Hz apart. I want under 0.5 Hz of drift across it, on a board that sits at -50 °C and warms up the moment it transmits.

The board must weigh under 3 g without cells or aerials. The 20 m dipole, two 5 m legs of hair-thin wire, solders on, as do the cell leads. Other aerials are your choice. GNSS has to keep working above 12 km and beside our own transmitter.

Our code runs on an RP2040. Bench loading should add next to no weight.
