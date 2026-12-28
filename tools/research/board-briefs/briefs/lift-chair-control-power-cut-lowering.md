# Lift-chair control box that still lowers the chair in a power cut

**Job:** replacement controller for a two-motor lift recliner.

**Supply:** the chair's original brick, 29 V, 2 A. It shuts down above about 2.3 A.

**Motors:** two brushed actuators, lift and recline. 1.5 A working, 5 A if stalled or started hard. Each has internal limit switches with diodes, so current falling to zero is the only end-of-travel signal we get.

**Handset:** also new, so wire it as you like. Five plain buttons on a 2 m cable: lift up/down, recline out/in, and "sit", which returns both to normal. Hold to run, release to stop. Contradictory buttons, a cut cable or one shorted wire: no movement. Soft start and stop. If something jams, stop and back off slightly.

**Power cut:** two 9 V alkaline blocks in series. They must give one full "sit" from fully raised or fully reclined. Measured at 18 V: 0.4 A per motor, 30 s each. Do not attempt lifting on batteries. Old blocks sag badly under a starting motor, and last time the logic reset halfway down.

**Waiting:** blocks get changed every two years. Drain while waiting under 5 µA, with the brick present or absent. The brick must never push current into them. A stalled motor dragging the brick down is not a power cut. Warn when they're weak, before the day they're needed.

**Fit:** old plastic box, 110 x 65 mm board, cables out of one short end, no vents.
