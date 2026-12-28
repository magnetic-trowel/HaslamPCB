# CAN FD and RS-485 adapter that fits inside a Framework laptop

My USB-to-CAN dongle has been ripped out of the laptop twice now, both times while I was fixing somebody's conveyor or pump on a weekend. The laptop is a Framework, with bays for little slide-in USB-C cards. I want the adapter to be one of those cards.

One end is the USB-C plug that mates inside the bay. The other end faces outward and has a small locking connector for a pigtail: CANH, CANL, RS-485 A and B, and ground. CAN FD up to 5 Mbit/s, RS-485 half duplex up to 3 Mbit/s. Both can share one field ground, but that ground must be isolated from the laptop, because last month I found 40 V between a pump skid and my charger. I'd like the barrier to hold 1.5 kV for a minute.

USB full speed is enough. I'd like an STM32G0B1 or similar, since it has USB and CAN FD built in and there's open firmware I can start from. 120 ohm termination on each bus should switch from software, off by default. I also need some way of loading firmware the first time.

The size is the cruel bit. The published card template is a 26 x 30 mm board, 0.8 mm thick, with the plug sunk into a cutout in the middle of one short edge and an M2 screw on each side. The printed shell is open on top, which leaves about 2.9 mm above the board and 1.5 mm below. The laptop around it is grounded aluminium, so the field side is never far from metal.

With both buses driving into terminated lines the isolated side needs about 120 mA at 5 V. Tiny isolated converters are perhaps 50 to 60 % efficient, so that's around half a watt of heat in a closed plastic shell, and they radiate, right beside the laptop's Wi-Fi.

It'll live in the laptop all week, so when the laptop sleeps it must draw under 2.5 mA, field side off.

Four layers and parts on both sides are fine. How you split the isolation is up to you.
