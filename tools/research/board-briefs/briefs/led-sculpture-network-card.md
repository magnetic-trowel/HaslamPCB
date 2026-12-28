# Sixteen-panel driver card for LED sculptures, with inputs

Our light sculptures hang in shopfronts, museum foyers and the odd festival. Pictures come over network cable from a PC, and a card inside the sculpture turns them into signals for ordinary HUB75 LED panels. We use cheap video-wall cards for that. They light panels fine, but every job now wants a beam sensor or a touch plate, and nothing can be plugged *into* them. I want one card that does both, and that our programmer can write his own code for.

What plugs in:

- **Two network sockets, gigabit.** Cards are strung one to the next, up to 50 m apart, and either socket can be in or out. Traffic for later cards passes through at full speed.
- **Sixteen panel sockets,** the standard 16-pin HUB75 ribbon header. Each one feeds two 64 x 64 panels in a chain, so a full card is 256 x 512 pixels. Ribbons are up to 60 cm. Panels want proper 5 V signals.
- **Sixteen sensor inputs** on pluggable screw terminals, cables up to 10 m. Some sensors pull the wire to ground, some drive it to 3.3 V, and the industrial ones give 24 V. I'm happy to set the type for each group of four. People will wire 24 V into the wrong hole, and the public will zap these wires off dry carpet; neither should cost me a card.
- **5 V in,** on screw terminals, from the same supplies as the panels. It sags to 4.5 V when everything goes white. The card may draw 2 A. Panels and sensors get their power elsewhere.

The picture should refresh at least 200 times a second with 10 bits per colour, or it shows as bands when people film it. New pictures arrive 60 times a second, and the card has to hold a complete one while the next comes in. A change on a sensor should be on its way back to the PC within 5 ms.

The programmer wants a Lattice ECP5, since the free tools work with it, and a header for his JTAG lead. He warned me to count pins early: panels, memory, two network ports and inputs nearly fill the usual package.

Trouble I've had with bought cards: ghost lines on panels, worse with longer ribbons and faster clocks. At switch-on the panels flash full white for a second before the card wakes up, which has tripped supplies; I want them dark until it is running. Each pair of panels can pull 15 A or so, and if somebody leaves a ground wire loose, part of that comes back through my ribbon and the network link drops out. Sixteen ribbons all switching at once next to the memory and network parts is, I expect, the bit that needs the most thought.

The card sits in a ventilated steel tray inside the sculpture, 0 to 50 °C, no fan. The tray takes 180 x 120 mm with a screw in each corner. Network sockets and 5 V go on one short side, sensor terminals on the other, ribbons anywhere else. I'd like labels I can read up a ladder, and lights for power, running and each network link.

Which size of chip, memory and network parts, how the inputs are protected, and how many layers are up to you. A normal assembly house has to be able to build it in batches of thirty.
