# Replacement clock board for a year-long seafloor seismometer

The clock module in our ocean-bottom seismometers has gone out of production and I have two working ones left, so I need a new board. The recorder lies on the seabed for twelve months in a sealed sphere. There is no GPS down there, and if the clock slips once and nobody can say when, the year's data is mostly wasted.

The time source is a Microchip SA65 chip-scale atomic clock, which we buy and solder in by hand. It wants 3.3 V within 0.1 V, draws up to 120 mW (140 mW while warming up), and gives 10 MHz and one pulse per second, with a 3.3 V serial port for status. It ages. Left alone it could be more than 100 ms out after a year, and we remove most of that by measuring it before launch and after recovery. What's left should be under 10 ms, and I'd like the board itself to be responsible for less than 1 ms of it. A 0.1 V change on the clock's supply is worth up to about 4 parts in 10^10, or 12 ms over the year. A slow sag as the batteries run down would be invisible.

The recorder takes 1 MHz and one pulse per second from us, 3.3 V logic, on a 20 cm cable. It has its own batteries.

I also want a compensated crystal oscillator running continuously as an understudy. Compare the two every hour. If the atomic clock loses lock or dies, the outputs should move to the crystal without a missing or extra 1 MHz cycle, and the log should show exactly when.

Power comes from two lithium thionyl chloride packs, nominally 10.8 V, 11 V fresh and down to 8 V at the end in the cold. Each holds about 850 Wh. The whole board gets 150 mW averaged over the year, taken at the packs. Either pack may fail or be swapped on deck, and the clock must not notice, though one alone need not last the year. Those cells sag for a while when first loaded after storage, so a fresh pack can't be trusted immediately. One dead pack must not drain the other.

Every hour, log temperature near the clock (to 0.1 °C), its supply voltage (to 1 mV), both pack voltages, lock status and the crystal comparison. The log has to survive total loss of power, even in the middle of a write.

On deck we plug in a GPS receiver's pulse (5 V or 3.3 V, 3 m of coax) and a laptop over USB. In an hour the board should measure the clock's offset to 100 ns, and its rate to about 3 parts in 10^11. It should only set the clock from GPS when I press a button and confirm on the laptop. Unplugging either cable must not disturb anything, and nothing used only on deck should cost power on the seabed. The laptop runs from ship's mains, and the grounds are filthy.

The seabed is a steady 2 °C, but the deck can be anywhere from -10 to 45 °C. The clock also responds to magnetic fields, so think about what sits next to it. The board bolts to a round plate and has to fit inside a 110 mm circle. Connectors should lock.

Processor, oscillator, supply arrangement and log memory are up to you. The packs, sphere and laptop software are ours.
