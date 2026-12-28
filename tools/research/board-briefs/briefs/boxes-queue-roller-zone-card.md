# Zone card for a 24 V roller conveyor

Most packing halls I fit out want a straight run of conveyor where cartons queue up without shoving each other, and nobody on site wants to look after a PLC. I need a little card, one per zone, that sorts it out with the cards on either side.

**The conveyor.** Zones are 750 mm long, up to twenty in a row, so 15 m. Each has one motorised roller driving the rest by belts, and a photo-eye at its far end. When a box reaches the eye and the zone ahead is taken, stop and hold it. When the zone ahead comes clear, send it on. If nothing has come through for ten seconds or so, let the roller sleep until the card behind says a box is on its way.

**What connects**

| | |
|---|---|
| Supply | 24 V, anywhere from 20 to 28 V, tapped off a trunk cable running under the frame |
| Roller | 24 V, 2 A running, 5 A for up to half a second at start; does its own commutation; 0-10 V speed input, a few milliamps at most |
| Photo-eye | three-wire, 24 V PNP, reflector type, lit when the path is clear, 30 mA |
| Neighbours | one two-core cable each way, up to 1.5 m |

The trunk current doesn't go through the card. The roller has plain power leads, so the card has to switch its 24 V. A heavy carton can push a roller faster than it wants to go, and then it feeds current back. A small screwdriver pot sets speed. The last card takes a dry contact from the packer's push button instead of a neighbour: closed means send.

**Where it goes wrong.** I feed ten zones from each 24 V, 30 A supply. Ten rollers starting together is 50 A and the supply gives up, so they mustn't, whether after a power cut or when a full line is released. Also, by the time a few rollers have started, the minus at one card can be a couple of volts away from the minus at the next. I've had that show up as boxes that weren't there. How you signal over two cores is up to you, but it has to live with that shift, and with being strapped to the roller leads for its whole length.

**When something fails.** A dead card, a cut neighbour cable or an unplugged eye must all look like "zone taken". The box behind waits, and the rest of the line carries on doing what it can. A jammed roller or shorted roller lead shuts down that zone only and shows a red light, and shouldn't blow a fuse I need a ladder to reach.

**Fitting.** It slides into the side channel, so 100 x 45 mm at most and 25 mm high. Pluggable terminals, all along one long edge, because I wire these lying on my back. Lights I can read from the aisle for power, eye, roller and fault. Halls run from 0 to 40 °C and are full of cardboard dust. Plugs get pulled live.

Every card must be identical, with no addresses to set. A small microcontroller is fine as long as I never have to program it. Emergency stop is separate and cuts the 24 V upstream; leave it out.
