# 51 W PoE splitter for a kiosk mini PC

The kiosk already exists, so interfaces first:

| Port | What it carries |
|---|---|
| Ethernet in | RJ45, gigabit plus 802.3bt power, up to 100 m of Cat5e |
| Ethernet out | RJ45, gigabit data only, to the PC |
| Adapter in | 12 V ±5 %, 5 A, 5.5 x 2.5 mm barrel plug, centre positive |
| DC out | 12 V to the PC, 3.8 A continuous |
| Status | open-collector "full power granted" signal on the PC's ground, plus one LED |

We install touch kiosks in libraries and want one cable to each. PoE+ units stop at about 25 W; our PCs need 40 W with the screen on, 45 W at worst. The board should therefore ask for Class 6: 51 W at its input, which arrives anywhere from 42.5 to 57 V. I expect at least 90 % efficiency from Ethernet jack to 12 V at full load.

If the switch grants less than 51 W and no adapter is in, leave the PC off and say so on the status output. A PC that trips the port in the middle of an update is worse than one that never starts. Overloads should be limited on our side for the same reason.

The adapter wins whenever it is plugged in. Connecting or pulling it must not reboot the PC, which misbehaves below 11.0 V. That must hold even after a week on the adapter; our trial unit passed on day one and failed later. Neither source may feed the other.

The 12 V output shares its ground with the PC and the kiosk's metalwork, so the cable side needs 1500 V AC isolation from it. The gigabit pairs have to cross that same barrier close to a switching transformer without dropping packets at full load.

It sits in a closed compartment behind the screen, 55 °C in summer, with no fan. About 5 W of heat has to leave through the board and a metal bracket underneath. The space is 120 x 70 mm with 25 mm of height; RJ45s on one short edge, DC connectors on the other.

Converter, magnetics and changeover method are up to you.
