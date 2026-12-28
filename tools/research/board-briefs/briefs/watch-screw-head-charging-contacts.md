# Charging board for a watch with two exposed screw-head contacts

Two gold-plated screw heads on the case back of our electronic wristwatch, 11 mm apart, will replace its USB socket as the charging contacts. A magnetic cable snaps onto them. This board sits just inside the case back, between the screws and the battery.

Our first prototype left battery voltage on the screws, and sweat pitted the plating within a week. So the main requirement is that, with no cable attached, the contacts are dead: no more than 50 nA through anything connected between them, in either direction, with a full 4.2 V cell at 40 °C.

**Cable side.** 5 V nominal from any USB supply, 4.75 to 5.25 V at the watch. It attaches either way round and must charge both ways. That leaves little to spare above a full cell. The contacts must survive 12 V, either polarity, from someone else's cable without passing it on, being bridged by keys, and static from a finger: 8 kV contact, 15 kV air.

**Battery side.** One 120 mAh lithium polymer cell, 4.2 V, with its own protection circuit and a 10 k NTC. Charge at about 60 mA, terminate properly, and don't charge below 5 or above 40 °C cell temperature. With no cable the board may take at most 1 µA from the cell.

**Watch side.** The mainboard takes the cell voltage straight through, microamps mostly and bursts up to 150 mA. Its 3 V logic also gets two signals, "cable present" and "charging", which must not feed current into it or draw any when the cable is off. No processor here, please.

**Heat.** The charger is linear, and the steel case back goes onto skin straight off the cable. It must not rise more than 5 °C above its surroundings, even with a nearly empty cell; charging more slowly then is fine.

**Fit.** 16 x 9 mm at most, 2.2 mm total height including the board, all parts on one side. How the screws reach the board is yours to propose. Other wires are soldered by hand. We will coat the board, but leakage across it counts towards the 50 nA too.

Two layers preferred, and few parts.
