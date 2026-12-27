# House node for sharing battery power along a 48 V street cable

By evening some batteries on our lane are full and others are flat. A dozen homes each have a panel, charger and 12 V battery, and our solar co-operative wants to bury a two-core cable so neighbours can lend each other power. This box goes in each house, between battery and street.

**Battery side:** 12 V lead-acid or LiFePO4, 10.5 to 14.6 V, with the family's own solar charger still connected. **Street side:** nominally 48 V, never above 56 V, on up to 100 m of cable. **Power:** 100 W in either direction, which is over 10 A at a low battery.

We don't want a data link between houses. Each node should judge from the street voltage alone whether to give or take, easing off gradually so several houses share the work. But with several homes trading, the two ends of the lane can differ by 5 V. Unequal sharing is acceptable. Nodes hunting, or a jolt when power reverses, are not. The first house on must also be able to bring up a dead street.

Each family sets how much battery to hold in reserve, using two buttons and a small display. The node also counts energy given and received separately, because neighbours settle up. I'd like 1 % at the street terminals from 10 W to 100 W, and the totals must survive a flat battery.

Assume people will wire it backwards, on either side, and connect it live. Someone will put a spade through the cable. A node that fails internally must drop off and leave the street running. If the street itself is shorted, every node must let go unharmed and reconnect once it is mended. Cutting off a short makes 100 m of cable kick back. Lightning nearby is normal here.

Battery and street negatives are common, earthed at one point on the lane, so isolation isn't needed.

It lives in a closed box on an indoor wall, up to 45 °C, no fan, but with an aluminium back plate to bolt to. Aim for 93 % efficiency at full power both ways, and under 0.5 W when nothing is being traded: that comes out of somebody's lighting.
