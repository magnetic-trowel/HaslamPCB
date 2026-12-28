# USB-C dock for 18 V tool batteries, both directions

Thirty DeWalt 18 V (20V Max) packs, never enough chargers on site: that is our student build team's problem. I want a dock that slides onto a pack: plug in a laptop supply and the pack charges, plug in a phone or laptop and the pack powers it. One USB-C port, no role switch in normal use, and a button to swap when a laptop could go either way.

**Pack side.** Five cells in series, 15 to 21 V, 2 to 5 Ah. We'll fix bought blade contacts in the printed case and solder their short leads to your board. They carry pack plus and minus, the four taps between cells, and a 10 k thermistor which, oddly, is tied to the *positive* terminal. There is no discharge cut-off in these packs; the tool normally does that. So the dock must stop at 3.0 V on the weakest cell, stop charging if any cell passes 4.2 V, and respect temperature. It needn't balance.

**USB side.** Output 5, 9, 15 and 20 V, up to 65 W, but only 60 W unless the cable is marked for more than 3 A. Input from whatever the supply offers: charge at up to 3 A, less from a 30 W phone brick, without tripping it. A 5 Ah pack should take about two hours from a 65 W supply.

What makes me nervous:
- The pack voltage passes right through 20 V, in both directions, and nothing should hiccup there.
- A pack can push over 100 A into a short. Contacts will be dirty and bounce while sliding on, and someone will solder plus and minus backwards.
- At full power I expect about 5 W of heat in a closed printed case with no fan.
- Docks get left on packs. Under 50 µA total idle drain, taps included, please.

A flat pack must still wake up when a charger is connected. LEDs for charge level and fault are enough.

The board has to fit under the pack's footprint: 70 x 55 mm, USB at one short end, contacts at the other. We have eight weeks and about $30 in parts per dock, so use chips in real stock that don't need an NDA to configure.
