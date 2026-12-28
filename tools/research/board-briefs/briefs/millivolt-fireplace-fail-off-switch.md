# Battery switch for our gas fireplace that always fails to "off"

Hi,

**The fireplace**

It's a standing-pilot unit with no mains supply. The pilot flame heats a thermopile that makes about 750 mV with nothing connected, and that alone powers the main valve through the wall switch. The valve draws roughly 0.15 to 0.2 A, and the service sheet allows no more than 10 mV lost across any switch in the loop. A control relay we tried let the burner drop out on cold evenings. We are not touching the gas valve or the pilot safety.

**What we want**

A small board in the wall box in place of that switch, joining our existing Zigbee network so the room thermostat and our phones can call for heat. A 10-second response is fine. It should also tell us the battery state and whether the valve loop is open or closed.

**Going out by itself**

This matters most. In automatic, if there is no fresh call for heat for 60 minutes, the fire goes out. That must happen in hardware even if the processor has crashed or is stuck in any state, and also if the batteries fade or are pulled out mid-burn. No single failed part may keep the fire lit, and the board should notice such a failure and refuse to light again. A latching relay looks tempting for the battery, but it stays wherever it was last put.

**By hand**

A three-position switch on the cover: off, automatic, on. Off always wins. On must work with dead batteries, because this is our heat in a power cut.

**Batteries**

Two AA cells, to last three years including summers. By my sums that is about 80 microamps average for everything.

**Fitting it in**

- Single-gang steel box with a plastic cover, so the radio has to get out through the front.
- Cells in a holder in the same box; board no bigger than 65 x 42 mm.
- Two screw terminals for the existing 18 AWG wires, which aren't marked for polarity.
- Beside the hearth, it can reach 50 °C.

The type of switch, how the timer works and the choice of radio chip are yours. Please show me the total resistance you expect between the terminals.
