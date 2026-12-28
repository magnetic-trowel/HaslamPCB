# 37.5 kHz pinger that wakes up when it lands in the sea

Last season a rocket's camera sled came down in 30 m of water and was never found. We launch again in ten weeks and every payload is getting a beacon. We need ten, so parts for one should stay near $25 without the ceramic.

It sits forgotten in a payload for up to three years. Once in seawater it sends a 10 ms burst at 37.5 kHz every second for 90 days, which is what the divers' borrowed handheld receiver expects. Frequency within 0.5 kHz, please.

The tube has a 20 mm bore, with one CR123A lithium cell in line with the board. That leaves a strip at most 18 mm wide and 60 mm long. Cell wires go to one end, transducer and water contacts to the other. Everything gets potted except the cell bay, so there will be no trimming afterwards.

The transducer is a piezo ceramic ring in the nose. In water it looks like about 2.2 kΩ in parallel with 5 nF, and gives about 135 dB re 1 µPa at 1 m per volt rms. We want at least 157 dB, so roughly 13 V rms from a cell that starts above 3 V and ends near 2 V, at 4 °C. Rings vary, and their resonance shifts by 1 kHz or so with temperature and potting. Level may drop 3 dB in the worst combination, but don't waste charge: the budget is about 1 Ah for the whole mission, sleep included.

Two titanium studs detect the water. This is where old beacons failed: some woke in ordinary use and were flat when needed. Sea fog, condensation and a dried salt film must not start it; several seconds of real immersion must. Once dry, it sleeps again. The studs stay in salt water for months, so a steady DC voltage would crust one with scale and oxidise the other. Asleep, the whole thing should draw under 2 µA.

Before sealing the bay we need a quick sign that cell and electronics are healthy. The ring rings on after each burst and makes voltage of its own when knocked, and rockets knock hard.

Microcontroller or logic, your choice.
