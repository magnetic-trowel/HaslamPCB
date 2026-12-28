# Water-tower gateway carrier: LoRaWAN, LTE and GNSS timing on one Ethernet cable

A town utility reads water meters and level sensors by LoRaWAN. Today its tower carries three boxes: a gateway, a cellular router and a small battery supply. Climbing the tower needs a permit and two people, so the first two are to become one box, with one cable up and nobody going back for years. This board is the carrier inside that box.

**What plugs into it**

- A Raspberry Pi Compute Module 4 with eMMC and no wireless. Its software exists and stays.
- A mini-PCIe LoRaWAN concentrator card based on the SX1303, for the US 902-928 MHz band. These cards use the connector but not PCIe: they are sold in SPI and USB versions, run from 3.3 V, take about 0.5 A while transmitting at 27 dBm and under 0.1 A listening. Tell us which version to buy.
- An M.2 key B LTE modem on USB 2.0, power class 3 (23 dBm). Module makers ask for a supply good for 2 A at 3.3 V nominal, drawn in bursts. It needs a SIM holder and two antennas.
- A GNSS timing receiver, which is yours to choose and goes on the carrier. Its pulse per second timestamps received packets, so it must reach the concentrator with well under 1 us of error, and the compute module should see it too. The active antenna sits at the end of up to 10 m of coax and is fed over it.

Four coax bulkheads leave the box: LoRa, LTE main, LTE second and GNSS. All go to antennas on the tower railing.

**Power.** Normal supply is 802.3at PoE through as much as 100 m of outdoor cable, with gigabit data on the same pairs. At 25.5 W available to the device, everything above fits with a sensible margin, but not if converter losses are ignored. The input must be isolated from the box, which is bonded to the tower steel. The second source is the 12 V lead-acid battery in that existing supply, charged by other equipment, 10.5 to 14.8 V at our terminals, connected by people who occasionally get it backwards. PoE has priority. Moving from one source to the other, in either direction, may not reboot anything or drop the modem.

When both are gone, software needs a clear warning and then at least 10 s to close its files. During that time the radios can be shut off and the compute module held to about 5 W. The previous box corrupted its storage twice in thunderstorms. After an outage it has to start again unattended, including after a brief dip that catches it halfway through shutting down. A hardware watchdog should be able to power-cycle the compute module, and software must be able to cut power separately to the modem and the concentrator, since both sometimes hang.

**The hard part is hearing.** At its slowest data rate the concentrator decodes signals near -139 dBm. The modem beside it can transmit +23 dBm between 824 and 849 MHz, and the antennas on the railing give us perhaps 25 dB between them, so roughly 0 dBm arrives at the LoRa input. Two different things then hurt: the strong carrier overloads the receiver, and the modem's own broadband noise lands inside the LoRa band. Our requirement is that a full-power LTE upload costs no more than 3 dB of LoRa sensitivity compared with the modem switched off. Loss added in the LoRa path counts against the same receiver, and that path also has to carry the 27 dBm transmit signal. How the filtering is split between the paths is your decision; the cards bring RF out on small coax connectors, so it can run through the carrier.

The converters are the second suspect. Several switching supplies, an isolated one among them, sit within a hand's width of that receiver along with USB and gigabit Ethernet. Burst current from the modem must not show up on the concentrator's 3.3 V either.

**Surroundings.** Sealed die-cast aluminium box, no fan, -20 to +50 °C outside air plus sun. The compute module throttles when hot and needs a route for its heat into the lid or floor. Usable floor is 180 x 130 mm. The Ethernet and battery entries are on one short wall, the four RF bulkheads on the opposite one. Lightning is routine: a direct strike is not our problem, but surges on the Ethernet cable, battery lead and every coax are. The Ethernet and GNSS surge parts must not spoil the signals they protect.

For service we want a USB console on the board, a few status LEDs, and measured input voltage and current for both sources. Local display, Wi-Fi and battery charging are out of scope.
