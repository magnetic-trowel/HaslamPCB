# Desk lamp that also transmits data

This is for our teaching lab. Students read by it while it sends their signal to a photodiode receiver with a blue filter.

**The light**

One white LED module, 30 V at 350 mA, on its own heatsink with 30 mm of wire to the board. At that current we measured about 8 ohms of slope resistance with roughly 2 nF across it. Brightness is fixed. Power is a 48 V, 0.5 A desktop brick.

**The signal**

An SMA input, 50 ohms. 1 V peak to peak should swing the LED current by 100 mA either side of its average. I'd like that current, measured in the LED wires, flat within 3 dB from 100 kHz to 20 MHz, with harmonics at least 35 dB down at half that swing.

**What worries me**

The current source and the amplifier meet at the same two LED wires. A switching converter's ripple lands right in our data, so please keep anything the board adds to the LED current 50 dB below full modulation.

Students will unplug the LED while it's running and plug it back in. Neither LED nor amplifier may die of that.

**The rest**

No processor, just a power switch. The lamp base has no fan and people touch it, so nothing reachable above 55 °C in a 25 °C room. How you combine the two circuits is up to you.
