# USB-powered 12 V antenna feed that you can't hear

The active loop antennas at our remote receiving sites need 12 V sent up their coax, and the USB-powered feed boxes that come with them are awful: the little boost converter inside sprays noise from 100 kHz to 5 MHz straight into the receiver. Swapping one for a plain passive feed on a linear supply has been shown to drop the noise by up to 50 dB at 3 MHz. I only have a laptop there, so I want a USB one done properly.

It's a box with two 50 ohm BNCs, receiver and antenna. Signals from 10 kHz to 60 MHz go through with less than 1 dB of loss. The antenna side carries 12 V, within half a volt, at up to 120 mA. The receiver side must see no DC, and no kick from the 12 V when things are plugged, unplugged or shorted, because some of my receivers have delicate front ends.

Power comes from an ordinary laptop port or phone charger through USB-C, power only. With a poor lead I see 4.5 V, and I want to stay under 500 mA.

The number I care about: measured at the receiver connector with the antenna side terminated and the full 120 mA flowing, nothing the box makes should exceed 0.2 microvolts into 50 ohms in a 1 kHz bandwidth, anywhere from 10 kHz to 60 MHz. Filtering the 12 V is only half of that. The laptop's own rubbish rides in on the USB ground and gets onto the coax screen.

Mind the part that feeds DC into the signal line, too. It has to look like nothing at 10 kHz and at 60 MHz, with the full supply current through it.

Water gets into masthead connectors, so a dead short on the coax for a week must do no harm, and it should come back by itself. The loops have a few hundred microfarads at their input. Give the antenna port sensible protection against static and nearby lightning, without adding distortion.

One LED showing that 12 V is actually reaching the antenna connector. It goes in a small diecast box, BNCs on one end, USB on the other. No processor.
