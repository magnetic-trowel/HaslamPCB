# Antenna protector for a school web receiver

Our school radio club's 100 W transmitter has already killed one receiver through the neighbouring antenna. That receiver is a public web one on the same roof, covering 10 kHz to 30 MHz. I want an inline box that protects its replacement, simple enough for pupils to follow, so no microcontroller.

Assume up to 5 W arrives from the antenna, anywhere from 1.8 to 60 MHz, for hours. The receiver must never see more than +13 dBm, even in the first microsecond. Within 3 ms a relay disconnects it, and after that no more than 0 dBm may leak through. It reconnects by itself two seconds after the transmitter goes quiet. With no power it stays disconnected.

Trip somewhere from -5 to +5 dBm; the receiver itself overloads near -15 dBm.

Otherwise it should be invisible: 50 ohms, under 0.5 dB loss. My fear is protection that creates its own signals. Two broadcast stations reach us at about -20 dBm each, and their mixing products must stay below -120 dBm.

Our wire antenna also builds up static in dry wind and picks up surges from distant lightning. Those need a way to earth. Direct strikes are out of scope.

BNC from the antenna, SMA to the receiver. Power is 5 V on a two-wire lead, up to 150 mA, from the receiver's noisy supply. A lamp shows a trip.
