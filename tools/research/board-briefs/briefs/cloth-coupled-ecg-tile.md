# Dry ECG electrode tile, reads through a shirt

Active electrode tile for a driver-fatigue rig. Two or more sit behind the thin fabric cover of a seat back and pick up heartbeat through a cotton shirt. No gel, no skin contact. Purpose: R-peak timing, not diagnosis.

**Source.** About 1 mV QRS, arriving through 20 to 150 pF of cloth. Varies with movement.

**Sensing face.** One smooth face, electrode area about 40 cm², nothing protruding. Tile no larger than 75 x 65 mm. Parts on the back only, 4 mm maximum height.

**Performance**
- Passband 0.5 to 40 Hz, flat within 3 dB with a 50 pF source.
- Noise under 15 µV rms in that band, same source.
- Tile-to-tile gain match 1 % from equal 50 pF sources. The receiver subtracts pairs to reject mains, which reaches about 0.1 V peak.

**Interface.** 2 m thin shielded cable to an existing receiver box: ±2.5 V from its isolated battery supply, ground, buffered signal out. 5 mA per tile. Locking connector on one short edge. No MCU.

**Known problems.** Our first version had an ordinary ESD diode array at the input; leakage railed the output. Shirt static on dry days took minutes to bleed off. This one must survive repeated static hits through the cloth and read again within 5 s. Boards will see humidity and handling grease.

Circuit and any gain: your call. Reference electrode is handled elsewhere.
