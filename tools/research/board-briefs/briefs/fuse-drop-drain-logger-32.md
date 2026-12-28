# Overnight logger for 32 fuse voltage drops

Auto electricians will clip this box to a fuse panel in the evening and read in the morning which circuit flattened the battery. Pulling fuses to find a drain wakes the car's modules and hides the fault, so we measure the voltage across each fuse in place. A car may take two hours to go to sleep, then draws under 80 mA in total.

**Inputs.** 32 pairs of probes, one pair per fuse, plus a clip to battery negative. Leads are 1.5 m, and each probe tip has a 1 kohm resistor inside so a pinched wire cannot burn. The harness unplugs from the box.

**Signal.** A 10 A mini fuse is about 7.3 milliohms, a 30 A one 1.8. So 10 mA gives 73 µV on the first and 18 µV on the second, while an awake circuit can give 100 mV. Current can flow either way.

- Error from the box, connectors included: ±3 µV plus 0.5 % of reading, every channel, 0 to 40 °C.
- Every fuse read at least once every 2 s, with time stamps, for 14 hours.
- Stored as voltages; the PC converts them.

**Common mode.** Fuses sit at battery voltage, 9 to 15 V, but some are switched and drop to 0 V on both sides when the car sleeps. Those must read correctly too. While the battery sags by 1 V, no reading may move more than 15 µV.

**Abuse.** A blown fuse puts the full battery voltage across one pair indefinitely, and the other 31 must stay accurate. Expect reversed clips, static and a 24 V jump start.

A probe that has slipped off looks exactly like a circuit drawing nothing. The box must detect this all night without the test disturbing a reading. With 1 kohm in each lead, one nanoamp is already a microvolt.

The box runs from its own rechargeable battery, never from the car, and may not draw more than 1 µA through any probe. USB-C charges it and downloads the log, sometimes to a mains-powered laptop while still clipped on.

One button, a few status lights, no radio. Scanning, converter and battery size are open. The case is hand-held, about 160 x 100 mm.
