# 128-element X-ray line detector strip, tileable

Bone, stones and metal in food trays on a moving belt: this detector has to show them. It goes into older shielded X-ray cabinets that we refit for small food packers. The cabinet, tube, shielding and interlocks exist and are certified; this job is only the detector under the belt. One board is a 102.4 mm strip of 128 elements. Up to four sit end to end for wider belts.

**Detector**
- Four 32-element photodiode arrays with scintillator, 0.8 mm pitch, on pins: Excelitas VTA0832H (low-energy version) or equivalent. Each element is up to 100 pF at zero bias, with dark current up to 10 pA.
- Open beam gives up to about 5 nA per element. Behind a thick tray it can be 100 pA, and a bone chip changes that by a percent or two.

**Readout**
- 250 lines per second at a belt speed of 0.2 m/s, so 4 ms per line, all elements integrating over the same interval and no dead time between lines.
- Noise no worse than 2 fC rms per element per line with the arrays fitted. That is 0.5 pA averaged over the line.
- After a dark calibration, each element's offset should stay within 1 pA for ten minutes.
- I expect multi-channel charge-integrating converters rather than 128 amplifiers, but that is your call. They are often out of stock at the assembler; I can supply them, and the arrays, as consigned parts.

**Mechanical**
- The elements run to both ends of the board. Neither the board nor anything on it may stick out past the 102.4 mm, because the next strip starts there. Losing one element at a joint is acceptable; software fills it in.
- The beam is a narrow fan along the array line. A lead cover starts 25 mm to one side of that line, and every semiconductor other than the arrays must live under it. Total board depth in the belt direction can be up to 110 mm, with 12 mm of height under the cover.
- All connectors go on the long edge away from the beam.

**Power and data**
- 12 V arrives through the cable, shared by the chain, from an ordinary switching supply. Budget 2.5 W per strip.
- Strips pass data and timing along the chain by short jumpers. The first connects through 3 m of shielded cable to our FPGA receiver, which has LVDS inputs and outputs. We write that side and will follow your framing. All strips must start a line within 10 µs of each other, on a line-start signal from the receiver.
- Each strip should know its place in the chain without our setting switches, and report its temperature.

**What went wrong last time**
- Our prototype showed fixed vertical stripes that moved with humidity, and faint bands that repeated with the data readout. The sensor lines have to travel out from the beam to the lead cover, and over that distance they pick up both leakage and digital activity. The housing is sealed and light-tight, but it sits in a food plant at 5 to 35 °C and the air inside can reach 85 % humidity.
- Differences between neighbouring elements matter more than absolute gain, which we calibrate out.

Image processing, belt encoder and reject gate are outside this board. Four layers would please me; use six if the converter package or the stripes demand it.
