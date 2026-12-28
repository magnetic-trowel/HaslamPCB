# Power bank whose two cells can be swapped one at a time

I have a drawer full of 21700 cells and a good bench charger, and I want a power bank that treats the cells like torch batteries. Two holders on an open board, one USB-C output at 5 V and 1.5 A. When it runs low I pull one cell, drop in a fresh one, and whatever is plugged in never notices. No charging on the board; the bench charger does that.

So either cell has to carry the whole load alone, without warning, down to 3.0 V. I make that about 2.8 A from one cell once the converter has taken its share. The output should stay above 4.75 V while I pull a cell at full load, scratchy spring contacts included. With two cells in, I don't mind whether they share or the fuller one goes first.

The reason nobody should just wire the holders in parallel: my cells are bare 4 Ah types with about 16 milliohms inside. Put a full one beside a flat one and nearly 30 A rushes across. I want no meaningful current from one cell into the other, ever, whether the bank is running or sitting on the shelf.

I'll also put one in backwards sooner or later, with the other cell working. Nothing should get hot, the output should stay up, and a red light by that holder should tell me. The cells have no protection of their own, so a short on the board mustn't become a fire either.

I need to know which cell to pull, so give each holder a light that comes on when its cell is nearly empty. The bank should switch itself off before it drags a cell below 2.5 V.

An on-off switch is fine. Switched off, it should take under 50 µA from each cell. I'll be handling it bare, so nothing I can touch should pass 60 °C in a 25 °C room at full output. Size is whatever the holders need, but I'd like the whole thing no thicker than the cells and holders already make it.
