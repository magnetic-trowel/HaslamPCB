# LCD drive-line tap with isolated serial output

**Need:** read the displayed number from old bench and handheld meters that have no data port. The board fits between the meter's PCB and its LCD, in the elastomer stack, passing every line through.

**Lines:** 28 contacts, 1.27 mm pitch, one row, matching gold pads on both faces. Display drive is static or multiplexed up to 4 backplanes, up to four voltage levels, 2.6 to 5.5 V swing, 25 to 100 Hz frame rate. Two wires bring the display chip's supply as reference, 10 µA maximum.

**Loading:** under 50 nA DC and 15 pF per line. The drivers are weak, and 50 mV of net DC across a segment slowly ruins the glass. This must also hold with only the meter or only the tap powered.

**Output:** 5 V logic serial, 9600 baud, 3 m cable, on/off state of every segment twice a second. The PC decodes digits, and tells the board which contacts are backplanes; that varies by meter. The cable also brings 5 V, 100 mA; nothing comes from the meter's battery.

**Isolation:** the meter's common may sit at 300 V RMS mains (CAT II) with someone holding the cable. Reinforced insulation, data and power. Converter noise crossing the barrier must not disturb a meter resolving 10 µV.

**Mechanical:** contact area 0.8 mm thick, 38 x 6 mm, no parts there. Electronics go on a tail beyond the glass, up to 7 mm high.

**Open:** everything else.
