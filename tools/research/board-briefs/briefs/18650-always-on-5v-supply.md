# Always-on 5 V supply with one 18650 that really gets full

Small projects that must never switch off usually end up on a cheap charger module with a boost converter hung on the battery. Such a module ends the charge when the current falls to a set level. If the project draws more than that, it never does, and the cell sits at full voltage for months. I want one board that does this properly.

**In and out**

- Input: USB-C socket, power only, 5 V. Expect 4.5 to 5.5 V at the socket, from phone chargers and laptop ports.
- Cell: one 18650 in a holder on the board, about 3 Ah, bare, with no protection circuit of its own.
- Output: 4.75 to 5.25 V, 0 to 1 A, on a USB-A socket and a two-way screw terminal.

**What it must do**

- With USB present, run the load from USB. The charger sees only the cell, ends the charge, then leaves it alone.
- Pull the plug at 1 A load and the output stays inside its limits. The same goes for putting it back, or a wobbly plug.
- On a 1.5 A charger, fill an empty cell within 10 hours with 500 mA being drawn from the output.
- Never take more than the USB source offers, and never over 1.5 A. The load comes first and charging gets what is left. On a weak port the cell may help out.
- Switch off at about 3.0 V under load and stay off until USB returns, drawing under 20 µA.
- Survive a cell put in backwards, a shorted output, and USB arriving with no cell fitted.
- Don't charge a cell below 0 °C or above 45 °C.

**What to watch**

At 1 A out and a nearly flat cell, the battery side carries close to 2 A, so the holder contacts matter. The charger and converter sit right beside the cell. In open air, keep the cell within about 15 °C of the room, please.

Two lamps are enough, one for charging or full and one for running on battery. No microcontroller. Keep it not much bigger than the cell holder, on two layers.
