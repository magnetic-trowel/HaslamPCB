# Ten seconds of power for the router when the lights flicker

Our student house has old wiring and a supply that blinks. The lights dip for a second or two, the router restarts, and five people lose their calls for three minutes. The cut itself hardly ever lasts ten seconds. I don't want a battery that has to be replaced every few years, so I'd like to do this with supercapacitors.

The board sits in the 12 V lead: the router's own adapter plugs into one side, a short lead to the router comes out of the other, both on the usual 5.5 x 2.1 mm barrel connectors, centre positive. The adapter is rated 12 V, 2 A and can be 5 % off either way. The router takes 15 W at its busiest and is happy anywhere from 10.8 to 13.2 V.

What it should do:

- Carry the full 15 W for ten seconds, starting from a full charge, and still manage that in five years when the capacitors have lost a fifth of their capacitance.
- Never let the router's supply leave its range at the moment of changeover, in either direction. When mains fails, the adapter's output sags away rather than vanishing, and that sag starts not far below what a low adapter gives on a good day.
- Recharge without asking the adapter for more than 1.8 A in total, router included. After a ten-second cut it should be ready again within about a minute, because flickers come in groups.
- Start the router straight away when first plugged in with the capacitors flat. They can fill behind it.

If the cut lasts longer, switch the router off cleanly instead of letting its supply droop and bring it back once when the mains returns. Nothing should flow back into the dead adapter.

It lives on a shelf at up to 35 °C beside the warm router, in a plastic box, so go easy on the capacitors: no cell above its safe voltage, even when they don't match. One light for "charged" is enough.

How many cells, what size and how you get 12 V out of them are up to you. Two layers, please.
