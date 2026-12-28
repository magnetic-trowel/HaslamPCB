# Passive DB-25 to eight TRS panel with selectable shields

This is a rack panel for a small studio: it turns an eight-channel multitrack cable into eight balanced quarter-inch jacks. It must work the same with line outputs or line inputs on the far end, so it is entirely passive: no power, no transformers, nothing in series with the audio except copper and contacts.

**Connections**
- One 25-pin female D-sub on the back with standard screw locks, wired to AES59, the usual TASCAM analogue arrangement. The TASCAM digital port uses the same shell and is not compatible, so the legend must say "analogue only" beside the connector.
- Eight TRS jacks on the front, tip hot, numbered 1 to 8 from the left.
- A bonding point for the rack chassis.

**Shield selection**
- Every jack's sleeve gets its own three-way choice: that channel's shield wire in the multicore, the chassis, or open.
- I hunt hum with music playing, so the choice must be changeable without tools or opening the rack, and readable at a glance.
- Moving one switch must not alter any other channel. A jack whose sleeve touches the metal panel defeats the whole idea.

**Performance**
- Levels up to +24 dBu, sources of 50 to 200 ohms, loads of 10 kilohms or more.
- Crosstalk between any two channels below -90 dB at 10 kHz, with 150 ohm sources and shields in any setting. The D-sub is where channels crowd together, and a few picofarads of lopsided coupling is enough to miss this.
- The two legs of each pair should match closely in resistance and in capacitance to everything around them. That match is what rejects hum.
- When a sleeve is set to chassis, current arriving on it, from a ground loop or a radio mast, should get there without travelling past the audio pairs.

**Mechanical**
- 1U panel, so nothing over 40 mm tall. Leave at least 22 mm between jack centres for fat plugs.
- The jacks and D-sub hold the board, and people yank cables. The solder joints should not take that load.
- Two layers, hand-solderable through-hole parts.

Switch type, board depth and how the panel fixes on are yours. I'll have the metal cut to match.
