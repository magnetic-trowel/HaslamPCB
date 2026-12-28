# Heliostat node for a 100-mirror solar furnace

A hundred steerable mirrors will aim at one furnace in our club's field, and each needs a controller on its back.

**The job.** Two 12 V brushed gearmotors (0.6 A running, 2 A stalled) with 5 V Hall encoders, and switch end-stops on both axes. Only one motor runs at a time. We want 0.1° pointing. The board, in a sealed box on the mirror frame, carries a tilt sensor that must repeat to 0.1° with the motors stopped, from -10 to 50 °C once calibrated.

**Power.** Each node has its own 5 W, 12 V-type panel and supercapacitors, no batteries. Tracking needs a second or two of motor per axis each minute. Overnight it may shut down completely.

**The bus.** One shielded pair, 600 m, visits all 100 nodes with sun and aim data every second. It carries no power. Every mirror stands on its own steel post in open ground, so expect earth differences and lightning.

**The part that worries me.** A stuck mirror keeps heating whatever it points at. If the bus goes quiet for 10 s, the panel fades or the processor hangs, the node must still swing 10° off target, either way: about 20 s of one motor from stored energy. It should never track without that much in reserve.

Processor, bus chips and capacitors are your call. Pluggable terminals; we wear gloves.
