# Dual-feed -48 V entry board, 10 A

Our customers are community networks and radio clubs running second-hand carrier equipment on hilltops. Each site has two battery strings, positive earthed. This board sits between them and the equipment.

- Inputs: feeds A and B, -40 to -60 V, each on 15 m of cable from a 25 A breaker. Screw terminals for 6 mm² wire.
- Output: 10 A continuous, same terminals, into equipment with up to 4,700 µF at its input. Assume it draws almost nothing until its supply is up.
- The stronger feed carries the load. Neither may ever charge the other, and a dead short on one must not drop the output.
- Survive reversed feeds, a shorted output, and lightning surges of 1 kV through 2 ohm on either feed. The equipment should not restart after a surge.
- Two isolated volt-free contacts, 60 V, 100 mA: "a feed is missing" and "output off". Both must also signal when the board is dead.
- No microcontroller.

Sites are unheated, -30 to 55 °C, no fan. Lose under 6 W at full load.

The awkward case: the equipment is running from a tired string at 44 V when the other returns at 56 V. The capacitors must rise 12 V while the load still draws 10 A. Limit too gently and it trips; too generously and the pass transistor cooks.

Use parts properly in stock.
