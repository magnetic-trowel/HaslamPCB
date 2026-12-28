# Mast-head carrier for a 5G M.2 modem, powered over its Ethernet cable

**Purpose.** Farm office at the edge of 5G coverage. A four-port MIMO panel antenna goes on a 12 m mast. Coax down the mast would lose what the antenna gains, so the modem moves up behind the panel. One 45 m outdoor Cat6 cable carries power up and data back to the farm router.

**Definition of done.** Sustained full-rate upload for an hour on a hot, still afternoon with no link drop, no modem restart and no throttling. After a power cut it comes back by itself.

**Fixed items**

- Modem: Quectel RM520N-GL, M.2 Key B, 30 x 52 mm, bought separately and plugged in. Four antenna leads go from the card's own connectors to the panel; no RF passes through this board.
- Ethernet: 2.5GBASE-T from a Realtek RTL8125B-family controller on the modem's PCIe lane. The modem is the PCIe host and its firmware carries that driver; there is no other processor.
- One nano-SIM, reachable with the lid off.
- A USB-C service port on the modem's USB 2.0 lines, for setup and firmware recovery. The modem always runs from PoE, but plugging in a laptop must be safe without it too.

**Power**

- Source: a standard 802.3at (PoE+) switch port or injector. 25.5 W at the board, 42.5 to 57 V after cable drop. Passive injectors are out of scope.
- Modem supply limits: 3.135 to 4.4 V, 3.7 V nominal. It switches itself off below 3.135 V. The maker asks for 3 A continuous, 4 A peak and under 100 mV of ripple.
- Measured averages on the data sheet are nearer 1 to 1.5 A, but transmit bursts step the load hard. The cheap carrier we tried loaded one page, then hung. We blame the modem supply.
- Isolation between the cable side and everything else, as the PoE standard requires. The enclosure and mast are earthed.

**Heat**

- The box is a sealed aluminium casting, 160 x 100 mm inside with 35 mm of clear height, partly in the sun. No fan, no vents.
- Outside air -20 to +40 °C. Casting about 60 °C in the worst hour.
- The modem holds its radio specification only up to 75 °C, and may be turning 5 W or more into heat. That leaves little margin, so the route from card to casting is part of this design. Commercial-grade 70 °C parts are not acceptable.

**Interference**

- The useful signal here is low-band 5G, 700 to 800 MHz, close to the receiver's noise floor. An isolated converter, a PCIe link and a multi-gigabit PHY all sit within a few centimetres of the card and its four antenna leads. Noise that would pass an emissions test can still cost us coverage. We will compare reported signal quality with the converter lightly and heavily loaded.

**Lightning and weather**

- Nearby strikes induce surges on the cable every summer, and those should not kill the board. A direct hit may. Protection must not spoil the 2.5 Gbit/s link.
- Cable enters through a gland on one short end and plugs into an RJ45 inside. Antenna leads exit at the opposite end. Expect condensation.

**Indicators.** Power, Ethernet link, network registration.

**Open.** Converter topology and number of rails, how the heat gets out, magnetics separate or built into the jack, board size and mounting. Four layers preferred, six if the links justify it.
