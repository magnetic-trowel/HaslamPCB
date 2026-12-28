# GPIB plug that drives a full bus and keeps the PC off our bench ground

A rack of 1980s IEEE-488 instruments in our student lab needs automating this semester. Cheap adapters wire the bus straight to MCU pins: they give up at five instruments and hang the bus when unpowered.

Design a controller that plugs into an instrument's 24-pin GPIB socket or the back of a stacked cable connector. It must drive all sixteen lines with 14 other devices attached (5 V, 48 mA sink), carry the standard terminations, and be invisible to the bus when off. 300 kB/s will do.

The PC side is USB-C, full speed, plus 10/100 Ethernet. Power is always the USB-C 5 V, from the PC or a phone charger, and the total stays under 500 mA. Bus drivers alone can take over 200 mA before any line moves.

Neither the PC's ground nor the network cable's shield may connect to the instrument chassis: that loop puts hum in our microvolt readings. Expect 60 V across the gap, not mains.

Eight data lines can switch at once and must not upset the handshake lines or the USB link.

It hangs from the plug, so keep it within 65 x 90 mm, plug on one short end, cables out of the other. Ten units, 60 dollars each in parts; we can solder the plug and bus drivers ourselves. We write the firmware; choose the rest.
