# Isolated carrier for pH and conductivity probes in one tank

This is a small carrier board for an aquarium controller. It holds two Atlas Scientific modules, the EZO pH and the EZO conductivity circuit, whose probes hang in the same water. Wired to a common supply, each reads correctly alone and the pH goes wrong as soon as the conductivity probe joins it. The water connects them, and the conductivity module drives current into it.

Each module therefore needs its own isolated supply and its own isolated I2C link, separate from the controller and from each other.

**Controller side.** A 1 m, four-wire cable brings 5 V, ground and I2C at 3.3 V levels, 100 kHz. Both modules are already set to I2C and have different addresses, so they share this one bus. Please stay under 200 mA from the 5 V.

**Module side.** Both plug into sockets, so they can be swapped, and each has a BNC on the board for its probe. They run from 3.3 to 5 V, and 3.3 V is a hard minimum, so a nominal 3.3 V rail that sags is not acceptable. Choose the voltage. The pH module draws under 20 mA; allow 50 mA for conductivity.

**Performance.** The pH reading should move by less than 0.01, about 0.6 mV at the probe, when the conductivity side is powered up or taking a reading. A glass electrode has a source resistance of 50 to 500 megohms, so moisture or flux residue around that BNC is already a load.

**The part people miss.** Isolated supplies are not silent. Each one's switching couples through its transformer to the output side as a whole, and from there the only way home is through the probe and the water.

Check the logic levels too: some I2C isolators have odd low levels on one side, and both links share the controller's bus.

The isolation is there for the measurement; I am not asking for a mains safety rating. The board sits in a vented plastic box beside the tank, in warm, humid, salty air. Two layers, please, and BNCs along one edge.
