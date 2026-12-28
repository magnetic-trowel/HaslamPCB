# AAC phrase board: 160 snap domes, speaks on press

**Purpose.** Communication aid for non-speaking users in a school. One press, one recorded phrase. Many users have poor fine motor control and cannot work a tablet. If the board is silent, the user has no voice, so silence is the worst fault.

**Front.** 10 x 16 grid of 12 mm metal snap domes at 15 mm pitch, under a printed spill-proof membrane. The membrane lies flat on the board and seals at the rim. Nothing else may stand proud on this face. Domes are placed by hand from an adhesive sheet after assembly.

**Back.** All electronics. 8 mm clearance. Speaker (4 ohm, 3 W, sealed) and a flat 2000 mAh single-cell Li-ion pack with its own protection sit in the case and plug in.

**Outline.** About 260 x 170 mm. USB-C, volume buttons and power switch on the short edge nearest the speaker end.

**Keys**
- Any of the 160 wakes the unit. Sound starts within 200 ms of an accepted press, asleep or not.
- Hold time before a press counts: adjustable, 0 to 1 s. Repeat lockout likewise.
- A palm resting on several domes must never produce a phrase nobody pressed.
- Previous prototype had dead and stuck keys: holes under the dome area let adhesive and moisture in, and some domes shorted to them.

**Audio**
- Recorded speech, 16-bit, 22.05 kHz or better, up to 3 s per phrase.
- Storage for two full sets of 160 (two languages). Uncompressed, one set is about 21 MB.
- Loud enough for a busy classroom: 3 W into the speaker on peaks, from a full cell or a nearly empty one. No pops, no hiss between phrases.
- Volume has a floor. It cannot be turned to zero.
- Phrases load over USB from a school laptop with no special driver.

**Power**
- Five school days between charges at 300 phrases a day, about 2 s each.
- Idle under 0.5 mA from the cell, so it still speaks after a six-week holiday.
- USB-C charge, 5 V, about 1 A. Must speak while charging, and must speak on the cable alone with a flat or missing cell.
- Spoken low-battery warning, with at least 20 more phrases after it. State of charge shown on a small LED for the carer.

**Known failure to design out.** Loud syllables pull more than 2 A in bursts from the cell. On the prototype, with the cell cold and half empty, that dip reset the processor in mid-word while it was reading flash. Full volume at 3.3 V on the cell must not disturb the logic.

**Static.** Carpeted rooms, synthetic clothes. Discharges arrive through the membrane edge and any pinhole over a dome, straight onto matrix lines that run the length of the board. Expect 8 kV contact, 15 kV air. A hit may click. It must not lock up, lose phrases or need a power cycle. If it does reset, it is ready again within a second.

**Processor.** Prototype ran CircuitPython on an RP2040. New firmware is being written, so the same family (RP2040 or RP2350) is preferred, not required. No wireless.

**Open.** Matrix arrangement and scanning, wake method, audio chain, how the loud path gets its supply, storage type, charger. Two layers preferred at this size; four if the matrix and the amplifier cannot share two.

**Out of scope.** Case, membrane artwork, speech synthesis.
