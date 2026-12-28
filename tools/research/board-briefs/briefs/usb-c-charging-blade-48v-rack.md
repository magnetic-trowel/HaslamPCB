# Two-port 100 W USB-C charging card for a 48 V subrack

"Forty people, two ordinary wall outlets, everyone leaves with a full laptop": schools and outdoor events keep asking our rental business for this. Our plan is a 3U, 19-inch subrack with twenty identical cards, each with two USB-C ports on its front edge, all fed from one 48 V bus. A bought-in supply shelf makes the 48 V. I need the card designed.

**The power sums.** Two 15 A, 120 V outlets loaded to 80 % give 2.88 kW. After losses that is about 60 W per port with all forty busy. Any single port must still be able to deliver a full 100 W (20 V, 5 A), and any card must run both ports at 100 W indefinitely. So power has to be shared out, and a controller card in the rack does that. Your card reports and obeys.

**Bus side**

- 48 V nominal, 44 to 54 V in normal use, common to all cards and good for hundreds of amps into a fault until something opens.
- At full output a card draws about 4.5 A.
- Data is CAN at 500 kbit/s, shared by all cards. The card must know which slot it is in from the backplane, so that a swapped card needs no setup. The backplane isn't drawn yet, so you may define the pinout, but it should use a DIN 41612 family connector.

**Swapping cards live.** Staff will pull and insert cards with the rack running and every port in use, sometimes slowly and sometimes crooked. No arcing at the contacts, inrush under 5 A, and a card should stay off until it is fully home. Pulling one at 200 W must be as harmless as plugging one in. Neighbouring cards must not drop a port or lose communication. If a card develops a short, it should disconnect itself before the bus sags enough for the other nineteen to notice, and stay disconnected.

**Port side**

- Fixed 5, 9, 15 and 20 V. PPS is welcome but not required.
- 5 A only when the cable identifies itself as capable of it, 3 A otherwise.
- Older phones that only understand 5 V should still charge.
- No voltage at an empty socket, as the standard requires.
- A shorted, wet or badly behaved cable on one port must leave the other port alone. These sockets will see sticky fingers, static and cables that have been stepped on.

**Sharing without annoying people.** The controller sends each port a power limit and reads back voltage, current, card temperature and state about once a second. When a limit changes, only that port may renegotiate. Its partner on the same card must not blink. We tried a consumer multiport charger where each new arrival made every other laptop drop and reconnect; that is the single complaint I do not want to hear again. If the controller goes silent for more than ten seconds, each port falls back to 60 W on its own, which is the level the wall outlets can always support.

**Heat and space.** The card is a standard 100 x 160 mm Eurocard on a 20.32 mm pitch, so component height is limited to about 13 mm and the back must stay nearly flat. At 95 % efficiency, two full ports leave roughly 10.5 W in that slot, next to a neighbour doing the same. A fan tray pushes air vertically at about 1 m/s, entering at up to 40 °C. The USB sockets are at the front, where hands go, so I don't want the hottest parts just behind them. I would rather a hot card asked for less power than shut a port off, though it must do the latter if the first isn't enough.

**Also wanted**

- One two-colour light per port, readable by a user: charging, limited, fault.
- Firmware updates over CAN, so we never have to open forty ports' worth of cards. A debug header for the bench is fine.
- Parts that can be assembled by machine, except the backplane connector.

We'd build a hundred to start, so cost matters, but a return visit to a school costs more than a better inductor. Converter type and switching frequency, the PD controller, the microcontroller and how the bus protection works are your choices. The supply shelf, backplane board, controller card and fan tray are not part of this job.
