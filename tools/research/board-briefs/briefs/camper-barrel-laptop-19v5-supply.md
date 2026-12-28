# 12 V camper supply for laptops with a barrel plug

USB-C laptops are easy to charge in a camper these days, but a lot of our customers travel with an older machine that has a round plug and wants 19.5 V. They run it from a mains inverter, which wastes battery and hums. We'd like a plain box: lighter plug on one lead, laptop plug on the other.

**The job**

Output is 19.5 V within 4 %, up to 4.6 A, which is a 90 W adapter. Input is the leisure battery, 11 to 15 V at the box, lead-acid or lithium iron phosphate, sometimes with the engine running and the alternator charging. The input lead is 1.5 m and the output lead 1.2 m; both are soldered or crimped to the board and clamped by the case. We'll supply output leads with different tips. Laptops that expect an identification signal on the centre pin are handled in the lead.

**Going easy on the socket**

Most camper sockets have a 10 A fuse and thin wiring. Ninety watts out needs about 8 A at 12 V and nearly 9 A at 11 V. A 10 A fuse and a spring contact shouldn't live like that for hours. So cap the input at 8 A. We need the full 90 W from 12.5 V upwards. Below that, output power should taper smoothly, to about 80 W at 11 V.

When the cap is reached the output voltage will sag, and most laptops respond by slowing their charging. If one doesn't, and the voltage gets too low to be useful, switch off properly, wait some seconds and try again. What we can't have is a laptop flickering between charging and not charging several times a second.

**Off has to mean off**

- Below about 10.8 V for half a minute, disconnect the laptop to save the battery. Reconnect only once the battery has clearly recovered. A water pump starting causes a dip of a second or so and shouldn't count.
- When the output is off, there should be no voltage on the laptop plug. Our first sample left battery voltage on it, and shorting the plug against the sink blew the socket fuse. A shorted plug must be harmless in any state, including at switch-on.
- If the regulation fails, the output must not go above 22 V for longer than a moment.
- With nothing plugged into the output, draw less than 10 mA from the battery. People will leave it in the socket.

**Heat**

Please aim for 94 % at full power from 12.5 V. That still means about 6 W inside a closed plastic case, around 110 x 65 x 30 mm, no fan and no slots because of crumbs and sand. After two hours at full load in a 35 °C van the outside shouldn't exceed 65 °C, and if it gets smothered it should reduce power or shut down before anything suffers.

It also sits near the van's FM and DAB radio with a metre of wire on each side, so it needs to be quiet electrically.

One light to show it is running. The choice of circuit, protection, and whether a small microcontroller is worthwhile is yours. We will make a few thousand, so ordinary parts, and two layers if the heat allows it.
