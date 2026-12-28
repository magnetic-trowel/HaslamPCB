# M.2 network card with pulse-per-second in and out

A timing cabinet, as I build them, holds a GPS clock, a small PC acting as time server, and a rack of gear that takes its time from it over the network. The mini PCs have no room for a normal expansion card, but nearly all of them have a spare M.2 slot meant for an SSD. I want a 2.5 gigabit network card that goes in that slot and also has two little coax sockets: one takes the once-a-second pulse from the GPS clock, the other sends one out so I can put it on a scope and prove the server is right.

The network chip should be from the Intel I226 family, because the Linux driver I rely on already does pulse in and pulse out on that chip's timing pins. It comes in several versions. Before you settle on one, check in its datasheet that the hardware clock and those timing pins are there and usable.

**The slot.** Standard 2280 size, 22 x 80 mm, 0.8 mm thick board, keyed to fit an ordinary NVMe slot. One PCI Express lane is all the chip uses. Many of these PCs have the slot flat against the motherboard, so nothing on the underside, and nothing on top higher than 1.5 mm. That includes the coax and network cables once plugged in. The slot supplies 3.3 V and nothing else. The chip and its supplies can be expected to turn a couple of watts into heat in a case with little airflow, up to 50 °C inside.

**The network jack.** It won't fit on the card. The jack, with its transformers built in, goes on a small bracket board in the PC's back panel, up to 150 mm away, and I'll have that made to match. You choose the cable and the connector on the card and tell me what order the wires come in. It carries four fast pairs at 100 ohm, whatever the transformers need on the chip side, and two link lights. It must hold a 2.5 gigabit link on 100 m of Cat 5e with no errors overnight.

**Pulse in.** GPS clocks vary. Some put out 5 V, some 3.3 V, some want a 50 ohm load and others sag if they see one, so I need to be able to choose the load. With the load on, a 3.3 V clock may give me only about 1.6 V, and that must still trigger cleanly. The clock is usually running before the PC is switched on, and often stays on when it's off. That must not hurt the card or creep into the PC's 3.3 V. Some hold the pulse high for half of every second.

**Pulse out.** At least 1.5 V into 50 ohms, with an edge of a few nanoseconds and no staircase in it, down half a metre of thin coax to the panel.

What I'm after is the server's pulse staying within 50 ns of the GPS pulse, day and night. A fixed delay through the card is fine, I can dial that out. A delay that wanders isn't. The chip's 25 MHz reference sets how steady things are between pulses, and on a card this small it will be sitting near the hottest part.

No Wi-Fi, no GPS receiver on the card, no battery. Six layers is all right if the chip needs it. The maker should fit every part.
