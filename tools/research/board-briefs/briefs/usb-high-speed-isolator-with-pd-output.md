# USB 2.0 high-speed isolator with a powered device port

**Purpose.** Break the ground loop between a lab PC and a USB instrument while keeping 480 Mbps and powering the instrument. Low-power isolators already on the bench are either 12 Mbps or give out only a watt or two. Typical devices: USB oscilloscopes, SDRs, audio analysers, a tablet under test. The instrument side may float on noisy equipment such as an inverter's control ground.

**Ports**

| Port | Side | Function |
|---|---|---|
| USB-C, PC | A | Data only. Draws nothing from the PC beyond detecting that it is present |
| USB-C, charger | A | PD sink, 45 W laptop charger |
| USB-C, device | B | Data plus PD source: 5 V at 3 A, 9 V at 2.5 A |

**Data**
- High, full and low speed, with automatic negotiation. No driver on the PC.
- 90 ohm differential on both sides of the gap. Must hold a sustained high-speed bulk transfer for 24 h at full output power without a disconnect, using 1 m cables.
- No connection is presented to the PC until its 5 V is there. Unplugging either end, or the charger, must leave nothing back-powered.

**Power**
- 22.5 W maximum at the device port. The charger also has to run everything else on the board, on both sides of the gap.
- If the charger offers less than needed, the device port must advertise less. It must not collapse under load.
- Device port cold until a device is attached; overcurrent and short-circuit protected. Ripple under 50 mVpp at full load.

**Barrier**
- Total capacitance from side A to side B: 50 pF or less, everything included. This is the number the product stands on. A 20 V, 10 ns switching edge through 100 pF is 200 mA of common-mode current, and it goes out through the instrument's ground.
- That budget rules out bridging the gap with a large capacitor to quiet the converter, which is the usual fix.
- Operating voltage across the gap: up to 60 V DC. Lay the barrier out for 8 mm creepage and clearance anyway, because somebody will eventually exceed it. Label it functional isolation, not safety isolation; no certification planned.
- Connector shells belong to their own side. Mounting hardware and the enclosure must not bridge the gap.

**Known difficulties**
- The high-speed pairs and the power transformer cross the same gap on a small board. Common-mode current from the converter shows up first as noise in the instrument, then as USB dropouts.
- Around 6 W of heat at full load in a closed plastic box, 0 to 35 °C ambient. Say where it goes.
- 480 Mbps isolated repeater chips exist from at least two makers but are often out of stock at the assembler. We can buy and fit that one part ourselves.

**Mechanical.** Plastic desktop box, board up to 110 x 60 mm. PC and charger connectors on one short end, device connector on the other. Indicators for charger contract, device power and data link.

**Open.** Catalogue isolated converter module or a discrete design; PD controllers; whether a small microcontroller is needed to tie the two PD contracts together across the gap.

**Out of scope.** SuperSpeed, DisplayPort, charging the PC, mains-referenced work.
