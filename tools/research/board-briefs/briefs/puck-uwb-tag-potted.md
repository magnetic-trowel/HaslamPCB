# UWB position tag, potted inside an ice hockey puck

Need: a tag that turns a training puck into something our rink-side anchors can follow. 50 position fixes per second for a 3 hour session, about 15 cm accuracy, 40 m maximum to an anchor.

**Existing system.** The anchors are installed and synchronised, with 6 dBi patch antennas. They listen on UWB channel 5 at 6.8 Mb/s, IEEE 802.15.4z framing. The tag only has to transmit a short numbered frame per fix. Our anchor code is tested against the Qorvo DW3000 family, so stay with that. MCU is open.

**Envelope.** The puck is standard: 76 mm across, 25 mm thick. We mould a central cavity 40 mm in diameter and 12 mm high, leaving under 7 mm of rubber above and below. Everything goes in there: board, cell, charging coil, shell, potting. Total insert mass 21 g, which is the rubber removed, with the centre of mass on the puck's centre. Tell us the board's mass and balance offset.

**Shock.** A shot hitting the post at 40 m/s stops in about a millisecond. That is around 4,000 g, any direction, many times per session. The cell is flexibly mounted and moves slightly relative to the board.

**Radio.** Either face can land up. The lower face then has ice against it and is useless, so the tag must radiate well from whichever side is up and must work out which that is. The cell and any coil shielding are opaque at 6.5 GHz. The carbon-filled rubber is lossy and shifts antenna tuning; we will measure this on first samples, so tuning has to be adjustable before potting.

**Power.** Rechargeable cell, your choice of size. It runs at -10 °C, where a small cell's resistance climbs steeply, and the transmitter draws roughly 50 mA in bursts. Charging is wireless through the rubber, overnight on our cradle; propose the scheme, we build the cradle to match. Pucks go onto it straight off the ice, and must not charge until the cell is above 0 °C.

**Sealed for life.** No button, no connector, no LED anyone can see. Wakes on movement, sleeps when left alone, survives two months stored. Programming access is needed only before potting.

Out of scope: anchors, cradle, position software.
