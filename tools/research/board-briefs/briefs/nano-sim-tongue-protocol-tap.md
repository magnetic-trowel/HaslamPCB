# Nano-SIM shaped tap for watching a modem talk to its card

**Interfaces**

- Tongue: part of the PCB itself, nano-SIM outline (12.3 x 8.8 mm, one chamfered corner) with the six standard contacts. It slides into the product's SIM holder in place of the card, chamfered end first.
- Socket: takes the real nano-SIM, on the wide part of the board outside the product.
- USB-C: full-speed data to a laptop, and the only power for the electronics.

**Limits**

- Card thickness is 0.60 to 0.70 mm including contacts. That sets the thickness of the whole board. A stick-on shim is acceptable if it comes out thin.
- Nothing may stand proud of the tongue on either face, nor on the first 5 mm of neck beyond it.
- Card supply 1.8 V or 3 V, chosen by the modem and sometimes changed during start-up. Up to 60 mA, with no more than 30 mV lost through us.
- Card clock 1 to 5 MHz. Data up to 625 kbit/s, half duplex on one open-drain line.
- No more than 15 pF added to clock or data, counting tongue, copper, protection, socket and inputs.

We develop cellular products, and when a card is rejected we need to know why. The board sits between modem and card, listens to reset, clock and data, measures the card supply, and streams timestamped bytes and voltage changes to the laptop. It never drives the card lines. Holders are open-fronted.

The modem and card must work the same whether or not the laptop is there. With USB unplugged the board is simply wires, and the unpowered electronics must not load the lines or draw current from them. With USB in and the modem off, nothing may leak back and half-wake either side.

Data bits are timed by the card clock, not by a fixed baud rate, and the ratio changes partway through a session. The microcontroller has to follow that at the top speed without dropping bytes.

The tongue gets handled, so static protection is needed, within the capacitance limit. People will also lever on the USB plug, and this is a thin board. Firmware is ours; give us a way to load it. The outline beyond the neck is up to you.
