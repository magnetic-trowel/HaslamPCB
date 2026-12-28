# Radar board for a handheld rebar and pipe scanner

This is the main board of a scanner that renovation contractors roll over a concrete wall or slab before drilling. It shows where the rebar, pipes and voids are. It should place them within 10 mm along the rolling direction, down to 150 mm in dry, cured concrete.

**Principle.** Stepped-frequency radar from 2.5 to 6 GHz, about 100 steps per sweep, coherent receiver recording amplitude and phase at each step. That separates targets 18 mm apart in depth: enough. Each reading uses one antenna to transmit and its neighbour to receive.

**Antennas.** Five end-fire tapered-slot (Vivaldi) elements, printed on this board along one long edge, roughly 60 mm apart. The board stands upright in the housing with that edge 5 mm from the wall behind a plastic sole, and the tool rolls broadside, at right angles to the row. Polarisation then runs along the bars being crossed, which gives the strongest echo. This makes the board about 310 mm wide; height is limited to 200 mm. The elements must work against concrete as well as air, and everything else has to stay out of their field.

**Scan rate.** A wheel encoder (two-phase, 3.3 V) marks position. We want all four neighbouring pairs swept every 5 mm at a rolling speed of 100 mm/s, so 50 ms for the set, including synthesizer settling.

**The hard part.** Direct leakage between neighbouring antennas and the reflection from the wall surface arrive one to three nanoseconds before the echo we want; we estimate a deep bar 50 to 60 dB below them. Receiver noise is not the main limit. What hurts is a path we can't subtract: leakage through switches meant to be off, coupling between transmit and receive sections, synthesizer signal reaching the receiver by another route, or a feed that reflects and rings. The fixed part can be removed in software only if gain and phase stay put for the few minutes of a scan, while the board warms up. The five feeds should match closely enough that one calibration per tool, done at the factory, suffices.

**Emissions.** Radiated power is tiny. Plan for no single tone above -41.3 dBm EIRP from 3.1 GHz up and -51.3 dBm below that, adjustable downwards. Harmonics count too. A trigger must be held to transmit, and releasing it must stop transmission even if the software has crashed. Certification is our job. There is no Wi-Fi or Bluetooth on the product, since they sit in or beside our band.

**Everything else.**
- Power from a removable two-cell lithium-ion pack, 6.0 to 8.4 V, 18 Wh, charged outside the tool. We need four hours of use, so 4 W average including the display.
- A 4.3 inch display module on a short ribbon, backlight 0.8 W from 5 V; propose the interface.
- USB-C for copying scans and updating firmware, plus a microSD socket.
- Trigger, three buttons, buzzer.

The processor must hold a one metre scan and turn it into a depth picture within two seconds of the user stopping.

Conditions are 0 to 40 °C, dust and knocks, in a sealed plastic housing with no airflow.

Receiver architecture, switch arrangement, laminate and shielding are yours to propose. Ordinary FR-4 would help the price, but only if its loss and its spread between batches don't spoil the matching. Use RF parts we can buy in hundreds. Imaging software is ours.
