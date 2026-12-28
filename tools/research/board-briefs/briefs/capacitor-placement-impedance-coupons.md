# Capacitor placement test board, readable down to 10 milliohms

Our old fixture for training repair technicians told us more about its connectors than about the capacitors, and its pads lifted after a dozen part swaps. The replacement should have no active parts.

Trainees solder one capacitor to a small patch of power and ground copper, measure its impedance by the two-port shunt method, then move it further away. We need two patches, one behaving like a two-layer board and one like a four-layer board with buried planes. Each takes a part right at the ports, then about 10, 50 and 100 mm away. Parts are 0603 and 1206 ceramics, D-case tantalums and 3.5 mm pitch radial electrolytics.

Each patch has its own pair of 50 ohm SMA jacks. Our handheld VNA covers 50 kHz to 1 GHz, with an external common-mode choke. Some lessons add up to 25 V DC through a bias tee.

Add open, short and through calibration pieces, and a known 10 milliohm reference with its own ports. The reference must read within 20 % from 100 kHz to 3 MHz. That signal is 68 dB below the generator, so anything crossing directly between jacks, or any impedance the ports share besides the part, becomes the answer. Loading one patch must not move a neighbour's reading by more than 1 dB.

It has to survive cable torque and fifty solderings per site.
