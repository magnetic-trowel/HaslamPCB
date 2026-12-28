# PCIe write-log card with DRAM that saves itself on power loss

**Purpose.** Our small file servers acknowledge a synchronous write only once it is on stable storage. Flash drives make that slow and wear out doing it. We want a card that takes those writes into DRAM and copies the DRAM to its own flash only when the host loses power. At the next boot it loads the contents back and the file system replays them. In five years of service it may dump a few hundred times, but each of those dumps is the reason the card exists.

An older product did this with an external DC supply plugged into the bracket, and was full height, so it fitted almost none of our chassis. Others used batteries, which age and which our customers don't want to service. This card must be low profile, no more than 167 mm long, one slot wide, and carry its own stored energy with no battery and no cable.

**Host interface**

- PCIe Gen2 x4, card edge. A full 4 KB write should complete in well under 20 µs as seen by the host.
- It must enumerate on a cold boot like any other card. FPGA cards that are still configuring when the BIOS scans the bus are a support call we have had before.
- A low-profile bracket with three LEDs visible: protected, dumping, fault. Nothing else leaves the card, apart from a debug header inside the chassis.

**Memory.** 4 GB of DDR3L, soldered. We already license PCIe and memory-controller cores for AMD Artix-7, so stay in that family. Bus width and device count are up to you, provided the DRAM keeps ahead of the PCIe link and the parts can be bought today. The backup store must hold two complete images, so that a failed dump never destroys the previous good one. Its technology is your decision.

**Riding through a power cut**

The slot is the only source, 25 W maximum over its 12 V and 3.3 V. It disappears without much warning: sometimes a clean fall, sometimes a sag that recovers, sometimes a brown-out that bounces three times in a second. The card has to notice, finish what the DRAM is doing, and move to stored energy with every memory rail inside its limits. A dip on the DRAM supply or its reference during the handover corrupts data silently, which is worse than losing it.

We estimate about 10 W for FPGA, DRAM and flash while dumping. At 400 MB/s the full 4 GB takes 10 s, so about 100 J delivered to the loads; at half that rate it is twice the energy. The write speed of the flash therefore sets the size of the capacitor bank, and the two need to be chosen together. Please show that sum in your notes. It has to hold at the end of five years, powered continuously, with 55 °C air around the card and the capacitors down to whatever capacitance and up to whatever resistance their maker predicts for that life.

Further points on the stored energy:

- Recharge from empty in under two minutes, inside the slot limit with the card also working.
- The card may claim to be protected only when it really holds enough energy for a full dump. We need capacitance and resistance measured in service, not just voltage, so an ageing card can report itself months early.
- One weak capacitor must not over-voltage its neighbours.
- While running on stored energy the card must not feed current back into a dead host.
- If host power returns mid-dump, the dump still completes. A new power cut straight after a restart is normal, and the card must not call itself protected until it can survive one.

**Heat.** Expect as little as 1 m/s of air, and possibly another warm card in the next slot. The FPGA will be the hottest thing on the board and the capacitors are what heat kills, and on a card this small they can't be far apart. A low heatsink on the FPGA is acceptable; a fan is not.

**Management.** Something other than the main FPGA logic should supervise the energy bank and log temperature, bank health and the result of every dump, so we can diagnose a card whose FPGA didn't configure. A small microcontroller is fine. The host reads this log through the card.

**Open to you.** Bank voltage and arrangement, converter topology, flash type and count, rail sequencing, clocking, FPGA size. We expect six layers or so and accept more if the memory routing needs it. Volumes are a few hundred a year, so a sensible extra part is cheaper than a field return.

**Not needed.** Hot plug, encryption, clustering between two hosts, or any network port. We write the FPGA logic and driver.
