# Picture store for a student satellite that can drop a sick memory chip

The camera on our student satellite shoots in bursts, the ground station gets a few minutes a pass, and in between the pictures have to sit somewhere safe.

A burst is 60 pictures of 10 MB in six seconds. They land in DDR3 with error correction, then get written within a minute to two separate eMMC chips, 8 GB or more each, a full copy on both.

**What plugs in**
- Camera: four LVDS data pairs and a clock, 250 Mbit/s a pair, on a 15 cm cable.
- Flight computer: CAN.
- Radio: 3.3 V SPI at 10 Mbit/s.
- Power: 5 V from the stack, 4.8 to 5.2 V, 1.5 A at the very most. CAN, SPI and power go through the usual 104-pin stack connector; you pick the pins.

The students want an FPGA that keeps its configuration in its own flash, PolarFire or similar.

Now the awkward bit. Up there a particle can make an ordinary chip latch up: it suddenly draws heavy current and cooks unless the power goes away. A reset won't clear it. So each eMMC needs its own watch and its own cutoff, off within 100 microseconds, left off about a second, then tried again. The DDR3 is more likely to hang than latch, but it still needs a power cycle of its own, as one group. While one memory is off, the other two carry on, and the FPGA copies back what was lost. The FPGA's own supplies need a guard too, one that recovers by itself.

Off has to mean off. A chip with its supply cut can still be fed through its signal pins, and then it stays latched. And normal bursts of write current mustn't trip anything.

The card is the standard 90 x 96 mm stack size. There's no air, so the heat, about 4 W while shooting, leaves only through the four corner standoffs, which run from -20 to +60 °C. No parts with liquid inside. We'll set the trip levels after testing, so they must be changeable.

Flight software and FPGA code are ours.
