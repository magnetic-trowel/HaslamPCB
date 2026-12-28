# Self-powered ohmic monitor for one 2 V standby jar

Telecom and substation batteries sit on float for fifteen years and must work on the day the mains fails. Ours are strings of up to 120 flooded or gel lead-acid jars, 2 V each and 200 to 1000 Ah. The failures we miss are slow: a jar dries out or corrodes and its resistance creeps up while its float voltage still looks normal. We want one module on every jar, measuring weekly, so that each jar is compared with its own history. We claim trend and fault detection only, not capacity.

**The measurement.** Healthy jars lie between about 0.3 and 1 milliohm. The module draws a test current from its own jar, up to 5 A, and measures the change in terminal voltage through separate sense leads. At 0.3 milliohm that change is 1.5 mV. Readings should repeat within 2 %, about 30 µV, from one week to the next; absolute accuracy of 5 % is enough. The charger stays connected throughout. Older thyristor chargers push about 3 A rms of ripple through the string at 100 or 120 Hz and its harmonics, so the interference is about as large as the signal. The test waveform is open, provided a measurement takes no more than a minute.

**Also measured, hourly:** jar voltage from 1.6 to 2.7 V within 5 mV, and post temperature within 1 °C from a sensor in a ring lug.

**Supply.** Everything on the jar side runs from that jar. It must start at 1.8 V and keep reporting down to 1.6 V during a discharge, on current leads about 400 mm long. Average drain, weekly test included, should be below 1 mA and alike between modules to 0.1 mA, because unequal drain slowly unbalances the string.

**Reporting.** A daisy-chained RS-485 cable links up to 60 modules over 40 m to a hub; long strings use two cables. The same cable carries 12 V from the hub, perhaps 9 V at the far end, and you may take up to 10 mA per module from it. A module without cable power must still sleep properly. The hub is earthed and people handle it, while any jar may sit 290 V DC away from it. Treat the barrier as protection for people, at that voltage continuously, in a dusty room with some acid mist. Installers need a simple way to set each address.

**Hazards on the jar side.** A 500 Ah jar delivers nearly 4000 A into a short circuit, so the leads need protection right from the posts. Installers will swap leads. In a deep discharge a weak jar can be driven to about -2 V, and if a jar or strap goes open under load, most of the string voltage may appear across the module. It may die then, but it must not burn. Nor may a stuck test load drain the jar or overheat the module.

The load turns more than 10 W into heat within centimetres of an amplifier looking for microvolts. Warming junctions produce voltages of that size, and those rise in step with the test.

The module goes in a plastic box on the jar lid, so the board is limited to 90 x 60 mm, with jar leads at one end and the two bus connectors at the other. Room temperature is 5 to 45 °C. We will buy hundreds, so two layers are preferred.
