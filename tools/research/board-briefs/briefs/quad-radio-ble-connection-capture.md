# Four-receiver capture pod for Bluetooth LE connection set-up

How reliably do Bluetooth Low Energy devices connect in a crowded room? The quantity we need is simple: for every connection request that was on the air, did we see it, and what followed? A single-radio sniffer cannot tell us. It listens on one advertising channel at a time, and while it is occupied with a scan exchange on channel 37 or 38 the request goes past on another. We lose events and can't say how many.

The instrument I'd like has four 2.4 GHz receivers on one board. Three are parked permanently on the advertising channels, at 2402, 2426 and 2480 MHz. The fourth hops with the connection once one starts. The first data packet can follow a connection request by as little as 1.25 ms, so whichever receiver hears the request must be able to pass its contents to the follower well inside that, without going through the computer.

Our firmware runs on the nRF52840, so please use four of them. All four report over one USB-C cable, which also powers the pod; each is an ordinary full-speed USB device, so a hub is needed on the board. Total draw must stay below 500 mA. After the first programming through debug pads, I want to update all four over that same cable.

**Time.** Packets from different receivers have to line up on one time axis to within 1 µs, for captures lasting hours. Crystals 40 ppm apart drift by that much in 25 ms, so this needs something in hardware. A common reference or a shared synchronising signal would do, if the chip truly supports it. I'd also like one 3.3 V sync input or output on a small connector, to mark events from our other equipment.

**Radio.** One antenna for all four, plus an SMA connector for cabled measurements, with a way to choose between them that does not degrade either. Splitting a signal four ways costs 6 dB before losses, and I don't want to pay it: each receiver should do as well as a lone nRF52840 on its own antenna, about -95 dBm at 1 Mbit/s, measured at the SMA on all the channels it uses. At the other extreme, a phone lying next to the pod must not overload it; packets at -10 dBm at the input should still decode. The SMA should survive +10 dBm by mistake. The four paths should agree within 2 dB. The pod never needs to transmit.

My worry is the board deafening itself. Harmonics of 32 MHz crystals fall at 2400, 2432 and 2464 MHz, and the fifth harmonic of high-speed USB's 480 MHz is also 2400 MHz, only 2 MHz from the lowest advertising channel. The wanted signal at that point is a fraction of a picowatt, and anything that enters ahead of the amplifier reaches all four receivers at once. I will compare sensitivity with one receiver running and with everything running at full USB traffic; 1 dB of difference is fine, 5 dB is not.

It will hang from a laptop or sit on a tripod in a lecture hall, in a small plastic case, at room temperature. USB on one short end and the RF connections on the other. Something near 100 x 40 mm is convenient.

Antenna type, amplifier, splitter, any filtering or shielding, the links between the processors and the power arrangement are open. Decoding, following and the PC software are ours.
