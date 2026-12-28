# IF tap buffer to hide inside an older HF transceiver

Hi, owners of older rigs want a waterfall display, and many solder a small capacitor straight onto the IF and hope. I'd like a tiny buffer board instead. It picks up the first IF, anywhere from 450 kHz to 75 MHz, and drives 50 ohm coax to an SDR outside the rig.

**Being invisible to the rig**

This matters most: the tap pad should present no more than 2 pF, with at least 10 kohm across it, even at 75 MHz. It must not make a tuned IF stage oscillate. I also need 70 dB isolation from coax back to tap (assume a 1 kohm IF circuit), because SDR dongles leak their clock.

**Signal**

- About unity voltage gain into 50 ohms, flat within 2 dB
- Input noise under 5 nV/√Hz
- Two 30 mV RMS signals at once, intermodulation 60 dB down
- Survives 2 V RMS at the tap during transmit

**Power and ground**

8 to 13.8 V from the rig, 30 mA at most, not clean. The SDR brings the computer's ground along, so please don't let hum or USB noise return through the rig's chassis.

**Fitting**

15 x 20 mm, 6 mm of parts on one side so it can be taped down. Solder pads for tap, supply and thin coax, no connectors. It reaches 60 °C in there.

The circuit is your call. Two layers if isolation allows.
