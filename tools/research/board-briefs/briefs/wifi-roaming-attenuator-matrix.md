# Four-by-four attenuator matrix for a Wi-Fi roaming lab

Why does a Wi-Fi client cling to a distant access point instead of moving to a nearer one? Students in my networking lab course have to find out, and at present they carry laptops along a corridor, and no two groups get the same result. I would like the corridor in a box: four access points on one side, four clients on the other, each radio in its own shielded enclosure and cabled to this board, with a script making the clients "walk".

Every access point must reach every client through its own programmable attenuator, so there are sixteen paths, all live at once and all working in both directions. Here is what I need from them:

- 50 ohm SMA, eight ports: access points along one long edge, clients along the opposite one.
- Coverage of 2.4 to 2.5 GHz and 5.15 to 5.9 GHz. I do not need the sub-gigahertz or 6 GHz bands.
- 0 to 60 dB of added attenuation per path at 2.4 GHz and at least 0 to 50 dB in the 5 GHz band, in steps of 0.5 dB and 1 dB respectively.
- Total loss with a path set to zero of no more than 35 dB at 5.9 GHz. Some loss is welcome, since the radios are much too close together. We can screw extra fixed pads onto the cables when we want weaker signals.
- The sixteen paths alike within 2 dB at the zero setting, before correction. After applying a stored correction table, each path should be within 2 dB of its setting when the other fifteen are at maximum.

The difficulty: path A1-B1 may be set to 60 dB, but the signal can also go from A1 to B2, turn round in the combiner there, travel back to A2 and reach B1 that way. There are nine such three-hop detours for every path. How well they are suppressed depends on how the splitters keep their branches apart, and on what comes back from a radio that is a poor match at its connector. With the other fifteen paths at zero, I want the unwanted sum to be at least 30 dB below a zero-set path, across both bands. Purely resistive splitters look marginal by my sums, while wideband ones with isolated branches take area. Choose, and show me the calculation, including the case where a neighbouring radio reflects a third of its voltage.

The ordinary kind of leakage counts as well. Sixteen paths cannot be drawn on one board without crossing, and at 5.9 GHz a signal will happily pass around a pair of attenuators through the air, the board or a shared supply. Leave room for whatever shielding it needs.

Access points transmit up to +23 dBm average, with OFDM peaks about 10 dB higher, and somebody will certainly plug one into a client port. No port may be damaged by that, continuously, at any setting. The ports should also shrug off static from students handling cables, and block up to 5 V DC in case a device feeds power up its antenna lead.

Control is by 100 Mbit Ethernet with a simple text protocol over TCP. A script uploads a table of all sixteen values and the board applies it. All sixteen must change within 10 µs of one another, and I want 100 tables a second for simulating fading. No path may dip towards zero attenuation on the way from one setting to the next, because clients notice a sudden strong signal and roam. At power-up everything should sit at maximum until told otherwise. A USB port for setting the network address and loading firmware is enough; no display.

Remember that clients in this set-up listen to signals near -90 dBm. Processor clocks, Ethernet and any switching converter share the board with the ports, and no tone they generate should leave an SMA above -100 dBm in those bands.

It runs from a 5 V USB-C supply and should need less than 1 A. It will live on a shelf in a classroom at 15 to 35 °C, in a metal box we will have made around it. Up to 300 x 220 mm is fine, with four mounting holes at least and the Ethernet and USB connectors together on a short edge, away from the coax.

An assembly house should be able to place the parts. Splitter type, attenuator chips, how the losses are shared out along the path, the microcontroller and the layer count are for you to settle. The board material matters to cost, so if ordinary laminate is good enough at 5.9 GHz over these lengths, use it, and if it is not, say how much it would hurt. The shielded enclosures, cables and script are my side of the job.

What I would call success: a group in October and a group in March run the same script and see their client change access point at the same moment.
