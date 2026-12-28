# Speed relay for an old truck: in at 35 mph, out at 33

The speed switch that brings in the lock-up clutch on my '71 truck's swapped-in overdrive gearbox has been driving me up the wall. It chatters, it drifts with the weather, and it once clicked in while I sat at the lights. I want a replacement I can understand and mend: ordinary analogue parts, no processor, through-hole where possible because I'll solder it myself.

The signal comes from an aftermarket cruise-control sensor on the propshaft, a two-wire coil that makes a rough sine wave. In my truck it gives about 78 Hz at 35 mph. Another installation could be half or twice that; cover both. Its size follows speed too: mine is about 0.1 V peak to peak at walking pace and 3 V flat out, but hotter sensors reach 40 V. The wire is about 3 m long and shares a loom with the ignition coil feed.

What it has to do:

- Pull in at 35 mph and drop out at 33, each staying within half a mph from -20 to 70 °C and with the supply anywhere from 9 to 16 V.
- One adjuster for the pull-in speed, one for the gap (1 to 5 mph). A test point where a cheap meter shows a voltage that follows speed.
- Act within a second of crossing the speed, and one clean click each way. At 78 pulses a second those two pull against each other.
- Stay off at key-on, during cranking, when parked with the engine running, and if the sensor wire breaks.

The board switches the coil of an ordinary cube relay, 160 mA, mounted elsewhere on about a metre of wire. Some of those relays have no suppression inside. An LED should show when it's on.

Power is the ignition-switched 12 V, with an old alternator behind it. It should survive a loose battery terminal (call it 80 V for a few tenths of a second) and a battery connected backwards.

It goes under the dash in a small plastic box, with screw terminals for supply, ground, sensor pair and relay, all along one side. Label the adjusters on the board.
