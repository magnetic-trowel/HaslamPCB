# Open 10 MHz crystal oven for the teaching lab

When one of the sealed oven oscillators in our precision electronics course dies, it goes in the bin. I want an open version that students can probe and I can repair.

The idea is that the board is its own oven. The crystal, its oscillator circuit, the temperature sensor and the heater sit on one thermally isolated island, part of the same board, held at the crystal's turnover temperature. A foam cover goes over it, top and bottom.

We buy ordinary leaded 10 MHz fundamental AT-cut crystals in HC-49/U cans, and students fit their own. Turnover varies from about 60 to 80 °C, so the set temperature must be adjustable, with a test point to read it. A crystal 20 ppm off at room temperature must still trim to exactly 10 MHz when hot, with the cover on. Last time we shut the lid and lost the adjustment. A 0 to 5 V tuning input then gives about ±2 ppm.

Target: frequency within 5 parts in 10^8 as the room goes from 15 to 35 °C, after half an hour of warm-up. The output is an SMA into 50 ohms, at least 0 dBm, and students will leave it open or short it. Doing so may shift the frequency by 1 part in 10^8 at most.

Supply is a 12 V, 1 A wall adapter. Heating must be all analogue and smooth, with no switching and no microcontroller. I'd like less than 2 W once settled and no more than 6 W while warming.

What worries me:

- Supply, tuning and output all have to reach the island, and their copper carries heat out.
- The sensor may read a steady value while the crystal beside it drifts with the room if the island heats unevenly.
- Overdriven crystals age and jump, so go gently.
- A broken or shorted sensor must not cook the board. The heater has to shut off by itself below 100 °C, even if the control loop has failed. These get left on over weekends.

The supports have to survive students pushing crystals in and years of heating and cooling. Two layers if possible. Shape and circuit are up to you.
