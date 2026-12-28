# Portable 13.56 MHz generator for Curie-point soldering irons

Induction soldering irons, whose tips regulate themselves at the alloy's Curie point, would be ideal for repairing instruments at remote geophysical stations, but their generators are mains-only and heavy. I need one for a tool bag.

It drives standard 13.56 MHz handpieces through a panel F connector. Supply is either a USB-C charger (20 V, 65 W class) or a 20-28 V battery on an XT30. Both may be plugged in; neither may ever feed the other, and connecting the battery must not spark.

Into a cold handpiece I want 60 W from the battery and about 40 W from the charger. That demand comes all at once; the charger must not trip.

The load is the difficulty. It is near 50 ohms cold, drops to perhaps a quarter of that as the tip reaches temperature, and is somewhat reactive throughout. An unplugged handpiece or a shorted cable must do no harm, and a hot idle tip should not be overdriven.

The output should be a clean sine, harmonics 40 dB down: on a metre of handpiece cable they would upset the receivers we repair, and the same field reaches the USB negotiation and any regulator feedback.

Board up to 110 x 70 mm, in a closed aluminium case, 40 °C ambient. A fan is allowed. I can wind coils, but want at most one tuning adjustment. Controls: power switch, fault light.
