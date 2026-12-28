# Power and lighting data over two slip rings

Could you design something for our theatre group? Our revolving stage prop has exactly two good slip-ring contacts, and I need 24 V at 5 A *and* lighting data through them. No radio, please.

My plan is data on the power wires as a high-frequency carrier. One board design, two copies: one under the stage, one on the prop, with a jumper to say which.

Under the stage it takes a 24 V supply (±10 %) and RS-485 from my lighting controller: 100 kbit/s, one way only, all levels repeated 40 times a second. On the prop it gives me the same RS-485 back, plus a protected 24 V output for LED drivers and a small brushed motor, 5 A total including motor start. Ring wiring is about 3 m of 1.5 mm² two-core each side.

What worries me:

- Everything on the prop puts electrical hash on those same wires.
- The parts separating data from power must still work at the full 5 A.
- The brushes bounce. A lost packet is fine, but at full load I want the 24 V output to stay above 18 V through a 2 ms gap, without welding the rings when contact returns or at switch-on.

Lights for "power" and "data arriving" would save me crawling about. It lives in vented plastic boxes, no fan. No firmware if you can avoid it.
