# Pulse buffer and gauge disc for a lithium-thionyl D cell

Our remote water meters must run ten years on one 3.6 V, 19 Ah bobbin-type Li-SOCl2 D cell. Their new cellular radio draws 500 mA for 200 ms, up to four times in ten seconds, every six hours. The cell can't do that, least of all cold.

We want a round board, 32 mm at most, that sits on the cell's end inside its sleeve, 12 mm high with the energy store. The cell arrives with welded tabs; four wires go to the host: supply, ground and 3.3 V I2C.

- The host supply stays between 2.8 and 3.7 V through all four bursts, from -30 to +60 °C, even when an old cell sags to 3.0 V.
- The cell never supplies more than 15 mA to refill the store.
- No single failed part may let current back into the cell, which could vent.
- The board uses under 5 µA average at 20 °C, store leakage and gauge included.
- The host can read charge used and gets a warning months before the end.

Cell voltage is flat almost to the end, so the warning must come from how a rested cell sags under a known pulse of tens of milliamps. The buffer hides exactly that. Meter pits are damp, and a megohm of flux residue would cost us most of the current budget.
