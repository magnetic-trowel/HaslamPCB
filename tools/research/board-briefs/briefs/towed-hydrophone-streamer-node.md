# Eight-hydrophone node for a towed whale-listening streamer

The hose is already designed, so limits first.

**Mechanical.** The streamer is a 100 m oil-filled polyurethane hose, 25 mm inside diameter, wound on a winch. Twelve identical boards sit inside it, about 8 m apart. Each must be no wider than 19 mm, no longer than 150 mm, and no more than 5 mm tall on either face, because the strength ropes run alongside. Parts sit in the oil at up to 5 bar and 0 to 35 °C.

**Hydrophones.** Eight bare piezo elements per node, each roughly 10 nF and -200 dB re 1 V/µPa, on twisted pairs up to 4 m long. Useful band 100 Hz to 40 kHz. Tow vibration below that is huge and must not overload the front end. Input noise should be 5 nV/√Hz or better at 10 kHz, so that the sea sets the floor in all but a flat calm.

**Conversion.** 24 bits, 96 kS/s, all channels simultaneous.

**Trunk.** Four 100 ohm twisted pairs, 26 AWG, enter one end of the board and leave at the other. They carry power, timing and data. Every node adds its samples to those from further aft, so the foremost link moves about 221 Mb/s before framing. How the pairs are shared is open.

**Power.** 48 V at the front of the hose, possibly down to 36 V at the tail. No node may take more than 1.5 W.

Biologists get bearings by beamforming all 96 channels, so the array has to act as one converter. After a fixed correction, sampling must agree within 1 µs end to end, and that correction must be the same after every power-up. Sample clock jitter should stay below 100 ps rms at the last node, eleven relays on.

Two worries. First, the power converter and trunk drivers sit centimetres from sub-microvolt inputs on a board with no room for distance, and any tone they leave in the band looks like an animal. Second, a node that loses power, hangs or shorts its supply must not take away the nodes behind it.

The unit at the front of the hose, which supplies the 48 V and drives the long tow cable, is somebody else's job. Describe your link well enough for them.
